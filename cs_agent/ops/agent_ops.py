# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright (c) 2026 ed3n
"""Agent operators: spawn, delete, pose helpers, plus the property update
logic for scale, rotation and part visibility."""

import os

import bpy
from bpy.props import EnumProperty, StringProperty
from mathutils import Matrix

from .. import utils
from ..kit import inspect_link
from ..library import gltf, registry
from . import patch_ops, placement, spawn


# ---------------------------------------------------------------------------
# Property updates (Object.cs_agent)
# ---------------------------------------------------------------------------

def apply_transform(root):
    """Rebuild the root's local transform from its location, the stored
    surface alignment and the panel's rotation and scale."""
    state = root.cs_agent
    loc = root.matrix_basis.to_translation()
    align = placement.stored_alignment(root)
    s = state.scale
    root.matrix_basis = (Matrix.Translation(loc) @ align.to_matrix().to_4x4()
                         @ Matrix.Rotation(state.rotation, 4, "Z") @ Matrix.Diagonal((s, s, s, 1.0)))


def apply_part_visibility(root):
    state = root.cs_agent
    for obj in utils.agent_parts(root):
        role = obj.get(utils.PROP_PART)
        if role == gltf.ROLE_DEFUSEKIT:
            hidden = not state.show_defusekit
        elif role == gltf.ROLE_GLOVES and obj.get(utils.PROP_DEFAULT_GLOVES, True):
            hidden = not state.show_gloves
        elif role == gltf.ROLE_FIRSTPERSON:
            # The first-person arm carries the model's gloves too: masked out
            # while they are hidden (e.g. cs.weapon gloves worn), the arm stays.
            mask = obj.modifiers.get(spawn.FP_GLOVES_MASK)
            if mask is not None:
                mask.show_viewport = mask.show_render = not state.show_gloves
            continue
        else:
            continue
        obj.hide_viewport = hidden
        obj.hide_render = hidden


# ---------------------------------------------------------------------------
# Spawning
# ---------------------------------------------------------------------------

def _spawn(op, context, agent, mode):
    """New agent with the placement settings, or None (reported)."""
    settings = context.scene.cs_agent_place
    target = None
    if mode == "SELECTED":
        target = placement.surface_target(context)
        if target is None:
            op.report({"ERROR"}, "Select a mesh object to stand on")
            return None
    if context.mode != "OBJECT" and context.active_object is not None:
        bpy.ops.object.mode_set(mode="OBJECT")
    try:
        root, warnings = spawn.create_agent(context, agent, settings.show_defusekit)
    except RuntimeError as exc:
        op.report({"ERROR"}, str(exc))
        return None
    if target is not None:
        loc, normal = placement.top_point(context, target)
        align = placement.alignment(normal, settings.align_to_surface)
        placement.place(root, loc, align, settings.rotation, settings.scale,
                        target if settings.parent_to_target else None)
    else:
        cursor = context.scene.cursor
        placement.place(root, cursor.location.copy(), placement.alignment(None, False),
                        settings.rotation, settings.scale)
    utils.select_only(context, root)
    utils.report_warnings(op, warnings)
    if not warnings:
        op.report({"INFO"}, f"Spawned {agent.display_name}")
    return root


