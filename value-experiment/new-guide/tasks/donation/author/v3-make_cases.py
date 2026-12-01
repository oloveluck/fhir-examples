#!/usr/bin/env python3
"""Generate and check this version's cases.json (the generator is ../make_cases.py)."""
import os, subprocess, sys

here = os.path.dirname(os.path.abspath(__file__))
sys.exit(subprocess.call([sys.executable, os.path.join(here, "..", "make_cases.py"), "3"]))
