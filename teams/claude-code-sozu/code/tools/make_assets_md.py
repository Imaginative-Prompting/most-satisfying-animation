#!/usr/bin/env python3
"""Assemble ASSETS.md from the two owners' lists: assets/ASSETS-audio.md (g) and assets/ASSETS-visual.md (f)."""
import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
parts = [("Sound", "assets/ASSETS-audio.md"), ("Picture: sky, textures, models for the surroundings", "assets/ASSETS-visual.md")]
out = ["# ASSETS — everything in \"Sōzu\" that we did not make ourselves", "",
       "Every outside asset is public domain or CC0, downloaded without an account, and listed here with its source.",
       "The objects at the centre of the act — the bamboo sōzu, its posts and axle, the spout, the cord lashings, the",
       "striking stone, the pond water and all the water in the air — are our own geometry and procedural materials",
       "(`scene/hero_*.py`); no outside model or texture is used on them.", ""]
for title, rel in parts:
    p = os.path.join(ROOT, rel)
    out.append(f"## {title}")
    out.append("")
    if os.path.exists(p):
        body = open(p).read().strip().splitlines()
        # drop the part's own top-level title
        while body and (body[0].startswith("# ") or not body[0].strip()):
            body.pop(0)
        out += [("#" + l if l.startswith("#") else l) for l in body]
    else:
        out.append("_(list not written yet)_")
    out.append("")
open(os.path.join(ROOT, "ASSETS.md"), "w").write("\n".join(out))
print("ASSETS.md written")
