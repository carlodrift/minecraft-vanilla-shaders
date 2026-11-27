"""Build and run the experiments in experiments/.

    python3 tools/experiments.py                 # run `check` on every experiment
    python3 tools/experiments.py --ingame        # also load each pack in the game, OpenGL and Vulkan
    python3 tools/experiments.py 08 14 --ingame  # only experiments whose id starts with 08 or 14

Each experiment is a directory with an experiment.json:

    {
      "title": "...",
      "expect": "pass" | "fail",
      "files": [
        {"path": "assets/minecraft/shaders/core/position_color.fsh",
         "vanilla": "assets/minecraft/shaders/core/position_color.fsh",   # start from the game's file
         "edits": [{"find": "...", "replace": "..."}]},                    # each find must match once
        {"path": "assets/mylib/shaders/include/x.glsl", "content": "..."}, # or a file written as-is
        {"path": "assets/sodium/shaders/blocks/block_layer_opaque.fsh",     # or a Sodium file plus edits,
         "sodium": "assets/sodium/shaders/blocks/block_layer_opaque.fsh",   # from the Sodium jar (SODIUM_JAR,
         "edits": [...]},                                                   # or build/mods/); left out without
        {"path": "assets/minecraft/textures/entity/creeper/creeper.png",     # or a vanilla PNG whose dark
         "vanilla_image": "assets/minecraft/textures/entity/creeper/creeper.png",  # pixels in a region get
         "mark": {"region": [8, 8, 16, 16], "max_brightness": 150, "alpha": 254,   # a marker alpha
                  "color": [120, 255, 140]}},                                      # (and optionally a color)
        {"script": "examples/minimap/map_faces.py"}   # or files written by a script: generate(jar, pack)
      ],
      "sodium": true,                  # optional: check and run with Sodium (screenshots: <backend>-sodium.png)
      "scene": {                       # optional: in game, join a test world and take a screenshot
        "commands": ["posteffect add @s mylib:gray"],
        "hud": true,                   # keep the HUD in the screenshot
        "seed": 20261017,              # a normal world with this seed instead of the flat one, the camera in
                                       # spectator mode on the surface near 0 0 (commands then move it)
        "options": {"improvedTransparency": "true"},   # options.txt entries
        "datapack": "datapack",        # a datapack folder of the experiment, installed in the test world first
        "quick": ["tp @s ~ ~ ~ ~5 ~"],  # run 50 ms apart right before the screenshot
        "inventory": true,             # open the inventory screen for the screenshot
        "log_pass": ["regex that must appear in the log"],
        "log_fail": ["regex that must not appear"]
      }
    }

Packs are built from the installed game jar, so the repository contains no copy of vanilla files.
Results are written to experiments/RESULTS.md.
"""
import argparse
import datetime
import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pngutil  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The launcher's directory; MINECRAFT_DIR overrides it (e.g. for a client fetched by tools/fetch.py).
MC = os.environ.get("MINECRAFT_DIR", os.path.expanduser("~/Library/Application Support/minecraft"))


def sodium_jar():
    """The Sodium jar to read Sodium files from: SODIUM_JAR, or the newest build/mods/sodium-fabric-*.jar."""
    if os.environ.get("SODIUM_JAR"):
        return os.environ["SODIUM_JAR"]
    jars = sorted(glob.glob(os.path.join(ROOT, "build", "mods", "sodium-fabric-*.jar")), key=os.path.getmtime)
    return jars[-1] if jars else None


