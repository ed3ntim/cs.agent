# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright (c) 2026 ed3n
"""Integration tests inside Blender with the generated test agents: spawning with the
rig, templates, placement, patches, deleting and the partner API."""

import math
import os
import unittest

import bpy
from mathutils import Vector

from cs_agent import api, utils
from cs_agent.library import gltf, registry
from cs_agent.nodes import eye_nodes, patch_nodes, surface_nodes
from cs_agent.ops import spawn

CT, T = "test_ct", "test_t"


def clean_scene():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    spawn.clear_templates()
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    bpy.context.scene.cursor.location = (0, 0, 0)
    bpy.context.scene.cursor.rotation_euler = (0, 0, 0)


def spawn_agent(agent_id=CT, mode="CURSOR"):
    result = bpy.ops.cs_agent.spawn(mode=mode, agent_id=agent_id)
    assert "FINISHED" in result, result
    return bpy.context.active_object


def pick_patch(patch_id):
    state = bpy.context.window_manager.cs_agent
    state.patch_search = ""
    ids = [it.patch_id for it in state.patch_items]
    state.patch_index = ids.index(patch_id)


class BlenderTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        registry.refresh(bpy.context)

    def setUp(self):
        clean_scene()


class LibraryUiTest(BlenderTestCase):
    def test_list_and_filters(self):
        state = bpy.context.window_manager.cs_agent
        state.search = ""
        state.filter_team = "ALL"
        self.assertGreaterEqual(len(state.items), 2)
        state.filter_team = "T"
        self.assertTrue(all(it.team == "T" for it in state.items))
        state.filter_team = "ALL"
        state.search = "alpha"
        self.assertEqual([it.agent_id for it in state.items], [CT])
        state.search = ""
        self.assertGreaterEqual(len(state.patch_items), 3)

    def test_previews(self):
        agent = registry.get_catalog().get(CT)
        self.assertTrue(os.path.isfile(agent.icon))
        # Preview loading may be unavailable in background mode; it must not fail.
        registry.preview_icon(agent)


