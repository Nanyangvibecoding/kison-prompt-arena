"""
Batch generator for all 6 world hero assets in Blender 4.0.2:
  1. station.glb       — Ghibli coastal railway station cottage & timber platform
  2. lighthouse.glb    — Striped red/white coastal lighthouse + keeper's cottage + LighthouseBeacon node
  3. town_houses.glb   — 3 Townscaper coastal houses (House_Bakery, House_Villa, House_Cafe)
  4. windmill.glb      — Stone & cream coastal windmill + rotatable WindmillBlades node
  5. sky_whale.glb     — 24m serene Cloud-Sea Whale + articulated WhaleTail node + bioluminescence
  6. balloon.glb       — 16-gore vintage hot-air balloon + wicker basket + burner glow

Reuses pbr_textures.py seamlessly with WebP glTF 2.0 packing for ultra-compact <10 MB total budget.
"""

import os
import sys
import math
import bmesh
import bpy
from mathutils import Vector, Matrix, Euler

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import pbr_textures

TEX_DIR = "/tmp/tram_textures"
ASSETS_DIR = os.path.dirname(SCRIPT_DIR)
PERSIST_TEX_DIR = os.path.join(ASSETS_DIR, "textures")
BLEND_DIR = os.path.join(ASSETS_DIR, "blend")
MODEL_DIR = os.path.join(ASSETS_DIR, "models")


def _resolve_tex(filename):
    p = os.path.join(PERSIST_TEX_DIR, filename)
    if os.path.exists(p):
        return p
    return os.path.join(TEX_DIR, filename)


# ---------------------------------------------------------------------------
# Shared Scene, Mesh & Material Helpers
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if not bpy.context.scene.collection:
        col = bpy.data.collections.new("SceneCollection")
        bpy.context.scene.collection.children.link(col)


def new_empty(name, loc=(0, 0, 0), parent=None):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_size = 0.3
    obj.location = loc
    bpy.context.scene.collection.objects.link(obj)
    if parent:
        obj.parent = parent
    return obj


def apply_uvs(bm, scale=0.6, mode="box"):
    uv_layer = bm.loops.layers.uv.verify()
    if mode == "box":
        for face in bm.faces:
            n = face.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for loop in face.loops:
                co = loop.vert.co
                if az >= ax and az >= ay:
                    u, v = co.x * scale, co.y * scale
                elif ax >= ay:
                    u, v = co.y * scale, co.z * scale
                else:
                    u, v = co.x * scale, co.z * scale
                loop[uv_layer].uv = (u, v)
    elif mode == "cyl_z":
        zs = [v.co.z for v in bm.verts]
        zmin, zmax = min(zs), max(zs)
        dz = max(zmax - zmin, 1e-5)
        for face in bm.faces:
            for loop in face.loops:
                co = loop.vert.co
                ang = math.atan2(co.y, co.x)
                loop[uv_layer].uv = ((ang / (2.0 * math.pi) + 0.5) * scale, (co.z - zmin) / dz)
    elif mode == "cyl_y":
        ys = [v.co.y for v in bm.verts]
        ymin, ymax = min(ys), max(ys)
        dy = max(ymax - ymin, 1e-5)
        for face in bm.faces:
            for loop in face.loops:
                co = loop.vert.co
                ang = math.atan2(co.x, co.z)
                loop[uv_layer].uv = ((ang / (2.0 * math.pi) + 0.5) * scale, (co.y - ymin) / dy)


def bake_vertex_ao(bm, strength=0.34, z_ground=0.0):
    """Bake fast organic ambient occlusion + ground-contact darkening + subtle macro variation into COLOR_0."""
    col_layer = bm.loops.layers.color.verify()
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    if not zs:
        return
    z_min, z_max = min(zs), max(zs)
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5
    span = max(z_max - z_min, 0.5)
    for face in bm.faces:
        n = face.normal
        # Slight under-eave / downward-facing shadow darkening
        down_ao = 1.0 - max(0.0, -n.z) * 0.24 * (strength / 0.34)
        for loop in face.loops:
            v = loop.vert
            # Contact darkening near ground/bottom seam
            h_rel = max(0.0, (v.co.z - z_ground) / min(span * 0.45, 1.35))
            ground_ao = (1.0 - strength * 0.72) + strength * 0.72 * min(1.0, h_rel)
            # Subtle concavity proxy using adjacent edge angles
            concave = 0.0
            for e in v.link_edges:
                if len(e.link_faces) == 2:
                    ang = e.calc_face_angle_signed(0.0)
                    if ang < -0.25:
                        concave += min(0.32, -ang * 0.16)
            # Irregular non-repeating macro tonal drift so large walls never look uniform
            w_var = 0.94 + 0.08 * math.sin(v.co.x * 0.73 + v.co.y * 0.51 + v.co.z * 0.43)
            ao = max(0.56, min(1.02, ground_ao * down_ao * (1.0 - min(0.30, concave)) * w_var))
            loop[col_layer] = (ao, ao * 0.99, ao * 0.97, 1.0)


