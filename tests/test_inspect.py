# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright (c) 2026 ed3n
"""Inspect links: agent with patches, loose patch, wrong item, not in the library."""

import unittest

import bpy

from cs_agent.kit import inspect_link
from cs_agent.library import registry
from cs_agent.ui import panels
from panel_probe import draw
from test_blender import CT, BlenderTestCase

PREFIX = "steam://rungame/730/76561202255233023/+csgo_econ_action_preview%20"
NUMBER_K = (PREFIX + "2838C7C0B0A3E42930D40C0828002D182C4A22202838C10B0DF737A6174A22202938C00B0DD50353"
    "174A22202A38F40B0DB6CDA61740ABA8A8A824583F1D899C55")
AVA = (PREFIX + "4858B6EFE2C8854950F4616848604E784C2A4D4048589F6B2A4D4049589B6B2A4D404A589A6B2050"
    "385FC6AA1248")


class InspectLinkTest(BlenderTestCase):
    def setUp(self):
        super().setUp()
        registry.refresh(bpy.context)
        self.agent = registry.get_catalog().get(CT)
        self.patches = registry.get_catalog().patches[:3]

    def ids(self, agent, *patches):
        self.agent.def_index = agent
        for patch, def_index in zip(self.patches, patches):
            patch.def_index = def_index

    def spawn_link(self, link):
        self.assertEqual(bpy.ops.cs_agent.import_inspect(link=link), {"FINISHED"})
        return bpy.context.active_object.cs_agent

    def test_agent_with_patches(self):
        for link, ids, sizes in ((NUMBER_K, (4732, 4585, 4584, 4572), (1.1103, 0.9811, 1.1164)),
                                 (AVA, (5308, 4567, 4563, 4562), (1.0, 1.0, 1.0))):
            self.ids(*ids)
            state = self.spawn_link(link)
            self.assertEqual(state.agent_id, CT)
            self.assertEqual([s.patch_id for s in state.patches], [p.id for p in self.patches])
            for slot, size in zip(state.patches, sizes):
                self.assertTrue(slot.enabled)
                self.assertAlmostEqual(slot.size, size, places=3)

    def test_missing_patch_keeps_the_others(self):
        self.ids(5308, 4567, 1, 4562)
        state = self.spawn_link(AVA)
        self.assertEqual([s.enabled for s in state.patches], [True, False, True])

    def test_loose_patch_goes_on_the_active_slot(self):
        link = inspect_link.link(defindex=4609, paintindex=0, stickers=[{"id": 4550}])
        with self.assertRaisesRegex(RuntimeError, "Select an agent"):
            bpy.ops.cs_agent.import_inspect(link=link)
        self.ids(5308, 4550, 1, 2)
        bpy.ops.cs_agent.spawn(agent_id=CT)
        state = bpy.context.active_object.cs_agent
        state.patch_index = 2
        self.spawn_link(link)
        self.assertEqual([s.patch_id for s in state.patches], ["", "", self.patches[0].id])

    def test_errors(self):
        for link, text in ((inspect_link.link(defindex=7, paintindex=44), "cs.weapon"),
                           (inspect_link.link(defindex=4680, paintindex=0), "Agent 4680 is not"), ("hello", "")):
            with self.assertRaisesRegex(RuntimeError, text):
                bpy.ops.cs_agent.import_inspect(link=link)

    def test_panel_row(self):
        self.assertIn(("operator", "cs_agent.import_inspect"), draw(panels.CSAGENT_PT_library))


del BlenderTestCase    # its subclasses run in test_blender
