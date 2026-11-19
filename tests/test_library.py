# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright (c) 2026 ed3n
"""Unit tests for the pure-Python library: catalog, glTF reading, patch
slots and their UV mapping, skeleton names.

The vmat values below are copied from real Source2Viewer exports
(ctm_sas_variantf, tm_phoenix_varianth)."""

import json
import math
import os
import struct
import tempfile
import unittest

from cs_agent.library import catalog as C
from cs_agent.library import gltf, rig
from cs_agent.library import patches as P

SAS_BODY_VMAT = {
    "Name": "agents/models/ctm_sas/materials/ctm_sas_body_variantf.vmat",
    "ShaderName": "csgo_character.vfx",
    "IntParams": {"F_PATCHES": 1, "F_CLOTH_SHADING": 1, "g_bEnablePatch0": 0, "g_bEnablePatch1": 0,
                  "g_bEnablePatch2": 0},
    "FloatParams": {
        "g_flPatch0BackingScale": 1.312, "g_flPatch0Rotation": 3.156, "g_flPatch0Scale": 13.617,
        "g_flPatch0Squash": 1, "g_flPatch1BackingScale": 1.364, "g_flPatch1Rotation": 3.15,
        "g_flPatch1Scale": 16, "g_flPatch1Squash": 1.08, "g_flPatch2BackingScale": 1.43,
        "g_flPatch2Rotation": -0.025, "g_flPatch2Scale": 7.042, "g_flPatch2Squash": 1},
    "VectorParams": {"g_vPatch0Offset": [-0.284, -0.22, 0, 0], "g_vPatch1Offset": [0.357, 0.217, 0, 0],
                     "g_vPatch2Offset": [-0.115, 0.385, 0, 0]},
    "TextureParams": {
        "g_tPatch0": "patches/case01/patch_teamstitch_ct_psd_242a5ddb.vtex",
        "g_tPatch0Backing": "patches/default/patch_backing_ukmtp_psd_390e66ef.vtex",
        "g_tPatch1": "patches/case01/patch_teamstitch_ct_psd_242a5ddb.vtex",
        "g_tPatch1Backing": "patches/default/patch_backing_ukmtp_psd_390e66ef.vtex",
        "g_tPatch2": "patches/case01/patch_teamstitch_ct_psd_242a5ddb.vtex",
        "g_tPatch2Backing": "patches/default/patch_backing_ukmtp_psd_390e66ef.vtex"},
}
# A patch item material: slot 0 only, the others have scale 0.
PATCH_ITEM_VMAT = {
    "ShaderName": "csgo_character.vfx",
    "IntParams": {"F_PATCHES": 1, "g_bEnablePatch0": 1},
    "FloatParams": {"g_flPatch0Scale": 1.206, "g_flPatch1Scale": 0, "g_flPatch2Scale": 0},
    "VectorParams": {"g_vPatch0Offset": [0, 0.054, 0, 0]},
}


def write_glb(path, data):
    """Minimal GLB: header + JSON chunk (no binary chunk needed here)."""
    payload = json.dumps(data).encode("utf-8")
    payload += b" " * ((4 - len(payload) % 4) % 4)
    with open(path, "wb") as fh:
        fh.write(struct.pack("<III", gltf.GLB_MAGIC, 2, 12 + 8 + len(payload)))
        fh.write(struct.pack("<II", len(payload), gltf.CHUNK_JSON))
        fh.write(payload)


