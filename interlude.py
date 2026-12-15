#!/usr/bin/env python3
"""The old entry point: hand-made installs' settings still run this path. The game now lives in mod/interlude.py."""
import os
import runpy

runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mod", "interlude.py"), run_name="__main__")
