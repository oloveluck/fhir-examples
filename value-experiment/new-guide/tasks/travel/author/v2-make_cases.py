#!/usr/bin/env python3
"""Regenerate and check v2/cases.json (the generator is ../make_cases.py)."""
import os, runpy, sys
sys.argv = [sys.argv[0], "2"]
runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "make_cases.py"), run_name="__main__")