class SpawnTest(BlenderTestCase):
    def test_spawn_keeps_rig(self):
        root = spawn_agent()
        self.assertTrue(utils.is_agent(root))
        self.assertEqual(root.type, "ARMATURE")
        self.assertEqual(root[utils.PROP_BONE_HEURISTIC], utils.prefs().bone_heuristic)
        names = {b.name for b in root.data.bones}
        self.assertTrue({"pelvis", "spine_2", "head_0", "hand_L", "hand_R", "ankle_R"} <= names)
        parts = utils.agent_parts(root)
        roles = sorted(p[utils.PROP_PART] for p in parts)
        self.assertEqual(roles, [gltf.ROLE_BODY, gltf.ROLE_GLOVES])
        for part in parts:
            mod = next(m for m in part.modifiers if m.type == "ARMATURE")
            self.assertIs(mod.object, root)
        # Standing on the floor, about human size, facing -Y (left hand at +X).
        body = utils.agent_parts(root, gltf.ROLE_BODY)[0]
        self.assertIn("pelvis", body.vertex_groups)
        zs = [(body.matrix_world @ Vector(c)).z for c in body.bound_box]
        self.assertAlmostEqual(min(zs), 0.0, delta=0.05)
        self.assertGreater(max(zs), 1.6)
        hand_l = root.matrix_world @ root.data.bones["hand_L"].head_local
        self.assertGreater(hand_l.x, 0.3)

    def test_posing_deforms_mesh(self):
        root = spawn_agent()
        body = utils.agent_parts(root, gltf.ROLE_BODY)[0]
        deps = bpy.context.evaluated_depsgraph_get()
        before = [v.co.copy() for v in body.evaluated_get(deps).data.vertices]
        pb = root.pose.bones["arm_upper_L"]
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (0.0, 0.0, 1.0)
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        after = [v.co for v in body.evaluated_get(deps).data.vertices]
        moved = sum(1 for a, b in zip(before, after) if (a - b).length > 1e-3)
        self.assertGreater(moved, 50)
        api.rest_pose(root)
        self.assertEqual(tuple(pb.rotation_euler), (0.0, 0.0, 0.0))

    def test_template_reused(self):
        a = spawn_agent()
        b = spawn_agent()
        templates = [c for c in bpy.data.collections if utils.PROP_TEMPLATE in c]
        self.assertEqual(len(templates), 1)
        self.assertIsNot(a.data, b.data)  # own armature data
        self.assertIsNot(utils.agent_parts(a)[0].data, utils.agent_parts(b)[0].data)
        # Templates are not part of the scene.
        self.assertFalse(any(o.name in bpy.context.scene.objects for o in templates[0].objects))

    def test_transform_and_parts(self):
        bpy.context.scene.cursor.location = (2, 3, 0)
        root = spawn_agent(T)
        self.assertAlmostEqual((root.matrix_world.translation - Vector((2, 3, 0))).length, 0, places=5)
        root.cs_agent.scale = 2.0
        root.cs_agent.rotation = math.pi / 2
        bpy.context.view_layer.update()
        self.assertAlmostEqual(root.matrix_world.to_scale().x, 2.0, places=5)
        self.assertAlmostEqual(root.matrix_world.to_euler().z, math.pi / 2, places=5)
        self.assertAlmostEqual((root.matrix_world.translation - Vector((2, 3, 0))).length, 0, places=5)
        gloves = utils.agent_parts(root, gltf.ROLE_GLOVES)[0]
        root.cs_agent.show_gloves = False
        self.assertTrue(gloves.hide_viewport and gloves.hide_render)
        root.cs_agent.show_gloves = True
        self.assertFalse(gloves.hide_viewport)

    def test_spawn_on_selected(self):
        bpy.ops.mesh.primitive_cube_add(size=2, location=(5, 0, 1))
        cube = bpy.context.active_object
        bpy.context.scene.cs_agent_place.parent_to_target = True
        try:
            root = spawn_agent(CT, mode="SELECTED")
        finally:
            bpy.context.scene.cs_agent_place.parent_to_target = False
        self.assertAlmostEqual((root.matrix_world.translation - Vector((5, 0, 2))).length, 0, places=4)
        self.assertIs(root.parent, cube)

    def test_spawn_on_selected_needs_target(self):
        for o in bpy.context.selected_objects:
            o.select_set(False)
        bpy.context.view_layer.objects.active = None
        with self.assertRaises(RuntimeError):
            bpy.ops.cs_agent.spawn(mode="SELECTED", agent_id=CT)

    def test_delete(self):
        root = spawn_agent()
        name = root.name
        mats = {m.name for p in utils.agent_parts(root) for m in p.data.materials
                if patch_nodes.is_patch_material(m)}
        self.assertEqual(len(mats), 1)
        n_meshes = len(bpy.data.meshes)
        bpy.ops.cs_agent.delete()
        self.assertFalse(any(utils.is_agent(o) for o in bpy.data.objects))
        self.assertLess(len(bpy.data.meshes), n_meshes)
        self.assertFalse(mats & {m.name for m in bpy.data.materials})
        self.assertIsNone(bpy.data.objects.get(name))


