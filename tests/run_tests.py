# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright (c) 2026 ed3n
"""Run all tests inside Blender (headless):

    blender -b --factory-startup --python tests/run_tests.py

Generates a small test library first (tests/fixtures/make_agents.py in a
separate Blender process) and points the add-on's library folder at it.
Exit code is non-zero when a test fails.
"""

import os
import subprocess
import sys
import tempfile
import unittest

import addon_utils
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

# Enable as a legacy add-on from the repo so preferences exist.
addon_utils.enable("cs_agent", default_set=True, persistent=True)
if "cs_agent" not in bpy.context.preferences.addons:
    print("FAILED: add-on could not be enabled")
    sys.exit(1)

# Test library: two rigged agents and three patches, made from scratch.
library = tempfile.mkdtemp(prefix="cs_agent_tests_")
subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", "--python-exit-code", "1", "--python",
                os.path.join(HERE, "fixtures", "make_agents.py"), "--", library],
               check=True, stdout=subprocess.DEVNULL)
bpy.context.preferences.addons["cs_agent"].preferences.settings.user_path = library

from cs_agent import utils  # noqa: E402
utils.DEFAULT_LIBRARY_DIR = ""    # never the library of the person testing

suite = unittest.defaultTestLoader.discover(HERE, pattern="test_*.py")
result = unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(0 if result.wasSuccessful() else 1)
