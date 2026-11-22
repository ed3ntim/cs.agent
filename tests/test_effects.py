# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright (c) 2026 ed3n
"""Special shaders (rain, frost) on agents: groups in the shared materials,
per-agent object attributes, removal and the interplay with patches."""

import os
import unittest
from unittest import mock

import bpy

from cs_agent import utils
from cs_agent.library import registry
from cs_agent.nodes import patch_nodes, special_shader as SS
from test_blender import BlenderTestCase, pick_patch, spawn_agent


def materials(root):
    return {m for p in utils.agent_parts(root) if p.type == "MESH" for m in p.data.materials if m}


def bsdf_of(mat):
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def sources(mat):
    """Node feeding each BSDF input SS touches (None if unlinked)."""
    bsdf = bsdf_of(mat)
    return {k: (bsdf.inputs[k].links[0].from_node.name if bsdf.inputs[k].is_linked else None)
            for k in SS.BSDF}


class TextureTest(BlenderTestCase):
    def test_catalog_lists_textures(self):
        shaders = registry.get_catalog().special_shaders
        self.assertTrue(os.path.isfile(shaders["rain"]["droplets"]))
        self.assertTrue(os.path.isfile(shaders["frost"]["frost"]))
        self.assertTrue(SS.available(SS.RAIN) and SS.available(SS.FROST) and SS.available(SS.NONE))

    def test_missing_texture_means_none(self):
        root = spawn_agent()
        with mock.patch.object(SS, "texture_path", return_value=""):
            self.assertFalse(SS.available(SS.FROST))
            root.cs_agent.special_shader = "FROST"
            self.assertEqual(SS.effect_of(root), SS.NONE)
        self.assertFalse(any(SS.has_effects(m) for m in materials(root)))

    def test_images_are_data(self):
        img = SS.effect_image(SS.FROST)
        self.assertEqual(img.colorspace_settings.name, "Non-Color")
        self.assertEqual(img.alpha_mode, "CHANNEL_PACKED")


class MaterialTest(BlenderTestCase):
    def test_frost_inserted_and_removed(self):
        root = spawn_agent()
        before = {m.name: sources(m) for m in materials(root)}
        root.cs_agent.special_shader = "FROST"
        for mat in materials(root):
            self.assertTrue(SS.has_effects(mat), mat.name)
            for name in SS.BSDF:
                self.assertEqual(bsdf_of(mat).inputs[name].links[0].from_node.name, SS.NODE_FROST)
            rain = mat.node_tree.nodes[SS.NODE_RAIN]
            self.assertEqual(rain.node_tree.name, SS.RAIN_GROUP)
            self.assertEqual(mat.node_tree.nodes[SS.NODE_FROST].inputs["Color"].links[0].from_node, rain)
        root.cs_agent.special_shader = "NONE"
        for mat in materials(root):
            self.assertFalse(SS.has_effects(mat))
            self.assertFalse([n for n in mat.node_tree.nodes if n.name.startswith(SS.PREFIX)])
            self.assertEqual(sources(mat), before[mat.name], mat.name)
            drivers = mat.node_tree.animation_data.drivers if mat.node_tree.animation_data else []
            self.assertFalse([d for d in drivers if SS.PREFIX in d.data_path])

    def test_insert_is_idempotent(self):
        root = spawn_agent()
        root.cs_agent.special_shader = "RAIN"
        mat = next(iter(materials(root)))
        count = len(mat.node_tree.nodes)
        SS.insert(mat)
        root.cs_agent.special_shader = "FROST"
        self.assertEqual(len(mat.node_tree.nodes), count)

    def test_attributes_per_agent(self):
        a, b = spawn_agent(), spawn_agent()
        a.cs_agent.frost_amount = 0.4
        a.cs_agent.frost_melt = 0.25
        a.cs_agent.special_shader = "FROST"
        for p in utils.agent_parts(a):
            if p.type == "MESH":
                self.assertAlmostEqual(p[SS.ATTR_FROST], 0.4, places=5)
                self.assertAlmostEqual(p[SS.ATTR_LIMIT], 1.0)
                self.assertAlmostEqual(p[SS.ATTR_MELT], 0.25, places=5)
                self.assertAlmostEqual(p[SS.ATTR_WETNESS], 0.0)
                self.assertIn(SS.TILE_ATTRIBUTE, p.data.attributes)
                self.assertIn(SS.SCALE_ATTRIBUTE, p.data.attributes)
        for p in utils.agent_parts(b):  # untouched: reads 0, i.e. no effect
            self.assertNotIn(SS.ATTR_ACTIVE, p)
        a.cs_agent.special_shader = "RAIN"
        a.cs_agent.rain_wetness = 0.6
        a.cs_agent.rain_water = 0.5
        p = next(p for p in utils.agent_parts(a) if p.type == "MESH")
        self.assertAlmostEqual(p[SS.ATTR_WETNESS], 0.6, places=5)
        self.assertAlmostEqual(p[SS.ATTR_WATER], 0.5, places=5)
        self.assertAlmostEqual(p[SS.ATTR_FROST], 0.0)
        self.assertAlmostEqual(p[SS.ATTR_LIMIT], 0.0)

    def test_attribute_nodes(self):
        root = spawn_agent()
        root.cs_agent.special_shader = "RAIN"
        tree = next(iter(materials(root))).node_tree
        rain, frost = tree.nodes[SS.NODE_RAIN], tree.nodes[SS.NODE_FROST]
        for group, sock, attr in ((rain, "Wetness", SS.ATTR_WETNESS), (rain, "Water", SS.ATTR_WATER),
                                  (frost, "Frost", SS.ATTR_FROST), (frost, "Limit", SS.ATTR_LIMIT)):
            node = group.inputs[sock].links[0].from_node
            self.assertEqual((node.attribute_type, node.attribute_name), ("OBJECT", attr))
        self.assertEqual(rain.inputs["Position"].links[0].from_socket.name, "Object")
        clock = tree.nodes[SS.NODE_CLOCK]
        fc = tree.animation_data.drivers.find(f'nodes["{clock.name}"].outputs[0].default_value')
        self.assertIsNotNone(fc)
        self.assertIn("frame", fc.driver.expression)

    def test_shared_material_stays_while_used(self):
        a, b = spawn_agent(), spawn_agent()
        a.cs_agent.special_shader = "FROST"
        b.cs_agent.special_shader = "RAIN"
        shared = materials(a) & materials(b)
        self.assertTrue(shared)
        a.cs_agent.special_shader = "NONE"
        self.assertTrue(all(SS.has_effects(m) for m in shared))
        b.cs_agent.special_shader = "NONE"
        self.assertFalse(any(SS.has_effects(m) for m in shared))