class PatchTest(BlenderTestCase):
    def test_slots_and_apply(self):
        root = spawn_agent()
        slots = root.cs_agent.patches
        self.assertEqual([s.name for s in slots], ["Patch 1", "Patch 2", "Patch 3"])
        mat = next(m for p in utils.agent_parts(root) for m in p.data.materials if patch_nodes.is_patch_material(m))
        mix = mat.node_tree.nodes["cs_agent_patch1_mix"]
        self.assertEqual(mix.inputs["Show"].default_value, 0.0)
        pick_patch("test_star")
        root.cs_agent.patch_index = 1
        self.assertIn("FINISHED", bpy.ops.cs_agent.apply_patch())
        self.assertTrue(slots[1].enabled)
        self.assertEqual(slots[1].patch_name, "Test Star")
        self.assertEqual(mix.inputs["Show"].default_value, 1.0)
        img = mat.node_tree.nodes["cs_agent_patch1_img"].image
        self.assertTrue(img.filepath.replace("\\", "/").endswith("patches/test_star.png"))
        # The backing of the model was found (not the empty placeholder).
        self.assertNotEqual(mat.node_tree.nodes["cs_agent_patch1_backing"].image.name, patch_nodes.EMPTY_IMAGE)
        # Adjustments reach the node inputs.
        uv = mat.node_tree.nodes["cs_agent_patch1_uv"]
        base_scale = uv.inputs["Scale"].default_value
        slots[1].size = 2.0
        self.assertAlmostEqual(uv.inputs["Scale"].default_value, base_scale / 2, places=4)
        slots[1].enabled = False
        self.assertEqual(mix.inputs["Show"].default_value, 0.0)
        bpy.ops.cs_agent.clear_patch(slot=1)
        self.assertEqual(slots[1].patch_name, "")

    def test_patches_are_per_agent(self):
        a = spawn_agent()
        b = spawn_agent()
        pick_patch("test_chevron")
        bpy.context.view_layer.objects.active = a
        bpy.ops.cs_agent.apply_patch(slot=0)
        self.assertTrue(a.cs_agent.patches[0].enabled)
        self.assertFalse(b.cs_agent.patches[0].enabled)
        mats = {m.name for o in (a, b) for p in utils.agent_parts(o) for m in p.data.materials
                if patch_nodes.is_patch_material(m)}
        self.assertEqual(len(mats), 2)

    def test_material_renders_patch_color(self):
        """The node chain really changes the color at the slot center."""
        root = spawn_agent()
        pick_patch("test_bullseye")
        bpy.ops.cs_agent.apply_patch(slot=0)
        mat = next(m for p in utils.agent_parts(root) for m in p.data.materials if patch_nodes.is_patch_material(m))
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        link = bsdf.inputs["Base Color"].links[0]
        self.assertEqual(link.from_node.name, "cs_agent_patch2_mix")
        self.assertTrue(bsdf.inputs["Roughness"].is_linked)