def link_mesh(name, bm, mat=None, parent=None, uv_scale=0.55, uv_mode="box", smooth=True, bevel_w=0.0, bevel_seg=1, do_ao=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if uv_mode != "preserve":
        apply_uvs(bm, scale=uv_scale, mode=uv_mode)
    if do_ao and (not mat or not any(k in mat.name for k in ("Glow", "Glass", "Beacon", "Burner"))):
        bake_vertex_ao(bm, strength=0.34)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        for p in mesh.polygons:
            p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    if parent is not None:
        obj.parent = parent
    if bevel_w > 0.0:
        mod = obj.modifiers.new(name="Bevel", type="BEVEL")
        mod.width = bevel_w
        mod.segments = bevel_seg
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(32)
        mod.use_clamp_overlap = True
    tri = obj.modifiers.new(name="Triangulate", type="TRIANGULATE")
    tri.keep_custom_normals = True
    return obj


def _load_img(path, colorspace="sRGB"):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = colorspace
    img.pack()
    return img


def _ensure_gltf_group():
    name = "glTF Material Output"
    if name in bpy.data.node_groups:
        return bpy.data.node_groups[name]
    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return ng


def make_pbr_mat(name, paths, normal_strength=0.95, tint=None, coat_weight=0.0, coat_rough=0.25,
                 emission_color=None, emission_strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_c = nt.nodes.new("ShaderNodeTexImage")
    tex_c.image = _load_img(paths["albedo"], "sRGB")
    if tint is not None:
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        mix.inputs[7].default_value = (*tint, 1.0)
        nt.links.new(tex_c.outputs["Color"], mix.inputs[6])
        nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    else:
        nt.links.new(tex_c.outputs["Color"], bsdf.inputs["Base Color"])

    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.image = _load_img(paths["orm"], "Non-Color")
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    gltf_out = nt.nodes.new("ShaderNodeGroup")
    gltf_out.node_tree = _ensure_gltf_group()
    nt.links.new(sep.outputs["Red"], gltf_out.inputs["Occlusion"])

    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.image = _load_img(paths["normal"], "Non-Color")
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.space = "TANGENT"
    nmap.inputs["Strength"].default_value = normal_strength
    nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if coat_weight > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat_weight
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
    if emission_color is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission_color, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def make_simple_mat(name, color, roughness=0.45, metallic=0.0, emission_color=None, emission_strength=0.0, alpha=1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission_color is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission_color, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND"
    return mat


def build_shared_mats(tex):
    return {
        "stucco_cream": make_pbr_mat("Mat_StuccoCream", tex["stucco_cream"], 0.9),
        "stucco_peach": make_pbr_mat("Mat_StuccoPeach", tex["stucco_peach"], 0.9),
        "stucco_sage": make_pbr_mat("Mat_StuccoSage", tex["stucco_sage"], 0.9),
        "roof_tiles": make_pbr_mat("Mat_RoofTiles", tex["roof_tiles"], 1.25),
        "roof_teal": make_pbr_mat("Mat_RoofTeal", tex["roof_tiles"], 1.15, tint=(0.45, 0.78, 0.78)),
        "stone": make_pbr_mat("Mat_StoneMasonry", tex["stone_masonry"], 1.2),
        "lighthouse": make_pbr_mat("Mat_LighthouseStripe", tex["lighthouse_stripe"], 0.95),
        "oak": make_pbr_mat("Mat_OakWood", tex["oak_wood"], 1.05),
        "mahogany": make_pbr_mat("Mat_MahoganyTrim", tex["mahogany_trim"], 0.85, coat_weight=0.25),
        "brass": make_pbr_mat("Mat_AntiqueBrass", tex["antique_brass"], 0.65),
        "copper_green": make_pbr_mat("Mat_VerdigrisCopper", tex["antique_brass"], 0.7, tint=(0.35, 0.78, 0.65)),
        "iron": make_pbr_mat("Mat_CastIron", tex["iron_bogie"], 1.0),
        "sail": make_pbr_mat("Mat_LinenSail", tex["linen_sail"], 0.85),
        "awning_coral": make_pbr_mat("Mat_AwningCoral", tex["linen_sail"], 0.85, tint=(0.92, 0.48, 0.36)),
        "wicker": make_pbr_mat("Mat_Wicker", tex["wicker"], 1.25),
        "balloon": make_pbr_mat("Mat_BalloonFabric", tex["balloon_fabric"], 1.05),
        "whale": make_pbr_mat("Mat_WhaleSkin", tex["whale_skin"], 0.85, coat_weight=0.25, coat_rough=0.22),
        "leaf": make_pbr_mat("Mat_CoastalLeaf", tex["coastal_leaf"], 0.8),
        "enamel_green": make_pbr_mat("Mat_EnamelGreen", tex["enamel_green"], 0.95),
        "window_glow": make_simple_mat("Mat_WindowGlow", (1.0, 0.87, 0.56), 0.2, 0.0, (1.0, 0.74, 0.30), 1.8),
        "lamp_glow": make_simple_mat("Mat_WarmLampGlow", (1.0, 0.93, 0.72), 0.15, 0.0, (1.0, 0.78, 0.34), 3.4),
        "beacon_glow": make_simple_mat("Mat_BeaconGlow", (1.0, 0.97, 0.82), 0.1, 0.0, (1.0, 0.86, 0.44), 5.0),
        "burner_glow": make_simple_mat("Mat_BurnerGlow", (1.0, 0.78, 0.32), 0.2, 0.0, (1.0, 0.56, 0.14), 4.5),
        "whale_glow": make_simple_mat("Mat_WhaleGlow", (0.68, 0.96, 1.0), 0.25, 0.0, (0.45, 0.90, 1.0), 2.2),
        "glass": make_simple_mat("Mat_LanternGlass", (0.76, 0.90, 0.96), 0.08, 0.1, alpha=0.28),
        "blossom_cream": make_simple_mat("Mat_BlossomCream", (0.98, 0.90, 0.80), 0.55),
        "blossom_coral": make_simple_mat("Mat_BlossomCoral", (0.94, 0.54, 0.58), 0.55),
        "clock_face": make_image_mat_world("Mat_ClockFace", _resolve_tex("station_clock.png"), 0.25),
        "station_sign": make_image_mat_world("Mat_StationSign", _resolve_tex("station_sign.png"), 0.35),
        "fresnel_prism": make_simple_mat("Mat_FresnelPrism", (0.86, 0.96, 1.0), 0.06, 0.05, alpha=0.45),
        "luggage": make_pbr_mat("Mat_LeatherLuggage", tex["leather_luggage"], 1.0),
        "dark_eye": make_simple_mat("Mat_DarkEye", (0.12, 0.16, 0.20), 0.25),
    }


def make_image_mat_world(name, path, roughness=0.35):
    if not os.path.exists(path):
        return make_simple_mat(name, (0.94, 0.90, 0.80), roughness)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = _load_img(path, "sRGB")
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def add_uv_card_x(bm, x, cy, cz, w, h, face_neg_x=True):
    uv_layer = bm.loops.layers.uv.verify()
    hw, hh = w * 0.5, h * 0.5
    if face_neg_x:
        # Viewer stands at -X looking +X: viewer left = +Y, right = -Y
        pts = [(x, cy + hw, cz - hh), (x, cy - hw, cz - hh), (x, cy - hw, cz + hh), (x, cy + hw, cz + hh)]
    else:
        pts = [(x, cy - hw, cz - hh), (x, cy + hw, cz - hh), (x, cy + hw, cz + hh), (x, cy - hw, cz + hh)]
    f = bm.faces.new([bm.verts.new(p) for p in pts])
    for loop, uv in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop[uv_layer].uv = uv


def add_box(bm, cx, cy, cz, sx, sy, sz, rot=(0, 0, 0)):
    mat = Matrix.Translation((cx, cy, cz)) @ Euler(rot, "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((sx, sy, sz, 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=mat)


def add_cyl(bm, cx, cy, cz, r, h, seg=14, axis="Z", cap=True):
    rot = Matrix.Identity(4)
    if axis == "X":
        rot = Matrix.Rotation(math.pi / 2, 4, "Y")
    elif axis == "Y":
        rot = Matrix.Rotation(math.pi / 2, 4, "X")
    bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=seg, radius1=r, radius2=r, depth=h, matrix=Matrix.Translation((cx, cy, cz)) @ rot)


def add_cone(bm, cx, cy, cz, r1, r2, h, seg=14, axis="Z"):
    rot = Matrix.Identity(4)
    if axis == "X":
        rot = Matrix.Rotation(math.pi / 2, 4, "Y")
    elif axis == "Y":
        rot = Matrix.Rotation(math.pi / 2, 4, "X")
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r1, radius2=r2, depth=h, matrix=Matrix.Translation((cx, cy, cz)) @ rot)


def add_gable_roof(bm, cx, cy, cz_eave, wx, ly, height, overhang=0.55):
    """Overhanging gabled pitched roof with clean thickness running ridge along Y."""
    hw = wx * 0.5 + overhang
    hl = ly * 0.5 + overhang
    t = 0.22
    # Two sloped slabs
    for sx in (-1.0, 1.0):
        pts_bot = [
            (cx, cy - hl, cz_eave + height),
            (cx + sx * hw, cy - hl, cz_eave),
            (cx + sx * hw, cy + hl, cz_eave),
            (cx, cy + hl, cz_eave + height),
        ]
        pts_top = [(x, y, z + t) for x, y, z in pts_bot]
        vb = [bm.verts.new(p) for p in pts_bot]
        vt = [bm.verts.new(p) for p in pts_top]
        bm.faces.new(vt if sx < 0 else vt[::-1])
        bm.faces.new(vb[::-1] if sx < 0 else vb)
        for i in range(4):
            ni = (i + 1) % 4
            bm.faces.new((vb[i], vb[ni], vt[ni], vt[i]) if sx < 0 else (vb[ni], vb[i], vt[i], vt[ni]))


def add_gable_wall_fill(bm, cx, cy, cz_eave, wx, ly, height):
    hw = wx * 0.5
    for sy in (-ly * 0.5, ly * 0.5):
        v0 = bm.verts.new((cx - hw, cy + sy, cz_eave))
        v1 = bm.verts.new((cx + hw, cy + sy, cz_eave))
        v2 = bm.verts.new((cx, cy + sy, cz_eave + height))
        bm.faces.new((v0, v1, v2) if sy < 0 else (v1, v0, v2))


def add_rafter_tails(bm_wood, cx, cy, cz_eave, wx, ly, height, overhang=0.55, count=7):
    """Exposed timber rafter tails along both overhanging eaves for warm Ghibli craft."""
    hw = wx * 0.5 + overhang * 0.88
    slope = height / max(wx * 0.5, 0.5)
    tilt = math.atan(slope)
    for i in range(count):
        y = cy - ly * 0.48 + (ly * 0.96) * (i / max(1, count - 1))
        for sx in (-1.0, 1.0):
            add_box(bm_wood, cx + sx * (hw - 0.18), y, cz_eave + 0.04, 0.52, 0.09, 0.12, rot=(0, sx * tilt, 0))


def add_corner_quoins(bm_stone, cx, cy, z0, z1, wx, ly, step=0.46):
    """Alternating dressed stone corner quoins on stucco walls."""
    hw, hl = wx * 0.5, ly * 0.5
    z = z0 + step * 0.5
    idx = 0
    while z < z1 - 0.15:
        long_x = (idx % 2 == 0)
        sx = 0.34 if long_x else 0.22
        sy = 0.22 if long_x else 0.34
        for fx in (-1.0, 1.0):
            for fy in (-1.0, 1.0):
                add_box(bm_stone, cx + fx * (hw - sx * 0.42), cy + fy * (hl - sy * 0.42), z, sx, sy, step * 0.82)
        z += step
        idx += 1


def add_clay_chimney_pot(bm_tile, cx, cy, z_top):
    """Flared terracotta chimney pot capping a stone chimney stack."""
    add_cone(bm_tile, cx, cy, z_top + 0.28, 0.20, 0.15, 0.56, seg=12)
    add_cyl(bm_tile, cx, cy, z_top + 0.56, 0.19, 0.08, seg=12)


def add_window_unit(bm_frame, bm_glow, bm_shutter, cx, cy, cz, w, h, normal="X-"):
    """Add framed glowing recessed cottage window + optional wooden shutters + sill."""
    if normal in ("X-", "X+"):
        sx_sign = 1.0 if normal == "X+" else -1.0
        add_box(bm_frame, cx, cy, cz, 0.14, w + 0.16, h + 0.16)
        add_box(bm_glow, cx + sx_sign * 0.04, cy, cz, 0.08, w - 0.04, h - 0.04)
        # Mullions & sill
        add_box(bm_frame, cx + sx_sign * 0.075, cy, cz, 0.04, w, 0.05)
        add_box(bm_frame, cx + sx_sign * 0.075, cy, cz, 0.04, 0.05, h)
        add_box(bm_frame, cx + sx_sign * 0.12, cy, cz - h * 0.5 - 0.06, 0.22, w + 0.28, 0.09)
        if bm_shutter is not None:
            for sy in (-1.0, 1.0):
                add_box(bm_shutter, cx + sx_sign * 0.08, cy + sy * (w * 0.5 + 0.22), cz, 0.06, 0.30, h + 0.04)
    else:
        sy_sign = 1.0 if normal == "Y+" else -1.0
        add_box(bm_frame, cx, cy, cz, w + 0.16, 0.14, h + 0.16)
        add_box(bm_glow, cx, cy + sy_sign * 0.04, cz, w - 0.04, 0.08, h - 0.04)
        add_box(bm_frame, cx, cy + sy_sign * 0.075, cz, w, 0.04, 0.05)
        add_box(bm_frame, cx, cy + sy_sign * 0.075, cz, 0.05, 0.04, h)
        add_box(bm_frame, cx, cy + sy_sign * 0.12, cz - h * 0.5 - 0.06, w + 0.28, 0.22, 0.09)
        if bm_shutter is not None:
            for sx in (-1.0, 1.0):
                add_box(bm_shutter, cx + sx * (w * 0.5 + 0.22), cy + sy_sign * 0.08, cz, 0.30, 0.06, h + 0.04)


def add_tube(bm, pts, r, seg=6, closed=False):
    n = len(pts)
    rings = []
    for i, p in enumerate(pts):
        if closed:
            t = (pts[(i + 1) % n] - pts[(i - 1) % n]).normalized()
        elif i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i + 1] - pts[i - 1]).normalized()
        up = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
        bn = t.cross(up).normalized()
        nm = bn.cross(t).normalized()
        rings.append([bm.verts.new(p + nm * (math.cos(2 * math.pi * s / seg) * r) + bn * (math.sin(2 * math.pi * s / seg) * r)) for s in range(seg)])
    cnt = n if closed else n - 1
    for i in range(cnt):
        r0, r1 = rings[i], rings[(i + 1) % n]
        for s in range(seg):
            ns = (s + 1) % seg
            bm.faces.new((r0[s], r0[ns], r1[ns], r1[s]))
    if not closed:
        bm.faces.new(rings[0][::-1])
        bm.faces.new(rings[-1])