class CSAGENT_OT_spawn(bpy.types.Operator):
    """Spawn the agent selected in the library"""
    bl_idname = "cs_agent.spawn"
    bl_label = "Spawn Agent"
    bl_options = {"REGISTER", "UNDO"}

    mode: EnumProperty(
        name="Where",
        items=[("CURSOR", "At 3D Cursor", "Stand at the 3D cursor"),
               ("SELECTED", "On Selected", "Stand on top of the selected object "
                                           "(below the 3D cursor if it is above it)")],
        default="CURSOR",
    )
    agent_id: StringProperty(name="Agent", description="Catalog id; empty = library selection",
                             options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        if props.mode == "SELECTED":
            return "Spawn the selected agent standing on the selected object"
        return "Spawn the selected agent at the 3D cursor"

    def execute(self, context):
        catalog = registry.get_catalog()
        agent = catalog.get(self.agent_id) if self.agent_id else registry.selected_agent(context)
        if agent is None:
            self.report({"ERROR"}, "No agent selected in the library")
            return {"CANCELLED"}
        return {"FINISHED"} if _spawn(self, context, agent, self.mode) else {"CANCELLED"}


class CSAGENT_OT_import_inspect(bpy.types.Operator):
    """Spawn the agent of a CS2 inspect link with its patches at the 3D cursor. The link of a patch puts it on the active slot of the active agent"""
    bl_idname = "cs_agent.import_inspect"
    bl_label = "Import Inspect Link"
    bl_options = {"REGISTER", "UNDO"}

    link: StringProperty(name="Link", description="Inspect link, console command or hex data")

    def execute(self, context):
        try:
            item = inspect_link.parse_item(self.link)
        except inspect_link.LinkError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        def_index, links = item["defindex"], item["stickers"]
        if def_index == inspect_link.DEF_PATCH:
            root = utils.active_agent(context)
            slots = root.cs_agent.patches if root is not None else ()
            if not slots:
                self.report({"ERROR"}, "Select an agent with patch slots first")
                return {"CANCELLED"}
            links = [{**entry, "slot": slots[min(root.cs_agent.patch_index, len(slots) - 1)].index} for entry in links[:1]]
        else:
            agent = next((a for a in registry.get_catalog().agents if def_index and a.def_index == def_index), None)
            if agent is None:
                self.report({"ERROR"}, inspect_link.other_addon(item, "cs.agent")
                            or f"Agent {def_index} is not in the library")
                return {"CANCELLED"}
            root = _spawn(self, context, agent, "CURSOR")
            if root is None:
                return {"CANCELLED"}
        missing = [str(entry.get("id", 0)) for entry in links if not _apply_link_patch(root, entry)]
        if missing:
            self.report({"WARNING"}, f"Patch {', '.join(missing)} not placed: not in the library or no such slot")
        return {"FINISHED"}


def _apply_link_patch(root, entry):
    """Put a patch of an inspect link (id = definition index) into its slot."""
    patch = next((p for p in registry.get_catalog().patches if p.def_index == entry.get("id")), None)
    slots = [s for s in root.cs_agent.patches if s.index == entry.get("slot", 0)]
    if patch is None or not slots or not os.path.isfile(patch.image):
        return False
    for slot in slots:
        slot.size = entry.get("scale") or 1.0
    return all([patch_ops.set_slot_image(root, slot, patch.image, patch.id, patch.name) for slot in slots])


# ---------------------------------------------------------------------------
# Active agent
# ---------------------------------------------------------------------------

class _ActiveAgentOp:
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return utils.active_agent(context) is not None


class CSAGENT_OT_delete(_ActiveAgentOp, bpy.types.Operator):
    """Delete the active agent with all its parts"""
    bl_idname = "cs_agent.delete"
    bl_label = "Delete Agent"

    def execute(self, context):
        root = utils.active_agent(context)
        name = root.name
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        spawn.delete_agent(root)
        self.report({"INFO"}, f"Deleted {name}")
        return {"FINISHED"}


class CSAGENT_OT_rest_pose(_ActiveAgentOp, bpy.types.Operator):
    """Clear the pose of the active agent (back to the bind pose)"""
    bl_idname = "cs_agent.rest_pose"
    bl_label = "Reset Pose"

    def execute(self, context):
        from .. import api
        api.rest_pose(utils.active_agent(context))
        return {"FINISHED"}


class CSAGENT_OT_pose_mode(_ActiveAgentOp, bpy.types.Operator):
    """Make the agent's armature active and switch to Pose Mode"""
    bl_idname = "cs_agent.pose_mode"
    bl_label = "Pose Agent"

    @classmethod
    def poll(cls, context):
        root = utils.active_agent(context)
        return root is not None and root.type == "ARMATURE"

    def execute(self, context):
        root = utils.active_agent(context)
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        utils.select_only(context, root)
        bpy.ops.object.mode_set(mode="POSE")
        return {"FINISHED"}


class CSAGENT_OT_select_in_library(_ActiveAgentOp, bpy.types.Operator):
    """Show the active agent in the library list"""
    bl_idname = "cs_agent.select_in_library"
    bl_label = "Show in Library"
    bl_options = {"REGISTER"}

    def execute(self, context):
        root = utils.active_agent(context)
        agent_id = root.get(utils.PROP_AGENT_ID, "")
        state = context.window_manager.cs_agent
        for attempt in range(2):
            for i, item in enumerate(state.items):
                if item.agent_id == agent_id:
                    state.index = i
                    return {"FINISHED"}
            # Not in the filtered list: clear the filters once.
            state["search"] = ""
            state["filter_team"] = 0
            state["filter_collection"] = 0
            registry.sync_items(state)
        self.report({"WARNING"}, "Agent not found in the current library")
        return {"CANCELLED"}


classes = (CSAGENT_OT_spawn, CSAGENT_OT_import_inspect, CSAGENT_OT_delete, CSAGENT_OT_rest_pose,
           CSAGENT_OT_pose_mode, CSAGENT_OT_select_in_library)
