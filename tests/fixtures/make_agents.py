# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright (c) 2026 ed3n
"""Test fixture: generate a small agent library for the Blender tests (run
inside Blender, tests/run_tests.py calls it in a subprocess):

    blender -b --factory-startup --python tests/fixtures/make_agents.py -- <out folder>

Writes catalog.json, two rigged test agents (.glb), a patch backing
texture, three patches and preview icons into <out folder>. Everything is
made from scratch here, no game assets, and nothing of it ships with the
add-on. The data layout matches a real Source2Viewer export, so the tests
exercise the whole pipeline:

* skeleton with the CS2 bone names (pelvis, spine_0..3, arm_upper_L, ...)
  in the A-pose of the game, meshes skinned to it, feet at z = 0, facing -Y,
* meshes named ``<model>.vmdl_c.thirdperson_body`` / ``..._default_gloves``,
* a body material whose glTF extras carry a ``csgo_character.vfx`` vmat
  with F_PATCHES and three patch slots (chest, left and right sleeve),
  computed from the UV layout so the patches come out round.
"""

import json
import math
import os
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Vector

OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.abspath("test_agents")
MODELS = "models"
PATCHES = "patches"
ICONS = "icons"
TEX = 256
RNG = np.random.default_rng(20261104)

# ---------------------------------------------------------------------------
# Skeleton (CS2 names, A-pose, meters)
# ---------------------------------------------------------------------------

BONES = [  # name, head, tail, parent
    ("root_motion", (0, 0, 0), (0, 0.15, 0), None),
    ("pelvis", (0, 0, 1.0), (0, 0, 1.1), "root_motion"),
    ("spine_0", (0, 0, 1.1), (0, 0, 1.2), "pelvis"),
    ("spine_1", (0, 0, 1.2), (0, 0, 1.3), "spine_0"),
    ("spine_2", (0, 0, 1.3), (0, 0, 1.42), "spine_1"),
    ("spine_3", (0, 0, 1.42), (0, 0, 1.54), "spine_2"),
    ("neck_0", (0, 0, 1.54), (0, 0, 1.64), "spine_3"),
    ("head_0", (0, 0, 1.64), (0, 0, 1.86), "neck_0"),
]
for side, sx in (("L", 1), ("R", -1)):
    BONES += [
        (f"clavicle_{side}", (0.03 * sx, 0, 1.49), (0.17 * sx, 0, 1.51), "spine_3"),
        (f"arm_upper_{side}", (0.17 * sx, 0, 1.51), (0.33 * sx, 0, 1.29), f"clavicle_{side}"),
        (f"arm_lower_{side}", (0.33 * sx, 0, 1.29), (0.48 * sx, -0.02, 1.10), f"arm_upper_{side}"),
        (f"hand_{side}", (0.48 * sx, -0.02, 1.10), (0.54 * sx, -0.03, 1.02), f"arm_lower_{side}"),
        (f"leg_upper_{side}", (0.10 * sx, 0, 0.98), (0.11 * sx, 0, 0.53), "pelvis"),
        (f"leg_lower_{side}", (0.11 * sx, 0, 0.53), (0.11 * sx, 0.02, 0.10), f"leg_upper_{side}"),
        (f"ankle_{side}", (0.11 * sx, 0.02, 0.10), (0.11 * sx, -0.10, 0.03), f"leg_lower_{side}"),
        (f"ball_{side}", (0.11 * sx, -0.10, 0.03), (0.11 * sx, -0.17, 0.03), f"ankle_{side}"),
    ]
BONE_POS = {b[0]: (Vector(b[1]), Vector(b[2])) for b in BONES}

# UV atlas cells (u0, v0, u1, v1), Blender orientation (v up).
CELLS = {
    "torso": (0.0, 0.5, 0.5, 1.0),
    "arm_upper_L": (0.5, 0.5, 0.75, 1.0),
    "arm_upper_R": (0.75, 0.5, 1.0, 1.0),
    "head": (0.0, 0.25, 0.25, 0.5),
    "neck": (0.25, 0.25, 0.375, 0.5),
    "pelvis": (0.375, 0.25, 0.5, 0.5),
    "arm_lower_L": (0.5, 0.25, 0.625, 0.5),
    "arm_lower_R": (0.625, 0.25, 0.75, 0.5),
    "leg_upper_L": (0.75, 0.25, 0.875, 0.5),
    "leg_upper_R": (0.875, 0.25, 1.0, 0.5),
    "leg_lower_L": (0.0, 0.0, 0.125, 0.25),
    "leg_lower_R": (0.125, 0.0, 0.25, 0.25),
    "feet": (0.25, 0.0, 0.5, 0.25),
    "glove": (0.0, 0.0, 1.0, 1.0),  # gloves have their own texture
}