def export_asset(name):
    os.makedirs(BLEND_DIR, exist_ok=True)
    os.makedirs(MODEL_DIR, exist_ok=True)
    bpath = os.path.join(BLEND_DIR, f"{name}.blend")
    gpath = os.path.join(MODEL_DIR, f"{name}.glb")
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass
    bpy.ops.wm.save_as_mainfile(filepath=bpath, compress=True)
    bpy.ops.export_scene.gltf(
        filepath=gpath,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_tangents=False,
        export_materials="EXPORT",
        export_image_format="WEBP",
        export_image_quality=84,
        export_lights=False,
        export_cameras=False,
    )
    sz_kb = os.path.getsize(gpath) / 1024
    print(f"[EXPORTED] {name}.glb  -> {sz_kb:.1f} KB")


# ---------------------------------------------------------------------------
# 1. Ghibli Coastal Station Cottage & Raised Boarding Platform
# ---------------------------------------------------------------------------
def build_station(tex):
    clear_scene()
    M = build_shared_mats(tex)
    root = new_empty("StationRoot")

    bm_stone = bmesh.new()
    bm_oak = bmesh.new()
    bm_mahog = bmesh.new()
    bm_stucco = bmesh.new()
    bm_tile = bmesh.new()
    bm_glow = bmesh.new()
    bm_lamp = bmesh.new()
    bm_brass = bmesh.new()
    bm_green = bmesh.new()
    bm_leaf = bmesh.new()
    bm_blos = bmesh.new()
    bm_clock = bmesh.new()

    # Raised boarding platform: X in [0.0 .. 4.6], Y in [-7.2 .. +7.2], deck top Z = 0.72
    # Foundation skirt extends down to Z=-0.53 so station seats solidly into every island grass deck
    add_box(bm_stone, 2.55, 0.0, 0.04, 5.10, 14.4, 1.14)
    add_box(bm_oak, 2.40, 0.0, 0.67, 5.18, 14.6, 0.10)
    # Stone approach steps at north/south ends of platform (seated downward)
    for sy in (-1.0, 1.0):
        add_box(bm_stone, 2.5, sy * 7.55, 0.14, 4.4, 0.72, 0.94)
        add_box(bm_stone, 2.5, sy * 8.15, -0.06, 4.4, 0.62, 0.82)

    # Cozy cream-stucco station cottage behind platform (X in [2.0 .. 5.5], Y in [-4.0 .. +4.0])
    add_box(bm_stone, 3.75, 0.0, 1.02, 3.7, 8.2, 0.62)
    add_box(bm_stucco, 3.75, 0.0, 2.52, 3.55, 8.0, 2.55)
    add_gable_wall_fill(bm_stucco, 3.75, 0.0, 3.79, 3.55, 8.0, 1.95)

    # Timber framing corner posts & waist band
    for px in (1.98, 5.52):
        for py in (-3.98, -1.4, 1.4, 3.98):
            add_box(bm_mahog, px, py, 2.48, 0.18, 0.18, 2.65)
    add_box(bm_mahog, 3.75, 0.0, 3.76, 3.68, 8.16, 0.16)

    # End gable round attic windows & diagonal timber braces for Ghibli charm
    for sy in (-1.0, 1.0):
        gy = sy * 4.02
        rot_y = Matrix.Translation((3.75, gy, 4.55)) @ Matrix.Rotation(math.pi / 2, 4, "X")
        bmesh.ops.create_cone(bm_brass, cap_ends=True, segments=16, radius1=0.44, radius2=0.44, depth=0.14, matrix=rot_y)
        bmesh.ops.create_cone(bm_glow, cap_ends=True, segments=16, radius1=0.33, radius2=0.33, depth=0.18, matrix=rot_y)
        for sx in (-1.0, 1.0):
            add_tube(bm_mahog, [Vector((3.75 + sx * 1.65, sy * 4.01, 3.78)), Vector((3.75 + sx * 0.52, sy * 4.01, 5.15))], 0.065, seg=6)
        add_box(bm_mahog, 3.75, sy * 4.02, 2.55, 3.62, 0.12, 0.12)

    # Overhanging clay-tile gabled roof + dark terracotta ridge cap beam + front dormer + stone chimney
    add_gable_roof(bm_tile, 3.75, 0.0, 3.68, 3.55, 8.0, 1.95, overhang=0.68)
    add_rafter_tails(bm_mahog, 3.75, 0.0, 3.68, 3.55, 8.0, 1.95, overhang=0.68, count=9)
    add_corner_quoins(bm_stone, 3.75, 0.0, 1.25, 3.72, 3.62, 8.06, step=0.48)
    add_box(bm_mahog, 3.75, 0.0, 5.82, 0.32, 9.45, 0.22)
    # Cute platform-facing dormer with proud readable station clock (clear of eaves!)
    add_box(bm_stucco, 2.55, 0.0, 4.45, 1.6, 1.75, 1.1)
    add_gable_roof(bm_tile, 2.55, 0.0, 4.92, 1.6, 1.75, 0.68, overhang=0.35)
    add_cyl(bm_brass, 1.71, 0.0, 4.40, 0.42, 0.14, seg=24, axis="X")
    add_uv_card_x(bm_clock, 1.63, 0.0, 4.40, 0.74, 0.74, face_neg_x=True)
    # Chimney + terracotta pot
    add_box(bm_stone, 4.85, 2.4, 5.15, 0.85, 0.85, 2.2)
    add_box(bm_tile, 4.85, 2.4, 6.28, 1.05, 1.05, 0.18)
    add_clay_chimney_pot(bm_tile, 4.85, 2.4, 6.37)

    # Ticket window & arched doorway facing track (-X) + back windows
    add_window_unit(bm_mahog, bm_glow, bm_green, 1.96, -2.55, 2.25, 1.4, 1.25, "X-")
    add_window_unit(bm_mahog, bm_glow, bm_green, 1.96, 2.55, 2.25, 1.4, 1.25, "X-")
    add_window_unit(bm_mahog, bm_glow, bm_green, 5.54, 0.0, 2.25, 1.8, 1.3, "X+")
    # Cozy doorway (recessed door leaf & glass behind frame front x=1.87 to eliminate Z-fighting)
    add_box(bm_mahog, 1.96, 0.0, 1.82, 0.18, 1.42, 2.20)
    add_box(bm_green, 1.95, 0.0, 1.78, 0.08, 1.18, 2.02)
    add_box(bm_glow, 1.915, 0.0, 2.15, 0.03, 0.72, 0.72)

    # Timber Platform Canopy extending toward track (X = 0.25 .. 2.15)
    for py in (-4.4, -1.5, 1.5, 4.4):
        add_box(bm_mahog, 0.45, py, 2.12, 0.18, 0.18, 2.82)
        add_tube(bm_mahog, [Vector((0.45, py, 2.85)), Vector((0.72, py, 3.22)), Vector((1.05, py, 3.38))], 0.055, seg=6)
    add_box(bm_mahog, 0.45, 0.0, 3.42, 0.20, 9.6, 0.20)
    # Canopy pitched tiled awning
    add_box(bm_tile, 1.15, 0.0, 3.55, 2.15, 9.9, 0.16, rot=(0, -0.22, 0))
    # Hanging wooden "潮光站" station signboard suspended cleanly below front canopy fascia!
    bm_sign = bmesh.new()
    add_box(bm_mahog, 0.22, 0.0, 2.94, 0.08, 2.52, 0.60)
    add_uv_card_x(bm_sign, 0.175, 0.0, 2.94, 2.40, 0.54, face_neg_x=True)
    for sy in (-1.0, 1.0):
        add_cyl(bm_brass, 0.22, sy * 0.95, 3.30, 0.018, 0.24, seg=6)
    # Hanging brass eaves lanterns flanking signboard cleanly (no overlap!)
    for ly in (-3.4, -1.85, 1.85, 3.4):
        add_cyl(bm_brass, 0.28, ly, 3.16, 0.015, 0.36, seg=6)
        add_cone(bm_brass, 0.28, ly, 2.98, 0.14, 0.03, 0.10, seg=8)
        add_cyl(bm_lamp, 0.28, ly, 2.82, 0.09, 0.22, seg=10)

    # Clear unobstructed waiting benches + lived-in luggage stack beside south bench
    for by in (-2.5, 2.5):
        add_box(bm_oak, 1.38, by, 1.16, 0.56, 1.85, 0.08)
        add_box(bm_oak, 1.62, by, 1.48, 0.08, 1.85, 0.48)
        for dy in (-0.75, 0.75):
            add_box(bm_mahog, 1.38, by + dy, 0.94, 0.50, 0.08, 0.44)
    # Flowerboxes neatly nestled on cottage end stone planters (no collision with benches!)
    for fy in (-4.35, 4.35):
        add_box(bm_mahog, 2.45, fy, 1.02, 0.55, 1.25, 0.48)
        for ky in (-0.36, 0.0, 0.36):
            bmesh.ops.create_icosphere(bm_leaf, subdivisions=1, radius=0.22, matrix=Matrix.Translation((2.45, fy + ky, 1.36)))
            bmesh.ops.create_icosphere(bm_blos, subdivisions=1, radius=0.10, matrix=Matrix.Translation((2.32, fy + ky, 1.50)))
    # Lived-in vintage luggage crate & leather suitcase resting on the platform deck
    bm_lug = bmesh.new()
    add_box(bm_oak, 1.35, -5.25, 0.98, 0.72, 0.85, 0.52)
    add_box(bm_lug, 1.32, -5.22, 1.36, 0.46, 0.62, 0.24, rot=(0, 0, 0.18))
    add_box(bm_lug, 1.28, 5.15, 0.94, 0.44, 0.66, 0.42, rot=(0, 0, -0.22))
    # Hanging glass/brass coastal wind chime bar near south canopy post (with 2 brass cords to beam)
    for dy in (-0.24, 0.24):
        add_cyl(bm_brass, 0.45, -3.75 + dy, 3.22, 0.012, 0.34, seg=6)
    add_cyl(bm_brass, 0.45, -3.75, 3.05, 0.02, 0.65, seg=6, axis="Y")
    for ci in range(4):
        cy_c = -3.95 + ci * 0.13
        add_cyl(bm_brass, 0.45, cy_c, 2.76 - ci * 0.04, 0.022, 0.26 + ci * 0.06, seg=6)

    link_mesh("Station_Stone", bm_stone, M["stone"], root, 0.32, bevel_w=0.025)
    link_mesh("Station_OakDeck", bm_oak, M["oak"], root, 0.35, bevel_w=0.015)
    link_mesh("Station_Mahogany", bm_mahog, M["mahogany"], root, 0.5, bevel_w=0.012)
    link_mesh("Station_Stucco", bm_stucco, M["stucco_cream"], root, 0.32, bevel_w=0.02)
    link_mesh("Station_RoofTiles", bm_tile, M["roof_tiles"], root, 0.35, bevel_w=0.018)
    link_mesh("Station_WindowGlow", bm_glow, M["window_glow"], root, smooth=False)
    link_mesh("Station_LanternGlow", bm_lamp, M["lamp_glow"], root)
    link_mesh("Station_Brass", bm_brass, M["brass"], root)
    link_mesh("Station_GreenTrim", bm_green, M["enamel_green"], root, 0.5)
    link_mesh("Station_Leaves", bm_leaf, M["leaf"], root)
    link_mesh("Station_Blossoms", bm_blos, M["blossom_coral"], root)
    link_mesh("Station_Luggage", bm_lug, M["luggage"], root, 1.4, bevel_w=0.02)
    link_mesh("Station_Clock", bm_clock, M["clock_face"], root, uv_mode="preserve", do_ao=False)
    link_mesh("Station_Sign", bm_sign, M["station_sign"], root, uv_mode="preserve", do_ao=False)
    export_asset("station")


