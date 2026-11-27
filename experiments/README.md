# Experiments

Each experiment changes one thing in a vanilla shader and records whether the game still loads it. Results: [RESULTS.md](RESULTS.md).

An experiment is a directory with an `experiment.json`. It has three fields:
- **`title`**: the question it answers.
- **`expect`**: `pass` or `fail`.
- **`files`**: the pack to build. A file either starts from the installed game's vanilla file and applies `edits` (`find` / `replace`; each `find` must match exactly once), or gives its full `content`, or is written by a `script` of this repository from the game's jar (see [tools/experiments.py](../tools/experiments.py)).

Building packs from the installed game keeps vanilla files out of this repository. It also flags an experiment as soon as a new version changes the vanilla file it edits, because the `find` no longer matches.

```sh
python3 tools/experiments.py            # tools/mcshaders check on every experiment
python3 tools/experiments.py --ingame   # also load each pack in the game, OpenGL then Vulkan (~20 s each)
```

In game, a pack **fails** when the log contains `Caught error loading resourcepacks`. It **passes** when the game finishes loading with the pack enabled.

Numbering:

| Range | Topic |
|---|---|
| 0x | includes |
| 1x | the first lines (`#version`, extensions) |
| 2x | varyings |
| 3x | vertex inputs |
| 4x | uniforms and samplers |
| 5x | post effects (in a test world, with screenshots), the main target's alpha, GUI vs world |
| 6x | Improved Transparency (OIT), post-effect textures and targets, data from datapacks, exact terrain texels, light levels |
| 7x | GUI positions and the item icon atlas, camera / world position / FOV, Nether lighting, a top-down map from terrain and its persistent memory |
| 8x | the minimap's capture: light levels of faces inside blocks; Sodium's region clock; GUI text in `core/text`: a payload in the color, marks in the glyph texture, the GUI size, `ModelViewMat`, moving and cutting glyphs, the shadow, a boss bar as carrier |
| 9x | GUI text quads: corners by `gl_VertexIndex` or by probing the atlas, `flat` varyings; an ID in a texel or in the glyph's height, a near-white code, turning the quad or the UVs, shapes from coordinates in a glyph, the vanilla font shifted |