AGENTS = [
    {"id": "test_ct", "name": "Test Alpha", "faction": "cs.agent Test", "team": "CT",
     "rarity": "legendary", "file": "ctm_test",
     "colors": {"shirt": (0.10, 0.14, 0.24), "vest": (0.06, 0.08, 0.12), "pants": (0.12, 0.14, 0.18),
                "skin": (0.62, 0.45, 0.36), "head": (0.08, 0.09, 0.11), "boots": (0.05, 0.05, 0.05),
                "glove": (0.07, 0.07, 0.08), "accent": (0.75, 0.62, 0.20)}},
    {"id": "test_t", "name": "Test Bravo", "faction": "cs.agent Test", "team": "T",
     "rarity": "mythical", "file": "tm_test",
     "colors": {"shirt": (0.42, 0.36, 0.24), "vest": (0.30, 0.24, 0.16), "pants": (0.22, 0.23, 0.17),
                "skin": (0.55, 0.40, 0.30), "head": (0.40, 0.08, 0.06), "boots": (0.14, 0.10, 0.07),
                "glove": (0.12, 0.10, 0.08), "accent": (0.80, 0.30, 0.12)}},
]

PATCH_DEFS = [
    ("test_star", "Test Star", "rare"),
    ("test_chevron", "Test Chevron", "mythical"),
    ("test_bullseye", "Test Bullseye", "legendary"),
]
PATCH_SIZE = 0.085      # meters, diameter of a patch on the body
BACKING_SCALE = 1.3


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------