class PatchSlotTest(unittest.TestCase):
    def test_slots_from_vmat(self):
        slots = P.slots_from_vmat(SAS_BODY_VMAT, "ctm_sas_body_variantf")
        self.assertEqual([s.index for s in slots], [0, 1, 2])
        s1 = slots[1]
        self.assertEqual(s1.material, "ctm_sas_body_variantf")
        self.assertAlmostEqual(s1.scale, 16.0)
        self.assertAlmostEqual(s1.squash, 1.08)
        self.assertEqual(s1.offset, (0.357, 0.217))
        self.assertTrue(s1.backing.endswith("patch_backing_ukmtp_psd_390e66ef.vtex"))
        self.assertFalse(s1.enabled)

    def test_unused_slots_are_skipped(self):
        slots = P.slots_from_vmat(PATCH_ITEM_VMAT)
        self.assertEqual([s.index for s in slots], [0])
        self.assertTrue(slots[0].enabled)

    def test_no_patches(self):
        self.assertEqual(P.slots_from_vmat({"IntParams": {"F_PATCHES": 0}}), [])
        self.assertEqual(P.slots_from_vmat(None), [])
        self.assertFalse(P.has_patches({}))

    def test_center_in_blender_uv(self):
        # Offset is in glTF UV (v down): center v flips.
        slot = P.slots_from_vmat(SAS_BODY_VMAT)[1]
        u, v = slot.center
        self.assertAlmostEqual(u, 0.857)
        self.assertAlmostEqual(v, 0.283)

    def test_patch_coords_center_and_size(self):
        slot = P.PatchSlot(index=0, offset=(0.1, -0.2), scale=10.0)
        cu, cv = slot.center
        self.assertEqual(tuple(round(x, 6) for x in P.patch_coords(cu, cv, slot)), (0.5, 0.5))
        # Half the patch size (1 / scale / 2) to the right lands on the image edge.
        pu, pv = P.patch_coords(cu + 0.05, cv, slot)
        self.assertAlmostEqual(pu, 1.0)
        self.assertAlmostEqual(pv, 0.5)
        # Up on the body is up in the image (v up in both).
        pu, pv = P.patch_coords(cu, cv + 0.05, slot)
        self.assertAlmostEqual(pv, 1.0)

    def test_patch_coords_rotation_and_squash(self):
        slot = P.PatchSlot(index=0, scale=10.0, rotation=math.pi)
        pu, pv = P.patch_coords(0.55, 0.5, slot)
        self.assertAlmostEqual(pu, 0.0)  # rotated by 180 degrees: right becomes left
        wide = P.PatchSlot(index=0, scale=10.0, squash=2.0)
        pu, _ = P.patch_coords(0.6, 0.5, wide)  # squash 2: twice as wide in UV
        self.assertAlmostEqual(pu, 1.0)

    def test_user_adjustments(self):
        slot = P.PatchSlot(index=0, scale=10.0)
        pu, _ = P.patch_coords(0.6, 0.5, slot, scale_mul=2.0)
        self.assertAlmostEqual(pu, 1.0)
        pu, pv = P.patch_coords(0.6, 0.5, slot, nudge=(0.1, 0.0))
        self.assertAlmostEqual(pu, 0.5)
        pu, _ = P.patch_coords(0.565, 0.5, P.PatchSlot(index=0, scale=10.0, backing_scale=1.3), backing=True)
        self.assertAlmostEqual(pu, 1.0)

    def test_roundtrip_dict(self):
        slot = P.slots_from_vmat(SAS_BODY_VMAT)[0]
        self.assertEqual(P.PatchSlot.from_dict(json.loads(json.dumps(slot.to_dict()))), slot)