# ---------------------------------------------------------------------------
# 2. Coastal Striped Lighthouse + Attached Keeper's Cottage + Beacon Node
# ---------------------------------------------------------------------------
def build_lighthouse(tex):
    clear_scene()
    M = build_shared_mats(tex)
    root = new_empty("LighthouseRoot")

    bm_stone = bmesh.new()
    bm_tower = bmesh.new()
    bm_copper = bmesh.new()
    bm_iron = bmesh.new()
    bm_brass = bmesh.new()
    bm_glass = bmesh.new()
    bm_stucco = bmesh.new()
    bm_tile = bmesh.new()
    bm_glow = bmesh.new()
    bm_mahog = bmesh.new()

    # Octagonal beveled stone base plinth
    add_cone(bm_stone, 0, 0, 1.35, 4.35, 3.85, 2.7, seg=8)
    add_cone(bm_stone, 0, 0, 2.75, 4.0, 3.5, 0.38, seg=8)
    # Tapered red-and-white striped tower (Z = 2.85 .. 15.2, smooth 36 segments)
    add_cone(bm_tower, 0, 0, 9.0, 3.05, 1.98, 12.3, seg=36)
    # Corbelled stone gallery deck at Z = 15.1 .. 15.85 + 18 carved stone corbel brackets
    add_cone(bm_stone, 0, 0, 15.15, 2.02, 2.75, 0.65, seg=36)
    add_cyl(bm_stone, 0, 0, 15.62, 2.85, 0.34, seg=36)
    for k in range(18):
        a = 2.0 * math.pi * k / 18
        cx_c, cy_c = math.cos(a) * 2.28, math.sin(a) * 2.28
        add_box(bm_stone, cx_c, cy_c, 14.92, 0.62, 0.24, 0.58, rot=(0, -0.34, a))
        add_box(bm_stone, math.cos(a) * 2.15, math.sin(a) * 2.15, 14.56, 0.42, 0.20, 0.32, rot=(0, 0, a))
    # Iron gallery railing around top deck
    r_rail = 2.68
    rail_pts = [Vector((math.cos(a) * r_rail, math.sin(a) * r_rail, 16.72)) for a in [2 * math.pi * k / 24 for k in range(24)]]
    add_tube(bm_iron, rail_pts, 0.048, seg=8, closed=True)
    rail_mid = [Vector((math.cos(a) * r_rail, math.sin(a) * r_rail, 16.22)) for a in [2 * math.pi * k / 24 for k in range(24)]]
    add_tube(bm_iron, rail_mid, 0.026, seg=6, closed=True)
    for k in range(18):
        a = 2 * math.pi * k / 18
        add_cyl(bm_iron, math.cos(a) * r_rail, math.sin(a) * r_rail, 16.25, 0.032, 0.96, seg=8)

    # Glazed lantern room + brass mullions
    add_cyl(bm_glass, 0, 0, 17.05, 1.72, 2.45, seg=24, cap=False)
    for k in range(10):
        a = 2 * math.pi * k / 10
        add_cyl(bm_brass, math.cos(a) * 1.75, math.sin(a) * 1.75, 17.05, 0.055, 2.55, seg=8)
    # Verdigris-copper onion dome roof + lightning spire
    dome_pts = [(1.98, 0.0), (2.06, 0.22), (1.82, 0.72), (1.42, 1.32), (0.94, 1.82), (0.45, 2.20), (0.14, 2.48), (0.04, 3.68)]
    rings = []
    for rad, zo in dome_pts:
        rings.append([bm_copper.verts.new((math.cos(2 * math.pi * i / 28) * rad, math.sin(2 * math.pi * i / 28) * rad, 18.28 + zo)) for i in range(28)])
    for j in range(len(rings) - 1):
        for i in range(28):
            ni = (i + 1) % 28
            bm_copper.faces.new((rings[j][i], rings[j][ni], rings[j + 1][ni], rings[j + 1][i]))
    bmesh.ops.create_uvsphere(bm_brass, u_segments=16, v_segments=10, radius=0.22, matrix=Matrix.Translation((0, 0, 20.82)))

    # Brass-rimmed round portholes ascending tower
    for pz, pa in ((5.8, -0.5), (9.0, 0.4), (12.2, -0.25), (7.6, 2.5), (11.2, 2.9)):
        pr = 3.05 - (pz - 2.85) / 12.3 * 1.07
        px, py = math.cos(pa) * pr, math.sin(pa) * pr
        rot_m = Matrix.Translation((px, py, pz)) @ Matrix.Rotation(pa, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "Y")
        bmesh.ops.create_cone(bm_brass, cap_ends=True, segments=18, radius1=0.46, radius2=0.46, depth=0.18, matrix=rot_m)
        bmesh.ops.create_cone(bm_glow, cap_ends=True, segments=18, radius1=0.33, radius2=0.33, depth=0.22, matrix=rot_m)

    # Keeper's red-tiled cottage nestled against base (+X)
    add_box(bm_stone, 4.35, 0.0, 0.45, 4.6, 5.8, 0.9)
    add_box(bm_stucco, 4.35, 0.0, 2.25, 4.3, 5.4, 2.8)
    add_corner_quoins(bm_stone, 4.35, 0.0, 0.9, 3.6, 4.36, 5.46, step=0.45)
    add_gable_wall_fill(bm_stucco, 4.35, 0.0, 3.65, 4.3, 5.4, 1.55)
    add_gable_roof(bm_tile, 4.35, 0.0, 3.56, 4.3, 5.4, 1.55, overhang=0.52)
    add_rafter_tails(bm_mahog, 4.35, 0.0, 3.56, 4.3, 5.4, 1.55, overhang=0.52, count=7)
    add_box(bm_tile, 4.35, 0.0, 5.26, 0.28, 6.45, 0.20)
    add_box(bm_stone, 5.65, -1.6, 4.75, 0.72, 0.72, 1.9)
    add_clay_chimney_pot(bm_tile, 5.65, -1.6, 5.70)
    # Arched mahogany keeper's door with stone voussoir surround (-Y wall)
    add_box(bm_mahog, 3.55, -2.70, 1.85, 1.02, 0.14, 1.85)
    add_cyl(bm_mahog, 3.55, -2.70, 2.75, 0.51, 0.14, seg=14, axis="Y")
    for vi in range(7):
        va = math.pi * (vi / 6.0)
        add_box(bm_stone, 3.55 + math.cos(va) * 0.62, -2.72, 2.75 + math.sin(va) * 0.62, 0.20, 0.18, 0.22, rot=(0, va - math.pi * 0.5, 0))
    add_window_unit(bm_mahog, bm_glow, None, 5.15, -2.72, 2.2, 1.05, 1.15, "Y-")
    add_window_unit(bm_mahog, bm_glow, None, 4.35, 2.72, 2.2, 1.2, 1.15, "Y+")
    add_window_unit(bm_mahog, bm_glow, None, 6.52, 0.0, 2.2, 1.4, 1.15, "X+")

    # Separate named Fresnel prism lens drum & filament core for rotating beam!
    beacon = new_empty("LighthouseBeacon", (0, 0, 17.05), root)
    bm_bc = bmesh.new()
    bm_fres_glass = bmesh.new()
    bm_fres_brass = bmesh.new()
    # Glowing inner filament core
    bmesh.ops.create_uvsphere(bm_bc, u_segments=16, v_segments=12, radius=0.42)
    # Multi-ring concentric Fresnel dioptric glass prisms + brass structural frame
    for rz, rr, hh in ((-0.62, 0.92, 0.20), (-0.32, 0.98, 0.20), (0.0, 1.02, 0.26), (0.32, 0.98, 0.20), (0.62, 0.92, 0.20)):
        add_cyl(bm_fres_glass, 0, 0, rz, rr, hh, seg=24, cap=False)
        add_cyl(bm_fres_brass, 0, 0, rz + hh * 0.5, rr + 0.03, 0.04, seg=24, cap=False)
    for k in range(6):
        a = 2.0 * math.pi * k / 6
        add_cyl(bm_fres_brass, math.cos(a) * 1.00, math.sin(a) * 1.00, 0.0, 0.038, 1.54, seg=8)
    # Twin bull's-eye condenser rings on ±X faces
    for sx in (-1.0, 1.0):
        for r_ring in (0.48, 0.30):
            pts_r = [Vector((sx * 1.03, math.cos(2 * math.pi * s / 18) * r_ring, math.sin(2 * math.pi * s / 18) * r_ring)) for s in range(18)]
            add_tube(bm_fres_brass, pts_r, 0.032, seg=6, closed=True)
    link_mesh("LighthouseBeacon_Core", bm_bc, M["beacon_glow"], beacon)
    link_mesh("LighthouseBeacon_FresnelGlass", bm_fres_glass, M["fresnel_prism"], beacon, do_ao=False)
    link_mesh("LighthouseBeacon_FresnelBrass", bm_fres_brass, M["brass"], beacon)

    link_mesh("Lighthouse_Stone", bm_stone, M["stone"], root, 0.25, bevel_w=0.03)
    link_mesh("Lighthouse_Tower", bm_tower, M["lighthouse"], root, 2.0, "cyl_z")
    link_mesh("Lighthouse_Dome", bm_copper, M["copper_green"], root, 0.5)
    link_mesh("Lighthouse_Iron", bm_iron, M["iron"], root)
    link_mesh("Lighthouse_Brass", bm_brass, M["brass"], root)
    link_mesh("Lighthouse_Glass", bm_glass, M["glass"], root)
    link_mesh("Lighthouse_CottageWall", bm_stucco, M["stucco_cream"], root, 0.32, bevel_w=0.02)
    link_mesh("Lighthouse_CottageRoof", bm_tile, M["roof_tiles"], root, 0.36, bevel_w=0.02)
    link_mesh("Lighthouse_WindowGlow", bm_glow, M["window_glow"], root, smooth=False)
    link_mesh("Lighthouse_WoodTrim", bm_mahog, M["mahogany"], root, 0.5)
    export_asset("lighthouse")