class RoughnessTest(BlenderTestCase):
    def _upstream(self, sock, seen=None):
        """Names of all nodes feeding ``sock``."""
        seen = set() if seen is None else seen
        for link in sock.links:
            node = link.from_node
            if node.name not in seen:
                seen.add(node.name)
                for inp in node.inputs:
                    self._upstream(inp, seen)
        return seen

    def test_control_in_every_material(self):
        root = spawn_agent()
        mats = {m for p in utils.agent_parts(root) for m in p.data.materials if m is not None}
        self.assertTrue(mats)
        for mat in mats:
            bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            self.assertIn(surface_nodes.NODE_RANGE, self._upstream(bsdf.inputs["Roughness"]), mat.name)
            rng = mat.node_tree.nodes[surface_nodes.NODE_RANGE]
            attr = rng.inputs["To Min"].links[0].from_node
            self.assertEqual((attr.attribute_type, attr.attribute_name), ("OBJECT", surface_nodes.ATTR))
            # The imported value (0.6 / 0.8 in the fixtures) still feeds the range.
            self.assertIn(round(rng.inputs["Value"].default_value, 4), (0.6, 0.8))

    def test_setup_is_idempotent(self):
        root = spawn_agent()
        mat = next(m for p in utils.agent_parts(root) for m in p.data.materials
                   if m is not None and not patch_nodes.is_patch_material(m))
        count = len(mat.node_tree.nodes)
        spawn_agent()
        surface_nodes.setup_material(mat)
        self.assertEqual(len(mat.node_tree.nodes), count)

    def test_value_per_agent(self):
        a = spawn_agent()
        b = spawn_agent()
        for p in utils.agent_parts(a):
            self.assertAlmostEqual(p[surface_nodes.ATTR], surface_nodes.DEFAULT_MIN)
        a.cs_agent.roughness_min = 0.75
        self.assertTrue(all(abs(p[surface_nodes.ATTR] - 0.75) < 1e-6 for p in utils.agent_parts(a)))
        self.assertTrue(all(abs(p[surface_nodes.ATTR] - surface_nodes.DEFAULT_MIN) < 1e-6
                            for p in utils.agent_parts(b)))

    def test_vmat_roughness_adjust(self):
        mat = bpy.data.materials.new("adjust test")
        if mat.node_tree is None:
            mat.use_nodes = True
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Roughness"].default_value = 0.4
        mat["vmat"] = {"VectorParams": {surface_nodes.VMAT_ADJUST: [0.222, 1.0, 0.0, 0.0]}}
        self.assertTrue(surface_nodes.setup_material(mat))
        node = mat.node_tree.nodes[surface_nodes.NODE_ADJUST]
        r = 0.4
        got = r * node.inputs[1].default_value + node.inputs[2].default_value
        self.assertAlmostEqual(got, surface_nodes.adjust_value(r, 0.222, 1.0), places=5)
        self.assertAlmostEqual(surface_nodes.adjust_value(0.4, 0.222, 1.0), 0.622, places=5)
        self.assertAlmostEqual(surface_nodes.adjust_value(0.9, 0.222, 1.0), 1.0)
        rng = mat.node_tree.nodes[surface_nodes.NODE_RANGE]
        self.assertEqual(rng.inputs["Value"].links[0].from_node.name, surface_nodes.NODE_ADJUST)

    def test_neutral_vmat_has_no_adjust(self):
        self.assertIsNone(surface_nodes.roughness_adjust(
            {"VectorParams": {surface_nodes.VMAT_ADJUST: [0, 1, 0, 0]}}))
        self.assertIsNone(surface_nodes.roughness_adjust(None))

    def test_property_default_matches_module(self):
        self.assertAlmostEqual(spawn_agent().cs_agent.roughness_min, surface_nodes.DEFAULT_MIN)