class GltfTest(unittest.TestCase):
    def test_mesh_roles(self):
        base = "agents\\models\\ctm_sas\\ctm_sas_variantf.vmdl_c."
        self.assertEqual(gltf.mesh_role(base + "thirdperson_body"), gltf.ROLE_BODY)
        self.assertEqual(gltf.mesh_role(base + "thirdperson_default_gloves"), gltf.ROLE_GLOVES)
        self.assertEqual(gltf.mesh_role(base + "firstperson_sleeves"), gltf.ROLE_FIRSTPERSON)
        self.assertEqual(gltf.mesh_role(base + "firstperson_default_gloves_arms"), gltf.ROLE_FIRSTPERSON)
        self.assertEqual(gltf.mesh_role(base + "defusekit.001"), gltf.ROLE_DEFUSEKIT)
        self.assertEqual(gltf.mesh_part(base + "thirdperson_body.003"), "thirdperson_body")
        self.assertEqual(gltf.mesh_role("Body"), gltf.ROLE_BODY)

    def test_resolve_cut_names(self):
        """Blender 4.5 cuts object names at 63 bytes; roles come from the glTF."""
        base = "agents\\models\\tm_phoenix\\tm_phoenix_varianth.vmdl_c."
        data = {"materials": [{"name": "body"}, {"name": "glove"}, {"name": "arm"}],
                "meshes": [{"primitives": [{"material": 0}]}, {"primitives": [{"material": 1}]},
                           {"primitives": [{"material": 2}, {"material": 1}]}],
                "nodes": [{"name": base + "thirdperson_body", "mesh": 0},
                          {"name": base + "thirdperson_default_gloves", "mesh": 1},
                          {"name": base + "firstperson_default_gloves_arms", "mesh": 2},
                          {"name": "root"}]}
        nodes = gltf.mesh_nodes(data)
        self.assertEqual(len(nodes), 3)
        cut = (base + "thirdperson")[:63]
        self.assertEqual(gltf.resolve_node(cut, {"glove"}, nodes)[1], gltf.ROLE_GLOVES)
        self.assertEqual(gltf.resolve_node(cut + ".001", {"body"}, nodes)[1], gltf.ROLE_BODY)
        self.assertEqual(gltf.resolve_node(base + "firstperso", {"x"}, nodes)[1], gltf.ROLE_FIRSTPERSON)
        self.assertIsNone(gltf.resolve_node(cut, {"other"}, nodes))

    def test_read_glb(self):
        data = {"asset": {"version": "2.0"},
                "materials": [{"name": "ctm_sas_body_variantf", "extras": {"vmat": SAS_BODY_VMAT}},
                              {"name": "glove"}],
                "nodes": [{"name": "pelvis"}, {"name": "hand_L"}], "skins": [{"joints": [0, 1]}],
                "images": [{"uri": "a.png"}, {"uri": "https://x/b.png"}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "m.glb")
            write_glb(path, data)
            read = gltf.read_json(path)
        self.assertEqual(gltf.joint_names(read), ["pelvis", "hand_L"])
        self.assertTrue(gltf.has_skin(read))
        self.assertEqual(gltf.image_uris(read), ["a.png"])
        self.assertEqual(len(P.slots_from_gltf(read)), 3)
        self.assertIsNone(gltf.material_extras(read)[1][1])

    def test_bad_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "bad.gltf")
            with open(path, "w") as fh:
                fh.write("not json")
            with self.assertRaises(ValueError):
                gltf.read_json(path)

    def test_texture_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            open(os.path.join(tmp, "patch_backing_ukmtp_psd_390e66ef.png"), "wb").close()
            self.assertTrue(gltf.texture_file("patches/default/patch_backing_ukmtp_psd_390e66ef.vtex", [tmp]))
            self.assertEqual(gltf.texture_file("x/missing.vtex", [tmp]), "")
            self.assertEqual(gltf.texture_file("", [tmp]), "")


class RigTest(unittest.TestCase):
    CS2 = ["root_motion", "pelvis", "spine_0", "spine_1", "spine_2", "spine_3", "neck_0", "head_0",
           "clavicle_L", "arm_upper_L", "arm_lower_L", "hand_L", "clavicle_R", "arm_upper_R",
           "arm_lower_R", "hand_R", "leg_upper_L", "leg_lower_L", "ankle_L", "ball_L", "wpn"]

    def test_cs2_map(self):
        bm = rig.bone_map(self.CS2)
        self.assertEqual(bm["hand_r"], "hand_R")
        self.assertEqual(bm["head"], "head_0")
        self.assertEqual(bm["foot_l"], "ankle_L")
        self.assertEqual(bm["weapon"], "wpn")
        self.assertNotIn("foot_r", bm)
        self.assertTrue(rig.is_cs2_skeleton(self.CS2))

    def test_other_naming(self):
        bm = rig.bone_map(["Hips", "Spine", "LeftHand", "RightHand", "Head"])
        self.assertEqual(bm["pelvis"], "Hips")
        self.assertEqual(bm["hand_l"], "LeftHand")
        self.assertFalse(rig.is_cs2_skeleton(["Hips", "Head"]))


