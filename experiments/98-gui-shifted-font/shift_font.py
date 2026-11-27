"""Fonts exp:t0 to exp:t8: the vanilla default font moved down by 0 to 8 GUI px.

Called by tools/experiments.py when it builds the experiment: generate(jar, pack). It reads the bitmap
providers of the installed game's font/include/default.json and writes them again with their ascent
lowered by k, so no vanilla file is copied into the repository.
"""
import json
import os


def generate(jar, pack):
    default = json.loads(jar.read("assets/minecraft/font/include/default.json"))
    bitmaps = [p for p in default["providers"] if p["type"] == "bitmap"]
    out = os.path.join(pack, "assets", "exp", "font")
    os.makedirs(out, exist_ok=True)
    for k in range(9):
        providers = [{"type": "reference", "id": "minecraft:include/space"}]
        for p in bitmaps:
            shifted = dict(p)
            shifted["ascent"] = p["ascent"] - k   # the glyph's top goes k px lower
            providers.append(shifted)
        with open(os.path.join(out, f"t{k}.json"), "w") as f:
            json.dump({"providers": providers}, f)
