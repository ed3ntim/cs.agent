# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright (c) 2026 ed3n
"""Settings (agent library, import options) and the add-on preferences.

The settings live in a PropertyGroup (CSAGENT_PG_settings). Standalone,
the AddonPreferences point to it and add the uninstall button. Under a host
add-on (cs.blend, register(host)) the host keeps the settings and draws
them through draw_prefs(); no AddonPreferences, no uninstall button.

Values stored directly on the AddonPreferences (0.1.0 builds) stay
declared there (hidden) and are moved into the settings once."""

import bpy
from bpy.props import BoolProperty, EnumProperty, PointerProperty, StringProperty

from .utils import ADDON_ID


# ---------------------------------------------------------------------------
# Uninstall
# ---------------------------------------------------------------------------

def install_location(context):
    """Where the add-on is installed: ("EXTENSION", repo_index, pkg_id),
    ("SYSTEM", repo_index, pkg_id) for a read-only system repo, or
    ("LEGACY", None, module) for an add-on outside the extension system."""
    parts = ADDON_ID.split(".")
    if len(parts) == 3 and parts[0] == "bl_ext":
        for i, repo in enumerate(context.preferences.extensions.repos):
            if repo.module == parts[1]:
                kind = "SYSTEM" if getattr(repo, "source", "") == "SYSTEM" else "EXTENSION"
                return kind, i, parts[2]
        return None
    return "LEGACY", None, ADDON_ID


def _uninstall(location):
    """Run Blender's uninstall once our operator has returned: the add-on
    unregisters itself, so it must not happen inside its own operator."""
    kind, repo_index, pkg = location
    wm = bpy.context.window_manager
    window = wm.windows[0] if wm.windows else None
    with bpy.context.temp_override(window=window):
        if kind == "EXTENSION":
            bpy.ops.extensions.package_uninstall(repo_index=repo_index, pkg_id=pkg)
        else:
            bpy.ops.preferences.addon_remove(module=pkg)
    return None  # one-shot timer


class CSAGENT_OT_uninstall(bpy.types.Operator):
    """Disable cs.agent and delete it from disk. Agents already spawned in
    your files stay as they are; your exported agent library is kept"""
    bl_idname = "cs_agent.uninstall"
    bl_label = "Uninstall cs.agent"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls, context):
        loc = install_location(context)
        return loc is not None and loc[0] != "SYSTEM"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(
            self, event, title="Uninstall cs.agent?",
            message="The add-on is disabled and its files are deleted.",
            confirm_text="Uninstall", icon="WARNING")

    def execute(self, context):
        location = install_location(context)
        bpy.app.timers.register(lambda: _uninstall(location), first_interval=0.1)
        return {"FINISHED"}


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def _on_path_change(self, context):
    from .library import registry
    registry.refresh(context)


BONE_HEURISTICS = [
    ("TEMPERANCE", "Temperance", "Bones point to a child where possible (good for posing)"),
    ("BLENDER", "Blender", "Bones point along Blender's +Y axis (glTF importer default)"),
    ("FORTUNE", "Fortune", "Bones point to their child, may be imprecise"),
]


class CSAGENT_PG_settings(bpy.types.PropertyGroup):
    user_path: StringProperty(
        name="Agent Library Folder",
        description="Folder made by tools/export_cs2_agents.py (catalog.json + models), or any "
                    "folder with .glb/.gltf agent models. First-level sub-folders become "
                    "collections, images in <folder>/patches become custom patches",
        subtype="DIR_PATH",
        update=_on_path_change,
    )
    bone_heuristic: EnumProperty(
        name="Bone Orientation", items=BONE_HEURISTICS, default="TEMPERANCE",
        description="How the glTF importer orients bones. Changing it affects newly imported "
                    "models only (use Reload Templates)",
    )
    include_incomplete: BoolProperty(
        name="List Incomplete Agents", default=True,
        description="Also list agents whose model file is missing (shown with a warning icon)",
    )


SETTINGS_KEYS = ("user_path", "bone_heuristic", "include_incomplete")


def draw_prefs(layout, settings):
    """Settings UI, for the AddonPreferences and for a host add-on."""
    layout.prop(settings, "user_path")
    row = layout.row(align=True)
    row.operator("cs_agent.refresh_library", icon="FILE_REFRESH")
    row.operator("cs_agent.open_user_folder", icon="FILEBROWSER")
    row.operator("cs_agent.clear_templates", icon="TRASH")
    layout.prop(settings, "bone_heuristic")
    layout.prop(settings, "include_incomplete")
    col = layout.column(align=True)
    col.label(text="Export the CS2 agents from your own game install:", icon="INFO")
    col.label(text="  python tools/export_cs2_agents.py --out <folder> --download-s2v")
    col.label(text="Loose models also work: <folder>/<Collection>/name.glb")
    col.label(text="Custom patches: PNG with alpha in <folder>/patches/")


class CSAGENT_AP_preferences(bpy.types.AddonPreferences):
    bl_idname = ADDON_ID

    settings: PointerProperty(type=CSAGENT_PG_settings)
    migrated: BoolProperty(options={"HIDDEN"})
    # Values of 0.1.0 builds, read once by migrate().
    user_path: StringProperty(options={"HIDDEN"})
    bone_heuristic: EnumProperty(items=BONE_HEURISTICS, default="TEMPERANCE", options={"HIDDEN"})
    include_incomplete: BoolProperty(default=True, options={"HIDDEN"})

    def draw(self, context):
        layout = self.layout
        draw_prefs(layout, self.settings)
        layout.separator()
        row = layout.row()
        row.alert = True
        row.operator("cs_agent.uninstall", icon="TRASH")
        loc = install_location(context)
        if loc is not None and loc[0] == "SYSTEM":
            layout.label(text="Installed in a system repository, remove it there.", icon="INFO")


def migrate(prefs):
    """Move the values of older builds into the settings (once). Item
    assignment skips the update callbacks: nothing is loaded here."""
    if prefs is None or prefs.migrated:
        return False
    s = prefs.settings
    s["user_path"] = prefs.user_path
    s.bone_heuristic = prefs.bone_heuristic  # enum: no update callback
    s["include_incomplete"] = prefs.include_incomplete
    prefs.user_path = ""
    prefs.bone_heuristic = "TEMPERANCE"
    prefs.include_incomplete = True
    prefs.migrated = True
    return True


_standalone = False


def register(host=None):
    global _standalone
    bpy.utils.register_class(CSAGENT_PG_settings)
    _standalone = host is None
    if not _standalone:
        return
    bpy.utils.register_class(CSAGENT_OT_uninstall)
    bpy.utils.register_class(CSAGENT_AP_preferences)
    addon = bpy.context.preferences.addons.get(ADDON_ID)
    if addon is not None:
        migrate(addon.preferences)


def unregister():
    global _standalone
    if _standalone:
        bpy.utils.unregister_class(CSAGENT_AP_preferences)
        bpy.utils.unregister_class(CSAGENT_OT_uninstall)
        _standalone = False
    bpy.utils.unregister_class(CSAGENT_PG_settings)