def save_png(rel, rgba):
    """Write an (h, w, 4) float array (row 0 = top) as PNG under OUT."""
    h, w = rgba.shape[:2]
    img = bpy.data.images.new(os.path.basename(rel), w, h, alpha=True)
    img.pixels.foreach_set(np.flipud(np.clip(rgba, 0, 1)).astype(np.float32).ravel())
    path = os.path.join(OUT, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    return img, rel


def special_shader_textures():
    """Stand-ins for the map textures of the special shaders (made here):
    droplets (rg normal, b phase, a mask) and frost (z noise, xy normal,
    w sparkle). Returns the catalog's "special_shaders" entry."""
    size = 64
    drops = np.zeros((size, size, 4), np.float32)
    drops[..., 0:2] = 0.5
    drops[..., 2] = RNG.random((size, size))
    drops[..., 3] = (RNG.random((size, size)) > 0.9).astype(np.float32)
    frost = np.zeros((size, size, 4), np.float32)
    frost[..., 0:2] = 0.5 + (RNG.random((size, size, 2)) - 0.5) * 0.2
    frost[..., 2] = RNG.random((size, size))
    frost[..., 3] = RNG.random((size, size))
    base = "game/materials/dev"
    return {"rain": {"droplets": save_png(f"{base}/water_droplets.png", drops)[1]},
            "frost": {"frost": save_png(f"{base}/frost.png", frost)[1]}}


def grid(size):
    """(u, v) per pixel, rows from the top, v pointing up (Blender UV)."""
    y, x = np.mgrid[0:size, 0:size].astype(np.float32) / size
    return x, 1.0 - y  # Blender orientation: v up


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def fabric(size, color, amount=0.06):
    rgb = np.ones((size, size, 3), np.float32) * np.array(color, np.float32)
    noise = RNG.normal(0, amount, (size, size, 1)).astype(np.float32)
    weave = 0.03 * np.sin(np.arange(size)[:, None, None] * 1.7) * np.sin(np.arange(size)[None, :, None] * 1.7)
    return np.clip(rgb * (1 + noise + weave), 0, 1)


def body_texture(colors):
    u, v = grid(TEX)
    rgb = fabric(TEX, colors["shirt"])

    def cell(name):
        u0, v0, u1, v1 = CELLS[name]
        return (u >= u0) & (u < u1) & (v >= v0) & (v < v1)

    def put(mask, color, amount=0.06):
        rgb[mask] = fabric(TEX, color, amount)[mask]

    t = cell("torso")
    tv = (v - 0.5) / 0.5  # 0 at the waist, 1 at the neck
    put(t & (tv < 0.62), colors["vest"], 0.08)
    # MOLLE straps on the vest and a stripe on the chest.
    straps = t & (tv < 0.5) & ((np.floor(tv * 40) % 3) == 0)
    rgb[straps] *= 0.6
    stripe = t & (np.abs(tv - 0.66) < 0.012)
    rgb[stripe] = colors["accent"]
    for name in ("pelvis", "leg_upper_L", "leg_upper_R", "leg_lower_L", "leg_lower_R"):
        put(cell(name), colors["pants"])
    put(cell("feet"), colors["boots"], 0.03)
    put(cell("arm_lower_L") | cell("arm_lower_R"), colors["skin"], 0.03)
    put(cell("neck"), colors["skin"], 0.03)
    h = cell("head")
    hv = (v - 0.25) / 0.25
    put(h, colors["head"], 0.05)
    # Face opening (eyes) at the front of the head (u center of the cell).
    hu = (u - 0.0) / 0.25
    eyes = h & (np.abs(hv - 0.55) < 0.06) & (np.abs(hu - 0.5) < 0.09)
    rgb[eyes] = np.array(colors["skin"]) * 0.9
    # Sleeve hems.
    for name in ("arm_upper_L", "arm_upper_R"):
        c = cell(name)
        av = (v - 0.5) / 0.5
        rgb[c & (av < 0.06)] *= 0.55
    alpha = np.ones((TEX, TEX, 1), np.float32)
    return np.concatenate([rgb, alpha], axis=2)


def glove_texture(colors):
    size = 256
    rgb = fabric(size, colors["glove"], 0.05)
    u, v = grid(size)
    rgb[(np.floor(v * 12) % 2) == 0] *= 1.25  # knuckle ribs
    return np.concatenate([rgb, np.ones((size, size, 1), np.float32)], axis=2)


def backing_texture():
    """Fabric square with rounded corners (alpha = shape)."""
    size = 256
    u, v = grid(size)
    d = np.maximum(np.abs(u - 0.5), np.abs(v - 0.5))
    corner = np.hypot(np.maximum(np.abs(u - 0.5) - 0.38, 0), np.maximum(np.abs(v - 0.5) - 0.38, 0))
    alpha = 1.0 - smoothstep(0.095, 0.105, corner) * (d > 0.38)
    alpha *= 1.0 - smoothstep(0.48, 0.49, d)
    rgb = fabric(size, (0.16, 0.17, 0.15), 0.08)
    edge = (d > 0.43) & (d < 0.47)
    rgb[edge] *= 0.6
    return np.concatenate([rgb, alpha[..., None]], axis=2)


def _star(x, y, r_out, r_in, points=5):
    ang = np.arctan2(x, y)
    r = np.hypot(x, y)
    sector = (ang % (2 * math.pi / points)) / (2 * math.pi / points)
    edge = r_in + (r_out - r_in) * np.abs(2 * sector - 1)
    return r < edge


def patch_texture(kind, size=256):
    """Patch designs: embroidered look, transparent outside."""
    u, v = grid(size)
    x, y = (u - 0.5) * 2, (v - 0.5) * 2
    r = np.hypot(x, y)
    rgb = np.zeros((size, size, 3), np.float32)
    if kind == "test_star":
        shape = r < 0.96
        rgb[:] = (0.08, 0.12, 0.30)
        rgb[(r > 0.84) & shape] = (0.85, 0.70, 0.25)
        rgb[_star(x, y, 0.72, 0.30)] = (0.92, 0.92, 0.88)
    elif kind == "test_chevron":
        shield = (np.abs(x) < 0.8 - np.maximum(0, -y - 0.2) * 0.9) & (y < 0.85) & (y > -0.95)
        shape = shield
        rgb[:] = (0.30, 0.05, 0.05)
        for k in range(3):
            c = (np.abs(y - 0.35 + k * 0.42 + np.abs(x) * 0.6) < 0.09) & shield
            rgb[c] = (0.95, 0.80, 0.30)
        border = shield & ~((np.abs(x) < 0.68 - np.maximum(0, -y - 0.25) * 0.9) & (y < 0.73) & (y > -0.8))
        rgb[border] = (0.95, 0.95, 0.90)
    else:  # bullseye
        shape = r < 0.96
        rings = np.floor(r * 5).astype(int) % 2 == 0
        rgb[:] = (0.92, 0.90, 0.85)
        rgb[rings] = (0.70, 0.10, 0.08)
        rgb[r < 0.18] = (0.10, 0.10, 0.10)
    # Embroidery: thread noise and a dark stitched rim.
    thread = 1 + 0.12 * np.sin((x * 0.7 + y) * 220)[..., None] + RNG.normal(0, 0.04, (size, size, 1))
    rgb = np.clip(rgb * thread, 0, 1)
    alpha = shape.astype(np.float32)
    # Soft edge (2 px).
    from math import ceil
    k = max(1, ceil(size / 256))
    for _ in range(k):
        alpha = (alpha + np.roll(alpha, 1, 0) + np.roll(alpha, -1, 0) + np.roll(alpha, 1, 1)
                 + np.roll(alpha, -1, 1)) / 5
    return np.concatenate([rgb, alpha[..., None]], axis=2)


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------

class Builder:
    """Collects tubes into one bmesh with UVs and per-vertex bone weights."""

    def __init__(self):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UVMap")
        self.deform = self.bm.verts.layers.deform.verify()
        self.groups = []

    def group(self, name):
        if name not in self.groups:
            self.groups.append(name)
        return self.groups.index(name)

    def tube(self, p0, p1, radius, cell, bone, center_theta=0.0, segments=20, rings=8,
             squash_y=1.0, bone_for_ring=None, front=Vector((0, -1, 0)), caps=True):
        """Tube from p0 (v = cell bottom) to p1 (v = cell top). ``radius(t)``
        gives the radius along the tube. Around the tube, theta = 0 faces
        ``front`` and increases toward a x F (image x = right as seen from
        outside). ``center_theta`` lands in the middle of the cell."""
        p0, p1 = Vector(p0), Vector(p1)
        a = (p1 - p0).normalized()
        f = (front - front.dot(a) * a)
        if f.length < 1e-4:
            f = Vector((0, 0, 1)) - a.z * a
        f.normalize()
        rgt = a.cross(f)
        u0, v0, u1, v1 = CELLS[cell]
        cols = []
        for i in range(rings + 1):
            t = i / rings
            c = p0.lerp(p1, t)
            r = radius(t)
            ring = []
            for j in range(segments + 1):
                # Seam opposite to center_theta, duplicated column for the UVs.
                frac = j / segments
                theta = center_theta - math.pi + frac * 2 * math.pi
                n_squashed = math.cos(theta) * f * squash_y + math.sin(theta) * rgt
                vert = self.bm.verts.new(c + n_squashed * r)
                g = self.group(bone_for_ring(t) if bone_for_ring else bone)
                vert[self.deform][g] = 1.0
                ring.append((vert, (u0 + frac * (u1 - u0), v0 + t * (v1 - v0))))
            cols.append(ring)
        for i in range(rings):
            for j in range(segments):
                quad = [cols[i][j], cols[i][j + 1], cols[i + 1][j + 1], cols[i + 1][j]]
                face = self.bm.faces.new([q[0] for q in quad])
                for loop, q in zip(face.loops, quad):
                    loop[self.uv].uv = q[1]
        if caps:
            for i, rev in ((0, True), (rings, False)):
                ring = [q[0] for q in cols[i][:-1]]
                if radius(i / rings) < 1e-4 or len(ring) < 3:
                    continue
                face = self.bm.faces.new(list(reversed(ring)) if rev else ring)
                for loop in face.loops:
                    loop[self.uv].uv = (u0 + 0.002, v0 + 0.002)

    def to_object(self, name, collection):
        mesh = bpy.data.meshes.new(name)
        self.bm.normal_update()
        self.bm.to_mesh(mesh)
        self.bm.free()
        for poly in mesh.polygons:
            poly.use_smooth = True
        obj = bpy.data.objects.new(name, mesh)
        collection.objects.link(obj)
        for g in self.groups:
            obj.vertex_groups.new(name=g)
        return obj


def _spine_bone(z):
    for name in ("spine_3", "spine_2", "spine_1", "spine_0"):
        if z >= BONE_POS[name][0].z - 1e-6:
            return name
    return "pelvis"


TORSO = (1.06, 1.56)     # z range of the torso tube
TORSO_RX, TORSO_RY = 0.18, 0.12
ARM_R = 0.058


def build_body(collection):
    b = Builder()
    z0, z1 = TORSO
    b.tube((0, 0, z0), (0, 0, z1), lambda t: TORSO_RX * (1 - 0.15 * (t - 0.5) ** 2 * 4 + 0.05 * t),
           "torso", "spine_2", segments=32, rings=12, squash_y=TORSO_RY / TORSO_RX,
           bone_for_ring=lambda t: _spine_bone(z0 + t * (z1 - z0)))
    b.tube((0, 0, 0.90), (0, 0, z0 + 0.02), lambda t: 0.16, "pelvis", "pelvis", segments=24, rings=3,
           squash_y=0.75)
    b.tube((0, 0, 1.53), (0, 0, 1.66), lambda t: 0.055, "neck", "neck_0", segments=16, rings=2)
    b.tube((0, 0, 1.64), (0, 0, 1.88), lambda t: 0.105 * math.sin(math.pi * min(max(t, 0.02), 0.98)) ** 0.7,
           "head", "head_0", segments=24, rings=12)
    for side, sx in (("L", 1), ("R", -1)):
        sh, el = BONE_POS[f"arm_upper_{side}"]
        _el, wr = BONE_POS[f"arm_lower_{side}"]
        # Upper arm: v runs from the elbow up to the shoulder (image up).
        b.tube(el, sh + (sh - el).normalized() * 0.03, lambda t: ARM_R * (0.9 + 0.2 * t),
               f"arm_upper_{side}", f"arm_upper_{side}", center_theta=math.pi / 2 * sx, segments=20,
               rings=6)
        b.tube(wr, el, lambda t: 0.045 + 0.01 * t, f"arm_lower_{side}", f"arm_lower_{side}", rings=5)
        hip, knee = BONE_POS[f"leg_upper_{side}"]
        _knee, ankle = BONE_POS[f"leg_lower_{side}"]
        b.tube(knee, hip + Vector((0, 0, 0.04)), lambda t: 0.075 + 0.02 * t, f"leg_upper_{side}",
               f"leg_upper_{side}", rings=6)
        b.tube(ankle, knee, lambda t: 0.055 + 0.015 * t, f"leg_lower_{side}", f"leg_lower_{side}", rings=6)
        heel = Vector((0.11 * sx, 0.05, 0.05))
        toe = Vector((0.11 * sx, -0.19, 0.04))
        b.tube(heel, toe, lambda t: 0.05, "feet", f"ankle_{side}", segments=8, rings=4,
               front=Vector((0, 0, 1)))
    return b.to_object("body", collection)


def build_gloves(collection):
    b = Builder()
    for side in ("L", "R"):
        hand, tip = BONE_POS[f"hand_{side}"]
        wrist = hand + (hand - tip).normalized() * 0.02
        b.tube(tip + (tip - hand).normalized() * 0.04, wrist, lambda t: 0.035 + 0.012 * math.sin(math.pi * t),
               "glove", f"hand_{side}", segments=12, rings=4)
    return b.to_object("gloves", collection)


def build_arms(collection):
    """First-person arms (view-model style): forearms and hands, slightly thicker."""
    b = Builder()
    for side in ("L", "R"):
        el, wr = BONE_POS[f"arm_lower_{side}"]
        hand, tip = BONE_POS[f"hand_{side}"]
        b.tube(wr, el, lambda t: 0.05 + 0.01 * t, "glove", f"arm_lower_{side}", segments=10, rings=4)
        b.tube(tip, hand, lambda t: 0.04, "glove", f"hand_{side}", segments=10, rings=3)
    return b.to_object("arms", collection)


# ---------------------------------------------------------------------------
# Patch slots from the UV layout
# ---------------------------------------------------------------------------

def slot_for(cell, theta, height_t, arc_radius, length):
    """Slot params for a patch centered at angle ``theta`` (relative to the
    cell center) and ``height_t`` (0..1 along the tube). ``arc_radius`` is
    the surface distance per radian, ``length`` the tube length."""
    u0, v0, u1, v1 = CELLS[cell]
    u = u0 + (0.5 + theta / (2 * math.pi)) * (u1 - u0)
    v = v0 + height_t * (v1 - v0)
    du_per_m = (u1 - u0) / (2 * math.pi * arc_radius)
    dv_per_m = (v1 - v0) / length
    scale = 1.0 / (PATCH_SIZE * dv_per_m)
    squash = du_per_m / dv_per_m
    return {"offset": [u - 0.5, (1.0 - v) - 0.5, 0.0, 0.0], "scale": scale, "squash": squash}


def patch_slots():
    z0, z1 = TORSO
    chest = slot_for("torso", math.radians(28), (1.44 - z0) / (z1 - z0), TORSO_RX, z1 - z0)
    sh, el = BONE_POS["arm_upper_L"]
    arm_len = (sh - el).length + 0.03
    arm_l = slot_for("arm_upper_L", 0.0, 0.68, ARM_R * 1.04, arm_len)
    arm_r = slot_for("arm_upper_R", 0.0, 0.68, ARM_R * 1.04, arm_len)
    return [chest, arm_l, arm_r]


def vmat_extras(name, slots):
    ints = {"F_PATCHES": 1, "F_CLOTH_SHADING": 1}
    floats, vectors, textures = {}, {}, {}
    for i, s in enumerate(slots):
        ints[f"g_bEnablePatch{i}"] = 0
        floats[f"g_flPatch{i}Scale"] = round(s["scale"], 4)
        floats[f"g_flPatch{i}Rotation"] = 0.0
        floats[f"g_flPatch{i}Squash"] = round(s["squash"], 4)
        floats[f"g_flPatch{i}BackingScale"] = BACKING_SCALE
        vectors[f"g_vPatch{i}Offset"] = [round(x, 4) for x in s["offset"]]
        textures[f"g_tPatch{i}"] = f"{PATCHES}/test_star.vtex"
        textures[f"g_tPatch{i}Backing"] = f"{MODELS}/test_patch_backing.vtex"
    return {"Name": f"materials/{name}.vmat", "ShaderName": "csgo_character.vfx",
            "IntParams": ints, "FloatParams": floats, "VectorParams": vectors, "TextureParams": textures}


# ---------------------------------------------------------------------------
# Scene assembly
# ---------------------------------------------------------------------------

def make_material(name, image, vmat=None, roughness=0.8):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:  # Blender 4.x: materials start without nodes
        mat.use_nodes = True
    tree = mat.node_tree
    bsdf = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = roughness
    if vmat is not None:
        mat["vmat"] = vmat
    return mat


def build_agent(spec, coll):
    name = spec["file"]
    arm_data = bpy.data.armatures.new(name)
    arm = bpy.data.objects.new(f"{name}.vmdl_c", arm_data)
    coll.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for bname, head, tail, parent in BONES:
        eb = arm_data.edit_bones.new(bname)
        eb.head, eb.tail = head, tail
        if parent:
            eb.parent = arm_data.edit_bones[parent]
            eb.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")

    colors = spec["colors"]
    body_img, _ = save_png(f"{MODELS}/{name}_body_color.png", body_texture(colors))
    glove_img, _ = save_png(f"{MODELS}/{name}_glove_color.png", glove_texture(colors))
    body = build_body(coll)
    gloves = build_gloves(coll)
    arms = build_arms(coll)
    body.name = f"{name}.vmdl_c.thirdperson_body"
    gloves.name = f"{name}.vmdl_c.thirdperson_default_gloves"
    arms.name = f"{name}.vmdl_c.firstperson_default_gloves_arms"
    body.data.materials.append(make_material(f"{name}_body", body_img, vmat_extras(f"{name}_body", patch_slots())))
    gloves.data.materials.append(make_material(f"{name}_gloves", glove_img, roughness=0.6))
    arms.data.materials.append(make_material(f"{name}_arms", body_img, roughness=0.6))
    arms.data.materials.append(make_material(f"glove_{name}_fp", glove_img, roughness=0.6))
    hands = {arms.vertex_groups[f"hand_{s}"].index for s in ("L", "R") if f"hand_{s}" in arms.vertex_groups}
    for poly in arms.data.polygons:   # hand faces wear the glove
        v = arms.data.vertices[poly.vertices[0]]
        if any(g.group in hands and g.weight > 0.5 for g in v.groups):
            poly.material_index = 1
    for obj in (body, gloves, arms):
        obj.parent = arm
        mod = obj.modifiers.new("Armature", "ARMATURE")
        mod.object = arm
    return arm, body, gloves, arms


def export_agent(arm, objs, rel):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in (arm, *objs):
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    path = os.path.join(OUT, *rel.split("/"))
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True,
                              export_extras=True, export_skins=True, export_animations=False,
                              export_yup=True, export_apply=False)


