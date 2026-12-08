#!/usr/bin/env python3
"""Assemble vertical UGC ads from clips: trim dead air, master loudness, burn captions.

Pure Python stdlib + ffmpeg/ffprobe. No network, no API key, no browser.

Quick start:
    python3 montage.py --config edit.json

Config shape (see templates/edit.example.json):

{
  "output": "final/final.mp4",
  "width": 1080, "height": 1920, "fps": 30,
  "max_pause_s": 0.35,
  "lufs": -14, "true_peak": -2,
  "captions": {"enabled": true, "font": "Arial", "size": 72,
               "primary": "&H00FFFFFF", "outline": "&H00000000",
               "outline_w": 6, "margin_v": 420},
  "clips": [
    {"src": "clip1.mp4", "t_in": 0.0, "t_out": 4.2,
     "caption": "linha 1\\nlinha 2", "trim_silences": true}
  ]
}
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


# ---------------------------------------------------------------- ffmpeg helpers

def ffmpeg(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y", *args],
        capture_output=True, text=True, errors="replace", cwd=str(cwd) if cwd else None,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}): {' '.join(args)}\n{proc.stderr[-2000:]}")
    return proc


def stderr_of(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    return (proc.stderr or "") + (proc.stdout or "")


def probe(path: Path) -> dict:
    out = stderr_of(["ffprobe", "-v", "error", "-print_format", "json",
                     "-show_format", "-show_streams", str(path)])
    try:
        data = json.loads(out[out.index("{"):])
    except Exception:
        raise RuntimeError(f"ffprobe could not read {path}")
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
    return {
        "duration": float(data.get("format", {}).get("duration") or 0.0),
        "width": video.get("width"),
        "height": video.get("height"),
        "fps": video.get("avg_frame_rate"),
        "has_audio": bool(audio),
    }


def measure_loudness(path: Path) -> dict:
    out = stderr_of(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path),
                     "-af", "loudnorm=print_format=json", "-f", "null", "-"])
    block = out[out.rfind("{"):out.rfind("}") + 1]
    try:
        data = json.loads(block)
    except Exception:
        return {}
    def f(key):
        try:
            return float(data[key])
        except (KeyError, TypeError, ValueError):
            return None
    return {
        "i": f("input_i"), "tp": f("input_tp"), "lra": f("input_lra"),
        "thresh": f("input_thresh"), "offset": f("target_offset"),
    }


def find_pauses(path: Path, threshold_db: int, min_s: float) -> list[tuple[float, float]]:
    out = stderr_of(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path),
                     "-af", f"silencedetect=noise={threshold_db}dB:d={min_s}", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", out)]
    return [(s, ends[i]) for i, s in enumerate(starts) if i < len(ends)]


# ---------------------------------------------------------------- per-clip stages

def normalize_clip(src: Path, dst: Path, width: int, height: int, fps: int,
                   t_in: float | None, t_out: float | None, fit: str = "pad") -> None:
    info = probe(src)
    args: list[str] = ["-i", str(src)]
    if not info["has_audio"]:
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    if t_in is not None:
        args += ["-ss", f"{t_in:.3f}"]
    if t_out is not None:
        args += ["-to", f"{t_out:.3f}"]
    if fit == "crop":
        geometry = (f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                    f"crop={width}:{height}")
    else:
        geometry = (f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                    f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black")
    vf = f"{geometry},fps={fps},setsar=1,format=yuv420p"
    args += [
        "-vf", vf, "-af", "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart", str(dst),
    ]
    ffmpeg(args)


def trim_pauses(src: Path, dst: Path, max_pause_s: float, min_keep_s: float = 0.25) -> tuple[bool, int]:
    """Cut internal pauses longer than max_pause_s, keeping a short natural breath."""
    total = probe(src)["duration"]
    pauses = find_pauses(src, -32, max_pause_s)
    if not pauses:
        return False, 0

    keep: list[tuple[float, float]] = []
    cursor = 0.0
    for start, end in pauses:
        if start > cursor + min_keep_s:
            keep.append((cursor, start + 0.12))          # keep 120 ms breath after speech
        cursor = max(cursor, end - 0.12)
    if total > cursor + min_keep_s:
        keep.append((cursor, total))
    keep = [(a, b) for a, b in keep if b - a >= min_keep_s]
    if not keep or (len(keep) == 1 and keep[0][1] - keep[0][0] >= total - 0.05):
        return False, 0

    parts, filters = [], []
    for i, (a, b) in enumerate(keep):
        filters.append(f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[v{i}]")
        filters.append(f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS[a{i}]")
        parts.append(f"[v{i}][a{i}]")
    filters.append(f"{''.join(parts)}concat=n={len(keep)}:v=1:a=1[vo][ao]")
    ffmpeg([
        "-i", str(src), "-filter_complex", ";".join(filters),
        "-map", "[vo]", "-map", "[ao]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k", str(dst),
    ])
    return True, len(pauses)


# ---------------------------------------------------------------- audio + captions

def master_audio(src: Path, dst: Path, lufs: float, true_peak: float) -> dict:
    m = measure_loudness(src)
    if not m or m.get("i") is None:
        shutil.copyfile(src, dst)
        return {}
    ffmpeg([
        "-i", str(src),
        "-af", (f"loudnorm=I={lufs}:TP={true_peak}:LRA=11:"
                f"measured_I={m['i']}:measured_TP={m['tp']}:measured_LRA={m['lra']}:"
                f"measured_thresh={m['thresh']}:offset={m['offset']}:linear=true"),
        "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", str(dst),
    ])
    return measure_loudness(dst)


def ass_time(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h:d}:{m:02d}:{s:05.2f}"


def ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


def build_ass(segments: list[dict], cfg: dict, width: int, height: int) -> str:
    cap = cfg.get("captions", {})
    font = cap.get("font", "Arial")
    size = int(cap.get("size", 72))
    primary = cap.get("primary", "&H00FFFFFF")
    outline = cap.get("outline", "&H00000000")
    outline_w = cap.get("outline_w", 6)
    margin_v = int(cap.get("margin_v", 420))
    max_chars = int(cap.get("max_chars_per_line", 22))

    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{font},{size},{primary},&H00FFFFFF,{outline},&H64000000,-1,0,0,0,100,100,0,0,1,{outline_w},2,2,60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [head]
    t = 0.0
    for seg in segments:
        dur = seg["duration"]
        text = (seg.get("caption") or "").strip()
        if text and dur > 0:
            wrapped: list[str] = []
            for raw in text.split("\n"):
                words, line = raw.split(), ""
                for word in words:
                    candidate = f"{line} {word}".strip()
                    if len(candidate) <= max_chars:
                        line = candidate
                    else:
                        if line:
                            wrapped.append(line)
                        line = word
                if line:
                    wrapped.append(line)
            body = "\\N".join(ass_escape(w) for w in wrapped)
            lines.append(f"Dialogue: 0,{ass_time(t)},{ass_time(t + dur)},Caption,,0,0,0,,{body}")
        t += dur
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- main pipeline

def main() -> None:
    ap = argparse.ArgumentParser(description="Assemble a vertical UGC ad: trim, master, caption, verify.")
    ap.add_argument("--config", required=True, help="path to edit.json")
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--trim-silences", action="store_true", help="force dead-air trimming on every clip")
    ap.add_argument("--max-pause", type=float, default=None, help="override max_pause_s")
    ap.add_argument("--fit", choices=["pad", "crop"], default=None,
                    help="pad = letterbox into 9:16; crop = fill 9:16 and cut the overflow")
    ap.add_argument("--keep-work", action="store_true", help="keep intermediate files")
    args = ap.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise SystemExit(f"montage error: {tool} not on PATH")

    cfg_path = Path(args.config).resolve()
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    base_dir = cfg_path.parent

    clips = cfg.get("clips") or []
    if not clips:
        raise SystemExit("montage error: config has no clips")

    width = int(cfg.get("width", 1080))
    height = int(cfg.get("height", 1920))
    fps = int(cfg.get("fps", 30))
    max_pause = float(args.max_pause if args.max_pause is not None else cfg.get("max_pause_s", 0.35))
    fit = (args.fit or cfg.get("fit", "pad")).lower()
    if fit not in ("pad", "crop"):
        raise SystemExit("montage error: fit must be 'pad' or 'crop'")
    lufs = float(cfg.get("lufs", -14))
    peak = float(cfg.get("true_peak", -2))

    out_path = (base_dir / cfg.get("output", "final/final.mp4")).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    work = (base_dir / cfg.get("work_dir", "work")).resolve()
    if work.exists() and not args.keep_work:
        shutil.rmtree(work)
    work.mkdir(parents=True, exist_ok=True)

    # 1. normalize + optional pause trim
    segments: list[dict] = []
    for i, clip in enumerate(clips, start=1):
        src = (base_dir / clip["src"]).resolve()
        if not src.is_file():
            raise SystemExit(f"montage error: clip not found: {src}")
        norm = work / f"clip{i}_norm.mp4"
        normalize_clip(src, norm, width, height, fps, clip.get("t_in"), clip.get("t_out"), fit)

        want_trim = args.trim_silences or bool(clip.get("trim_silences"))
        current = norm
        if want_trim:
            trimmed = work / f"clip{i}_trim.mp4"
            did_trim, count = trim_pauses(norm, trimmed, max_pause)
            if did_trim:
                current = trimmed
                print(f"  clip {i}: removed {count} pause(s) > {max_pause}s")
        duration = probe(current)["duration"]
        segments.append({"index": i, "path": current, "duration": duration,
                         "caption": clip.get("caption", "")})

    # 2. concat
    concat_list = work / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{s['path'].as_posix()}'" for s in segments) + "\n", encoding="utf-8")
    joined = work / "joined.mp4"
    ffmpeg(["-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(joined)])

    # 3. audio master
    mastered = work / "mastered.mp4"
    final_audio = master_audio(joined, mastered, lufs, peak)

    # 4. captions
    captions_on = not args.no_captions and cfg.get("captions", {}).get("enabled", True)
    if captions_on:
        (work / "captions.ass").write_text(build_ass(segments, cfg, width, height), encoding="utf-8")
        ffmpeg([
            "-i", str(mastered), "-vf", "ass=captions.ass",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-c:a", "copy", "-movflags", "+faststart", str(out_path),
        ], cwd=work)
    else:
        ffmpeg([
            "-i", str(mastered), "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
            "-color_trc", "bt709", "-c:a", "copy", "-movflags", "+faststart", str(out_path),
        ])

    # 5. verify
    info = probe(out_path)
    final_loud = measure_loudness(out_path)
    verified = out_path.parent / "verify"
    verified.mkdir(parents=True, exist_ok=True)
    timeline, t = [], 0.0
    for seg in segments:
        mid = t + seg["duration"] / 2
        shot = verified / f"beat{seg['index']}.png"
        ffmpeg(["-ss", f"{mid:.3f}", "-i", str(out_path), "-frames:v", "1",
                "-vf", f"scale={width // 2}:-2", str(shot)])
        timeline.append({"index": seg["index"], "start": round(t, 3),
                         "end": round(t + seg["duration"], 3),
                         "caption": seg["caption"], "keyframe": str(shot)})
        t += seg["duration"]

    (work / "timeline.json").write_text(
        json.dumps({"output": str(out_path), "total_s": round(t, 3), "segments": timeline},
                   indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nfinal: {out_path}")
    print(f"  {info['width']}x{info['height']} · {round(info['duration'], 2)}s · audio "
          f"{round(final_loud.get('i') or 0, 1)} LUFS / {round(final_loud.get('tp') or 0, 1)} dBTP")
    print(f"  timeline: {work / 'timeline.json'}")
    print(f"  keyframes: {verified}/beat*.png  (inspect caption placement before shipping)")
    if not args.keep_work:
        for f in work.glob("clip*_norm.mp4"):
            f.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