# ---------------------------------------------------------------------------
# 3. Three Distinct Townscaper/Ghibli Coastal Houses (Bakery / Villa / Cafe)
# ---------------------------------------------------------------------------
def build_town_houses(tex):
    clear_scene()
    M = build_shared_mats(tex)

    # Shared helper builds one styled cottage under its own root empty
    # House_Bakery (peach 2.5-story townhouse)
    bk = new_empty("House_Bakery", (0, 0, 0))
    bm_b_wall, bm_b_st, bm_b_rf, bm_b_wd, bm_b_gl, bm_b_sh, bm_b_aw = [bmesh.new() for _ in range(7)]
    add_box(bm_b_st, 0, 0, 0.5, 5.2, 4.8, 1.0)
    add_box(bm_b_wall, 0, 0, 3.6, 4.9, 4.5, 5.4)
    add_corner_quoins(bm_b_st, 0, 0, 1.0, 6.2, 4.96, 4.56, step=0.52)
    add_gable_wall_fill(bm_b_wall, 0, 0, 6.3, 4.9, 4.5, 1.9)
    add_gable_roof(bm_b_rf, 0, 0, 6.2, 4.9, 4.5, 1.9, overhang=0.55)
    add_rafter_tails(bm_b_wd, 0, 0, 6.2, 4.9, 4.5, 1.9, overhang=0.55, count=7)
    add_box(bm_b_rf, 0, 0, 8.22, 0.28, 5.72, 0.20)
    add_box(bm_b_st, 1.5, 1.2, 7.3, 0.72, 0.72, 1.8)
    add_clay_chimney_pot(bm_b_rf, 1.5, 1.2, 8.20)
    for wy in (-2.26, 2.26):
        n_dir = "Y-" if wy < 0 else "Y+"
        add_window_unit(bm_b_wd, bm_b_gl, bm_b_sh, -1.1, wy, 4.6, 0.95, 1.15, n_dir)
        add_window_unit(bm_b_wd, bm_b_gl, bm_b_sh, 1.1, wy, 4.6, 0.95, 1.15, n_dir)
    add_window_unit(bm_b_wd, bm_b_gl, bm_b_sh, 0.0, -2.26, 2.2, 2.1, 1.4, "Y-")
    # Striped shop awning & small upper wood balcony
    add_box(bm_b_aw, 0.0, -2.75, 3.15, 3.1, 1.15, 0.14, rot=(0.35, 0, 0))
    add_box(bm_b_wd, 0.0, 2.68, 3.9, 2.8, 0.95, 0.14)
    add_box(bm_b_wd, 0.0, 3.12, 4.38, 2.8, 0.10, 0.85)
    link_mesh("Bakery_Wall", bm_b_wall, M["stucco_peach"], bk, 0.28, bevel_w=0.025)
    link_mesh("Bakery_Stone", bm_b_st, M["stone"], bk, 0.30, bevel_w=0.02)
    link_mesh("Bakery_Roof", bm_b_rf, M["roof_tiles"], bk, 0.35, bevel_w=0.02)
    link_mesh("Bakery_Wood", bm_b_wd, M["mahogany"], bk, 0.45)
    link_mesh("Bakery_Glow", bm_b_gl, M["window_glow"], bk, smooth=False)
    link_mesh("Bakery_Shutters", bm_b_sh, M["enamel_green"], bk, 0.5)
    link_mesh("Bakery_Awning", bm_b_aw, M["awning_coral"], bk, 0.5)

    # House_Villa (wide cream Mediterranean hillside house)
    vl = new_empty("House_Villa", (10.0, 0, 0))
    bm_v_wall, bm_v_st, bm_v_rf, bm_v_wd, bm_v_gl, bm_v_sh = [bmesh.new() for _ in range(6)]
    add_box(bm_v_st, 0, 0, 0.6, 6.8, 5.2, 1.2)
    add_box(bm_v_wall, 0, 0, 2.6, 6.4, 4.8, 2.9)
    add_corner_quoins(bm_v_st, 0, 0, 1.2, 4.0, 6.46, 4.86, step=0.46)
    add_gable_wall_fill(bm_v_wall, 0, 0, 4.05, 6.4, 4.8, 1.75)
    add_gable_roof(bm_v_rf, 0, 0, 3.98, 6.4, 4.8, 1.75, overhang=0.58)
    add_rafter_tails(bm_v_wd, 0, 0, 3.98, 6.4, 4.8, 1.75, overhang=0.58, count=7)
    add_box(bm_v_rf, 0, 0, 5.86, 0.28, 6.08, 0.20)
    # Upper stepped tower wing
    add_box(bm_v_wall, -1.5, 0.4, 5.2, 3.2, 3.2, 2.4)
    add_gable_roof(bm_v_rf, -1.5, 0.4, 6.32, 3.2, 3.2, 1.25, overhang=0.48)
    add_rafter_tails(bm_v_wd, -1.5, 0.4, 6.32, 3.2, 3.2, 1.25, overhang=0.48, count=5)
    add_box(bm_v_rf, -1.5, 0.4, 7.68, 0.24, 4.24, 0.18)
    add_box(bm_v_st, 2.1, 1.1, 5.25, 0.72, 0.72, 1.9)
    add_clay_chimney_pot(bm_v_rf, 2.1, 1.1, 6.20)
    for wx in (-1.8, 0.2, 2.0):
        add_window_unit(bm_v_wd, bm_v_gl, bm_v_sh, wx, -2.42, 2.65, 1.0, 1.25, "Y-")
    add_window_unit(bm_v_wd, bm_v_gl, bm_v_sh, -1.5, -1.22, 5.3, 1.1, 1.15, "Y-")
    add_window_unit(bm_v_wd, bm_v_gl, bm_v_sh, 1.8, 2.42, 2.65, 1.2, 1.25, "Y+")
    link_mesh("Villa_Wall", bm_v_wall, M["stucco_cream"], vl, 0.28, bevel_w=0.025)
    link_mesh("Villa_Stone", bm_v_st, M["stone"], vl, 0.30, bevel_w=0.02)
    link_mesh("Villa_Roof", bm_v_rf, M["roof_tiles"], vl, 0.35, bevel_w=0.02)
    link_mesh("Villa_Wood", bm_v_wd, M["mahogany"], vl, 0.45)
    link_mesh("Villa_Glow", bm_v_gl, M["window_glow"], vl, smooth=False)
    link_mesh("Villa_Shutters", bm_v_sh, M["enamel_green"], vl, 0.5)

    # House_Cafe (mint-sage seaside cottage with teal tiled roof & veranda)
    cf = new_empty("House_Cafe", (-10.0, 0, 0))
    bm_c_wall, bm_c_st, bm_c_rf, bm_c_wd, bm_c_gl, bm_c_dk = [bmesh.new() for _ in range(6)]
    add_box(bm_c_st, 0, 0, 0.4, 5.2, 5.2, 0.8)
    add_box(bm_c_wall, 0, 0.4, 2.3, 4.8, 4.0, 3.1)
    add_corner_quoins(bm_c_st, 0, 0.4, 0.8, 3.8, 4.86, 4.06, step=0.46)
    add_gable_wall_fill(bm_c_wall, 0, 0.4, 3.85, 4.8, 4.0, 1.65)
    add_gable_roof(bm_c_rf, 0, 0.4, 3.78, 4.8, 4.0, 1.65, overhang=0.55)
    add_rafter_tails(bm_c_wd, 0, 0.4, 3.78, 4.8, 4.0, 1.65, overhang=0.55, count=6)
    add_box(bm_c_rf, 0, 0.4, 5.56, 0.26, 5.22, 0.18)
    # Cozy front wooden veranda
    add_box(bm_c_dk, 0, -2.35, 0.62, 4.8, 1.85, 0.14)
    for vx in (-2.1, -0.7, 0.7, 2.1):
        add_cyl(bm_c_wd, vx, -3.1, 1.75, 0.08, 2.2, seg=10)
    add_box(bm_c_rf, 0, -2.35, 2.95, 5.1, 2.05, 0.14, rot=(0.24, 0, 0))
    add_window_unit(bm_c_wd, bm_c_gl, None, -1.2, -1.62, 2.1, 1.25, 1.35, "Y-")
    add_window_unit(bm_c_wd, bm_c_gl, None, 1.2, -1.62, 2.1, 1.25, 1.35, "Y-")
    add_window_unit(bm_c_wd, bm_c_gl, None, 0.0, 2.42, 2.3, 1.5, 1.2, "Y+")
    link_mesh("Cafe_Wall", bm_c_wall, M["stucco_sage"], cf, 0.28, bevel_w=0.025)
    link_mesh("Cafe_Stone", bm_c_st, M["stone"], cf, 0.30, bevel_w=0.02)
    link_mesh("Cafe_Roof", bm_c_rf, M["roof_teal"], cf, 0.36, bevel_w=0.02)
    link_mesh("Cafe_Wood", bm_c_wd, M["mahogany"], cf, 0.45)
    link_mesh("Cafe_Glow", bm_c_gl, M["window_glow"], cf, smooth=False)
    link_mesh("Cafe_Deck", bm_c_dk, M["oak"], cf, 0.4)

    export_asset("town_houses")