class EyeTest(unittest.TestCase):
    VMAT = {"IntParams": {"F_EYEBALLS": 1},
            "FloatParams": {"g_flEyeBallRadius1": 0.6, "g_flEyeIrisSize1": 1.0, "g_flEyePupilSize1": 0.15,
                            "g_flEyeBallWalleyeL1": 0.0, "g_flEyeBallWalleyeR1": 0.0,
                            "g_flEyeHueShift1": 0.0, "g_flEyeSaturation1": 1.0}}

    def test_eye_uv_math(self):
        p = eye_nodes.eye_params(self.VMAT)
        self.assertAlmostEqual(p["radius"], 0.6 * 0.0254)
        center = (0.03, -0.08, 1.8)
        self.assertEqual(eye_nodes.eye_uv(center, center, p, True), (0.5, 0.5))
        u, v = eye_nodes.eye_uv((0.03 + p["radius"], -0.08, 1.8), center, p, True)
        self.assertAlmostEqual(u, 1.0)
        p2 = dict(p, iris=2.0)
        u, _ = eye_nodes.eye_uv((0.03 + p["radius"], -0.08, 1.8), center, p2, True)
        self.assertAlmostEqual(u, 0.75)  # bigger iris = texture spread wider
        p3 = dict(p, walleye_l=10.0)
        u, _ = eye_nodes.eye_uv(center, center, p3, True)
        self.assertLess(u, 0.5)  # left eye looks outward (+X): iris center moves to +X

    def test_islands_uv_and_material(self):
        # Two front eyeballs and one patch further back, all in the mask.
        verts, faces, uvs = [], [], []
        for cx, cy, uc in ((0.03, -0.08, 0.2), (-0.03, -0.08, 0.6), (0.13, 0.0, 0.85)):
            base = len(verts)
            verts += [(cx - 0.01, cy, 1.8 - 0.005), (cx + 0.01, cy, 1.8 - 0.005),
                      (cx + 0.01, cy, 1.8 + 0.005), (cx - 0.01, cy, 1.8 + 0.005)]
            faces.append((base, base + 1, base + 2, base + 3))
            uvs += [(uc, 0.1), (uc + 0.05, 0.1), (uc + 0.05, 0.15), (uc, 0.15)]
        mesh = bpy.data.meshes.new("eye test")
        mesh.from_pydata(verts, [], faces)
        layer = mesh.uv_layers.new(name="UVMap")
        for poly in mesh.polygons:
            for li in poly.loop_indices:
                layer.data[li].uv = uvs[mesh.loops[li].vertex_index]
        mask = bpy.data.images.new("eye test mask", 32, 32)
        mask.pixels[:] = [1.0, 0.0, 0.0, 1.0] * (32 * 32)
        mat = bpy.data.materials.new("eye test head")
        if mat.node_tree is None:
            mat.use_nodes = True
        mesh.materials.append(mat)
        albedo = bpy.data.images.new("eye test albedo", 8, 8, alpha=True)

        islands = eye_nodes.eyeball_islands(mesh, 0, mask)
        self.assertEqual(len(islands), 2)
        self.assertTrue(all(lo[1] < -0.07 for _f, lo, _hi in islands))
        params = eye_nodes.eye_params(self.VMAT)
        eye_nodes.project_uv(mesh, islands, params)
        self.assertEqual(mesh.uv_layers.active.name, "UVMap")
        eye = mesh.uv_layers[eye_nodes.UV_EYE].data
        poly = mesh.polygons[0]
        us = [eye[li].uv.x for li in poly.loop_indices]
        self.assertAlmostEqual(sum(us) / len(us), 0.5, places=4)
        side = mesh.attributes[eye_nodes.ATTR_SIDE].data
        self.assertEqual(side[mesh.polygons[0].vertices[0]].value, 1.0)  # +X = left eye
        self.assertEqual(side[mesh.polygons[1].vertices[0]].value, 0.0)
        centers = list(mesh[eye_nodes.PROP_CENTERS])
        self.assertAlmostEqual(centers[0], 0.03)
        self.assertAlmostEqual(centers[1], -0.08 + params["radius"])
        self.assertTrue(eye_nodes.setup_material(mat, albedo, mask, params, "UVMap"))
        self.assertTrue(eye_nodes.has_eyes(mat))
        self.assertEqual(albedo.alpha_mode, "CHANNEL_PACKED")  # sclera not black in Cycles
        count = len(mat.node_tree.nodes)
        eye_nodes.setup_material(mat, albedo, mask, params, "UVMap")
        self.assertEqual(len(mat.node_tree.nodes), count)
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        self.assertEqual(bsdf.inputs["Base Color"].links[0].from_node.name, eye_nodes.NODE_PREFIX + "mix")

    def test_gaze_math(self):
        eye = (0.03, -0.06, 1.8)
        self.assertEqual(eye_nodes.gaze(eye, (0.03, -2.0, 1.8)), (0.0, 0.0))
        sx, sz = eye_nodes.gaze(eye, (1.03, -1.06, 1.8))
        self.assertAlmostEqual(sx, math.sqrt(0.5))
        self.assertAlmostEqual(sz, 0.0)
        p = eye_nodes.eye_params(self.VMAT)
        du, dv = eye_nodes.gaze_shift((0.5, -0.2), dict(p, iris=1.25))
        self.assertAlmostEqual(du, 0.2)
        self.assertAlmostEqual(dv, -0.08)

    def test_gaze_expressions(self):
        # Rotated eye_target bone: its local X points along armature -Y.
        rest, rot = (0.0, -2.5, 1.8), ((0, 1, 0), (-1, 0, 0), (0, 0, 1))
        eye = (0.03, -0.06, 1.84)
        exprs = eye_nodes.gaze_expressions(eye, rest, rot)
        for lx, ly, lz in ((0, 0, 0), (0.4, 1.2, 0), (0, 0, 0.9)):
            target = tuple(rest[a] + sum(rot[a][j] * (lx, ly, lz)[j] for j in range(3)) for a in range(3))
            want = eye_nodes.gaze(eye, target)
            got = tuple(eval(e, {"sqrt": math.sqrt, "pow": pow}, {"lx": lx, "ly": ly, "lz": lz}) for e in exprs)
            self.assertAlmostEqual(got[0], want[0], places=3)
            self.assertAlmostEqual(got[1], want[1], places=3)
        self.assertTrue(all(len(e) < 256 for e in exprs))

    def test_gaze_drivers(self):
        arm = bpy.data.armatures.new("gaze test")
        root = bpy.data.objects.new("gaze test", arm)
        bpy.context.scene.collection.objects.link(root)
        bpy.context.view_layer.objects.active = root
        bpy.ops.object.mode_set(mode="EDIT")
        head = arm.edit_bones.new("head_0")
        head.head, head.tail = (0, 0, 1.7), (0, 0, 1.9)
        tgt = arm.edit_bones.new(eye_nodes.TARGET_BONE)
        tgt.head, tgt.tail = (0, -2.5, 1.8), (0, -2.5, 1.9)
        tgt.parent = head
        bpy.ops.object.mode_set(mode="OBJECT")
        mesh = bpy.data.meshes.new("gaze test")
        mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        mesh.uv_layers.new(name=eye_nodes.UV_EYE)
        mesh[eye_nodes.PROP_CENTERS] = [0.03, -0.06, 1.8, -0.03, -0.06, 1.8]
        part = bpy.data.objects.new("gaze test part", mesh)
        bpy.context.scene.collection.objects.link(part)
        plain = bpy.data.objects.new("gaze test plain", bpy.data.meshes.new("gaze test plain"))
        self.assertEqual(eye_nodes.setup_gaze(root, [part, plain]), 1)
        self.assertEqual(eye_nodes.setup_gaze(root, [part]), 1)  # again: drivers replaced
        drivers = part.animation_data.drivers
        self.assertEqual(len(drivers), 4)
        self.assertTrue(all(fc.driver.is_simple_expression for fc in drivers))
        # Look to the agent's left (+X).
        pb = root.pose.bones[eye_nodes.TARGET_BONE]
        pb.location = root.data.bones[eye_nodes.TARGET_BONE].matrix_local.to_3x3().inverted() @ Vector((1.5, 0, 0))
        bpy.context.view_layer.update()
        ev = part.evaluated_get(bpy.context.evaluated_depsgraph_get())
        self.assertGreater(ev[eye_nodes.PROP_GAZE["L"]][0], 0.4)
        self.assertGreater(ev[eye_nodes.PROP_GAZE["R"]][0], 0.4)
        self.assertEqual(eye_nodes.setup_gaze(None, [part]), 0)

    def test_not_an_eye_material(self):
        self.assertFalse(eye_nodes.is_eye_material({"IntParams": {}}))
        self.assertFalse(eye_nodes.is_eye_material(None))


