#!/usr/bin/env python3
"""Measure a reference short-form video: pacing, cuts, pauses, loudness, frames.

Pure Python stdlib + ffmpeg/ffprobe. No network, no API key.

Usage:
    python3 analyze_ref.py competitor.mp4 --out-dir ref-study/comp-1

Outputs (inside --out-dir):
    pacing.json   machine-readable metrics
    report.md     short human/agent summary
    frames/*.jpg  evenly spaced stills for caption/emoji inspection
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    return (proc.stderr or "") + (proc.stdout or "")


def probe(video: Path) -> dict:
    out = run([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(video),
    ])
    try:
        data = json.loads(out[out.index("{"):])
    except Exception:
        raise SystemExit(f"ffprobe could not read {video}")
    video_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    audio_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
    num, _, den = (video_stream.get("avg_frame_rate") or "0/1").partition("/")
    try:
        fps = round(float(num) / float(den or 1), 3)
    except ZeroDivisionError:
        fps = 0.0
    return {
        "width": video_stream.get("width"),
        "height": video_stream.get("height"),
        "fps": fps,
        "duration_s": round(float(data.get("format", {}).get("duration") or 0.0), 3),
        "has_audio": bool(audio_stream),
        "video_codec": video_stream.get("codec_name"),
        "audio_codec": audio_stream.get("codec_name"),
        "video_bitrate": video_stream.get("bit_rate"),
        "size_bytes": int(data.get("format", {}).get("size") or 0),
    }


def scene_cuts(video: Path, threshold: float) -> list[float]:
    out = run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
        "-filter:v", f"select='gt(scene,{threshold})',showinfo",
        "-an", "-f", "null", "-",
    ])
    cuts = [round(float(t), 3) for t in re.findall(r"pts_time:([0-9.]+)", out)]
    return sorted(cuts)


def silences(video: Path, noise_db: int, min_s: float) -> list[tuple[float, float]]:
    out = run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
        "-af", f"silencedetect=noise={noise_db}dB:d={min_s}",
        "-f", "null", "-",
    ])
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", out)]
    pairs = []
    for i, start in enumerate(starts):
        end = ends[i] if i < len(ends) else None
        if end is not None:
            pairs.append((round(start, 3), round(end, 3)))
    return pairs


def loudness(video: Path) -> dict:
    out = run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
        "-af", "loudnorm=print_format=json", "-f", "null", "-",
    ])
    block = out[out.rfind("{"):out.rfind("}") + 1]
    try:
        data = json.loads(block)
    except Exception:
        return {}
    def f(key):
        try:
            return round(float(data.get(key)), 2)
        except (TypeError, ValueError):
            return None
    return {"lufs": f("input_i"), "true_peak_db": f("input_tp"), "lra": f("input_lra")}


def extract_frames(video: Path, out_dir: Path, duration: float, count: int) -> list[str]:
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    names = []
    if duration <= 0 or count <= 0:
        return names
    for i in range(count):
        t = duration * (i + 0.5) / count
        name = f"frame_{i + 1:02d}_{t:06.2f}s.jpg"
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
            "-vf", "scale='min(720,iw)':-2", "-q:v", "3", str(frames_dir / name),
        ], capture_output=True)
        if (frames_dir / name).exists():
            names.append(name)
    return names


def main() -> None:
    ap = argparse.ArgumentParser(description="Measure reference video pacing, cuts, pauses and loudness.")
    ap.add_argument("video")
    ap.add_argument("--out-dir", default="ref-study")
    ap.add_argument("--scene-threshold", type=float, default=0.30,
                    help="scene-change score 0-1; lower catches softer cuts (default 0.30)")
    ap.add_argument("--frames", type=int, default=10, help="evenly spaced stills to extract")
    ap.add_argument("--noise-db", type=int, default=-30, help="silence threshold in dB (default -30)")
    ap.add_argument("--min-silence", type=float, default=0.25, help="minimum pause length in seconds")
    args = ap.parse_args()

    video = Path(args.video)
    if not video.is_file():
        raise SystemExit(f"analyze_ref error: video not found: {video}")
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise SystemExit(f"analyze_ref error: {tool} not on PATH")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    info = probe(video)
    cuts = scene_cuts(video, args.scene_threshold)
    pauses = silences(video, args.noise_db, args.min_silence) if info["has_audio"] else []
    audio = loudness(video) if info["has_audio"] else {}

    duration = info["duration_s"] or 0.0
    bounds = [0.0] + cuts + [duration]
    shots = [round(b - a, 3) for a, b in zip(bounds, bounds[1:]) if b - a > 0.05]
    cuts_per_10s = round(len(cuts) / (duration / 10), 2) if duration > 0 else 0.0
    pauses_total = round(sum(b - a for a, b in pauses), 2)
    longest_pause = round(max((b - a for a, b in pauses), default=0.0), 2)
    voiced_ratio = round(1 - (pauses_total / duration), 3) if duration > 0 else None

    frames = extract_frames(video, out_dir, duration, args.frames)

    pacing = {
        "file": video.name,
        "specs": info,
        "loudness": audio,
        "cuts": {
            "count": len(cuts),
            "timestamps_s": cuts,
            "cuts_per_10s": cuts_per_10s,
            "avg_shot_s": round(statistics.mean(shots), 2) if shots else None,
            "median_shot_s": round(statistics.median(shots), 2) if shots else None,
        },
        "speech": {
            "pauses_ge_min": len(pauses),
            "pauses": pauses,
            "pauses_total_s": pauses_total,
            "longest_pause_s": longest_pause,
            "voiced_ratio": voiced_ratio,
        },
        "frames": frames,
        "params": {
            "scene_threshold": args.scene_threshold,
            "noise_db": args.noise_db,
            "min_silence_s": args.min_silence,
        },
    }
    (out_dir / "pacing.json").write_text(json.dumps(pacing, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        f"# Reference pacing — {video.name}",
        "",
        f"- **Specs:** {info['width']}x{info['height']} @ {info['fps']} fps · **Duration:** {duration}s",
        f"- **Loudness:** {audio.get('lufs')} LUFS / {audio.get('true_peak_db')} dBTP",
        f"- **Cut cadence:** {len(cuts)} cuts ({cuts_per_10s} cuts/10s) · "
        f"avg shot {pacing['cuts']['avg_shot_s']}s (median {pacing['cuts']['median_shot_s']}s)",
        f"- **Speech density:** {round((voiced_ratio or 0) * 100, 1)}% voiced · "
        f"{len(pauses)} pauses >= {args.min_silence}s (total {pauses_total}s, longest {longest_pause}s)",
        "",
        "## How to read this",
        "",
        f"- Target cut cadence for your edit: **{cuts_per_10s} cuts/10s**.",
        f"- Cut pauses longer than **{max(round(longest_pause, 2), 0.3)}s**; anything above "
        f"{args.min_silence}s already reads as dead air on this style.",
        f"- Master to **{audio.get('lufs')} LUFS / {audio.get('true_peak_db')} dBTP** to sit level with it.",
        "",
        "## Extracted frames (inspect caption font, placement, stroke, emoji density)",
        "",
    ]
    for name in frames:
        stamp = re.search(r"_([0-9.]+)s\.jpg$", name)
        lines.append(f"- `{stamp.group(1) + 's' if stamp else name}` — `frames/{name}`")
    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Wrote {out_dir / 'pacing.json'}")
    print(f"Wrote {out_dir / 'report.md'}")
    print(f"Extracted {len(frames)} frames into {out_dir / 'frames'}")


if __name__ == "__main__":
    sys.exit(main())
