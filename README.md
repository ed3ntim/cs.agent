# cs.agent

Blender add-on that spawns CS2 player models (agents) of both teams, fully
rigged with the game's own skeleton, so they can be posed and animated.
Patches go onto the agent's real patch slots (chest and sleeves, as the
game defines them per agent), from the game's patch collection or from
any image of your own. Target: Blender 5.3, compatible back to 4.5.

**[⬇ Download cs_agent.zip (latest release)](https://github.com/ed3ntim/cs.agent/releases/latest/download/cs_agent.zip)**
(the add-on only; it creates the agent library from your own game install,
see [CS2 agents](#cs2-agents))

## Installation

1. Download [`cs_agent.zip`](https://github.com/ed3ntim/cs.agent/releases/latest/download/cs_agent.zip)
   (all versions: [Releases](https://github.com/ed3ntim/cs.agent/releases)).
2. Blender: *Edit > Preferences > Get Extensions > ⌄ > Install from Disk...*
   and pick the zip (drag & drop onto the Blender window works too).
3. 3D Viewport sidebar (`N`), tab **cs.agent**.

*Check for Update* in the preferences looks for a newer release on GitHub
and installs it on click. With *Allow Online Access* (*Preferences >
System*) the add-on checks once a day and shows a popup once per new
version. Your agent library is kept.

To remove it: *Edit > Preferences > Add-ons > cs.agent > Uninstall
cs.agent* (or *Uninstall* in the extension's ⌄ menu). Agents already in your
files stay as they are, your exported library is not touched.

The add-on contains no agents: create the library once from your CS2
install (see [CS2 agents](#cs2-agents)).

## Usage

1. **Library**: search by name, faction, collection, team or rarity
   (all words must match), switch between both teams, CT or T, filter by
   collection. The info box shows faction, collection, rarity,
   whether the agent takes patches, and the inventory image as preview.
   **Inspect link** (top row): paste the CS2 inspect link of an agent and press
   **Spawn**: it comes with its patches at the 3D cursor. The link of a single
   patch puts it on the selected slot of the active agent. Old links of the form `S...A...D...`
   hold no item data and cannot be read.
2. **Placement**:
   - **Scale** (1.0 = CS2 size, about 1.8 m) and **Rotation** around the
     vertical axis (0 = facing -Y, toward the Blender front view).
   - **Defuse Kit**: show the defuse kit of CT agents.
   - **Spawn at Cursor**: the agent stands at the 3D cursor.
   - **Spawn on Selected**: the agent stands on top of the selected object,
     below the 3D cursor if the cursor is above the object, else at its
     center. *Align to Surface* stands it along the surface normal instead
     of upright, *Parent to Target* parents it to the object.
3. **Active Agent** (the agent of the active object, also when a mesh part
   is selected): scale, rotation, show or hide the agent's gloves and
   defuse kit, *Min Roughness* (lowest roughness of the agent's materials,
   raise it if the agent looks glossy), *Pose Agent* (armature active +
   Pose Mode), *Reset Pose*,
   *Delete Agent* (removes all parts and data).
   - **Eyes / gaze**: agents with eyes look at their `eye_target` bone,
     like in the game. Move it in Pose Mode (it follows the head) to make
     the agent look somewhere, or animate it.
   - **Patches**: the patch slots of the agent (three on patchable
     agents). Pick a slot, pick a patch in the patch library (search,
     collection, preview) and *Apply Patch*, or *Custom Image* for any
     PNG with alpha. Per slot: show/hide, size, rotation, offset, fabric
     backing on/off, *Reset Placement*.
   - **Gloves** (needs [cs.weapon](https://github.com/ed3ntim/cs.weapon)
     0.8.5 or newer with a weapon library exported with `--rig`): the
     picker lists all glove skins with their inventory image (search,
     filter by glove type, large preview), *Apply Gloves* puts the picked
     skin on the agent with pattern and float. The gloves replace the
     agent's own and are bound to its rig, so they follow every pose and
     animation. Fingerless gloves (Hand Wraps, Bloodhound, Broken Fang,
     Hydra) get bare fingers in the agent's own skin tone. Pattern and
     float of the worn gloves are set here or in cs.weapon's panel, the X
     goes back to the agent's own gloves. If another glove model is picked
     for them in cs.weapon, *Fit Gloves Again* binds the new model.
   - **Special Shader**: rain or frost as the game draws them on agents
     (de_train, de_cbble), per agent. Rain: wetness, water level (wet
     from the feet up to it, as when wading), drop speed and timer, or
     animated with the frame. Frost: how far it has grown and melt water.
     Like in the game the frost starts at the lower legs and boots, then
     rough parts like cloth, metal last. Gloves from cs.weapon get the
     same effect. Needs the two effect textures in the agent library
     (exported since 1.1.0; *Update Library* adds them).
   - **Integrations**: UI of partner add-ons (animation from cs.anim) once
     they are installed.

Every agent is a copy of the imported model: its own armature (94 bones
for most CS2 agents: `pelvis`, `spine_0..3`, `head_0`, `arm_upper_L`,
`hand_R`, fingers, twist and jiggle bones) and its own meshes skinned to
it. Patches are part of the body material, so they follow every pose and
animation. The first spawn of a model imports it (about 1 s), every
further spawn copies it in a few milliseconds.

## CS2 agents

Valve's agent models and textures are copyrighted game assets and are not part of this
repository or the release. The add-on exports them from **your own** CS2
installation with
[Source2Viewer](https://github.com/ValveResourceFormat/ValveResourceFormat):

1. *Preferences > Add-ons > cs.agent > Create Library*. All agents, patches
   and preview images, about 2 GB, a few minutes.
2. The library goes to `cs-library/cs_agent` in your user folder. To put it
   elsewhere, set another empty folder first.
3. If CS2 is not found, choose its folder under *CS2 Folder*.

Downloading Source2Viewer needs *Preferences > System > Allow Online
Access*. After a CS2 update click *Update Library*; the library only
changes when the export succeeds. 

### Command line

The same export without Blender's window (it clears the subfolders of
`--out`; Windows, Steam, Python 3.9 or newer, no extra packages):

```
git clone https://github.com/ed3ntim/cs.agent
cd cs.agent
python tools/export_cs2_agents.py --out D:/cs2_agents --download-s2v
```

- `--download-s2v` fetches [Source2Viewer-CLI](https://github.com/ValveResourceFormat/ValveResourceFormat/releases)
  (asset `cli-windows-x64.zip`) into `<out>/_tools`. Or pass an existing
  one with `--s2v C:/tools/Source2Viewer-CLI.exe`. Version **21.1 or newer**
  is required: older versions lose the roughness of many agent materials
  (they look like glass). Libraries exported with an older version show a
  load warning in the add-on; export them again. Since 0.6.0 the exporter
  also writes the eye textures (iris, eye mask); export older libraries
  again to get irises and pupils. Since 1.1.0 it also writes the two
  textures of the special shaders (rain drops, frost); add them to an
  older library with `--special-shaders-only`.
- CS2 is found through Steam (`libraryfolders.vdf`); otherwise pass
  `--cs2 "<...>/Counter-Strike Global Offensive"`.
- `--only ctm_sas,tm_leet` exports only matching models (quick test).
- `--language german` takes the names from another localization.

The tool reads the agent items from `scripts/items/items_game.txt` (name
and faction from the localization, team, collection such as *Shattered
Web Agents*, rarity), exports every agent model from `agents/models/` as
`.glb` with skeleton and materials, the patch backings, all patches with
their collections and the inventory images, and writes `catalog.json`.
Default agents are listed once per model. A full export is about 2 GB and
takes a few minutes. After a CS2 update simply run it again.

Then set the `--out` folder in *Preferences > Add-ons > cs.agent*.

Export for your own use only and do not redistribute the files.

### Your own models and patches

The library folder also takes loose files:

- `<folder>/<Collection>/<name>.glb`: any glTF model, rigged or not. The
  team is guessed from the file name (`ctm_*` = CT, `tm_*` = T), an image
  `<name>_icon.png` or `icons/<name>.png` next to it is the preview.
- `<folder>/patches/*.png` (sub-folders become patch collections): custom
  patches for the patch library. Any RGBA image works, the alpha is the
  patch shape. *Custom Image* in the Patches panel takes a single file
  without adding it to the library.

### Personal full build

`tools/build_zip.py --with-agents D:/cs2_agents` bakes the exported library
into the add-on: `dist/cs_agent-<version>-full.zip` installs like the
normal zip and needs no library folder. It contains Valve's assets, so it
is for your own use only; do not share it.

## Patch slots

Patchable agents have a body material (`csgo_character.vfx`, `F_PATCHES`)
with three slots, each placed in the UV space of the body texture:
center `0.5 + g_vPatchNOffset`, size `1 / g_flPatchNScale`, rotation
`g_flPatchNRotation`, aspect `g_flPatchNSquash`, backing size
`g_flPatchNBackingScale` with the agent's own backing fabric. cs.agent
rebuilds that in two shared node groups (*cs.agent Patch UV* and
*cs.agent Patch Mix*) in front of the Principled BSDF of the material the
glTF importer creates. The slot adjustments in the panel are relative to
the slot of the model.

## For add-on developers

`cs_agent/api.py` is the interface for partner add-ons (planned: cs.weapon
for selectable gloves, cs.anim for animation and posing):

```python
import sys
mod = next(m for k, m in sys.modules.items() if k == "cs_agent" or k.endswith(".cs_agent"))
api = mod.api                      # api.API_VERSION == 2
for agent in api.agents():         # agent roots (armature objects) in the scene
    print(agent.name, api.team(agent), api.hand_bones(agent))
```

- `bone_map(agent)` / `bone(agent, "hand_r")`: canonical bone names
  (`pelvis`, `spine_0..3`, `head`, `upper_arm_l`, `hand_r`, `foot_l`, ...)
  mapped to the bones of the model.
- `wear_gloves(agent, "sporty_gloves:10037", seed, wear)`: glove skin from
  cs.weapon bound to the agent's rig, `remove_gloves(agent)`,
  `worn_gloves(agent)`.
- `bind_mesh(agent, obj)`: skin a mesh with CS2 bone weights (for example a
  glove model from `agents/models/shared/arms/`) to the agent's armature,
  `set_default_gloves_visible(agent, False)` hides the agent's own gloves,
  `attach_to_bone(agent, obj, "hand_r")` parents a rigid object to a bone.
- `rest_pose(agent)`, `parts(agent, role)`, `glove_objects(agent)`.
- `first_person_parts(agent)` (API 2): the agent's own first-person arms
  and sleeves, bound to its rig (not part of a normal spawn),
  `remove_first_person(agent)` takes them off. Every spawned agent carries
  `cs_agent_bone_heuristic`, the glTF bone heuristic it was imported with.
- `register_provider("gloves" | "animation", provider)`: the provider's
  `draw(layout, context, agent)` appears in the *Integrations* panel.
- `register_spawn_handler(fn)`: `fn(agent)` runs after every spawn.

## Development

```
blender -b --factory-startup --python tests/run_tests.py   # all tests
python tools/build_zip.py                                  # dist/cs_agent-<version>.zip
```

The tests generate their own small library (two rigged agents and three
patches made from scratch, `tests/fixtures/make_agents.py`) in a temporary
folder. The library code (`cs_agent/library/`, except `registry.py`) is
pure Python and shared with the export tool.

## License

[PolyForm Noncommercial 1.0.0](LICENSE.md), Copyright 2026 ed3n.
Noncommercial use is free; commercial use or distribution needs a written
agreement, see [COMMERCIAL.md](COMMERCIAL.md). Contact:
[contact@ed3n.gallery](mailto:contact@ed3n.gallery).

Counter-Strike 2 and its assets are property of Valve Corporation. This
project is not affiliated with Valve.
