# Working on Voxel Director

## Rules

- The skill folder `skills/voxel-director/` must work on its own. Nothing in it may refer to a file outside it.
- `scripts/vdlib` uses the Python standard library only and must parse with Python 3.9. `scripts/vdblend` runs inside Blender.
- No media, skins, rigs, fonts, .blend files or songs in the repository. Pictures in `docs/images` are rendered from the shipped demo.
- Find shader nodes by type, never by name: names are translated.
- A new setting needs an entry in `vdlib/spec.py`, a line in the matching page under `references/` and a test.

## Tests

```
python -m unittest discover -s tests
```

This takes about 25 seconds. Tests that need FFmpeg are skipped without it. The tests with a real Blender take about a minute more:

```
# PowerShell
$env:VOXEL_DIRECTOR_TEST_BLENDER = "1"; python -m unittest discover -s tests
# macOS, Linux, Git Bash
VOXEL_DIRECTOR_TEST_BLENDER=1 python3 -m unittest discover -s tests
```

To test an extracted release instead of the working copy, set `VOXEL_DIRECTOR_SKILL` to its folder.

## Release

1. Change `VERSION` in `vdlib/__init__.py` and add a section to `CHANGELOG.md`.
2. Run all tests, including those with Blender.
3. `python tools/scan.py`, and once more with `--words` and your own private word list.
4. `python tools/package.py` writes the archive, its checksum and draft release notes to `dist/`. A file that is not on the list in the script stops it.
5. Extract the archive to a new folder, run `doctor --render-test` and `demo` from there, and watch the video.
