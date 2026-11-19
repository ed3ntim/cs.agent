# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright (c) 2026 ed3n
"""Gloves from cs.weapon on an agent, with a stand-in for cs.weapon: its
API spawns a rigged "glove" (a cube per hand, weighted to hand_L / hand_R)
under its own armature, placed somewhere else, the way cs.weapon does.
Checks binding to the agent's rig, posing, replacing, refitting after a
change in cs.weapon, going back to the default gloves and deleting.
Fingerless gloves: a small rig glb written at test time with skin faces
on the hand and on the forearm; only the hand part becomes the fingers.
Plus the picker list (search, glove type) and preview lookup."""

import os
import sys
import tempfile
import types
import unittest

import bpy
from mathutils import Matrix, Vector

from cs_agent import api as agent_api
from cs_agent import utils
from cs_agent.ops import gloves
from test_blender import CT, BlenderTestCase, spawn_agent

SKINS = {"test_gloves:1": "Test Gloves | Red", "test_gloves:2": "Test Gloves | Blue",
         "wrap_gloves:1": "Wraps | Sand",       # fingerless: rig glb with bare skin
         "flat_gloves:1": "Flat Gloves | Grey"}  # flat: no skeleton in the library
RIG_GLB = {}  # skin id prefix -> rig glb written by write_rig_glb
CUBE = 0.03
EXTRA_OFFSET = Vector((0.01, 0.04, -0.02))  # extra hand bone relative to its hand


class FakeState(bpy.types.PropertyGroup):
    seed: bpy.props.IntProperty(name="Pattern", min=0, max=1000)
    wear: bpy.props.FloatProperty(name="Float", default=0.01, min=0.0, max=1.0)


def _cube_mesh(name, centers):
    """Mesh with one cube per (center, group) and the vertex indices per group."""
    verts, faces, groups = [], [], {}
    for center, group in centers:
        base = len(verts)
        for dx in (-CUBE, CUBE):
            for dy in (-CUBE, CUBE):
                for dz in (-CUBE, CUBE):
                    verts.append(center + Vector((dx, dy, dz)))
        faces += [(base + a, base + b, base + c, base + d) for a, b, c, d in
                  ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))]
        groups[group] = list(range(base, base + 8))
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    return me, groups


class FakeWeaponApi:
    """The parts of cs.weapon's api.py that cs.agent uses."""
    API_VERSION = 1

    def __init__(self, skeleton):
        self.skeleton = skeleton  # armature data with the agent's bone layout
        self.spawned = 0
        self.rename = None        # bone renamed in the next spawn (mismatch test)
        self.extra = None         # (bone, parent) added in the next spawn, weighted (Moto Gloves)

    def gloves(self, scene=None):
        return []

    def skins(self, weapon_id="", weapon_type=""):
        return sorted(SKINS.items(), key=lambda s: s[1]) if weapon_type == "gloves" else []

    def skin_info(self, obj_or_id):
        skin_id = obj_or_id if isinstance(obj_or_id, str) else obj_or_id.get("cs_weapon_skin", "")
        if skin_id not in SKINS:
            return None
        kind = skin_id.split(":")[0]
        return {"id": skin_id, "name": SKINS[skin_id], "glove": True, "type": "gloves",
                "weapon_name": SKINS[skin_id].split(" | ")[0], "rig": kind != "flat_gloves",
                "icon": RIG_GLB.get("icon", ""), "rig_path": RIG_GLB.get(kind, ""), "model_path": ""}

    def spawn(self, context, skin_id, rigged=False, seed=0, wear=0.01, location=None):
        self.spawned += 1
        data = self.skeleton.copy()
        if self.rename:
            data.bones[self.rename].name = self.rename + "_X"
        arm = bpy.data.objects.new(f"{skin_id} Rig", data)
        arm.matrix_world = Matrix.Translation((5.0, -3.0, 0.5)) @ Matrix.Rotation(0.7, 4, "Z")
        context.scene.collection.objects.link(arm)
        bones = self.skeleton.bones
        cubes = [(bones["hand_L"].head_local, "hand_L"), (bones["hand_R"].head_local, "hand_R")]
        if self.extra:
            name, parent = self.extra
            active = context.view_layer.objects.active
            context.view_layer.objects.active = arm
            bpy.ops.object.mode_set(mode="EDIT")
            eb = data.edit_bones.new(name)
            eb.parent = data.edit_bones[parent]
            eb.head = data.edit_bones[parent].head + EXTRA_OFFSET
            eb.tail = eb.head + Vector((0.0, 0.0, 0.02))
            bpy.ops.object.mode_set(mode="OBJECT")
            context.view_layer.objects.active = active
            cubes.append((data.bones[name].head_local, name))
        me, groups = _cube_mesh(skin_id, cubes)
        obj = bpy.data.objects.new(SKINS[skin_id], me)
        context.scene.collection.objects.link(obj)
        for name, indices in groups.items():
            obj.vertex_groups.new(name=name).add(indices, 1.0, "REPLACE")
        mat = bpy.data.materials.new(f"{skin_id} glove")
        obj.data.materials.append(None)
        obj.material_slots[0].link = "OBJECT"
        obj.material_slots[0].material = mat
        obj.parent = arm
        obj.modifiers.new("Armature", "ARMATURE").object = arm
        obj["cs_weapon_skin"] = skin_id
        obj.cs_weapon.seed = seed
        obj.cs_weapon.wear = wear
        return obj

    def armature(self, obj):
        parent = obj.parent if obj is not None else None
        return parent if parent is not None and parent.type == "ARMATURE" else None


