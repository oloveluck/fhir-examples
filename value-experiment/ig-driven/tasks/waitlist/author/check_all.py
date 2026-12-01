#!/usr/bin/env python3
"""Copy make_scenarios.py into each version directory, run it there, and check the outputs."""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for v in ("v1", "v2", "v3"):
    d = os.path.join(HERE, v)
    shutil.copy(os.path.join(HERE, "make_scenarios.py"), os.path.join(d, "make_scenarios.py"))
    subprocess.run([sys.executable, os.path.join(d, "make_scenarios.py")], check=True)
for v in ("v1", "v2", "v3"):
    d = os.path.join(HERE, v)
    with open(os.path.join(d, "scenarios.json")) as f:
        sc = json.load(f)
    ids = [s["id"] for s in sc]
    assert len(ids) == len(set(ids)), v
    kinds = {}
    for s in sc:
        for st in s["steps"]:
            kinds[st["kind"]] = kinds.get(st["kind"], 0) + 1
    print(v, len(sc), "scenarios parse, ids unique;", kinds)
    print("   samples:", [s["about"][:30] for s in sc[::4]])
    print("   files:", sorted(os.listdir(d)))
