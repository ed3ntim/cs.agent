# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright (c) 2026 ed3n
"""Every sidebar panel draws, with only existing properties, operators and icons."""

import unittest

import bpy

from cs_agent.library import registry
from cs_agent.ui import panels
from panel_probe import draw


class PanelTest(unittest.TestCase):
    def test_all_panels(self):
        registry.refresh(bpy.context)
        self.assertIn(("list", "CSAGENT_UL_library"), draw(panels.CSAGENT_PT_library))
        self.assertIn(("operator", "cs_agent.spawn"), draw(panels.CSAGENT_PT_placement))
        self.assertEqual(bpy.ops.cs_agent.spawn(mode="CURSOR"), {"FINISHED"})
        shown = draw(panels.CSAGENT_PT_active)
        for key in ("rig", "patches", "gloves", "integrations"):
            self.assertIn(("section", f"cs_agent_{key}"), shown)
        self.assertEqual(shown[-1], ("operator", "cs_agent.delete"))
        for effect in ("RAIN", "FROST", "NONE"):
            bpy.context.active_object.cs_agent.special_shader = effect
            draw(panels.CSAGENT_PT_active)
        self.assertEqual(bpy.ops.cs_agent.delete(), {"FINISHED"})
        self.assertEqual(draw(panels.CSAGENT_PT_active), [])


if __name__ == "__main__":
    unittest.main()