def write_rig_glb(path, skeleton):
    """Glove rig like cs.weapon's: armature + "viewmodel" mesh with a
    glove part (hand_R) and the bare skin (bare_arm_133) on hand_L and on
    arm_lower_L."""
    scene = bpy.context.scene
    arm = bpy.data.objects.new("glove_wrap.vmdl_c", skeleton.copy())
    scene.collection.objects.link(arm)
    bones = skeleton.bones
    me, groups = _cube_mesh("viewmodel", [(bones["hand_L"].head_local, "hand_L"),
                                          (bones["arm_lower_L"].head_local, "arm_lower_L"),
                                          (bones["hand_R"].head_local, "hand_R")])
    skin, glove = bpy.data.materials.new("bare_arm_133"), bpy.data.materials.new("glove_wrap_right")
    me.materials.append(skin)
    me.materials.append(glove)
    for i, poly in enumerate(me.polygons):
        poly.material_index = 1 if i >= 12 else 0  # third cube: glove
    obj = bpy.data.objects.new("glove_wrap.vmdl_c.viewmodel", me)
    scene.collection.objects.link(obj)
    for name, indices in groups.items():
        obj.vertex_groups.new(name=name).add(indices, 1.0, "REPLACE")
    obj.parent = arm
    obj.modifiers.new("Armature", "ARMATURE").object = arm
    for o in bpy.context.view_layer.objects:
        o.select_set(o in (arm, obj))
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True,
                              export_skins=True, export_animations=False)
    mesh, arm_data = obj.data, arm.data
    bpy.data.objects.remove(obj)
    bpy.data.objects.remove(arm)
    bpy.data.meshes.remove(mesh)
    bpy.data.armatures.remove(arm_data)
    for mat in (skin, glove):
        bpy.data.materials.remove(mat)


def cube_center(obj, group):
    """World center of a hand cube after modifiers (follows the pose)."""
    deps = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(deps)
    me = ev.to_mesh()
    index = obj.vertex_groups[group].index
    pts = [ev.matrix_world @ v.co for v in me.vertices
           if any(g.group == index for g in obj.data.vertices[v.index].groups)]
    ev.to_mesh_clear()
    return sum(pts, Vector()) / len(pts)


def hand_head(root, name):
    return root.matrix_world @ root.pose.bones[name].head