def build(exp, name, jar, out_dir, pack_format):
    """Build the pack described by `exp` (experiment.json / example.json content) into out_dir/name."""
    pack = os.path.join(out_dir, name)
    shutil.rmtree(pack, ignore_errors=True)
    os.makedirs(pack)
    meta = {"pack": {"description": exp["title"], "min_format": pack_format, "max_format": pack_format}}
    meta.update(exp.get("mcmeta", {}))   # extra pack.mcmeta sections, e.g. "sodium"
    with open(os.path.join(pack, "pack.mcmeta"), "w") as f:
        json.dump(meta, f)
    sodium = None
    for spec in exp["files"]:
        if "vanilla" in spec or "sodium" in spec:
            if "sodium" in spec:
                if sodium is None:
                    path = sodium_jar()
                    if path is None:
                        print(f"{name}: no Sodium jar, {spec['path']} left out (see tools/fetch.py sodium)", file=sys.stderr)
                        continue
                    sodium = zipfile.ZipFile(path)
                    # Sodium's files are under the PolyForm Shield 1.0.0 license, which must come with them.
                    target = os.path.join(pack, "assets", "sodium", "LICENSE-Sodium.md")
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    with open(target, "w") as f:
                        f.write("The files under assets/sodium/ are modified from Sodium (https://github.com/CaffeineMC/sodium),\n"
                                "by JellySquid and the CaffeineMC contributors, under this license:\n\n"
                                + sodium.read("LICENSE.md").decode())
                source, origin = sodium.read(spec["sodium"]).decode(), spec["sodium"]
            else:
                source, origin = jar.read(spec["vanilla"]).decode(), spec["vanilla"]
            text = source
            for edit in spec.get("edits", []):
                count = text.count(edit["find"])
                if count != 1:
                    raise SystemExit(f"{name}: edit matches {count} times in {origin}: {edit['find']!r}")
                text = text.replace(edit["find"], edit["replace"])
        elif "png" in spec:
            # A small generated image: "colors" lists width x height RGBA pixels, row by row,
            # or "pattern": "coords" writes each pixel's coordinates in green and blue.
            png = spec["png"]
            if png.get("pattern") == "coords":
                # Each pixel holds its own coordinates: red = png["red"], green = x, blue = y.
                rows = [[[png["red"], x, y, 255] for x in range(png["width"])] for y in range(png["height"])]
            else:
                rows = [png["colors"][y * png["width"]:(y + 1) * png["width"]] for y in range(png["height"])]
            target = os.path.join(pack, spec["path"])
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as f:
                f.write(pngutil.write(png["width"], png["height"], rows))
            continue
        elif "script" in spec:
            # Files generated from the game's jar by a script of this repository, which defines
            # generate(jar, pack) and writes them into the pack (e.g. many vanilla models, each edited).
            loader = importlib.util.spec_from_file_location("pack_script", os.path.join(ROOT, spec["script"]))
            module = importlib.util.module_from_spec(loader)
            loader.loader.exec_module(module)
            module.generate(jar, pack)
            continue
        elif "vanilla_image" in spec:
            # Copy a vanilla PNG, marking the dark pixels of a region with an alpha (and a color) (see "mark").
            width, height, rows = pngutil.read(jar.read(spec["vanilla_image"]))
            mark = spec["mark"]
            x0, y0, x1, y1 = mark["region"]
            for y in range(y0, y1):
                for x in range(x0, x1):
                    if rows[y][x][3] == 255 and sum(rows[y][x][:3]) <= mark["max_brightness"]:
                        rows[y][x] = list(mark.get("color", rows[y][x][:3])) + [mark["alpha"]]
            target = os.path.join(pack, spec["path"])
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as f:
                f.write(pngutil.write(width, height, rows))
            continue
        else:
            text = spec["content"]
        target = os.path.join(pack, spec["path"])
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w") as f:
            f.write(text)
    return exp, pack


# Fabric Loader version for runs with Sodium.
FABRIC_LOADER = "0.20.1"   # Sodium Extra 0.9.5 needs at least 0.20.1


def run_check(pack, env, sodium=None):
    r = subprocess.run([os.path.join(ROOT, "tools", "mcshaders"), "check", pack] + (["--sodium", sodium] if sodium else []),
                       capture_output=True, text=True, env=env)
    problems = [l[4:] for l in r.stdout.splitlines() if l.startswith("  | ")]
    return ("pass" if r.returncode == 0 else "fail"), (problems[0] if problems else "")


SCENE = """world shader-test
wait 2
command time set noon
command setblock 2 4 5 minecraft:red_wool
command setblock 3 4 5 minecraft:lime_wool
command setblock 4 4 5 minecraft:blue_wool
command setblock 3 5 5 minecraft:glowstone
command tp @s 3 6 0 0 20
hud off
wait 3
"""

