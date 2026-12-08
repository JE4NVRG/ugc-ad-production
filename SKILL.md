---
name: ugc-ad-production
description: Use when producing AI UGC ads. Teardown, script, montage.
version: 1.0.0
author: JE4NDEV
license: MIT
metadata:
  hermes:
    tags: [ugc, ads, video, ffmpeg, tiktok, reels, captions, creative]
---

# UGC Ad Production

Pipeline for short-form vertical ads (TikTok / Reels / Shorts) that reads as native, not as an agency spot. Six stages, each with a hard gate: **teardown → angle → script → stills → clips → montage → QA**.

Work the stages in order. Skipping teardown is how an ad ends up looking like the model's idea of an ad instead of the feed's idea of one.

## Non-negotiable rules

1. **Measure a winner before you write anything.** Run `scripts/analyze_ref.py` on 1–3 competitor ads in the same niche and use their cut cadence, pause length and loudness as the target. Your taste is not the reference; the feed is.
2. **One hook, one promise, one CTA per ad.** If a second idea fits, it is a second ad, not a longer script.
3. **Speech first.** Write for the ear and the mouth, not the page: contractions, short clauses, no subordinate-clause pile-ups. Read it out loud once before generating audio.
4. **Never copy a real person's face.** Reference images give composition, light, wardrobe, color and camera feel. Consent and likeness are a production blocker, not a detail.
5. **Burn captions and master audio to the platform's level.** An ad that is 6 dB quieter than the feed gets scrolled. Target −14 LUFS / −2 dBTP, captions inside the middle safe zone.
6. **QA every keyframe.** `work/verify/beat*.png` must show captions inside the safe zone, no mouth or product label covered, no mid-word cut.
7. **Declare the model cost per ad before generating.** State the model, the seconds, and the estimated total. Do not start a batch whose cost is unstated.

## Stage 1 — Teardown (reference intel)

```bash
python3 scripts/analyze_ref.py ref/competitor.mp4 --out-dir ref/comp-1
```

Reads: `pacing.json` (cuts, cuts per 10s, pause stats, LUFS) and `frames/`.

From the frames, record in the brief:
- caption style: font weight, casing, stroke, max words per line, y-position
- emoji/sticker density: one hook callout or 1–2 inline accents, never every line
- cut rhythm: `cuts_per_10s` from the reference, ±20% is the target
- pause ceiling: longest pause that survives before it reads as dead air (usually 0.3–0.45s)

If a transcript is needed, transcribe the reference with the STT already available in the runtime; do not hand-wave it.

## Stage 2 — Angle

Write one sentence: *"For [audience] who [situation], this shows [change] by [mechanism]."* Then choose the proof: demo, before/after, objection kill, or social proof. The angle picks the format; the format does not pick the angle.

## Stage 3 — Script

See `references/hooks-and-scripts.md` for the hook archetypes, the 3-beat spine and the CTA rules.

Output per ad: 3 hook variants × 1 body × 2 CTAs, each with a second-by-second beat sheet and a spoken word count. Budget spoken words at ~2.6 words/second for a natural pace: 30s ≈ 75–85 words.

Reject a hook that needs context to land. If it does not work in the first 1.5 seconds standing alone, it is not a hook.

## Stage 4 — Stills

See `references/prompt-craft.md`. The stills carry realism: skin texture, imperfect light, phone-camera depth of field, lived-in background. Avoid the tells: glossy studio light, symmetrical composition, perfect teeth, plastic skin, floating product.

Generate 3–4 candidates per scene, keep the one whose hands and eyes survive inspection, and keep the prompt that produced it.

## Stage 5 — Clips

Image-to-video or text-to-video, 5–10s per shot, 9:16 native. Route the model by cost/quality, not by habit — see `references/model-routing-and-captions.md`.

Keep every shot's source dialog synchronized: a line of narration per shot, no dialogue split across a cut.

## Stage 6 — Montage

```bash
python3 scripts/montage.py --config edit.json --trim-silences
```

Does, in one pass: normalize to 1080×1920/30fps, trim internal pauses longer than `max_pause_s` (keeps a 120 ms breath), concat, two-pass loudness master, burn ASS captions, and write `work/timeline.json` plus one keyframe per shot in `final/verify/`.

Template and every field: `templates/edit.example.json`.

Flags:
- `--fit crop` fills 9:16 and cuts overflow (use for 16:9 sources); default `pad` letterboxes
- `--max-pause 0.30` tighter than the default 0.35s
- `--no-captions` for a clean master you will caption elsewhere
- `--keep-work` keeps `clip*_norm.mp4`

## Stage 7 — QA gate

Ship only when all of these hold:

- [ ] `final/final.mp4` is 1080×1920, H.264, yuv420p, `+faststart`
- [ ] audio −14 LUFS ±1 and true peak ≤ −2 dBTP (the script prints both)
- [ ] every `final/verify/beat*.png` inspected: captions inside the safe zone, nothing covered
- [ ] no cut lands mid-word; no shot starts on a blink
- [ ] the first frame alone communicates the promise
- [ ] the ad does not claim a result the product cannot deliver

A missing keyframe inspection is not a pass. Say which checklist items you verified and which you did not.

## Layout

```
edit.json            # your config (see templates/)
ref/                 # reference studies: pacing.json, report.md, frames/
final/final.mp4      # deliverable
final/verify/*.png   # QA keyframes
work/timeline.json   # exact cut times + captions
```

## Platform note (Windows / git-bash)

Pass native paths to the scripts (`F:/projeto/clip.mp4`, not `/f/projeto/clip.mp4`). MSYS-style paths reach bash but not the Python interpreter, and the scripts report `clip not found` for a file that exists. The same applies inside `edit.json`.

