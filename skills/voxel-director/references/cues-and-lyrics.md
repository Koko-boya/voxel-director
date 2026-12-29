# Cues and lyrics

## The cue table

One row per sung word or short phrase, CSV or JSON:

```
id,text,start,emphasis,end,placement,style,status,note
home_1,HOME,2.10,2.35,3.60,river sign,,verified,
home_2,HOME,5.00,5.20,6.40,night sky,ice,estimate,breath before it
```

| Column | Meaning |
|---|---|
| `id` | this occurrence. A repeated word gets one row and one id each time |
| `start` | the word begins to appear, dimly |
| `emphasis` | its main light: the sung attack. Left out = `start` |
| `end` | exclusive: gone from here on |
| `placement` | where it stands, from `placements` in the project file |
| `status` | `verified` or `estimate` (default). Every report repeats which words are estimates |

Times are seconds **of the film**, not of the song file. With `"in": 12.5` a word sung at 14.0 in the song is at 1.5 here (plus `delay`). Leading silence is time like any other: it is never trimmed.

Frame = 1 + round(seconds x fps), halves up. At 24 fps 0.75 s is frame 19.

## Getting the times

1. Use the real words. Ask for them. Never fill gaps.
2. `mark --audio song.wav --words "FIRST,SECOND"` writes a page. Open it, tap a key on each word while listening, fine-tune, save the CSV into the project.
3. Without ears, enter `estimate` and say so.

What does not work: finding words from loudness. Attacks in a mix are drums, consonants and strings alike. `qa --onsets` lists the nearest attack per cue as a hint. If a song has isolated vocals, mark on those and keep the same start point as the mix.

Three times are easily confused: the **sung attack** (what the eye expects), the **drum beat** beside it (often 1 to 4 frames away), and an **offset of the file** (a container that starts its sound late, visible in `review`). Do not fix one by shifting another.

## Placements

```json
"placements": {
  "river sign": {"stage": "river", "mode": "sign", "at": [-1.9, 2.6, 2.1], "cell": 0.1},
  "night sky":  {"stage": "river", "mode": "sky", "screen": [0.5, 0.8], "distance": 14, "height": 0.13, "light": 0}
}
```

| Mode | Look |
|---|---|
| `solid` | block letters standing or floating in the scene |
| `water` | stands on water, one block above it, so a dark gap keeps letters and reflection apart. `mirror` dims the reflection |
| `sign` | lit dots on a dark board, on posts unless `"posts": false` |
| `sky` | loose glowing dots, for words far away |

- `at` fixes a word in the world: good for signs the camera travels past.
- `screen: [x, y]` puts the middle of the word at that share of the picture halfway through its reading time, `distance` metres away. `height` is the letter height as a share of the picture. The word shrinks if it would leave the safe area.
- `cell` sets the size of one block in metres; a letter is 5 wide and 7 high.
- `light` is the lamp that lets the word light its surroundings.

## Making words readable

- Dark, calm background: night sky, dark roof, board. Not in front of bright leaves.
- At least .7 s of light; two short words need two places or a gap.
- Nothing may cross in front of it: petals, reeds, actors. The check names what is in the way.
- Keep the camera calm while it is read. Motion blur is reduced by itself in that time.
- A word may be dim before its attack, never bright.

## Letters

A to Z, digits, common signs and accented Latin letters are built in on a 5 x 7 grid. For other writing give your own file:

```json
{"ñ": [".#.#.", "#.#..", "#.##.", "##..#", "#...#", "#...#", "#...#"]}
```

Seven rows of five, `#` = block. The picture of a letter is yours to check; scripts that join or reorder letters are not shaped by this tool.