# ---------------------------------------------------------------------------
# 4. Coastal Windmill + Rotatable WindmillBlades Node
# ---------------------------------------------------------------------------
def build_windmill(tex):
    clear_scene()
    M = build_shared_mats(tex)
    root = new_empty("WindmillRoot")

    bm_stone = bmesh.new()
    bm_wall = bmesh.new()
    bm_roof = bmesh.new()
    bm_wood = bmesh.new()
    bm_glow = bmesh.new()
    bm_copper = bmesh.new()

    add_cone(bm_stone, 0, 0, 1.55, 3.65, 3.18, 3.1, seg=32)
    add_cone(bm_wall, 0, 0, 6.85, 3.12, 2.15, 7.6, seg=32)
    # Curved terracotta cap roof
    cap_pts = [(2.48, 0.0), (2.35, 0.65), (1.72, 1.65), (0.85, 2.38), (0.18, 2.75)]
    rings = []
    for rad, zo in cap_pts:
        rings.append([bm_roof.verts.new((math.cos(2 * math.pi * i / 28) * rad, math.sin(2 * math.pi * i / 28) * rad, 10.45 + zo)) for i in range(28)])
    for j in range(len(rings) - 1):
        for i in range(28):
            ni = (i + 1) % 28
            bm_roof.faces.new((rings[j][i], rings[j][ni], rings[j + 1][ni], rings[j + 1][i]))
    add_cone(bm_copper, 0, 0, 13.55, 0.14, 0.03, 0.9, seg=12)
    # Door & warm glowing windows
    add_window_unit(bm_wood, bm_glow, None, 0, 2.75, 5.2, 0.95, 1.25, "Y+")
    add_window_unit(bm_wood, bm_glow, None, 0, -2.75, 5.2, 0.95, 1.25, "Y-")
    add_box(bm_wood, 0, 3.35, 1.25, 1.35, 0.35, 2.4)

    # Separate rotatable rotor hub node positioned cleanly at (0, 3.45, 9.75) facing +Y (glTF -Z)
    hub = new_empty("WindmillBlades", (0, 3.45, 9.75), root)
    bm_spar = bmesh.new()
    bm_sail = bmesh.new()
    add_cyl(bm_spar, 0, -0.75, 0, 0.42, 2.0, seg=20, axis="Y")
    for k in range(4):
        ang = k * math.pi * 0.5 + 0.35
        rot = Matrix.Rotation(ang, 4, "Y")
        # Main bevelled wooden spar extending 5.6m radially in XZ plane (clears base!)
        m_spar = rot @ Matrix.Translation((0, 0.25, 2.95)) @ Matrix.Diagonal((0.18, 0.18, 5.6, 1.0))
        bmesh.ops.create_cube(bm_spar, size=1.0, matrix=m_spar)
        # Cross lattice bars
        for ri in range(1, 6):
            rz = 1.3 + ri * 0.86
            m_bar = rot @ Matrix.Translation((0.68, 0.25, rz)) @ Matrix.Diagonal((1.45, 0.08, 0.08, 1.0))
            bmesh.ops.create_cube(bm_spar, size=1.0, matrix=m_bar)
        # Curved billowing linen sail cloth
        segs_z = 8
        s_verts = []
        for sz in range(segs_z + 1):
            t = sz / segs_z
            rz = 1.25 + t * 4.4
            p0 = rot @ Vector((0.10, 0.30, rz))
            p1 = rot @ Vector((0.82, 0.12 - math.sin(t * math.pi) * 0.16, rz))
            p2 = rot @ Vector((1.42, 0.26, rz))
            s_verts.append((bm_sail.verts.new(p0), bm_sail.verts.new(p1), bm_sail.verts.new(p2)))
        for sz in range(segs_z):
            for ci in (0, 1):
                bm_sail.faces.new((s_verts[sz][ci], s_verts[sz][ci + 1], s_verts[sz + 1][ci + 1], s_verts[sz + 1][ci]))

    link_mesh("Windmill_Stone", bm_stone, M["stone"], root, 0.25, bevel_w=0.03)
    link_mesh("Windmill_Wall", bm_wall, M["stucco_cream"], root, 0.30)
    link_mesh("Windmill_Cap", bm_roof, M["roof_tiles"], root, 0.35)
    link_mesh("Windmill_Wood", bm_wood, M["mahogany"], root, 0.45)
    link_mesh("Windmill_Glow", bm_glow, M["window_glow"], root, smooth=False)
    link_mesh("Windmill_Finial", bm_copper, M["copper_green"], root)
    link_mesh("WindmillBlades_Spars", bm_spar, M["mahogany"], hub, 0.5)
    sails_obj = link_mesh("WindmillBlades_Sails", bm_sail, M["sail"], hub, 0.6)
    sol = sails_obj.modifiers.new(name="Solidify", type="SOLIDIFY")
    sol.thickness = 0.025
    sol.offset = 0.0
    export_asset("windmill")


