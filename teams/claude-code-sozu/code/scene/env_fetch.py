#!/usr/bin/env python3
"""Fetch the CC0 Poly Haven assets the set uses into assets/, and write assets/ASSETS-visual.md.

    python3 scene/env_fetch.py            # download anything missing, then rewrite the list
    python3 scene/env_fetch.py --list     # only rewrite assets/ASSETS-visual.md from what is on disk

Everything is CC0 (https://polyhaven.com/license), downloaded without an account. Nothing here is at the centre
of the act: the sozu, the spout, the striking stone and the water are self-made (scene/hero_*.py).

Each entry says where it ended up: "final" (in the delivered picture), "attempt" (built into the scene during the
run and then thrown away, so it is in the saved timelapse steps and must stay on disk for them to open), or
"unused" (downloaded while choosing, never put in the scene).
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
API = "https://api.polyhaven.com/files/"
UA = "blender-set-fetch/1.0"

# id -> (resolution, status, what it is used for / why not)
MODELS = {
    "fern_02": ("1k", "final", "the ferns between the stones (cut-out alpha made binary, back-lit lobe added)"),
    "rock_moss_set_01": ("2k", "final", "garden and pond-rim stones (regraded to wet blue-charcoal, moss added on top faces)"),
    "rock_moss_set_02": ("2k", "final", "garden and pond-rim stones (same regrade)"),
    "boulder_01": ("1k", "final", "the boulder behind the sozu's tail (LOD2, same regrade)"),
    "stone_01": ("1k", "final", "small stones along the waterline (LOD3, decimated)"),
    "rock_07": ("1k", "final", "small stones along the waterline (LOD3, decimated)"),
    "rock_09": ("1k", "final", "small stones along the waterline (LOD3, decimated)"),
    "moss_01": ("1k", "attempt", "moss strands scattered on the banks: at this distance they read as coarse grass and "
                                 "sparkled; replaced by the procedural cushion-moss shader"),
    "shrub_02": ("1k", "attempt", "bushes by and beyond the fence: sparse, read as pale palm cut-outs in the haze"),
    "shrub_03": ("1k", "attempt", "small plants beside the act: twiggy weeds, removed for calm"),
    "shrub_04": ("1k", "attempt", "small plants beside the act: removed with shrub_03"),
    "jacaranda_tree": ("1k", "unused", "considered for a background tree; 1.8 M triangles, never placed"),
}
HDRIS = {
    "ninomaru_teien": ("2k", "final", "sky light and what the pond reflects: a Kyoto garden (Ninomaru, Nijo castle) "
                                      "with a low sun at the same bearing as the scene's key"),
    "mossy_forest": ("2k", "unused", "considered as the sky for look B; B used the same sky as A in the end"),
}
TEXTURES = {
    "river_small_rocks": ("1k", "final", "the pond bed (diffuse, roughness, normal)"),
    "trident_maple_bark": ("1k", "final", "maple trunks and limbs (box-projected)"),
    "japanese_cedar_bark": ("1k", "final", "the old cedar trunks behind (box-projected)"),
    "ganges_river_pebbles": ("1k", "unused", "second choice for the pond bed"),
    "forest_ground_04": ("1k", "unused", "considered for bare earth under the moss"),
    "mossy_rock": ("1k", "unused", "meant for a stone lantern that was not built"),
}
TEX_MAPS = {"Diffuse": "jpg", "nor_gl": "jpg", "Rough": "jpg", "Displacement": "jpg", "AO": "jpg"}


def get_json(asset):
    # the API sometimes cuts a response short: retry, and only accept a body that parses
    last = None
    for _ in range(6):
        try:
            out = subprocess.run(
                ["curl", "-sS", "-L", "--fail", "--compressed", "--max-time", "60", "-A", UA, API + asset],
                check=True, capture_output=True,
            ).stdout
            return json.loads(out)
        except Exception as e:
            last = e
    raise last


def fetch(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return False
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".part"
    subprocess.run(["curl", "-sS", "-L", "--fail", "--max-time", "600", "-A", UA, "-o", tmp, url], check=True)
    os.replace(tmp, dest)
    return True


def download():
    for aid, (res, _, _) in MODELS.items():
        d = os.path.join(ASSETS, "models", aid)
        try:
            b = get_json(aid)["blend"][res]["blend"]
            fetch(b["url"], os.path.join(d, os.path.basename(b["url"])))
            for rel, inc in b.get("include", {}).items():
                fetch(inc["url"], os.path.join(d, rel))
            print("ok model", aid, flush=True)
        except Exception as e:  # keep going: one missing asset must not stop the rest
            print("FAILED model", aid, e, flush=True)
    for aid, (res, _, _) in HDRIS.items():
        try:
            fetch(get_json(aid)["hdri"][res]["hdr"]["url"], os.path.join(ASSETS, "hdri", f"{aid}_{res}.hdr"))
            print("ok hdri", aid, flush=True)
        except Exception as e:
            print("FAILED hdri", aid, e, flush=True)
    for aid, (res, _, _) in TEXTURES.items():
        d = os.path.join(ASSETS, "textures", aid)
        try:
            j = get_json(aid)
            for m, ext in TEX_MAPS.items():
                if m in j and res in j[m] and ext in j[m][res]:
                    u = j[m][res][ext]["url"]
                    fetch(u, os.path.join(d, os.path.basename(u)))
            print("ok texture", aid, flush=True)
        except Exception as e:
            print("FAILED texture", aid, e, flush=True)


def on_disk(kind, aid, res):
    if kind == "HDRI":
        return os.path.exists(os.path.join(ASSETS, "hdri", f"{aid}_{res}.hdr"))
    return os.path.isdir(os.path.join(ASSETS, "models" if kind == "model" else "textures", aid))


def write_list():
    rows = ([("model", a, *v) for a, v in MODELS.items()] + [("HDRI", a, *v) for a, v in HDRIS.items()]
            + [("texture", a, *v) for a, v in TEXTURES.items()])
    rows = [r for r in rows if on_disk(r[0], r[1], r[2])]
    lines = [
        "# Visual assets (the place around the act)",
        "",
        "All from Poly Haven, licence CC0 (https://polyhaven.com/license), downloaded without an account by",
        "`scene/env_fetch.py` into `assets/`. The sozu, spout, striking stone and water are self-made and not listed",
        "here. Everything else in the set is built by `scene/env_build.py` from nothing: the ground and its moss, the",
        "pond's banks, the bamboo fence, the maples and every leaf, the fallen leaves, the cedar trunks, the bamboo",
        "grove, the clipped mounds, the haze, and the leaf-canopy that dapples the sun.",
        "",
        "In the delivered picture:",
        "",
        "| Asset | Kind | Res | Page | Licence | Used for |",
        "|---|---|---|---|---|---|",
    ]
    for kind, aid, res, status, use in rows:
        if status == "final":
            lines.append(f"| {aid} | {kind} | {res} | https://polyhaven.com/a/{aid} | CC0 | {use} |")
    lines += ["", "Built into the scene during the run and then thrown away (they appear in the timelapse, and its saved",
              "steps need the files):", "", "| Asset | Kind | Res | Page | Licence | What happened |", "|---|---|---|---|---|---|"]
    for kind, aid, res, status, use in rows:
        if status == "attempt":
            lines.append(f"| {aid} | {kind} | {res} | https://polyhaven.com/a/{aid} | CC0 | {use} |")
    lines += ["", "Downloaded while choosing, never put in the scene:", "",
              "| Asset | Kind | Res | Page | Licence | Why not |", "|---|---|---|---|---|---|"]
    for kind, aid, res, status, use in rows:
        if status == "unused":
            lines.append(f"| {aid} | {kind} | {res} | https://polyhaven.com/a/{aid} | CC0 | {use} |")
    with open(os.path.join(ASSETS, "ASSETS-visual.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("wrote assets/ASSETS-visual.md")


if __name__ == "__main__":
    if "--list" not in sys.argv:
        download()
    write_list()
