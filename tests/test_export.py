# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright (c) 2026 ed3n
"""Tests for tools/export_cs2_agents.py without CS2 or Source2Viewer: the
items_game / localization parsing and catalog building, on a fixture that
mirrors the real file structure (CS2, 2026-11)."""

import importlib.util
import json
import os
import tempfile
import unittest

from test_library import SAS_BODY_VMAT, write_glb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("export_cs2_agents",
                                               os.path.join(ROOT, "cs_agent", "export_cs2_agents.py"))
EX = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(EX)

ITEMS_GAME = r'''
"items_game"
{
	"items"
	{
		"5029"
		{
			"name"		"ct_gloves"
			"prefab"		"hands"
			"model_player"		"agents/models/shared/arms/glove_hardknuckle/glove_hardknuckle.vmdl"
		}
		"5037"
		{
			"name"		"customplayer_ct_map_based"
			"prefab"		"customplayer"
			"model_player"		"agents/models/ctm_sas/ctm_sas.vmdl"
			"item_name"		"#CSGO_CustomPlayer_ct_map_based"
			"image_inventory"		"econ/characters/customplayer_ctm_sas"
			"used_by_classes"
			{
				"counter-terrorists"		"1"
			}
		}
		"5058"
		{
			"name"		"customplayer_ctm_gign"
			"prefab"		"customplayer"
			"model_player"		"agents/models/ctm_sas/ctm_sas.vmdl"
			"item_name"		"#CSGO_CustomPlayer_ct_map_based"
		}
		"5100"
		{
			"name"		"customplayer_tm_leet_varianta"
			"prefab"		"customplayer"
			"model_player"		"agents/models/tm_leet/tm_leet_varianta.vmdl"
			"item_name"		"#CSGO_CustomPlayer_t_map_based"
			"used_by_classes"
			{
				"terrorists"		"1"
			}
		}
		"5105"
		{
			"name"		"customplayer_tm_leet_variantg"
			"prefab"		"customplayertradable"
			"item_rarity"		"rare"
			"model_player"		"agents/models/tm_leet/tm_leet_variantg.vmdl"
			"item_name"		"#CSGO_CustomPlayer_tm_leet_variantg"
			"used_by_classes"
			{
				"terrorists"		"1"
			}
		}
		"5601"
		{
			"name"		"customplayer_ctm_sas_variantf"
			"prefab"		"customplayertradable"
			"item_rarity"		"rare"
			"model_player"		"agents/models/ctm_sas/ctm_sas_variantf.vmdl"
			"item_name"		"#CSGO_CustomPlayer_ctm_sas_variantf"
			"image_inventory"		"econ/characters/customplayer_ctm_sas_variantf"
			"used_by_classes"
			{
				"counter-terrorists"		"1"
			}
		}
	}
	"item_sets"
	{
		"set_op9_characters"
		{
			"name"		"#CSGO_set_op9_characters"
			"items"
			{
				"customplayer_ctm_sas_variantf"		"1"
			}
		}
	}
	"sticker_kits"
	{
		"1"
		{
			"name"		"sticker_only"
			"sticker_material"		"x/y"
		}
		"4550"
		{
			"name"		"patch_banana"
			"item_name"		"#PatchKit_patch_banana"
			"patch_material"		"case01/patch_banana"
			"item_rarity"		"mythical"
		}
		"4551"
		{
			"name"		"patch_boss"
			"item_name"		"#PatchKit_patch_boss"
			"patch_material"		"case01/patch_boss"
			"item_rarity"		"legendary"
		}
	}
	"client_loot_lists"
	{
		"crate_patch_pack01_mythical"
		{
			"[patch_banana]patch"		"1"
		}
	}
}
'''