# ---------------------------------------------------------------------------
# 5. Serene 26m Sculpted Humpback Cloud-Sea Whale (云鲸) + WhaleTail Pivot
# ---------------------------------------------------------------------------
def build_sky_whale(tex):
    clear_scene()
    M = build_shared_mats(tex)
    root = new_empty("SkyWhaleRoot")

    bm_body = bmesh.new()
    bm_eye = bmesh.new()
    uv_layer = bm_body.loops.layers.uv.verify()

    # 22 longitudinal sections: broad rounded humpback snout (+11.8) -> graceful peduncle (-9.8)
    # Format: (y, rx_half_width, rz_top, rz_bot, z_center, throat_pleat_strength, dorsal_ridge)
    sections = [
        (11.80, 0.96, 0.56, 0.42, 0.18, 0.05, 0.00),
        (11.35, 1.85, 0.88, 0.88, 0.16, 0.25, 0.00),
        (10.65, 2.48, 1.18, 1.48, 0.12, 0.55, 0.00),
        (9.65,  2.88, 1.42, 1.98, 0.08, 0.85, 0.00),
        (8.45,  3.12, 1.66, 2.34, 0.05, 1.00, 0.00),
        (7.10,  3.24, 1.88, 2.52, 0.06, 1.00, 0.02),
        (5.60,  3.28, 2.08, 2.50, 0.10, 1.00, 0.04),
        (4.05,  3.20, 2.22, 2.38, 0.14, 0.88, 0.06),
        (2.45,  3.00, 2.26, 2.18, 0.18, 0.65, 0.10),
        (0.85,  2.72, 2.18, 1.96, 0.18, 0.40, 0.16),
        (-0.75, 2.38, 2.00, 1.72, 0.16, 0.16, 0.28),
        (-2.20, 2.02, 1.82, 1.48, 0.12, 0.04, 0.88),  # iconic swept humpback dorsal fin
        (-3.20, 1.76, 1.64, 1.28, 0.08, 0.00, 1.24),
        (-4.15, 1.50, 1.44, 1.10, 0.04, 0.00, 0.48),
        (-5.20, 1.26, 1.24, 0.94, 0.00, 0.00, 0.18),
        (-6.25, 1.04, 1.05, 0.80, -0.02, 0.00, 0.14),
        (-7.30, 0.84, 0.88, 0.68, -0.04, 0.00, 0.12),
        (-8.25, 0.68, 0.74, 0.56, -0.04, 0.00, 0.08),
        (-9.10, 0.54, 0.60, 0.46, -0.04, 0.00, 0.04),
        (-9.80, 0.44, 0.46, 0.36, -0.03, 0.00, 0.00),
    ]

    seg_ring = 32
    rings = []
    for j, (y, rx, rz_top, rz_bot, zc, pleat_k, dorsal_k) in enumerate(sections):
        ring = []
        arch_z = math.sin((y + 9.8) / 21.6 * math.pi) * 0.28
        for i in range(seg_ring):
            a = 2.0 * math.pi * i / seg_ring  # 0=+X, pi/2=top (+Z), 3pi/2=belly (-Z)
            ca, sa = math.cos(a), math.sin(a)
            rz = rz_top if sa >= 0 else rz_bot
            # Broad bulbous humpback rostrum top + fuller lower throat/jaw pouch
            jaw_flare = 1.0
            if y > 4.5 and sa < -0.05:
                jaw_flare = 1.0 + 0.08 * min(1.0, (y - 4.5) / 6.0)
            px = ca * rx * jaw_flare
            pz = zc + arch_z + sa * rz
            # Distinct gentle upward-curved mouthline crease wrapping snout
            if 5.2 < y < 11.65 and -0.22 < sa < 0.08:
                crease = math.exp(-((sa + 0.03) / 0.065) ** 2) * min(1.0, (y - 5.2) / 2.2)
                px *= (1.0 - 0.09 * crease)
                pz -= 0.06 * crease
            # 16 deep geometric ventral throat pleats under throat & chest
            if sa < -0.15 and pleat_k > 0.01:
                belly_w = min(1.0, (-sa - 0.15) / 0.42)
                pleat_wave = math.cos(ca * 16.0 * math.pi * 0.5) * 0.085 * pleat_k * belly_w
                pz -= pleat_wave
                px *= (1.0 + pleat_wave * 0.06)
            # Pronounced curved humpback dorsal ridge & fin
            if sa > 0.72 and dorsal_k > 0.01:
                fin_w = ((sa - 0.72) / 0.28) ** 2.6
                pz += dorsal_k * fin_w
                px *= (1.0 - min(0.72, dorsal_k * 0.48 * fin_w))
            ring.append(bm_body.verts.new((px, y, pz)))
        rings.append(ring)

    n_sec = len(rings)
    for j in range(n_sec - 1):
        u0, u1 = j / (n_sec - 1), (j + 1) / (n_sec - 1)
        for i in range(seg_ring):
            ni = (i + 1) % seg_ring
            f = bm_body.faces.new((rings[j][i], rings[j][ni], rings[j + 1][ni], rings[j + 1][i]))
            for loop, (ii, uu) in zip(f.loops, ((i, u0), (ni, u0), (ni, u1), (i, u1))):
                ang = 2.0 * math.pi * ii / seg_ring
                v_skin = 0.5 + 0.45 * math.sin(ang)
                loop[uv_layer].uv = (uu * 2.0, v_skin)

    # Rounded bulbous nose dome cap (NOT a sharp point!)
    nose_ctr = bm_body.verts.new((0.0, 12.15, 0.18))
    for i in range(seg_ring):
        ni = (i + 1) % seg_ring
        f = bm_body.faces.new((nose_ctr, rings[0][ni], rings[0][i]))
        for loop in f.loops:
            loop[uv_layer].uv = (0.0, 0.50)
    tail_ctr = bm_body.verts.new((0.0, -9.92, -0.03))
    for i in range(seg_ring):
        ni = (i + 1) % seg_ring
        f = bm_body.faces.new((tail_ctr, rings[-1][i], rings[-1][ni]))
        for loop in f.loops:
            loop[uv_layer].uv = (2.0, 0.50)

    # Subtle authentic humpback rostrum tubercles (organic knobs along snout & jaw)
    for ty, tx, tz, rad in (
        (11.3, 0.0, 0.72, 0.10), (10.5, 0.0, 1.02, 0.11), (9.6, 0.0, 1.28, 0.10),
        (10.8, 0.58, 0.80, 0.085), (9.8, 0.85, 1.12, 0.09), (8.7, 1.02, 1.38, 0.09),
        (10.8, -0.58, 0.80, 0.085), (9.8, -0.85, 1.12, 0.09), (8.7, -1.02, 1.38, 0.09),
        (11.1, 0.42, -0.08, 0.075), (11.1, -0.42, -0.08, 0.075),
    ):
        bmesh.ops.create_uvsphere(
            bm_body, u_segments=8, v_segments=6, radius=rad,
            matrix=Matrix.Translation((tx, ty, tz)) @ Matrix.Diagonal((1.0, 1.35, 0.72, 1.0))
        )

    # Sweeping wing-like pectoral flippers (±10.5m span, 14 cambered airfoil sections, scalloped leading edge!)
    for sx in (-1.0, 1.0):
        flip_secs = 14
        f_rings = []
        for s in range(flip_secs):
            t = s / (flip_secs - 1)
            # Sweeps smoothly outward, gracefully arched back & slightly downward
            fx = sx * (2.68 + t * 7.82)
            fy = 4.65 - (t ** 1.38) * 5.85
            fz = -0.78 - math.sin(t * math.pi * 0.82) * 1.15 + (t ** 2.2) * 0.45
            chord = (1.58 * (1.0 - t * 0.84)) * (1.0 + 0.18 * math.sin(t * math.pi))
            thick = 0.34 * (1.0 - t * 0.86)
            bank = -0.18 + 0.28 * t
            ring = []
            seg_af = 12
            for k in range(seg_af):
                u_a = 2.0 * math.pi * k / seg_af
                # Cambered airfoil: plump rounded leading edge (+cos), razor-tapered trailing edge (-cos)
                cl = math.cos(u_a)
                sl = math.sin(u_a)
                scallop = 1.0
                if cl > 0.35 and 0.12 < t < 0.90:
                    scallop = 1.0 + 0.14 * (0.5 + 0.5 * math.sin(t * 26.0)) * (cl - 0.35)
                local_y = cl * chord * scallop
                local_z = sl * thick * (1.0 - 0.38 * (1.0 - cl) * 0.5) + (1.0 - cl * cl) * 0.05 * chord
                # Twist gently along wingtip
                ry = local_y * math.cos(bank) - local_z * math.sin(bank)
                rz = local_y * math.sin(bank) + local_z * math.cos(bank)
                ring.append(bm_body.verts.new((fx, fy + ry, fz + rz)))
            f_rings.append(ring)
        for j in range(len(f_rings) - 1):
            for i in range(12):
                ni = (i + 1) % 12
                verts = (f_rings[j][i], f_rings[j][ni], f_rings[j + 1][ni], f_rings[j + 1][i])
                f = bm_body.faces.new(verts if sx > 0 else verts[::-1])
                for loop in f.loops:
                    loop[uv_layer].uv = (0.5 + (j / flip_secs) * 0.9, 0.24 + 0.35 * (loop.vert.co.z > -1.0))
        f_tip = bm_body.faces.new(f_rings[-1] if sx > 0 else f_rings[-1][::-1])
        for loop in f_tip.loops:
            loop[uv_layer].uv = (1.4, 0.32)

    # Dark serene whale eyes recessed gently beneath brow ridge
    for sx in (-1.0, 1.0):
        bmesh.ops.create_uvsphere(
            bm_eye, u_segments=12, v_segments=8, radius=0.14,
            matrix=Matrix.Translation((sx * 2.72, 6.75, -0.02))
        )

    # Seamless articulated crescent tail flukes (±6.8m span, deeply scalloped trailing notch!) under WhaleTail
    tail = new_empty("WhaleTail", (0, -9.5, -0.04), root)
    bm_tail = bmesh.new()
    t_uv = bm_tail.loops.layers.uv.verify()
    for sx in (-1.0, 1.0):
        fl_secs = 12
        tr = []
        for s in range(fl_secs):
            t = s / (fl_secs - 1)
            fx = sx * (0.04 + t * 6.76)
            # Swept crescent curve with graceful trailing notch at center (t~0) and swept-back tips
            fy = -0.30 - (t ** 1.25) * 3.85
            fz = 0.06 * math.sin(t * math.pi)
            chord = 1.65 * (1.0 - t * 0.85) * (0.72 + 0.48 * math.sin(t * math.pi * 0.72))
            thick = 0.28 * (1.0 - t * 0.90)
            ring = []
            for k in range(12):
                a = 2.0 * math.pi * k / 12
                cl, sl = math.cos(a), math.sin(a)
                # Subtle organic trailing edge undulation
                trail_wave = 0.0
                if cl < -0.25 and 0.15 < t < 0.92:
                    trail_wave = 0.16 * math.sin(t * 20.0) * (-cl - 0.25)
                ring.append(bm_tail.verts.new((fx, fy + cl * chord + trail_wave, fz + sl * thick)))
            tr.append(ring)
        for j in range(len(tr) - 1):
            for i in range(12):
                ni = (i + 1) % 12
                vs = (tr[j][i], tr[j][ni], tr[j + 1][ni], tr[j + 1][i])
                f = bm_tail.faces.new(vs if sx > 0 else vs[::-1])
                for loop in f.loops:
                    loop[t_uv].uv = (1.6 + (j / fl_secs) * 0.4, 0.36 + 0.25 * (loop.vert.co.z > 0))
        f_end = bm_tail.faces.new(tr[-1] if sx > 0 else tr[-1][::-1])
        for loop in f_end.loops:
            loop[t_uv].uv = (2.0, 0.40)

    body_obj = link_mesh("SkyWhale_Body", bm_body, M["whale"], root, uv_mode="preserve", do_ao=False)
    sub_b = body_obj.modifiers.new(name="Subsurf", type="SUBSURF")
    sub_b.levels = 1
    sub_b.render_levels = 2

    link_mesh("SkyWhale_Eyes", bm_eye, M["dark_eye"], root, do_ao=False)

    fluke_obj = link_mesh("WhaleTail_Flukes", bm_tail, M["whale"], tail, uv_mode="preserve", do_ao=False)
    sub_f = fluke_obj.modifiers.new(name="Subsurf", type="SUBSURF")
    sub_f.levels = 1
    sub_f.render_levels = 2

    export_asset("sky_whale")


