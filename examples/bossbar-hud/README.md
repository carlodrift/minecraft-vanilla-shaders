# Boss bar HUD

![A desert, with a gold score in the top-left corner, a white kill count in the top-right one and red health above the hotbar on the right](screenshot.jpg)

A HUD placed anywhere on the screen, from text a server sends: the title of a hidden boss bar. `core/text` recognizes its glyphs by their color, moves each one to an anchor (a corner of the screen) and colors it from a palette. It is GUI, so F1 hides it and it follows the GUI scale. In the example, the scene's commands play the server's part.

## How

**1. The boss bar is hidden.** The pink bar's sprites are empty (`gui/sprites/boss_bar/pink_background.png`, `pink_progress.png`), and the boss bar is pink. Only its title remains: a line of GUI text the server rewrites whenever it likes.

**2. The text's color is a code** ([exp 83](../../experiments/83-gui-text-color-payload/)). Blue 200 marks a HUD glyph, green is 4 × its anchor and red 4 × its color:

```mcfunction
bossbar add bhud:hud [{text:"SCORE 12",color:"#0400C8"},{text:"fdcb",font:"bhud:space"}, ...]
```

The factor 4 is for the shadow. The game draws it as a second glyph at a quarter of the color, rounded down ([exp 88](../../experiments/88-gui-text-shadow/)), so a shadow has blue 50, and the anchor and the color themselves. `text.vsh` recognizes both. Without that, the shadow would stay at the top of the screen, where the title is.

**3. Every element starts at the middle of the screen.** The game centers a boss bar title on its own width, 3 GUI px from the top *(code: `BossHealthOverlay`)*. After each element, the server writes a negative space as wide as the element (font `bhud:space`: -1, -2, -4 ... -128), so the pen comes back to where it started and the title's total width stays 0. A right-aligned element gets its negative space before it instead, so it ends there. The widths are the vanilla font's: a glyph's rightmost opaque column, plus one; 4 for a space.

**4. `text.vsh` moves each glyph** to its anchor, keeping its offset from the middle of the screen. The anchors come from the GUI size, `2 / ProjMat[0][0]` by `-2 / ProjMat[1][1]` ([exp 85](../../experiments/85-gui-size-from-projmat/)). The palette index goes to `text.fsh` in a `flat` varying, the same on the four vertices ([exp 91](../../experiments/91-gui-flat-varying-quad/)), which colors the glyph with it, a quarter as bright for a shadow.

Checked on OpenGL and Vulkan, and on Vulkan with Sodium 0.9.2: the same, since Sodium doesn't draw the GUI.

## Limits

- **The values here are fixed:** the scene writes the title once. A live HUD needs the server to rewrite it when a value changes, and the negative spaces with it, since `HP 9` is narrower than `HP 20`. A boss bar's title is resolved when it is set, not for each viewer, so per-player values need one boss bar per player.
- **Every GUI text with these colors is moved,** the chat included: when the command that creates the boss bar echoes its title in the chat, those glyphs go to the anchors too, on top of the HUD. A server sending the title itself echoes nothing. Pick codes nothing else uses.
- **No view direction:** the GUI pass's `ModelViewMat` has no rotation ([exp 86](../../experiments/86-gui-modelview/)). A compass or a turning map needs the direction from the server, in a color, or a post effect fed by a [particle bus](../particle-bus/).
- **The widths must be computed the way the client does,** or the elements drift.

## Try it

```sh
python3 tools/examples.py bossbar-hud --out ~/Desktop
```