class PatchInterplayTest(BlenderTestCase):
    def test_patches_stay_before_effects(self):
        a = spawn_agent()
        a.cs_agent.special_shader = "FROST"
        b = spawn_agent()  # its patch copy comes from a material with the effects
        own = next(m for m in materials(b) if patch_nodes.is_patch_material(m))
        self.assertFalse(SS.has_effects(own))
        self.assertEqual(sources(own)["Base Color"], "cs_agent_patch2_mix")
        b.cs_agent.special_shader = "FROST"
        pick_patch("test_bullseye")
        bpy.context.view_layer.objects.active = b
        bpy.ops.cs_agent.apply_patch(slot=0)
        self.assertEqual(sources(own)["Base Color"], SS.NODE_FROST)
        rain = own.node_tree.nodes[SS.NODE_RAIN]
        self.assertEqual(rain.inputs["Color"].links[0].from_node.name, "cs_agent_patch2_mix")


class MeshTest(unittest.TestCase):
    def test_face_factors(self):
        bpy.ops.mesh.primitive_plane_add(size=1.0)
        obj = bpy.context.active_object
        mesh = obj.data  # 1 m^2 face with the full UV square: 1 / 1550 UV per square inch
        self.assertEqual(SS.tile_factors(mesh), [3.0])
        # UV per inch = sqrt(1 / 1550) = 0.0254; S = 2^round(log2(0.25 / 0.0254)) = 8
        self.assertEqual(SS.frost_scales(mesh), [8.0])
        SS.ensure_attributes(mesh)
        self.assertEqual(mesh.attributes[SS.SCALE_ATTRIBUTE].domain, "FACE")
        bpy.data.objects.remove(obj, do_unlink=True)


class GroupTest(unittest.TestCase):
    def test_groups_build(self):
        for build, name, outs in ((SS.rain_group, SS.RAIN_GROUP, 3), (SS.frost_group, SS.FROST_GROUP, 4)):
            tree = build()
            self.assertEqual(tree.name, name)
            self.assertEqual(tree[SS.VERSION_KEY], SS.GROUP_VERSION)
            self.assertEqual(len([s for s in tree.interface.items_tree if s.in_out == "OUTPUT"]), outs)
            self.assertIs(build(), tree)  # reused, not rebuilt
        frost = SS.frost_group()
        # the character-only height term: a smoothstep over 24 inches
        ranges = [n for n in frost.nodes if n.bl_idname == "ShaderNodeMapRange"
                  and abs(n.inputs[2].default_value - SS.FEET_FROST) < 1e-6]
        self.assertTrue(ranges)


if __name__ == "__main__":
    unittest.main()