SEEDED_SCENE = """world shader-test {seed}
wait 3
command gamemode spectator
command spreadplayers 0 0 0 1 false @s
wait 2
hud off
"""


def run_game(exp, exp_dir, pack, backend, gamedir, env, sodium=None):
    """Load the pack in the game. With a "scene", join a test world, run its commands and take a screenshot."""
    name = os.path.basename(pack)
    cmd = [sys.executable, "-I", os.path.join(ROOT, "tools", "launch.py"), "--gamedir", gamedir,
           "--pack", pack, "--backend", backend]
    scene = exp.get("scene")
    if scene is not None:
        script = os.path.join(gamedir, "script.txt")
        with open(script, "w") as f:
            f.write(SCENE if "seed" not in scene else SEEDED_SCENE.format(seed=scene["seed"]))
            if scene.get("datapack"):
                # Copied into the world's datapacks/, then /reload enables it (the test agent's "datapack").
                f.write(f"datapack {os.path.abspath(os.path.join(exp_dir, scene['datapack']))}\nwait 3\n")
            if scene.get("hud"):
                f.write("hud on\n")
            for command in scene.get("commands", []):
                f.write(f"command {command}\nwait 1\n")
            f.write("wait 2\n" if "seed" not in scene else "wait 12\n")   # a normal world has more to load
            # "quick" commands run 50 ms apart right before the screenshot, e.g. to move the camera.
            for command in scene.get("quick", []):
                f.write(f"command {command}\nwait 0.05\n")
            if scene.get("inventory"):
                f.write("inventory\nwait 1\n")
            f.write("screenshot experiment\nwait 1\nquit\n")
        shot = os.path.join(gamedir, "screenshots", "experiment.png")
        if os.path.exists(shot):
            os.remove(shot)
        cmd += ["--script", script, "--seconds", "150" if sodium else "90", "--size", "640x360"]
        for key, value in scene.get("options", {}).items():
            cmd += ["--option", f"{key}={value}"]
    else:
        cmd += ["--seconds", "40" if sodium else "20"]
    if sodium:
        cmd += ["--fabric", FABRIC_LOADER, "--mod", sodium]
    subprocess.run(cmd, capture_output=True, env=env)
    shutil.rmtree(os.path.join(gamedir, "resourcepacks", name), ignore_errors=True)
    with open(os.path.join(gamedir, "logs", "latest.log"), errors="replace") as f:
        log = f.read()
    device = re.search(r"Using graphics backend (\w+), using drivers: (.*)", log)
    device = device.groups() if device else None
    if "Caught error loading resourcepacks" in log:
        m = re.search(r"(ShaderCompileException: .*|Couldn't parse GLSL: .*)", log)
        return "fail", (m.group(1) if m else "packs removed"), device
    if "Couldn't compile pipeline" in log or "Reported exception thrown" in log:
        # A shader that doesn't compile when a world opens (Sodium's) crashes the game instead.
        m = re.search(r"(Couldn't parse GLSL: .*|Failed to find or load pipeline .*)", log)
        return "fail", (m.group(1) if m else "crashed"), device
    if f"file/{name}" not in log:
        return "not loaded", "", device
    if scene is not None:
        shot = os.path.join(gamedir, "screenshots", "experiment.png")
        if not os.path.exists(shot):
            # The script stopped before its screenshot (a failed agent action, a crash): not a pass.
            m = re.search(r"\[shader-test-agent\] failed: (.*)", log)
            return "fail", ("no screenshot: " + m.group(1)[:160]) if m else "no screenshot", device
        target = os.path.join(exp_dir, f"{backend}{'-sodium' if sodium else ''}.png")
        subprocess.run(["sips", "-Z", "640", shot, "--out", target], capture_output=True)
        for pattern in scene.get("log_fail", []):
            m = re.search(pattern + ".*", log)
            if m:
                return "fail", m.group(0)[:200], device
        for pattern in scene.get("log_pass", []):
            if not re.search(pattern, log):
                return "fail", f"log never matched: {pattern}", device
    return "pass", "", device


