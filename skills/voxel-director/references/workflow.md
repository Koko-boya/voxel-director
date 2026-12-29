# From an idea to a film

## Questions worth asking

Only those whose answer changes the work: What happens? Where will it be shown? Silent or with sound? Which material exists, and may it be used? Everything else gets a default that you name.

| Shown on | Shape | Template |
|---|---|---|
| Reels, Shorts, TikTok, full height | 1080 x 1920, safe area right .86, bottom .12 | `silent-short` |
| The same places, square picture between bars | 1080 x 1080 on a 1080 x 1920 canvas | `lyric-square` |
| YouTube, screens | 1920 x 1080 or 1280 x 720 | `landscape-loop` |
| Feed posts | 1080 x 1080 without `delivery` | `demo` |

The *picture* is what is rendered. The *canvas* only adds bars at export; it never scales the picture. Lettering and faces must fit the picture's safe area, not the canvas.

## Using a reference video

Run `review <reference> --motion` and look at the contact sheet. Write down per shot: what the eye follows, how large it is at the start and at the end, what moves near the lens and what far away, the action, how long a word can be read, and the shape on which the next shot begins. Take the grammar, not the content.

Be plain about what you know. A contact sheet shows single frames. File data shows length and rate. Neither tells how it feels or what is sung.

## Planning shots

One line per shot, before any building:

```
2  2.75-5.0 s  she lets the light go   eye: heart, small to large   near: petals   word LITTLE above the roof   out: heart in the empty sky
3  5.0-8.0 s   it comes down to him    eye: heart to face           near: leaves   word LIGHT beside the moon   in: heart in the same sky
```

- **One thing to follow at a time.** While a word is read, the camera and the actor are calm; the big move happens between words.
- **Size must change** within a shot or across a cut: wide, medium, face, detail. Three shots of the same size in a row feel like a slide show.
- **Depth makes speed.** Something close to the lens (post, reeds, leaves) passes quickly, houses slowly, the sky not at all.
- **Leave on a shape.** A cut is smooth when the next picture starts with the same thing in the same place: a round lantern to the moon, a heart in the sky to the same heart above another set.
- **Close on purpose.** A tight crop on a face or a hand is a choice. Do not "fix" it because a frame check would prefer the whole body; remove `subject` from the shot instead.
- **Acting has a before and an after.** Look first, then turn, then walk. Hold the end of a gesture for half a second.

## Connecting two sets

Sets stand far apart, so nothing of one is visible in the other. These moves carry the camera across without a visible cut:

- **Through the sky:** `sky_rise` ends and `sky_fall` begins at the same join. Both sets share the sky, so the picture is identical. Let a `heart` (any colour) travel with `screen` keys so the eye has something to follow.
- **Through water:** `water_dive`, `water_rise`, or `water_pass` for both. Both sets need water at the join; only reflected sky may be in view there. Point the camera steeply down and enlarge the pool until the check "join cannot be seen" passes.

## Order of work

1. Draft preview of the whole film: rhythm, order, readability. Change the plan now, it costs a minute.
2. Shot by shot with `preview --shots`. Words and faces at the `preview` profile.
3. `qa`, then show the preview.
4. After the approval: `render`, `export`, `qa` on the export.

Do not raise a motion number for its own sake. A calm shot between two fast ones is part of the rhythm.

## Loops

`"loop": true` closes idle motion, petals, water and drifting lights over the film's length. The frame after the last one equals the first one. A seam nobody sees also needs a moving camera on both sides: give the first and the last shot the same join (as `landscape-loop` does) or the same `take`. Then `preview --loop-seam` plays the last and the first 1.5 seconds in a row.