class GloveTest(BlenderTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        bpy.utils.register_class(FakeState)
        bpy.types.Object.cs_weapon = bpy.props.PointerProperty(type=FakeState)
        root = spawn_agent(CT)
        cls.skeleton = root.data.copy()
        cls.skeleton.use_fake_user = True
        cls.tmp = tempfile.TemporaryDirectory()
        RIG_GLB["wrap_gloves"] = os.path.join(cls.tmp.name, "glove_wrap.rig.glb")
        write_rig_glb(RIG_GLB["wrap_gloves"], cls.skeleton)
        icon = bpy.data.images.new("glove icon", 8, 8)
        icon.filepath_raw = RIG_GLB["icon"] = os.path.join(cls.tmp.name, "icon.png")
        icon.file_format = "PNG"
        icon.save()
        bpy.data.images.remove(icon)
        cls.module = types.ModuleType("cs_weapon")
        cls.module.api = FakeWeaponApi(cls.skeleton)
        sys.modules["cs_weapon"] = cls.module

    @classmethod
    def tearDownClass(cls):
        del sys.modules["cs_weapon"]
        del bpy.types.Object.cs_weapon
        bpy.utils.unregister_class(FakeState)
        bpy.data.armatures.remove(cls.skeleton)
        RIG_GLB.clear()
        cls.tmp.cleanup()

    def setUp(self):
        super().setUp()
        gloves.invalidate()
        self.module.api.rename = None
        self.module.api.extra = None
        scene = bpy.context.scene
        scene.cursor.location = (1.0, 2.0, 0.0)
        scene.cs_agent_place.rotation = 0.6
        scene.cs_agent_place.scale = 1.2
        self.root = spawn_agent(CT)

    def tearDown(self):
        place = bpy.context.scene.cs_agent_place
        place.rotation, place.scale = 0.0, 1.0

    def wear(self, skin="test_gloves:1", seed=0, wear=0.01):
        result = bpy.ops.cs_agent.apply_gloves(skin=skin, seed=seed, wear=wear)
        self.assertIn("FINISHED", result)
        worn = gloves.custom_gloves(self.root)
        self.assertEqual(len(worn), 1)
        return worn[0]

    def test_api_found_and_skins_with_skeleton(self):
        self.assertIs(gloves.weapon_api(), self.module.api)
        self.assertEqual([s for s, _ in gloves.glove_skins()], ["test_gloves:2", "test_gloves:1", "wrap_gloves:1"])
        self.assertEqual(gloves.glove_count_without_rig(), 1)

    def test_bound_to_agent_rig(self):
        glove = self.wear(seed=42, wear=0.3)
        self.assertIs(glove.parent, self.root)
        mod = next(m for m in glove.modifiers if m.type == "ARMATURE")
        self.assertIs(mod.object, self.root)
        self.assertFalse([o for o in bpy.data.objects if o.name.endswith(" Rig")], "glove rig removed")
        self.assertEqual(set(glove.users_collection), set(self.root.users_collection))
        self.assertEqual(glove[utils.PROP_PART], "GLOVES")
        self.assertEqual((glove.cs_weapon.seed, round(glove.cs_weapon.wear, 3)), (42, 0.3))
        self.assertFalse(self.root.cs_agent.show_gloves)
        default = [o for o in agent_api.glove_objects(self.root) if o.get(utils.PROP_DEFAULT_GLOVES, True)]
        self.assertTrue(default and all(o.hide_viewport for o in default))
        self.assertFalse(glove.hide_viewport)
        self.assertIs(bpy.context.active_object, self.root)
        bpy.context.view_layer.update()
        for side in ("L", "R"):
            self.assertLess((cube_center(glove, f"hand_{side}") - hand_head(self.root, f"hand_{side}")).length,
                            1e-4)

    def test_follows_pose_and_transform(self):
        glove = self.wear()
        pb = self.root.pose.bones["arm_upper_L"]
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (0.9, 0.2, -0.4)
        self.root.cs_agent.rotation = 2.0
        bpy.context.view_layer.update()
        moved = hand_head(self.root, "hand_L")
        self.assertLess((cube_center(glove, "hand_L") - moved).length, 1e-4)
        self.assertLess((cube_center(glove, "hand_R") - hand_head(self.root, "hand_R")).length, 1e-4)

    def test_replace_refit_and_default(self):
        first = self.wear("test_gloves:1")
        first_name = first.name
        second = self.wear("test_gloves:2", seed=7)
        self.assertNotIn(first_name, bpy.data.objects)
        self.assertIn("Blue", second.name)
        # cs.weapon gave the gloves another model: stale until fitted again
        self.assertFalse(gloves.is_stale(second))
        other, _ = _cube_mesh("other model", [])
        second.data = other
        self.assertTrue(gloves.is_stale(second))
        self.assertIn("FINISHED", bpy.ops.cs_agent.refit_gloves())
        refit = gloves.custom_gloves(self.root)[0]
        self.assertFalse(gloves.is_stale(refit))
        self.assertEqual((refit[utils.PROP_GLOVE], refit.cs_weapon.seed), ("test_gloves:2", 7))
        self.assertIn("FINISHED", bpy.ops.cs_agent.default_gloves())
        self.assertEqual(gloves.custom_gloves(self.root), [])
        self.assertTrue(self.root.cs_agent.show_gloves)
        self.assertFalse(bpy.ops.cs_agent.default_gloves.poll())

    def test_refused(self):
        with self.assertRaises(RuntimeError):  # no skeleton in the library
            gloves.apply_gloves(bpy.context, self.root, "flat_gloves:1")
        self.module.api.rename = "hand_L"
        before = set(bpy.data.objects)
        with self.assertRaises(RuntimeError):  # bone the agent does not have
            gloves.apply_gloves(bpy.context, self.root, "test_gloves:1")
        self.assertEqual(set(bpy.data.objects), before, "nothing left behind")
        self.assertTrue(self.root.cs_agent.show_gloves)

    def test_extra_hand_bone_added_to_agent(self):
        """Moto Gloves: weighted attachHand_L below hand_L, not in the agent."""
        self.assertNotIn("attachHand_L", self.root.data.bones)
        self.module.api.extra = ("attachHand_L", "hand_L")
        glove = self.wear()
        bone = self.root.data.bones.get("attachHand_L")
        self.assertIsNotNone(bone)
        self.assertEqual(bone.parent.name, "hand_L")
        self.assertLess((bone.head_local - (self.root.data.bones["hand_L"].head_local + EXTRA_OFFSET)).length, 1e-5)
        self.assertEqual(self.root.mode, "OBJECT")
        bpy.context.view_layer.update()
        self.assertLess((cube_center(glove, "attachHand_L") - self.root.matrix_world @ self.root.pose.bones["attachHand_L"].head).length, 1e-4)
        # follows the hand
        pb = self.root.pose.bones["arm_lower_L"]
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (0.5, 0.3, 0.8)
        bpy.context.view_layer.update()
        attach = self.root.matrix_world @ self.root.pose.bones["attachHand_L"].head
        self.assertLess((cube_center(glove, "attachHand_L") - attach).length, 1e-4)
        self.assertLess((cube_center(glove, "hand_L") - hand_head(self.root, "hand_L")).length, 1e-4)
        # wearing them again does not add the bone twice
        self.wear()
        self.assertEqual(len([b for b in self.root.data.bones if b.name.startswith("attachHand_L")]), 1)

    def test_extra_bone_outside_hand_refused(self):
        self.module.api.extra = ("attachSpine", "spine_0")
        with self.assertRaises(RuntimeError):
            gloves.apply_gloves(bpy.context, self.root, "test_gloves:1")
        self.assertNotIn("attachSpine", self.root.data.bones)

    def test_partner_api_and_delete(self):
        glove = agent_api.wear_gloves(self.root, "test_gloves:1", seed=3)
        self.assertEqual(agent_api.worn_gloves(self.root), [glove])
        self.assertIsNone(agent_api.wear_gloves(self.root, "flat_gloves:1"))
        name = glove.name
        self.assertIn("FINISHED", bpy.ops.cs_agent.delete())
        self.assertNotIn(name, bpy.data.objects)

    def test_bare_fingers_of_fingerless_gloves(self):
        self.wear("wrap_gloves:1")
        fingers = gloves.finger_parts(self.root)
        self.assertEqual(len(fingers), 1)
        obj = fingers[0]
        # only the hand cube (12 triangles after the glTF round trip), not the forearm or the glove
        self.assertEqual(len(obj.data.polygons), 12)
        hand = obj.vertex_groups["hand_L"].index
        self.assertTrue(all(any(g.group == hand and g.weight > 0.99 for g in v.groups) for v in obj.data.vertices))
        self.assertIs(next(m for m in obj.modifiers if m.type == "ARMATURE").object, self.root)
        self.assertTrue(obj.material_slots[0].material.name.startswith("bare_arm_133"))  # no skin on the agent
        bpy.context.view_layer.update()
        self.assertLess((cube_center(obj, "hand_L") - hand_head(self.root, "hand_L")).length, 1e-4)
        pb = self.root.pose.bones["arm_lower_L"]
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (0.5, 0.0, 0.8)
        bpy.context.view_layer.update()
        self.assertLess((cube_center(obj, "hand_L") - hand_head(self.root, "hand_L")).length, 1e-4)
        # gloves with fingers: no bare fingers; imported data cleaned up
        self.wear("test_gloves:1")
        self.assertEqual(gloves.finger_parts(self.root), [])
        self.assertFalse([a for a in bpy.data.actions if a.users == 0 and "glove_wrap" in a.name])
        # the agent's own skin tone, cached mesh reused
        skin = bpy.data.materials.new("bare_arm_55")
        self.root[utils.PROP_SKIN] = skin
        self.wear("wrap_gloves:1")
        cached = [m for m in bpy.data.meshes if m.get(utils.PROP_HANDS_KEY)]
        self.assertEqual(len(cached), 1, "finger mesh imported once")
        obj = gloves.finger_parts(self.root)[0]
        self.assertIs(obj.material_slots[0].material, skin)
        self.assertIn("FINISHED", bpy.ops.cs_agent.default_gloves())
        self.assertEqual(gloves.finger_parts(self.root), [])

    def test_picker(self):
        state = bpy.context.window_manager.cs_agent
        state.glove_search = ""
        state.glove_type = "ALL"
        gloves.sync_glove_items(state)
        self.assertEqual([it.skin_id for it in state.glove_items],
                         ["test_gloves:2", "test_gloves:1", "wrap_gloves:1"])
        self.assertFalse(gloves.needs_sync(state))
        state.glove_type = "Wraps"
        self.assertEqual([it.skin_id for it in state.glove_items], ["wrap_gloves:1"])
        state.glove_type = "ALL"
        state.glove_search = "red"
        self.assertEqual([it.skin_id for it in state.glove_items], ["test_gloves:1"])
        state.glove_index = 0
        state.glove_seed, state.glove_wear = 9, 0.4
        self.assertIn("FINISHED", bpy.ops.cs_agent.apply_gloves())
        glove = gloves.custom_gloves(self.root)[0]
        self.assertEqual((glove[utils.PROP_GLOVE], glove.cs_weapon.seed), ("test_gloves:1", 9))
        self.assertIsInstance(gloves.preview_icon("test_gloves:1"), int)  # may be 0 in background mode
        state.glove_search = ""

    def test_without_cs_weapon(self):
        del sys.modules["cs_weapon"]
        try:
            self.assertIsNone(gloves.weapon_api())
            self.assertFalse(bpy.ops.cs_agent.apply_gloves.poll())
        finally:
            sys.modules["cs_weapon"] = self.module


if __name__ == "__main__":
    unittest.main()