TOKENS = {
    "csgo_customplayer_ct_map_based": "Default CT Agent",
    "csgo_customplayer_t_map_based": "Default T Agent",
    "csgo_customplayer_tm_leet_variantg": "Ground Rebel  | Elite Crew",
    "csgo_customplayer_ctm_sas_variantf": "B Squadron Officer | SAS",
    "csgo_set_op9_characters": "Shattered Web Agents",
    "patchkit_patch_banana": "Crazy Banana",
    "patchkit_patch_boss": "The Boss",
    "csgo_crate_patch_pack01": "CS:GO Patch Pack",
}


def touch(path, data=b""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.agents, self.sets, self.kits, self.packs = EX.load_items(ITEMS_GAME)

    def test_items(self):
        self.assertEqual(sorted(self.agents), ["5037", "5058", "5100", "5105", "5601"])  # no gloves
        self.assertEqual(sorted(self.kits), ["4550", "4551"])                            # no stickers
        self.assertEqual(self.packs, {"patch_banana": "crate_patch_pack01"})

    def test_entries_dedupe_default_models(self):
        ids = [k for k, _e in EX.agent_entries(self.agents)]
        self.assertEqual(ids, ["5037", "5100", "5105", "5601"])  # 5058 shares the SAS default model

    def test_teams(self):
        self.assertEqual(EX.agent_team(self.agents["5601"]), "CT")
        self.assertEqual(EX.agent_team(self.agents["5058"]), "CT")  # no classes: from the model path
        self.assertEqual(EX.agent_team(self.agents["5105"]), "T")

    def test_describe(self):
        d = EX.describe_agents(EX.agent_entries(self.agents), TOKENS, self.sets)
        self.assertEqual(d["5601"], ("B Squadron Officer", "SAS", "Shattered Web Agents"))
        self.assertEqual(d["5105"], ("Ground Rebel", "Elite Crew", "Elite Crew"))
        self.assertEqual(d["5100"], ("Default T Agent (Variant A)", "Elite Crew", EX.DEFAULT_COLLECTION))
        self.assertEqual(d["5037"][0], "Default CT Agent")

    def test_patch_entries(self):
        rows = EX.patch_entries(self.kits, TOKENS, self.packs)
        self.assertEqual([(r[2], r[3]) for r in rows],
                         [("Crazy Banana", "CS:GO Patch Pack"), ("The Boss", EX.PATCH_COLLECTION)])

    def test_helpers(self):
        self.assertEqual(EX.variant_label("varianta"), "Variant A")
        self.assertEqual(EX.variant_label("var1"), "Variant 1")
        self.assertEqual(EX.variant_label("heavy"), "Heavy")
        self.assertEqual(EX.split_name("Osiris | Elite Crew"), ("Osiris", "Elite Crew"))
        self.assertEqual(EX.icon_vpk("econ/patches/case01/patch_banana"),
                         "panorama/images/econ/patches/case01/patch_banana_png.vtex_c")
        self.assertTrue(EX.vpk_to_out("o", "agents/models/a/b.vmdl", ".glb").endswith(os.path.join("a", "b.glb")))

    def test_parse_vmat_compiled(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "p.vmat")
            with open(path, "w") as fh:
                fh.write('"Layer0"\n{\n "shader" "csgo_character.vfx"\n "Compiled Textures"\n {\n'
                         '  "g_tPatch0" "patches/case01/patch_banana_psd_4b95f6fb.vtex"\n }\n}\n')
            self.assertEqual(EX.parse_vmat_compiled(path),
                             {"g_tPatch0": "patches/case01/patch_banana_psd_4b95f6fb.vtex"})


class BuildCatalogTest(unittest.TestCase):
    def test_build(self):
        agents, sets, kits, packs = EX.load_items(ITEMS_GAME)
        with tempfile.TemporaryDirectory() as out:
            game, raw = os.path.join(out, EX.GAME_DIR), os.path.join(out, EX.RAW_DIR)
            glb = {"asset": {"version": "2.0"}, "nodes": [{"name": "pelvis"}], "skins": [{"joints": [0]}],
                   "materials": [{"name": "ctm_sas_body_variantf", "extras": {"vmat": SAS_BODY_VMAT}}]}
            sas = os.path.join(game, "agents", "models", "ctm_sas", "ctm_sas_variantf.glb")
            os.makedirs(os.path.dirname(sas))
            write_glb(sas, glb)
            write_glb(os.path.join(game, "agents", "models", "ctm_sas", "ctm_sas.glb"),
                      {"asset": {"version": "2.0"}, "skins": [], "materials": []})
            touch(os.path.join(game, "patches", "default", "patch_backing_ukmtp_psd_390e66ef.png"))
            touch(os.path.join(game, "panorama", "images", "econ", "characters",
                               "customplayer_ctm_sas_variantf_png.png"))
            # Banana: image from the decompiled material; Boss: only the inventory image.
            touch(os.path.join(raw, "patches", "case01", "patch_banana.vmat"),
                  b'"Layer0" { "Compiled Textures" { "g_tPatch0" "patches/case01/patch_banana_psd_1.vtex" } }')
            touch(os.path.join(game, "patches", "case01", "patch_banana_psd_1.png"))
            touch(os.path.join(game, "panorama", "images", "econ", "patches", "case01", "patch_boss_png.png"))

            rows, patches, warnings = EX.build_catalog(out, game, raw, agents, sets, kits, packs, TOKENS)
            with open(os.path.join(out, "catalog.json"), encoding="utf-8") as fh:
                written = json.load(fh)

        self.assertEqual(written["agents"], rows)
        by_id = {r["def_index"]: r for r in rows}
        self.assertEqual(sorted(by_id), [5037, 5601])  # leet models were not "exported"
        sas = by_id[5601]
        self.assertEqual(sas["model"], "game/agents/models/ctm_sas/ctm_sas_variantf.glb")
        self.assertTrue(sas["patchable"])
        self.assertEqual(sas["team"], "CT")
        self.assertEqual(sas["textures"], {"patch_backing_ukmtp_psd_390e66ef":
                                           "game/patches/default/patch_backing_ukmtp_psd_390e66ef.png"})
        self.assertTrue(sas["icon"].endswith("customplayer_ctm_sas_variantf_png.png"))
        self.assertFalse(by_id[5037]["patchable"])
        self.assertTrue(any("no skeleton" in w for w in warnings))
        self.assertTrue(any("model not exported" in w for w in warnings))
        images = {p["name"]: p["image"] for p in patches}
        self.assertEqual(images["Crazy Banana"], "game/patches/case01/patch_banana_psd_1.png")
        self.assertTrue(images["The Boss"].endswith("patch_boss_png.png"))


class SourceViewerVersionTest(unittest.TestCase):
    """21.2 lists no textures in decompiled materials: a newer tool than the tested one is replaced."""

    def find(self, text, download=False):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            exe = os.path.join(tmp, "Source2Viewer-CLI.exe")
            open(exe, "w").close()
            versions = [text, "Version: 21.1.7798+942df5b"]
            with mock.patch.object(EX.subprocess, "run", side_effect=lambda *a, **k: mock.Mock(stdout=versions[0])), \
                    mock.patch.object(EX.shutil, "which", return_value=None), \
                    mock.patch.object(EX, "download_s2v", side_effect=lambda dest: versions.pop(0)) as load:
                found = EX.find_s2v(exe, tmp, download)
            return found == exe, load.called

    def test_newer_version_is_replaced(self):
        self.assertEqual(self.find("Version: 21.2.8000+abc", download=True), (True, True))

    def test_newer_version_without_download_stops(self):
        with self.assertRaises(SystemExit):
            self.find("Version: 22.0.1")

    def test_tested_or_unknown_version_is_kept(self):
        for text in ("Version: 21.1.7798+942df5b", "Version: 20.1.7000", ""):
            self.assertEqual(self.find(text, download=True), (True, False))


if __name__ == "__main__":
    unittest.main()
