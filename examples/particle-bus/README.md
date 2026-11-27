# Particle bus

![A desert coast, with a compass in the top-right corner whose north needle points up and to the left](screenshot.jpg)

A post effect gets the view direction without giving up the sky. A datapack sends each player tiny dust particles that only they receive. `core/particle` recognizes them and turns them into two pixels of data. To show that the value is right, the post effect draws a compass: in the screenshot the camera faces north-east, so north is 45 degrees to the left of up.

The [data bus](../data-bus/) carries more, but its writer is the sky disc, which no longer draws the sky. Here the sky, the sun, the moon and the stars stay as the game draws them.

## How

**1. The datapack sends the writers** ([datapack/data/pbus/function/tick.mcfunction](datapack/data/pbus/function/tick.mcfunction)). Every tick, it sends 40 pure blue dust particles, scattered around each player's eyes:

```mcfunction
execute as @a at @s anchored eyes positioned ^ ^ ^ run particle minecraft:dust{color:[0.0,0.0,1.0],scale:0.1} ~ ~ ~ 0.5 0.5 0.5 0 40 force @s
```

The facts that make this work, from the 26.3 code ([Techniques](../../docs/techniques.md#particles-as-writers)):
- **`force @s` sends them to that player only,** and the client creates them whatever its "Particles" option is.
- **A particle is drawn only if its position is in view.** The quad that the shader moves elsewhere doesn't count. With 40 particles in random directions, at least one is nearly always in view, and the post effect keeps the last value for the frames where none is.
- **Dust multiplies its color by random factors,** so pure blue keeps red and green at exactly 0. That is the key `particle.vsh` looks for.
- **`scale` 0.1 makes it live 1 to 4 ticks** (`max(lifetime × scale, 1)`), so particles don't pile up.

**2. `particle.vsh` moves their quad onto the bus.** Each corner, by `gl_VertexIndex % 4`, goes to column 0, rows 0 to 2, at the near plane (NDC z 0.999: depth is reversed). It computes the heading from `ModelViewMat`, whose first row is the camera's right vector. That vector is always horizontal, since the view has no roll, so the heading stays defined looking straight up or down, where the forward vector has no horizontal part:

```glsl
vec3 right = vec3(view[0][0], view[1][0], view[2][0]);
vec2 facing = vec2(right.z, -right.x);                          // (x, z)
float turns = fract(atan(facing.x, -facing.y) / 6.2831853 + 1.0);   // clockwise from north
```

**3. `particle.fsh` writes the bus:** a magenta marker in row 0, and the heading as 24 bits in row 1. This happens before the alpha test, because the dust sprite is transparent in its corners.

**4. Nothing drawn later can cover it.** Dust is drawn by the `opaque_particle` pipeline: no blending, depth written and tested. At the near plane, the strip wins the depth test against everything drawn after it with one: water, weather, clouds, and translucent particles with Improved Transparency. What is drawn without a depth test discards its fragments in column 0, as in the data bus:
- `entity` and `item`: the first-person hand and held items;
- `position_tex_color`: the screen effects (under water, on fire, inside a block). Vanilla's has no includes (it is used at startup), so the example declares the `Projection` block in it directly;
- `oit_composite`.

The GUI is left alone: it is orthographic, and drawn after the post effect anyway.

**5. The post effect reads the bus** (`end_of_frame`). It takes the heading when the marker is there. Otherwise, it keeps the last one in a 1 × 1 `persistent` target. It draws the compass, and paints column 0 over with its neighbour.

## Checked in game

- **This example:** on OpenGL and Vulkan, and on both with Sodium 0.9.2. Sodium needs no edit, since terrain takes no part.
- **The same mechanism, in a minimap pack** made with it (same writer, same protections): the heading survived the first-person hand with a shield, being under water, on fire and inside a block, third person, and Improved Transparency. It followed nine quick 40-degree turns, with a screenshot 0.1 s after each.

Which of the protected programs would actually cover the bus without its discard was not tested.

## Limits

- **It needs a datapack (or a plugin) on the server,** sending one packet per player per tick.
- **Only the view's heading travels:** it is enough for a compass or a map. More values would need more rows, written the same way.
- **Pure blue dust from anything else is taken for the bus:** it disappears from the world and writes its own heading, which is the same, so nothing breaks.
- **Column x = 0 of the screen** shows its neighbour, a line one pixel wide.

## Try it

```sh
python3 tools/examples.py particle-bus --out ~/Desktop
```

Put `examples/particle-bus/datapack` in a world's `datapacks/` folder.
