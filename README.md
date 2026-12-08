# UGC Ad Production

A vendor-neutral pipeline for AI UGC ads: measure a winning reference, write the script against its pacing, generate stills and clips, then assemble a finished 9:16 MP4 with trimmed dead air, mastered loudness and burned native captions.

Two stdlib-only Python scripts and a set of opinionated references. No API key, no framework, no browser. FFmpeg does the work.

```bash
python3 scripts/analyze_ref.py ref/competitor.mp4 --out-dir ref/comp-1
python3 scripts/montage.py --config edit.json --trim-silences
```

## Why this exists

Most "UGC ad" toolkits are a thin UI over one paid generator: the moment you change providers, the workflow dies. Here the generation step is deliberately out of scope — the scripts take **files**, so you can produce the shots with any model (or a real phone) and keep the same montage, caption and QA path.

## Requirements

- `ffmpeg` and `ffprobe` on PATH (5.x+; tested on 9.0)
- Python 3.9+ (no packages to install)

## Install

**As an agent skill** (Hermes, Claude Code, any SKILL.md-aware runtime): copy this directory into your skills folder. The `SKILL.md` frontmatter already describes when to use it.

**As plain scripts:** clone and run; nothing else needed.

## What each script does

### `scripts/analyze_ref.py`

Measures a reference short:

- specs: resolution, fps, duration
- cut cadence via scene detection (`cuts`, `cuts/10s`, average and median shot length)
- pause distribution via `silencedetect` (count, total, longest, voiced ratio)
- loudness via `loudnorm` (LUFS + true peak)
- evenly spaced JPEG frames for caption/emoji inspection

Writes `pacing.json`, `report.md` and `frames/`.

```
python3 scripts/analyze_ref.py video.mp4 --out-dir ref/comp-1 \
  --scene-threshold 0.30 --frames 10 --noise-db -30 --min-silence 0.25
```

### `scripts/montage.py`

One pass from clips to a publishable master:

1. normalize every clip to 1080×1920/30fps (`--fit pad|crop`)
2. optionally trim internal pauses longer than `max_pause_s`, keeping a 120 ms breath
3. concat
4. two-pass loudness master to `lufs` / `true_peak`
5. burn ASS captions (bold white, black outline, wrapped to `max_chars_per_line`)
6. write `work/timeline.json` and one QA keyframe per shot in `final/verify/`

Config: see `templates/edit.example.json`. Flags: `--no-captions`, `--trim-silences`, `--max-pause`, `--fit`, `--keep-work`.

## Verified run

Windows 11, ffmpeg 9.0.1, Python 3.14, three source clips (16:9 screen recordings, 3.5s + 3.5s + 3.5s trimmed):

```
clip 1: removed 2 pause(s) > 0.35s
clip 2: removed 3 pause(s) > 0.35s
final: final/final.mp4
  1080x1920 · 8.85s · audio -13.7 LUFS / -2.0 dBTP
  keyframes: final/verify/beat*.png
```

Keyframe inspection confirmed the caption band sits in the lower third, inside the safe zone, not covering the speaker.

## Method notes

`SKILL.md` is the operating procedure; the `references/` files carry the craft:

- `hooks-and-scripts.md` — hook archetypes, 3-beat spine, CTA rules, testing matrix
- `prompt-craft.md` — prompt skeleton for hyper-real UGC stills, realism vs. AI tells, likeness rule
- `model-routing-and-captions.md` — caption spec, 1080×1920 safe zones, cost-per-ad routing

## License

MIT. See `LICENSE`.

Inspired by the open-source `machinas-ugc-studio` (MIT) — this repo is an independent, vendor-neutral implementation: no dependency on any generation broker, ASS-only captions, and a QA gate that produces keyframes and a timeline.
