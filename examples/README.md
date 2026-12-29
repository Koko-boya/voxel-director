# Example requests

Say these to your agent after installing the skill. File names are examples; use your own.

## 1. A short film without sound

> Use voxel-director. Make a silent 7-second portrait short in a new folder `rainy-hello`: a small traveler runs through the rain, jumps into a puddle and then waves at the camera. Show me a preview before you render anything big.

Starts from the template `silent-short`. Result: a preview video, a contact sheet and a report. [silent-short.json](silent-short.json) shows a shot list you can change.

## 2. Your song with timed words

> Use voxel-director. I have the rights to `song.wav`. Make the 30 seconds from 0:12 as a square lyric video with portrait bars. The words are: FIRST LIGHT, THEN HOME. I will mark the times by ear, please prepare the page for that.

Starts from `lyric-square` and `mark`. The agent must not guess words or times. [timed-words.csv](timed-words.csv) shows a cue table with a repeated word and one estimate.

## 3. Something is wrong with a finished video

> Use voxel-director to look at `clip.mp4`. The second word feels late and one cut stutters. Tell me what you find, change nothing.

Uses `review`; no project and no Blender. Result: `review.md`, a contact sheet and a page to step through the frames.

## More

> Is everything ready on this computer for voxel-director?

> My character is in `rigs/hero.blend`. Can the skill use it? Show me the faces.

> The render was interrupted last night. Go on.