class CatalogTest(unittest.TestCase):
    def make_library(self, root):
        os.makedirs(os.path.join(root, "models"))
        os.makedirs(os.path.join(root, "pics"))
        for name in ("models/ctm_a.glb", "models/tm_b.glb", "pics/p.png", "pics/a.png"):
            open(os.path.join(root, *name.split("/")), "wb").close()
        catalog = {
            "version": 1,
            "s2v_version": "21.1.7798+942df5b",
            "agents": [
                {"id": "a", "name": "Alpha", "faction": "SAS", "team": "CT", "collection": "Set One",
                 "rarity": "rare", "model": "models/ctm_a.glb", "icon": "pics/a.png", "patchable": True,
                 "textures": {"backing": "pics/p.png"}},
                {"id": "b", "name": "Bravo", "faction": "Phoenix", "collection": "Set Two",
                 "rarity": "ancient", "model": "models/tm_b.glb"},
                {"id": "c", "name": "Ghost", "team": "T", "model": "models/missing.glb"},
                {"name": "No Model"},
            ],
            "patches": [{"id": "p", "name": "Crazy Banana", "collection": "Pack", "image": "pics/p.png"},
                        {"name": "broken"}],
        }
        with open(os.path.join(root, C.CATALOG_FILE), "w", encoding="utf-8") as fh:
            json.dump(catalog, fh)

    def test_s2v_version(self):
        self.assertEqual(C.s2v_tuple("21.1.7798+942df5b"), (21, 1, 7798))
        self.assertEqual(C.s2v_tuple(""), ())
        self.assertTrue(C.s2v_ok("21.1.7798+942df5b"))
        self.assertTrue(C.s2v_ok("22.0"))
        self.assertFalse(C.s2v_ok("20.1.7000"))
        self.assertFalse(C.s2v_ok(""))

    def test_old_export_warns(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make_library(tmp)
            path = os.path.join(tmp, C.CATALOG_FILE)
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            del data["s2v_version"]
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            cat = C.Catalog().load(bundled_dir=tmp)
            self.assertTrue(any("Source2Viewer" in w for w in cat.report.warnings))

    def test_load_and_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make_library(tmp)
            cat = C.Catalog().load(bundled_dir=tmp)
            self.assertEqual(len(cat.report.warnings), 2)  # agent without model, patch without image
            self.assertEqual(sorted(a.id for a in cat.agents), ["a", "b", "c"])
            self.assertEqual(cat.agents[0].id, "a")  # CT first
            a = cat.get("a")
            self.assertEqual(a.display_name, "Alpha | SAS")
            self.assertTrue(a.patchable)
            self.assertTrue(os.path.isabs(a.textures["backing"]))
            self.assertEqual(cat.get("b").team, "T")  # from the model name
            self.assertEqual(cat.get("c").missing_files(), ["model"])
            self.assertEqual(sorted(x.id for x in cat.filter(team="T")), ["b", "c"])
            self.assertEqual([x.id for x in cat.filter(search="phoenix")], ["b"])
            self.assertEqual([x.id for x in cat.filter(search="master")], ["b"])  # rarity label
            self.assertEqual([x.id for x in cat.filter(collection="Set One")], ["a"])
            self.assertEqual([x.id for x in cat.filter(search="counter alpha")], ["a"])
            self.assertEqual(cat.collections(), ["Set One", "Set Two", "User"])
            self.assertEqual([p.id for p in cat.filter_patches("banana")], ["p"])
            self.assertEqual(cat.patch_collections(), ["Pack"])

    def test_loose_files_in_user_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "Mine", "icons"))
            os.makedirs(os.path.join(tmp, "patches", "squad"))
            for name in ("Mine/ctm_custom.glb", "Mine/ctm_custom_physics.glb", "Mine/icons/ctm_custom.png",
                         "patches/logo.png", "patches/squad/badge.png", "patches/readme.txt"):
                open(os.path.join(tmp, *name.split("/")), "wb").close()
            cat = C.Catalog().load(user_dir=tmp)
            self.assertEqual(len(cat.agents), 1)
            agent = cat.agents[0]
            self.assertEqual((agent.collection, agent.team, agent.name), ("Mine", "CT", "Ctm Custom"))
            self.assertTrue(agent.icon.endswith("ctm_custom.png"))
            self.assertEqual(sorted((p.name, p.collection) for p in cat.patches),
                             [("Badge", "Squad"), ("Logo", C.DEFAULT_PATCH_COLLECTION)])

    def test_user_overrides_bundled(self):
        with tempfile.TemporaryDirectory() as bundled, tempfile.TemporaryDirectory() as user:
            self.make_library(bundled)
            self.make_library(user)
            cat = C.Catalog().load(bundled_dir=bundled, user_dir=user)
            self.assertEqual(cat.get("a").source, C.SOURCE_USER)
            self.assertEqual(len([a for a in cat.agents if a.id == "a"]), 1)

    def test_team_from_text(self):
        self.assertEqual(C.team_from_text("agents/models/ctm_fbi/ctm_fbi_variantb.vmdl"), "CT")
        self.assertEqual(C.team_from_text("customplayer_tm_leet_varianth"), "T")
        self.assertEqual(C.team_from_text("mannequin"), "")


if __name__ == "__main__":
    unittest.main()