# ---------------------------------------------------------------------------
# 6. Vintage 16-Gore Ghibli Hot Air Balloon + Wicker Basket
# ---------------------------------------------------------------------------
def build_balloon(tex):
    clear_scene()
    M = build_shared_mats(tex)
    root = new_empty("BalloonRoot")

    bm_env = bmesh.new()
    bm_wick = bmesh.new()
    bm_brass = bmesh.new()
    bm_iron = bmesh.new()
    bm_flame = bmesh.new()

    # Woven beveled wicker basket (resting on Z = 0)
    add_box(bm_wick, 0, 0, 0.62, 1.52, 1.52, 1.24)
    # Leather/brass upper rim collar
    for sx, sy, w, d in ((0, 0.76, 1.62, 0.12), (0, -0.76, 1.62, 0.12), (0.76, 0, 0.12, 1.62), (-0.76, 0, 0.12, 1.62)):
        add_box(bm_brass, sx, sy, 1.26, w, d, 0.10)
    # Suspension cables & burner frame
    for sx in (-0.68, 0.68):
        for sy in (-0.68, 0.68):
            add_tube(bm_iron, [Vector((sx, sy, 1.26)), Vector((sx * 1.15, sy * 1.15, 3.25))], 0.025, seg=5)
    add_cyl(bm_brass, 0, 0, 2.38, 0.34, 0.24, seg=12)
    bmesh.ops.create_uvsphere(bm_flame, u_segments=10, v_segments=8, radius=0.38,
                              matrix=Matrix.Translation((0, 0, 2.86)) @ Matrix.Diagonal((0.8, 0.8, 1.55, 1.0)))

    # Smooth scalloped 16-gore teardrop envelope (Z = 3.25 .. 12.2, max R = 3.9m)
    prof = [
        (0.95, 3.25), (1.45, 4.15), (2.45, 5.25), (3.45, 6.65),
        (3.88, 8.05), (3.65, 9.45), (2.92, 10.65), (1.82, 11.55), (0.55, 12.05), (0.08, 12.18)
    ]
    seg_g = 24
    uv_layer = bm_env.loops.layers.uv.verify()
    rings = []
    for rad, z in prof:
        ring = []
        for i in range(seg_g):
            a = 2.0 * math.pi * i / seg_g
            # Gentle scalloped puff between 12 gores
            scallop = 1.0 + 0.032 * abs(math.sin(a * 8.0))
            ring.append(bm_env.verts.new((math.cos(a) * rad * scallop, math.sin(a) * rad * scallop, z)))
        rings.append(ring)
    for j in range(len(rings) - 1):
        v0, v1 = j / (len(rings) - 1), (j + 1) / (len(rings) - 1)
        for i in range(seg_g):
            ni = (i + 1) % seg_g
            f = bm_env.faces.new((rings[j][i], rings[j][ni], rings[j + 1][ni], rings[j + 1][i]))
            u0, u1 = i / seg_g, (i + 1) / seg_g
            for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                loop[uv_layer].uv = uv
    bm_env.faces.new(rings[-1])

    link_mesh("Balloon_Envelope", bm_env, M["balloon"], root, uv_mode="preserve")
    link_mesh("Balloon_Basket", bm_wick, M["wicker"], root, 1.4, bevel_w=0.05)
    link_mesh("Balloon_Brass", bm_brass, M["brass"], root)
    link_mesh("Balloon_Rigging", bm_iron, M["iron"], root)
    link_mesh("Balloon_Flame", bm_flame, M["burner_glow"], root)
    export_asset("balloon")


def main():
    print("=== Generating complete 22-set PBR texture library ===")
    tex = pbr_textures.generate_all(TEX_DIR)
    build_station(tex)
    build_lighthouse(tex)
    build_town_houses(tex)
    build_windmill(tex)
    build_sky_whale(tex)
    build_balloon(tex)
    # Remove any .blend1 backups
    for f in os.listdir(BLEND_DIR):
        if f.endswith(".blend1"):
            os.remove(os.path.join(BLEND_DIR, f))
    total_mb = sum(os.path.getsize(os.path.join(MODEL_DIR, f)) for f in os.listdir(MODEL_DIR) if f.endswith(".glb")) / (1024 * 1024)
    print(f"=== ALL 7 GLB MODELS READY! Total combined raw GLB size: {total_mb:.2f} MB ===")


if __name__ == "__main__":
    main()