def main():
    p = argparse.ArgumentParser()
    p.add_argument("ids", nargs="*")
    p.add_argument("--ingame", action="store_true")
    p.add_argument("--version", default="26.3")
    args = p.parse_args()

    env = dict(os.environ, MC_VERSION=args.version)
    jar_path = os.path.join(MC, "versions", args.version, args.version + ".jar")
    jar = zipfile.ZipFile(jar_path)
    pack_format = json.loads(jar.read("version.json"))["pack_version"]["resource_major"]
    exp_root = os.path.join(ROOT, "experiments")
    dirs = sorted(d for d in os.listdir(exp_root)
                  if os.path.isfile(os.path.join(exp_root, d, "experiment.json"))
                  and (not args.ids or any(d.startswith(i) for i in args.ids)))

    out_dir = tempfile.mkdtemp(prefix="mcshaders-exp-")
    gamedir = os.path.join(ROOT, "build", "game")
    os.makedirs(gamedir, exist_ok=True)
    results_path = os.path.join(exp_root, "results.json")
    results = {}
    if os.path.exists(results_path):
        with open(results_path) as f:
            results = json.load(f)

    mismatches = 0
    for d in dirs:
        with open(os.path.join(exp_root, d, "experiment.json")) as f:
            exp = json.load(f)
        exp, pack = build(exp, d, jar, out_dir, pack_format)
        row = results.get(d, {})
        row.update(title=exp["title"], expect=exp["expect"], version=args.version)
        # "sodium": true runs the experiment with Sodium (build/mods/ or SODIUM_JAR), in the check and in game.
        sodium = sodium_jar() if exp.get("sodium") else None
        if exp.get("sodium") and sodium is None:
            raise SystemExit(f"{d} needs a Sodium jar: python3 tools/fetch.py sodium")
        row["check"], row["check_message"] = run_check(pack, env, sodium)
        line = f"{d:40} expect={exp['expect']:4} check={row['check']:4}"
        if args.ingame:
            for backend in ("opengl", "vulkan"):
                verdict, message, device = run_game(exp, os.path.join(exp_root, d), pack, backend, gamedir, env, sodium)
                row[backend] = verdict
                row[backend + "_message"] = message
                if device:
                    row[backend + "_device"] = f"{device[0]} {device[1]}"
                row["ingame_date"] = datetime.date.today().isoformat()
                line += f" {backend}={verdict}"
        mismatch = {row.get(k) for k in ("check", "opengl", "vulkan") if row.get(k)} != {exp["expect"]}
        print(line + ("   <-- MISMATCH" if mismatch else ""))
        mismatches += mismatch
        results[d] = row

    with open(results_path, "w") as f:
        json.dump(results, f, indent=2, sort_keys=True)
        f.write("\n")
    write_markdown(results, os.path.join(exp_root, "RESULTS.md"))
    shutil.rmtree(out_dir)
    if mismatches:
        raise SystemExit(f"{mismatches} experiment(s) did not give the expected result")


def write_markdown(results, path):
    devices = sorted({r[k] for r in results.values() for k in ("opengl_device", "vulkan_device") if r.get(k)})
    lines = [
        "# Experiment results",
        "",
        "Generated by `tools/experiments.py`. `check` is `tools/mcshaders check`; the OpenGL and Vulkan",
        "columns come from loading the pack in the game and reading `logs/latest.log`.",
        "",
        "Tested on: " + "; ".join(devices) if devices else "Not run in game yet.",
        "",
        "| Experiment | Expected | check | OpenGL | Vulkan | Message | Screenshot |",
        "|---|---|---|---|---|---|---|",
    ]
    for d, r in sorted(results.items()):
        message = r.get("check_message") or r.get("opengl_message") or ""
        message = message.replace("|", "\\|")
        if len(message) > 140:
            message = message[:137] + "..."
        shots = " · ".join(f"[{b}{s}]({d}/{b.lower()}{s.replace(' + ', '-').lower()}.png)"
                           for b in ("OpenGL", "Vulkan") for s in ("", " + Sodium")
                           if os.path.exists(os.path.join(os.path.dirname(path), d, f"{b.lower()}{s.replace(' + ', '-').lower()}.png")))
        lines.append(f"| [{d}]({d}/) {r['title']} | {r['expect']} | {r['check']} | {r.get('opengl', '-')} | {r.get('vulkan', '-')} | {message} | {shots} |")
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