def render_icon(objs, rel, size=256):
    scene = bpy.context.scene
    engines = {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    scene.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in engines else "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    if scene.world is None:
        scene.world = bpy.data.worlds.new("icon world")
    scene.world.color = (0.6, 0.6, 0.65)
    cam_data = bpy.data.cameras.new("icon cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 2.05
    cam = bpy.data.objects.new("icon cam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (2.6, -4.5, 1.05)
    direction = Vector((0, 0, 0.95)) - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    light = bpy.data.objects.new("icon key", bpy.data.lights.new("icon key", "SUN"))
    light.data.energy = 4.0
    light.rotation_euler = (math.radians(50), 0, math.radians(30))
    scene.collection.objects.link(light)
    hidden = [o for o in scene.objects if o.type in ("MESH", "ARMATURE") and o not in objs]
    for o in hidden:
        o.hide_render = True
    scene.render.filepath = os.path.join(OUT, *rel.split("/"))
    bpy.ops.render.render(write_still=True)
    for o in hidden:
        o.hide_render = False
    bpy.data.objects.remove(cam)
    bpy.data.objects.remove(light)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    os.makedirs(OUT, exist_ok=True)
    save_png(f"{MODELS}/test_patch_backing.png", backing_texture())
    patch_rows = []
    for pid, pname, rarity in PATCH_DEFS:
        _img, rel = save_png(f"{PATCHES}/{pid}.png", patch_texture(pid))
        patch_rows.append({"id": pid, "name": pname, "collection": "cs.agent Test Patches",
                           "rarity": rarity, "image": rel, "tags": ["test"]})
    agent_rows = []
    for spec in AGENTS:
        coll = bpy.data.collections.new(spec["file"])
        bpy.context.scene.collection.children.link(coll)
        arm, body, gloves, arms = build_agent(spec, coll)
        rel = f"{MODELS}/{spec['file']}.glb"
        export_agent(arm, (body, gloves, arms), rel)
        arms.hide_render = True   # not in the icon
        render_icon((body, gloves), f"{ICONS}/{spec['file']}.png", size=64)
        # The textures are embedded in the glb, the loose copies are not needed.
        for img in (body.data.materials[0], gloves.data.materials[0]):
            tex = next(n.image for n in img.node_tree.nodes if n.type == "TEX_IMAGE")
            os.remove(bpy.path.abspath(tex.filepath_raw))
        coll.hide_render = True
        agent_rows.append({
            "id": spec["id"], "name": spec["name"], "faction": spec["faction"], "team": spec["team"],
            "collection": "cs.agent Test", "rarity": spec["rarity"], "model": rel,
            "icon": f"{ICONS}/{spec['file']}.png", "patchable": True,
            "textures": {"test_patch_backing": f"{MODELS}/test_patch_backing.png"},
            "tags": ["test", spec["file"]],
        })
    catalog = {"version": 1, "generator": "cs.agent tests/fixtures/make_agents.py", "s2v_version": "21.1.0",
               "note": "Test agents and patches made from scratch, no game assets.",
               "agents": agent_rows, "patches": patch_rows,
               "special_shaders": special_shader_textures()}
    with open(os.path.join(OUT, "catalog.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(catalog, fh, indent=1)
    print(f"wrote {len(agent_rows)} test agents and {len(patch_rows)} patches to {OUT}")


if __name__ == "__main__":
    main()
    sys.stdout.flush()
