# Captions, safe zones and model routing

## Captions: the look that reads native

- rounded or neutral sans, **bold**, sentence case (not ALL CAPS)
- white fill `&H00FFFFFF` with a real black outline `&H00000000`, outline 5–7 at 1080 wide
- 2 lines max, 18–22 characters per line, 3–4 words per line
- one caption chunk per spoken sentence; chunk boundaries follow speech, not the cut
- emoji: one hook callout or one inline accent. More reads as spam

The engine writes `captions.ass` with these defaults and burns it. Override per ad in `edit.json`:

```json
"captions": {
  "enabled": true, "font": "Arial", "size": 72,
  "primary": "&H00FFFFFF", "outline": "&H00000000",
  "outline_w": 6, "margin_v": 420, "max_chars_per_line": 22
}
```

## Safe zones (1080×1920)

| Zone | Keep free because |
|---|---|
| top 0–220 px | app header, progress, "Following" |
| right 0–180 px from x=900 | like/comment/share stack |
| bottom 0–430 px | description, music, CTA button, nav bar |
| caption band ≈ y 1300–1490 | the only reliably visible band → `margin_v` 420–620 |

Rules of thumb:
- Keep the subject's eyes in the upper third and the product in the middle third.
- Anything a viewer must read goes in the caption band; anything decorative can live elsewhere.
- `margin_v` is measured from the bottom. `420` puts the text block just above the bottom UI; raise it to `560–620` when the shot's lower area holds the product.

## Audio

- master to **−14 LUFS, true peak ≤ −2 dBTP** (the script does this in two passes)
- voice intelligible on a phone speaker: cut below 90 Hz, no low-end mud
- music bed 18–22 dB under the voice; duck it if the runtime's mixer supports it
- never normalize a quiet take to fix a bad take — regenerate the voice instead

## Model routing

Pick by **cost per finished ad**, not by which model is trending. Compute it before the batch:

```
cost_per_ad = (seconds of video × $/s) + (stills × $/img) + (voice chars × $/1k) + music
```

Reference points (verify live prices before quoting a client):

| Tier | Typical use | Indicative cost for a 4×10s ad |
|---|---|---|
| cheap video model | iteration, talking heads, internal drafts | ~$0.8–1.5 |
| mid video model (720p, audio native) | publishing when the cheap tier shows artifacts | ~$4–9 |
| premium model | hero shots only, 1 per ad | +$2–7 per shot |
| stills | 3–4 candidates per scene | ~$0.05–0.35 per scene |
| voice | 30s script, ~80 words | ~$0.03–0.10 |
| music | one bed per ad | ~$0.05–0.10 |

Rules:
- Iterate on the cheap tier, publish on the mid tier, spend premium only on the shot that carries the hook.
- A model that returns audio natively saves an entire voice step; price that in.
- Prefer providers with per-generation quoting and idempotency keys: a failed generation must cost $0, and a retry must not double-charge.
- Do not lock the pipeline to one broker. The scripts here take files, not vendors, so swapping the generator never touches the montage.

## Cheap-first ladder

1. Generate stills, inspect hands/eyes/teeth.
2. Generate one 5s clip of the hook shot on the cheap tier.
3. If motion is clean, batch the rest on the same tier.
4. Re-generate only the shots the QA gate rejects, on the next tier up.
5. Publish; keep the winning prompt and settings next to the asset.
