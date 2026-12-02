"""Assemble the shot with another set file in place of scene/env.blend (for look variants). Not a render.

    blender -b --factory-startup --python scene/env_preview.py -- --env scene/env_B.blend --out scene/preview_f_B.blend
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import assemble  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
env = os.path.abspath(argv[argv.index("--env") + 1])
out = argv[argv.index("--out") + 1]
assemble.PARTS = [(p, names) if os.path.basename(p) != "env.blend" else (env, names) for p, names in assemble.PARTS]
sys.argv = sys.argv[:sys.argv.index("--") + 1] + ["--out", out]
assemble.main()
