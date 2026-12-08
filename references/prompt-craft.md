# Prompt craft for hyper-real UGC stills

The goal is a photo that looks shot on a phone by a person who is not a photographer, of a product that is really there.

## Prompt skeleton

Fill in this order; it keeps the model from drifting to stock-photo defaults:

```
[shot type + lens feel] of [subject: age range, wardrobe, one specific garment],
[action: what the hands are doing], [product placement: where and at what scale],
[location: room, objects, time of day, one sign of use],
[light: source, direction, quality, one imperfection],
[camera: phone sensor feel, slight grain, mild motion blur, imperfect framing],
[color: palette, white balance bias],
[exclusions]
```

Example:

```
Vertical 9:16 close-up of a 32-year-old Brazilian woman in an oversized grey
sweatshirt holding a phone at chest height, awkwardly mid-laugh, sitting on a
kitchen floor with a coffee mug and a scuffed cabinet behind her, morning window
light from the left with a hard shadow edge, phone-camera depth of field with the
background slightly soft, faint sensor grain, imperfect off-center framing,
warm white balance, no studio lighting, no retouching, no logo, no text
```

## Realism tells (add these)

- imperfect posture, hands caught mid-motion, a hair out of place
- one visible sign of use: scuff, stain, cable, crumpled cloth
- mixed color temperature (window + warm bulb)
- slight framing error: subject too close to the edge, horizon off
- skin with pores, uneven tone, no glow

## AI tells (exclude these)

- symmetrical composition, centered hero product, floating object
- glossy rim-light, softbox sheen, studio backdrop
- perfect teeth, plastic skin, over-smooth hair
- text, logos, watermarks, UI, watercolor/bokeh overuse
- hands holding objects in impossible grips; check fingers before you pay for video

## Workflow

1. Build 3–4 prompt variants that differ in **one** variable (light, framing, wardrobe), not in everything.
2. Generate stills, keep the one whose hands and eyes survive a zoom.
3. Record the winning prompt next to the asset — an unrecorded success cannot be reproduced.
4. Reuse one environment prompt across an ad set so shots cut together; vary subject and angle, not the room.

## Likeness rule

Reference images may inform composition, light, wardrobe and palette. They may not reproduce an identifiable person. If a reference is a real creator, describe the *look*, never the *face*: "same neutral expression and eye direction", not "same face". Paid UGC talent needs written usage rights, and that is a blocker before generation, not after.