class ApiTest(BlenderTestCase):
    def test_api(self):
        root = spawn_agent(T)
        self.assertEqual(api.API_VERSION, 2)
        self.assertEqual(api.agents(), [root])
        self.assertIs(api.agent_root(utils.agent_parts(root)[0]), root)
        self.assertEqual(api.team(root), "T")
        self.assertEqual(api.hand_bones(root), {"L": "hand_L", "R": "hand_R"})
        self.assertEqual(api.bone(root, "head"), "head_0")
        self.assertEqual(len(api.glove_objects(root)), 1)
        api.set_default_gloves_visible(root, False)
        self.assertTrue(api.glove_objects(root)[0].hide_render)
        # Rigid attachment to a bone.
        bpy.ops.mesh.primitive_cube_add(size=0.05)
        cube = bpy.context.active_object
        self.assertTrue(api.attach_to_bone(root, cube, "hand_r"))
        self.assertEqual(cube.parent_bone, "hand_R")
        # Binding a skinned mesh (e.g. a glove model) to the agent.
        bpy.ops.mesh.primitive_cube_add(size=0.05)
        glove = bpy.context.active_object
        glove.vertex_groups.new(name="hand_L")
        self.assertTrue(api.bind_mesh(root, glove))
        self.assertIs(glove.parent, root)
        self.assertIn(glove, api.glove_objects(root))
        self.assertFalse(api.bind_mesh(None, glove))
        self.assertIsNone(api.agent_root(None))

    def test_first_person_parts(self):
        root = spawn_agent(CT)
        self.assertEqual(api.parts(root, gltf.ROLE_FIRSTPERSON), [])        # not on spawn
        self.assertEqual(api.first_person_parts(root, create=False), [])
        arms = api.first_person_parts(root)
        self.assertEqual(len(arms), 1)
        fp = arms[0]
        self.assertIs(fp.parent, root)
        self.assertEqual(fp[utils.PROP_PART], gltf.ROLE_FIRSTPERSON)
        self.assertIs(next(m for m in fp.modifiers if m.type == "ARMATURE").object, root)
        self.assertEqual(api.first_person_parts(root), arms)                 # no second copy
        # follows the agent's pose
        root.location = (3.0, 0.0, 0.0)
        pb = root.pose.bones["arm_upper_R"]
        pb.rotation_mode = "XYZ"
        before = self._hand_center(fp)
        pb.rotation_euler = (0.0, 0.0, 0.6)
        self.assertGreater((self._hand_center(fp) - before).length, 0.05)
        self.assertGreater(before.x, 2.0)
        # the model's gloves on the arm go with the agent's own gloves, the arm stays
        mask = fp.modifiers[spawn.FP_GLOVES_MASK]
        self.assertGreater(len([v for v in fp.data.vertices if v.groups]), 0)
        self.assertFalse(mask.show_render)
        full = self._vertex_count(fp)
        api.set_default_gloves_visible(root, False)
        self.assertTrue(mask.show_render and mask.show_viewport)
        masked = self._vertex_count(fp)
        self.assertGreater(masked, 0)
        self.assertLess(masked, full)
        api.set_default_gloves_visible(root, True)
        self.assertEqual(self._vertex_count(fp), full)
        # a second agent of the same model gets its own copy
        other = spawn_agent(CT)
        self.assertIsNot(api.first_person_parts(other)[0].data, fp.data)
        self.assertEqual(api.remove_first_person(root), 1)
        self.assertEqual(api.parts(root, gltf.ROLE_FIRSTPERSON), [])
        self.assertEqual(api.first_person_parts(None), [])

    @staticmethod
    def _vertex_count(obj):
        bpy.context.view_layer.update()
        return len(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices)

    @staticmethod
    def _hand_center(obj):
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(dg)
        vs = [obj.matrix_world @ v.co for v in ev.data.vertices]
        return sum(vs, Vector()) / len(vs)

    def test_providers_and_spawn_handler(self):
        seen = []

        class Provider:
            label = "Test Gloves"

            def poll(self, agent):
                return True

            def draw(self, layout, context, agent):
                layout.label(text="test")

        p = Provider()
        api.register_provider("gloves", p)
        api.register_spawn_handler(seen.append)
        try:
            root = spawn_agent()
            self.assertEqual(seen, [root])
            self.assertEqual(api.providers("gloves", root), [p])
            with self.assertRaises(ValueError):
                api.register_provider("hats", p)
        finally:
            api.unregister_provider("gloves", p)
            api.unregister_spawn_handler(seen.append)
        self.assertEqual(api.providers("gloves"), [])


if __name__ == "__main__":
    unittest.main()
