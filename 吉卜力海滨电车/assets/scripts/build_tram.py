"""
Hero Ghibli Coastal Tram ("潮光号 · 07 / Saltlight Line") generator for Blender 4.0.2.

Builds a richly sculpted, warmly beveled, hollow-interior vintage coastal tram with:
  - 100% procedural PBR + tangent-space normal + ORM maps (packed into .blend & .glb)
  - True recessed arched window openings, curved bullnose body, clerestory roof
  - Articulated bogies with flanged lathe-turned wheels, leaf & coil springs
  - Detailed warm wooden interior (oak planks, velvet pleated benches, brass stanchions
    & leather straps, milk-glass pendant lamps, driver throttle console, sleeping calico cat)
  - Clean named hierarchy compatible with Three.js animation (Bogie_*, Wheel_*, Door_*)

Axis convention:
  Blender X-right, Y-forward (+Y = front), Z-up (Z = 0 = top of rail)
  -> glTF 2.0 (export_yup=True) maps to: Three.js X-right, -Z forward, Y-up (Y = 0 = top of rail)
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
BLEND_OUT = os.path.join(ASSETS_DIR, "blend", "tram.blend")
GLB_OUT = os.path.join(ASSETS_DIR, "models", "tram.glb")


def _resolve_tex(filename):
    p = os.path.join(PERSIST_TEX_DIR, filename)
    if os.path.exists(p):
        return p
    return os.path.join(TEX_DIR, filename)


# ---------------------------------------------------------------------------
# Scene Reset & Collection Helpers
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if not bpy.context.scene.collection:
        col = bpy.data.collections.new("SceneCollection")
        bpy.context.scene.collection.children.link(col)


def new_empty(name, loc=(0, 0, 0), parent=None):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_size = 0.2
    obj.location = loc
    bpy.context.scene.collection.objects.link(obj)
    if parent:
        obj.parent = parent
    return obj


def bake_vertex_ao(bm, strength=0.28):
    col_layer = bm.loops.layers.color.verify()
    zs = [v.co.z for v in bm.verts]
    if not zs:
        return
    z_min, z_max = min(zs), max(zs)
    span = max(z_max - z_min, 0.4)
    for face in bm.faces:
        down_ao = 1.0 - max(0.0, -face.normal.z) * 0.22 * (strength / 0.28)
        for loop in face.loops:
            v = loop.vert
            h_rel = max(0.0, (v.co.z - z_min) / min(span * 0.45, 0.9))
            g_ao = (1.0 - strength * 0.48) + strength * 0.48 * min(1.0, h_rel)
            conc = 0.0
            for e in v.link_edges:
                if len(e.link_faces) == 2:
                    ang = e.calc_face_angle_signed(0.0)
                    if ang < -0.25:
                        conc += min(0.26, -ang * 0.14)
            w_var = 0.95 + 0.06 * math.sin(v.co.x * 1.1 + v.co.y * 0.72 + v.co.z * 0.85)
            ao = max(0.62, min(1.02, g_ao * down_ao * (1.0 - min(0.26, conc)) * w_var))
            loop[col_layer] = (ao, ao * 0.99, ao * 0.97, 1.0)


def link_mesh(name, bm, mat=None, parent=None, smooth=True, uv_scale=1.0, uv_mode="box", bevel_w=0.0, bevel_seg=2):
    """Create object from bmesh with real-world UVs, optional bevel, and smooth normals."""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if uv_mode != "preserve":
        apply_uvs(bm, scale=uv_scale, mode=uv_mode)
    if uv_mode != "preserve" and mat is not None and not any(k in mat.name for k in ("Glow", "Glass", "Clerestory", "Signboard", "Number", "Gauge")):
        bake_vertex_ao(bm, strength=0.28)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth = True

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
        mod.harden_normals = False

    return obj


def apply_uvs(bm, scale=1.0, mode="box"):
    """Assign clean real-world-scale UVs so PBR textures have uniform density and valid tangents."""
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
    elif mode == "cyl_y":
        for face in bm.faces:
            for loop in face.loops:
                co = loop.vert.co
                ang = math.atan2(co.z, co.x)
                loop[uv_layer].uv = ((ang / (2.0 * math.pi) + 0.5) * scale, co.y * scale)
    elif mode == "cyl_z":
        for face in bm.faces:
            for loop in face.loops:
                co = loop.vert.co
                ang = math.atan2(co.y, co.x)
                loop[uv_layer].uv = ((ang / (2.0 * math.pi) + 0.5) * scale, co.z * scale)
    elif mode == "planar_xy":
        xs = [v.co.x for v in bm.verts]
        ys = [v.co.y for v in bm.verts]
        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(ys), max(ys)
        dx = max(xmax - xmin, 1e-5)
        dy = max(ymax - ymin, 1e-5)
        for face in bm.faces:
            for loop in face.loops:
                co = loop.vert.co
                loop[uv_layer].uv = ((co.x - xmin) / dx, (co.y - ymin) / dy)


# ---------------------------------------------------------------------------
# Material Factory (Blender 4.0.2 + glTF 2.0 ORM/Normal/Occlusion Ready)
# ---------------------------------------------------------------------------
def _load_img(path, colorspace="sRGB"):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = colorspace
    img.pack()
    return img


def _ensure_gltf_settings_group():
    name = "glTF Material Output"
    if name in bpy.data.node_groups:
        return bpy.data.node_groups[name]
    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return ng


def make_pbr_mat(name, paths, normal_strength=0.95, coat_weight=0.0, coat_rough=0.15,
                 rough_scale=1.0, emission_color=None, emission_strength=0.0,
                 alpha=1.0, specular=0.5, tint=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (260, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Base color
    tex_c = nt.nodes.new("ShaderNodeTexImage")
    tex_c.location = (-400, 260)
    tex_c.image = _load_img(paths["albedo"], "sRGB")
    if tint is not None:
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        mix.inputs[7].default_value = (*tint, 1.0)
        mix.location = (-60, 260)
        nt.links.new(tex_c.outputs["Color"], mix.inputs[6])
        nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    else:
        nt.links.new(tex_c.outputs["Color"], bsdf.inputs["Base Color"])

    # ORM (R=AO, G=Roughness, B=Metallic)
    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.location = (-400, -40)
    tex_orm.image = _load_img(paths["orm"], "Non-Color")
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-120, -40)
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])

    if abs(rough_scale - 1.0) > 1e-3:
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.use_clamp = True
        mul.inputs[1].default_value = rough_scale
        mul.location = (60, -40)
        nt.links.new(sep.outputs["Green"], mul.inputs[0])
        nt.links.new(mul.outputs["Value"], bsdf.inputs["Roughness"])
    else:
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])

    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    # Connect AO to glTF Material Output so exporter embeds occlusionTexture in ORM
    gltf_out = nt.nodes.new("ShaderNodeGroup")
    gltf_out.node_tree = _ensure_gltf_settings_group()
    gltf_out.location = (260, -340)
    nt.links.new(sep.outputs["Red"], gltf_out.inputs["Occlusion"])

    # Normal map
    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.location = (-400, -340)
    tex_n.image = _load_img(paths["normal"], "Non-Color")
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (-100, -340)
    nmap.space = "TANGENT"
    nmap.inputs["Strength"].default_value = normal_strength
    nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    # Coat / Specular / Emission / Alpha (Blender 4.0 sockets)
    bsdf.inputs["Specular IOR Level"].default_value = specular
    if coat_weight > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat_weight
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
    if emission_color is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission_color, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND"

    return mat


def make_image_mat(name, path, roughness=0.42, metallic=0.04, emission_strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-360, 120)
    tex.image = _load_img(path, "sRGB")
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission_strength > 0.0:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def make_simple_mat(name, color, roughness=0.4, metallic=0.0, emission_color=None, emission_strength=0.0, alpha=1.0):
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


def build_materials(tex_paths):
    M = {}
    M["enamel"] = make_pbr_mat(
        "Mat_EnamelGreen", tex_paths["enamel_green"],
        normal_strength=1.0, coat_weight=0.55, coat_rough=0.14, specular=0.6
    )
    M["cream"] = make_pbr_mat(
        "Mat_CreamWood", tex_paths["cream_wood"],
        normal_strength=0.9, coat_weight=0.18, coat_rough=0.28
    )
    M["oak"] = make_pbr_mat(
        "Mat_OakWood", tex_paths["oak_wood"],
        normal_strength=1.1, coat_weight=0.15, coat_rough=0.35
    )
    M["mahogany"] = make_pbr_mat(
        "Mat_MahoganyTrim", tex_paths["mahogany_trim"],
        normal_strength=0.85, coat_weight=0.38, coat_rough=0.22
    )
    M["brass"] = make_pbr_mat(
        "Mat_AntiqueBrass", tex_paths["antique_brass"],
        normal_strength=0.65, specular=0.85
    )
    M["copper"] = make_pbr_mat(
        "Mat_CopperTrim", tex_paths["antique_brass"],
        normal_strength=0.65, tint=(0.95, 0.62, 0.44), specular=0.8
    )
    M["roof_terra"] = make_pbr_mat(
        "Mat_RoofTerracotta", tex_paths["roof_terracotta"],
        normal_strength=1.25
    )
    M["iron"] = make_pbr_mat(
        "Mat_CastIron", tex_paths["iron_bogie"],
        normal_strength=1.05
    )
    M["velvet"] = make_pbr_mat(
        "Mat_VelvetSeat", tex_paths["velvet_seat"],
        normal_strength=1.15, specular=0.25
    )
    M["cushion_sage"] = make_pbr_mat(
        "Mat_CushionSage", tex_paths["velvet_seat"],
        normal_strength=0.95, tint=(0.55, 0.88, 0.68), specular=0.2
    )
    M["leather"] = make_pbr_mat(
        "Mat_LeatherSaddle", tex_paths["leather_luggage"],
        normal_strength=1.05, coat_weight=0.12, coat_rough=0.38
    )
    M["leather_dark"] = make_pbr_mat(
        "Mat_LeatherDark", tex_paths["leather_luggage"],
        normal_strength=1.05, tint=(0.68, 0.56, 0.52), coat_weight=0.15, coat_rough=0.32
    )
    M["leather_tan"] = make_pbr_mat(
        "Mat_LeatherTan", tex_paths["leather_luggage"],
        normal_strength=1.0, tint=(1.0, 0.92, 0.72), coat_weight=0.10, coat_rough=0.40
    )
    M["wicker"] = make_pbr_mat(
        "Mat_Wicker", tex_paths["wicker"], normal_strength=1.35
    )
    M["cat"] = make_pbr_mat(
        "Mat_CalicoCat", tex_paths["cat_coat"], normal_strength=0.75
    )
    M["clay"] = make_pbr_mat(
        "Mat_ClayPot", tex_paths["clay_pot"], normal_strength=0.9
    )
    M["leaf"] = make_pbr_mat(
        "Mat_CoastalLeaf", tex_paths["coastal_leaf"], normal_strength=0.85, coat_weight=0.12
    )
    M["glass"] = make_simple_mat(
        "Mat_TramGlass", (0.72, 0.87, 0.94), roughness=0.06, metallic=0.12, alpha=0.20
    )
    M["lamp_glow"] = make_simple_mat(
        "Mat_WarmLampGlow", (1.0, 0.93, 0.72), roughness=0.18,
        emission_color=(1.0, 0.78, 0.36), emission_strength=3.6
    )
    M["headlight_glow"] = make_simple_mat(
        "Mat_HeadlightGlow", (1.0, 0.96, 0.84), roughness=0.08,
        emission_color=(1.0, 0.86, 0.54), emission_strength=4.5
    )
    M["clerestory_glow"] = make_simple_mat(
        "Mat_ClerestoryGlass", (0.95, 0.72, 0.36), roughness=0.35,
        emission_color=(1.0, 0.68, 0.24), emission_strength=0.65, alpha=0.88
    )
    M["tail_glow"] = make_simple_mat(
        "Mat_TailRedGlow", (0.95, 0.22, 0.14), roughness=0.15,
        emission_color=(1.0, 0.18, 0.08), emission_strength=3.0
    )
    M["porcelain"] = make_simple_mat("Mat_Porcelain", (0.93, 0.90, 0.84), roughness=0.16, metallic=0.02)
    M["blossom_cream"] = make_simple_mat("Mat_BlossomCream", (0.98, 0.90, 0.82), roughness=0.55)
    M["blossom_pink"] = make_simple_mat("Mat_BlossomPink", (0.92, 0.56, 0.62), roughness=0.55)
    M["flower_center"] = make_simple_mat("Mat_FlowerCenter", (0.95, 0.74, 0.22), roughness=0.6)
    M["soil"] = make_simple_mat("Mat_Soil", (0.24, 0.16, 0.11), roughness=0.95)
    M["paper"] = make_simple_mat("Mat_Paper", (0.95, 0.90, 0.78), roughness=0.82)
    M["steel_rail"] = make_simple_mat("Mat_WheelSteel", (0.34, 0.38, 0.42), roughness=0.34, metallic=0.86)
    M["reflector"] = make_simple_mat("Mat_ReflectorSilver", (0.94, 0.95, 0.96), roughness=0.06, metallic=0.98)
    M["wisteria_lavender"] = make_simple_mat("Mat_WisteriaLavender", (0.72, 0.62, 0.88), roughness=0.48)
    M["wisteria_blush"] = make_simple_mat("Mat_WisteriaBlush", (0.94, 0.70, 0.76), roughness=0.48)
    M["wisteria_cream"] = make_simple_mat("Mat_WisteriaCream", (0.98, 0.93, 0.84), roughness=0.48)
    M["furin_glass"] = make_simple_mat("Mat_FurinGlass", (0.68, 0.90, 0.96), roughness=0.05, metallic=0.05, alpha=0.34)
    M["cat_dark"] = make_simple_mat("Mat_CatNose", (0.24, 0.15, 0.12), roughness=0.45)

    # Crisp signage textures (persistent repo textures preferred)
    sign_path = _resolve_tex("signboard.png")
    if os.path.exists(sign_path):
        M["signboard"] = make_image_mat("Mat_Signboard", sign_path, roughness=0.32, emission_strength=0.22)
    else:
        M["signboard"] = M["cream"]

    num_path = _resolve_tex("numberplate_07.png")
    if os.path.exists(num_path):
        M["number07"] = make_image_mat("Mat_NumberPlate07", num_path, roughness=0.28, metallic=0.12)
    else:
        M["number07"] = M["brass"]

    gauge_path = _resolve_tex("gauge_dial.png")
    if os.path.exists(gauge_path):
        M["gauge"] = make_image_mat("Mat_GaugeDial", gauge_path, roughness=0.24, emission_strength=0.05)
    else:
        M["gauge"] = M["cream"]

    return M


# ---------------------------------------------------------------------------
# Geometry Helpers (Rounded Profiles, Lathes, Sweeps, Extrusions)
# ---------------------------------------------------------------------------
def rounded_rect_pts(half_w, half_l, radius, corner_seg=6):
    r = min(radius, half_w * 0.95, half_l * 0.95)
    pts = []
    corners = [
        (half_w - r, half_l - r, 0.0, math.pi * 0.5),
        (-half_w + r, half_l - r, math.pi * 0.5, math.pi),
        (-half_w + r, -half_l + r, math.pi, math.pi * 1.5),
        (half_w - r, -half_l + r, math.pi * 1.5, math.pi * 2.0),
    ]
    for cx, cy, a0, a1 in corners:
        for i in range(corner_seg + 1):
            a = a0 + (a1 - a0) * (i / corner_seg)
            pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    return pts


def add_box(bm, cx, cy, cz, sx, sy, sz, rot=(0, 0, 0)):
    mat = Matrix.Translation((cx, cy, cz)) @ Euler(rot, "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((sx, sy, sz, 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=mat)


def add_cyl(bm, cx, cy, cz, r, length, seg=18, axis="Z", cap=True):
    rot = Matrix.Identity(4)
    if axis == "X":
        rot = Matrix.Rotation(math.pi / 2, 4, "Y")
    elif axis == "Y":
        rot = Matrix.Rotation(math.pi / 2, 4, "X")
    mat = Matrix.Translation((cx, cy, cz)) @ rot
    bmesh.ops.create_cone(
        bm, cap_ends=cap, cap_tris=False, segments=seg,
        radius1=r, radius2=r, depth=length, matrix=mat
    )


def add_cone(bm, cx, cy, cz, r1, r2, length, seg=18, axis="Z", cap=True):
    rot = Matrix.Identity(4)
    if axis == "X":
        rot = Matrix.Rotation(math.pi / 2, 4, "Y")
    elif axis == "Y":
        rot = Matrix.Rotation(math.pi / 2, 4, "X")
    mat = Matrix.Translation((cx, cy, cz)) @ rot
    bmesh.ops.create_cone(
        bm, cap_ends=cap, cap_tris=False, segments=seg,
        radius1=r1, radius2=r2, depth=length, matrix=mat
    )


def add_lathe_x(bm, profile_ry, seg=28, center=(0, 0, 0)):
    """Revolve profile [(radius, x_offset), ...] around the X axis."""
    cx, cy, cz = center
    rings = []
    for r, xoff in profile_ry:
        ring = []
        for i in range(seg):
            a = 2.0 * math.pi * i / seg
            ring.append(bm.verts.new((cx + xoff, cy + math.cos(a) * r, cz + math.sin(a) * r)))
        rings.append(ring)
    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        for i in range(seg):
            ni = (i + 1) % seg
            bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
    # Cap ends if radius > 0
    if profile_ry[0][0] > 1e-4:
        bm.faces.new(rings[0][::-1])
    if profile_ry[-1][0] > 1e-4:
        bm.faces.new(rings[-1])


def add_lathe_z(bm, profile_rz, seg=24, center=(0, 0, 0)):
    """Revolve profile [(radius, z_offset), ...] around the Z axis."""
    cx, cy, cz = center
    rings = []
    for r, zoff in profile_rz:
        ring = []
        for i in range(seg):
            a = 2.0 * math.pi * i / seg
            ring.append(bm.verts.new((cx + math.cos(a) * r, cy + math.sin(a) * r, cz + zoff)))
        rings.append(ring)
    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        for i in range(seg):
            ni = (i + 1) % seg
            bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
    if profile_rz[0][0] > 1e-4:
        bm.faces.new(rings[0][::-1])
    if profile_rz[-1][0] > 1e-4:
        bm.faces.new(rings[-1])


def add_tube_along_points(bm, pts, r, seg=10, closed=False):
    """Sweep a circular cross-section along a polyline of 3D Vector points."""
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
        binorm = t.cross(up).normalized()
        norm = binorm.cross(t).normalized()
        ring = []
        for s in range(seg):
            a = 2.0 * math.pi * s / seg
            off = norm * (math.cos(a) * r) + binorm * (math.sin(a) * r)
            ring.append(bm.verts.new(p + off))
        rings.append(ring)
    count = n if closed else n - 1
    for i in range(count):
        r0, r1 = rings[i], rings[(i + 1) % n]
        for s in range(seg):
            ns = (s + 1) % seg
            bm.faces.new((r0[s], r0[ns], r1[ns], r1[s]))
    if not closed:
        bm.faces.new(rings[0][::-1])
        bm.faces.new(rings[-1])


def add_extruded_ring_shell(bm, outer_pts, inner_pts, z0, z1):
    """Create a hollow extruded wall shell from matched outer and inner 2D loops."""
    n = len(outer_pts)
    ob = [bm.verts.new((x, y, z0)) for x, y in outer_pts]
    ot = [bm.verts.new((x, y, z1)) for x, y in outer_pts]
    ib = [bm.verts.new((x, y, z0)) for x, y in inner_pts]
    it = [bm.verts.new((x, y, z1)) for x, y in inner_pts]
    for i in range(n):
        ni = (i + 1) % n
        bm.faces.new((ob[i], ob[ni], ot[ni], ot[i]))
        bm.faces.new((ib[ni], ib[i], it[i], it[ni]))
        bm.faces.new((ot[i], ot[ni], it[ni], it[i]))
        bm.faces.new((ob[ni], ob[i], ib[i], ib[ni]))


def add_extruded_solid_z(bm, pts_2d, z0, z1):
    """Extrude a closed 2D polygon cleanly from z0 to z1."""
    b = [bm.verts.new((x, y, z0)) for x, y in pts_2d]
    t = [bm.verts.new((x, y, z1)) for x, y in pts_2d]
    n = len(pts_2d)
    for i in range(n):
        ni = (i + 1) % n
        bm.faces.new((b[i], b[ni], t[ni], t[i]))
    bm.faces.new(b[::-1])
    bm.faces.new(t)


def add_arch_frame_window_x(bm_frame, bm_glass, bm_transom, x_center, y_center, w_y, z_sill, z_top, arch_h, depth=0.14):
    """Add a recessed mahogany arched window frame with sill, upper transom, mullion, and clear glass."""
    hw = w_y * 0.5
    thick = 0.048
    # Protruding exterior + interior mahogany sill
    add_box(bm_frame, x_center, y_center, z_sill + 0.025, depth + 0.08, w_y + 0.10, 0.055)
    # Left & right vertical jambs
    h_vert = z_top - z_sill - arch_h
    add_box(bm_frame, x_center, y_center - hw + thick * 0.5, z_sill + 0.05 + h_vert * 0.5, depth, thick, h_vert)
    add_box(bm_frame, x_center, y_center + hw - thick * 0.5, z_sill + 0.05 + h_vert * 0.5, depth, thick, h_vert)
    # Transom horizontal bar separating clear pane and amber transom arch
    z_bar = z_top - arch_h - 0.02
    add_box(bm_frame, x_center, y_center, z_bar, depth * 0.92, w_y - 0.04, 0.038)
    # Center vertical slim mullion
    add_box(bm_frame, x_center, y_center, (z_sill + 0.05 + z_bar) * 0.5, depth * 0.45, 0.022, z_bar - z_sill - 0.05)

    # Smooth curved arch top frame
    arch_pts = []
    segs = 12
    for i in range(segs + 1):
        t = i / segs
        ang = math.pi * t
        py = y_center + math.cos(ang) * (hw - thick * 0.35)
        pz = (z_top - arch_h) + math.sin(ang) * arch_h
        arch_pts.append(Vector((x_center, py, pz)))
    add_tube_along_points(bm_frame, arch_pts, 0.034, seg=8)

    # Clear lower glass pane
    add_box(bm_glass, x_center, y_center, (z_sill + 0.05 + z_bar) * 0.5, 0.014, w_y - thick * 1.6, z_bar - z_sill - 0.06)

    # Soft amber arched transom stained pane
    vs_inner = []
    for i in range(segs + 1):
        t = i / segs
        ang = math.pi * t
        py = y_center + math.cos(ang) * (hw - thick * 0.65)
        pz = (z_top - arch_h) + math.sin(ang) * (arch_h - 0.025)
        vs_inner.append((py, pz))
    # Front and back thin polygon
    for dx in (-0.006, 0.006):
        ring_v = [bm_transom.verts.new((x_center + dx, py, pz)) for py, pz in vs_inner]
        if dx > 0:
            bm_transom.faces.new(ring_v)
        else:
            bm_transom.faces.new(ring_v[::-1])


def add_rounded_uv_card(bm, center, width, height, normal_dir="Y+"):
    """Create a UV-mapped rectangular card for crisp signage/numberplates."""
    cx, cy, cz = center
    hw, hh = width * 0.5, height * 0.5
    uv_layer = bm.loops.layers.uv.verify()
    if normal_dir == "Y+":
        pts = [(cx + hw, cy, cz - hh), (cx - hw, cy, cz - hh), (cx - hw, cy, cz + hh), (cx + hw, cy, cz + hh)]
    elif normal_dir == "Y-":
        pts = [(cx - hw, cy, cz - hh), (cx + hw, cy, cz - hh), (cx + hw, cy, cz + hh), (cx - hw, cy, cz + hh)]
    elif normal_dir == "X+":
        pts = [(cx, cy - hw, cz - hh), (cx, cy + hw, cz - hh), (cx, cy + hw, cz + hh), (cx, cy - hw, cz + hh)]
    else:  # X-
        pts = [(cx, cy + hw, cz - hh), (cx, cy - hw, cz - hh), (cx, cy - hw, cz + hh), (cx, cy + hw, cz + hh)]
    vs = [bm.verts.new(p) for p in pts]
    face = bm.faces.new(vs)
    uvs = [(0, 0), (1, 0), (1, 1), (0, 1)]
    for loop, uv in zip(face.loops, uvs):
        loop[uv_layer].uv = uv


# ---------------------------------------------------------------------------
# 1. Articulated Bogies & Flanged Lathe-Turned Wheels
# ---------------------------------------------------------------------------
def build_bogie(name, y_pos, parent, M):
    bogie = new_empty(name, (0, y_pos, 0), parent)
    wheel_r = 0.36
    rail_x = 0.72
    axle_ys = [0.66, -0.66]

    # Flanged wheel lathe profile (local X relative to wheel center)
    # Positive side faces inward toward center when sign = -1 for +X wheel
    def build_wheel(wname, x_c, y_c, inward_sign):
        bm_iron = bmesh.new()
        bm_steel = bmesh.new()
        # Steel tread & flange
        fl_x = inward_sign * 0.055
        prof_steel = [
            (0.325, -inward_sign * 0.055),
            (0.358, -inward_sign * 0.055),
            (0.362, 0.0),
            (0.364, fl_x * 0.78),
            (0.398, fl_x * 0.96),
            (0.398, fl_x * 1.18),
            (0.335, fl_x * 1.24),
        ]
        if inward_sign < 0:
            prof_steel = [(r, x) for r, x in prof_steel]
        add_lathe_x(bm_steel, prof_steel, seg=28, center=(x_c, 0.0, 0.0))
        # Cast iron inner dish & hub
        prof_dish = [
            (0.085, -inward_sign * 0.08),
            (0.115, -inward_sign * 0.045),
            (0.285, -inward_sign * 0.032),
            (0.330, -inward_sign * 0.05),
            (0.330, inward_sign * 0.055),
            (0.125, inward_sign * 0.06),
            (0.09, inward_sign * 0.09),
        ]
        add_lathe_x(bm_iron, prof_dish, seg=24, center=(x_c, 0.0, 0.0))
        # 6 raised radial cast ribs for crisp rolling silhouette
        for k in range(6):
            a = 2.0 * math.pi * k / 6.0
            ry = math.cos(a) * 0.19
            rz = math.sin(a) * 0.19
            add_box(bm_iron, x_c - inward_sign * 0.038, ry, rz, 0.022, 0.04, 0.18, rot=(a + math.pi / 2, 0, 0))
        w_grp = new_empty(wname, (0.0, y_c, wheel_r), bogie)
        link_mesh(f"{wname}_Rim", bm_steel, M["steel_rail"], w_grp, uv_scale=2.0)
        link_mesh(f"{wname}_Dish", bm_iron, M["iron"], w_grp, uv_scale=2.5)

    for idx, ay in enumerate(axle_ys, 1):
        build_wheel(f"{name}_Wheel_L{idx}", -rail_x, ay, 1.0)
        build_wheel(f"{name}_Wheel_R{idx}", rail_x, ay, -1.0)

    # Axles, sideframes, axle journal boxes, leaf springs, coil springs, brake shoes
    bm_frame = bmesh.new()
    bm_brass = bmesh.new()
    for ay in axle_ys:
        add_cyl(bm_frame, 0, ay, wheel_r, 0.058, rail_x * 2.38, seg=14, axis="X")
    # Bolster crossbeam
    add_box(bm_frame, 0, 0, 0.56, 1.88, 0.28, 0.18)
    for sx in (-1.0, 1.0):
        fx = sx * 0.87
        # Main curved sideframe beams
        add_box(bm_frame, fx, 0, 0.53, 0.09, 1.86, 0.12)
        add_box(bm_frame, fx, 0, 0.34, 0.075, 0.84, 0.08)
        # End arch bars down to axle boxes
        for ay in axle_ys:
            add_box(bm_frame, fx, ay, 0.36, 0.16, 0.22, 0.22)
            # Brass oil lid cap
            add_box(bm_brass, fx + sx * 0.09, ay, 0.37, 0.03, 0.12, 0.12)
            # Brake shoe curved pad hugging inner tread
            sy_in = -0.34 if ay > 0 else 0.34
            add_box(bm_frame, sx * rail_x, ay + sy_in, 0.32, 0.08, 0.08, 0.22)
        # Laminated leaf spring pack + twin coil springs at bogie center
        for li in range(4):
            add_box(bm_frame, fx + sx * 0.03, 0, 0.42 + li * 0.028, 0.08, 0.58 - li * 0.08, 0.024)
        for cy_off in (-0.17, 0.17):
            pts = []
            for s in range(28):
                t = s / 27.0
                ang = t * 4.5 * 2.0 * math.pi
                pts.append(Vector((fx + math.cos(ang) * 0.055, cy_off + math.sin(ang) * 0.055, 0.34 + t * 0.20)))
            add_tube_along_points(bm_frame, pts, 0.015, seg=6)

    link_mesh(f"{name}_Frame", bm_frame, M["iron"], bogie, uv_scale=2.0, bevel_w=0.012, bevel_seg=2)
    link_mesh(f"{name}_BrassCaps", bm_brass, M["brass"], bogie, uv_scale=4.0, bevel_w=0.008, bevel_seg=2)


# ---------------------------------------------------------------------------
# 2. Underframe, Steps, Cowcatchers, Buffers & Air Tanks
# ---------------------------------------------------------------------------
def build_underframe(parent, M):
    bm_oak = bmesh.new()
    bm_iron = bmesh.new()
    bm_brass = bmesh.new()

    # Rounded heavy oak main sill platform
    sill_pts = rounded_rect_pts(1.20, 3.96, 0.38, corner_seg=14)
    add_extruded_solid_z(bm_oak, sill_pts, 0.72, 0.94)
    # Recessed lower chassis skirt beam
    skirt_pts = rounded_rect_pts(1.12, 3.84, 0.34, corner_seg=14)
    add_extruded_solid_z(bm_iron, skirt_pts, 0.62, 0.72)

    # Underbody air tanks & electrical resistor box
    add_cyl(bm_iron, -0.52, 0.15, 0.44, 0.18, 1.35, seg=16, axis="Y")
    add_cyl(bm_iron, 0.42, -0.25, 0.47, 0.15, 0.95, seg=16, axis="Y")
    add_box(bm_iron, 0.35, 0.62, 0.49, 0.48, 0.56, 0.26)

    # Curved brass/iron cowcatcher slatted fenders at both ends
    for sy in (1.0, -1.0):
        # Mounting side struts
        for sx in (-0.72, 0.72):
            pts = [
                Vector((sx, sy * 3.55, 0.62)),
                Vector((sx * 0.94, sy * 4.02, 0.34)),
                Vector((sx * 0.85, sy * 4.18, 0.22)),
            ]
            add_tube_along_points(bm_iron, pts, 0.028, seg=8)
        # Front curved bumper bar
        arc_bot = [
            Vector((math.sin(a) * 0.92, sy * (3.92 + math.cos(a) * 0.32), 0.22))
            for a in [lerp_a for lerp_a in [(-1.05 + 2.1 * i / 10) for i in range(11)]]
        ]
        arc_top = [
            Vector((math.sin(a) * 0.96, sy * (3.76 + math.cos(a) * 0.26), 0.48))
            for a in [(-1.05 + 2.1 * i / 10) for i in range(11)]
        ]
        add_tube_along_points(bm_iron, arc_bot, 0.026, seg=8)
        add_tube_along_points(bm_iron, arc_top, 0.026, seg=8)
        for p0, p1 in zip(arc_bot, arc_top):
            add_tube_along_points(bm_brass, [p0, p1], 0.014, seg=6)
        # Twin classic buffers & center coupler hook
        for sx in (-0.64, 0.64):
            add_cyl(bm_iron, sx, sy * 4.08, 0.78, 0.065, 0.28, seg=14, axis="Y")
            add_cyl(bm_iron, sx, sy * 4.22, 0.78, 0.14, 0.045, seg=18, axis="Y")
            add_cyl(bm_brass, sx, sy * 3.96, 0.78, 0.095, 0.06, seg=16, axis="Y")
        # Center coupler pocket
        add_box(bm_iron, 0, sy * 4.10, 0.66, 0.22, 0.34, 0.16)
        add_box(bm_iron, 0, sy * 4.28, 0.66, 0.16, 0.18, 0.18)

    # Oak & brass boarding steps under center doorway (+X side, also subtle tread on -X)
    for sx in (1.0,):
        add_box(bm_oak, sx * 1.24, 0, 0.60, 0.24, 1.72, 0.06)
        add_box(bm_brass, sx * 1.35, 0, 0.62, 0.03, 1.72, 0.04)
        add_box(bm_oak, sx * 1.30, 0, 0.40, 0.22, 1.66, 0.06)
        add_box(bm_brass, sx * 1.40, 0, 0.42, 0.03, 1.66, 0.04)
        # Step hangers
        for sy_h in (-0.76, 0.76):
            add_box(bm_iron, sx * 1.18, sy_h, 0.56, 0.06, 0.06, 0.38)

    link_mesh("Underframe_OakSill", bm_oak, M["oak"], parent, uv_scale=0.65, bevel_w=0.018, bevel_seg=3)
    link_mesh("Underframe_Iron", bm_iron, M["iron"], parent, uv_scale=1.2, bevel_w=0.012, bevel_seg=2)
    link_mesh("Underframe_Brass", bm_brass, M["brass"], parent, uv_scale=2.5, bevel_w=0.006, bevel_seg=2)


# ---------------------------------------------------------------------------
# 3. Rounded Bullnose Lower Body, Belt Rails & Number Medallions
# ---------------------------------------------------------------------------
def build_lower_body(parent, M):
    bm_enamel = bmesh.new()
    bm_brass = bmesh.new()
    bm_terra = bmesh.new()
    bm_mahog = bmesh.new()

    outer = rounded_rect_pts(1.20, 3.92, 0.40, corner_seg=14)
    inner = rounded_rect_pts(1.09, 3.81, 0.32, corner_seg=14)
    add_extruded_ring_shell(bm_enamel, outer, inner, 0.94, 1.88)

    # Lower brass skirt molding & dual belt rails flanking terracotta stripe
    outer_b_lo = rounded_rect_pts(1.225, 3.945, 0.415, corner_seg=14)
    inner_b_lo = rounded_rect_pts(1.19, 3.91, 0.39, corner_seg=14)
    add_extruded_ring_shell(bm_brass, outer_b_lo, inner_b_lo, 0.93, 1.00)
    add_extruded_ring_shell(bm_brass, outer_b_lo, inner_b_lo, 1.66, 1.71)
    add_extruded_ring_shell(bm_brass, outer_b_lo, inner_b_lo, 1.83, 1.885)

    # Warm terracotta racing stripe band wrapping the entire tram
    outer_t = rounded_rect_pts(1.215, 3.935, 0.41, corner_seg=14)
    inner_t = rounded_rect_pts(1.19, 3.91, 0.39, corner_seg=14)
    add_extruded_ring_shell(bm_terra, outer_t, inner_t, 1.71, 1.83)

    # Cutout doorway opening indicator: mahogany door threshold/jamb frame on +X side
    # Wait: lower body shell wraps cleanly across doorway? Better split lower body across doorway!
    # Re-create bm_enamel with door opening notch using explicit doorway step panel?
    # Actually let's build the outer shell properly with a real doorway cutout on +X for Y in [-0.84, +0.84]!
    bm_enamel.free()
    bm_enamel = bmesh.new()
    # Left wall (-X continuous)
    add_box(bm_enamel, -1.145, 0.0, 1.41, 0.11, 7.06, 0.94)
    # Right wall (+X split around doorway [-0.84, +0.84])
    add_box(bm_enamel, 1.145, -2.18, 1.41, 0.11, 2.70, 0.94)
    add_box(bm_enamel, 1.145, 2.18, 1.41, 0.11, 2.70, 0.94)
    # Front & rear curved bullnose aprons (exact rounded corner strips!)
    for sy in (1.0, -1.0):
        # Straight center apron
        add_box(bm_enamel, 0.0, sy * 3.865, 1.41, 1.62, 0.11, 0.94)
        # Curved corner quadrants
        for sx in (-1.0, 1.0):
            cx, cy = sx * 0.80, sy * 3.52
            segs = 14
            o_pts, i_pts = [], []
            for k in range(segs + 1):
                t = k / segs
                ang = t * math.pi * 0.5
                ox = cx + sx * math.cos(ang) * 0.40
                oy = cy + sy * math.sin(ang) * 0.40
                ix = cx + sx * math.cos(ang) * 0.29
                iy = cy + sy * math.sin(ang) * 0.29
                o_pts.append((ox, oy))
                i_pts.append((ix, iy))
            for k in range(segs):
                v_o0 = bm_enamel.verts.new((o_pts[k][0], o_pts[k][1], 0.94))
                v_o1 = bm_enamel.verts.new((o_pts[k + 1][0], o_pts[k + 1][1], 0.94))
                v_o2 = bm_enamel.verts.new((o_pts[k + 1][0], o_pts[k + 1][1], 1.88))
                v_o3 = bm_enamel.verts.new((o_pts[k][0], o_pts[k][1], 1.88))
                v_i0 = bm_enamel.verts.new((i_pts[k][0], i_pts[k][1], 0.94))
                v_i1 = bm_enamel.verts.new((i_pts[k + 1][0], i_pts[k + 1][1], 0.94))
                v_i2 = bm_enamel.verts.new((i_pts[k + 1][0], i_pts[k + 1][1], 1.88))
                v_i3 = bm_enamel.verts.new((i_pts[k][0], i_pts[k][1], 1.88))
                bm_enamel.faces.new((v_o0, v_o1, v_o2, v_o3))
                bm_enamel.faces.new((v_i1, v_i0, v_i3, v_i2))
                bm_enamel.faces.new((v_o3, v_o2, v_i2, v_i3))
                bm_enamel.faces.new((v_i0, v_i1, v_o1, v_o0))

    # Recreate belt trims with doorway gap on +X so sliding doors sit unobstructed!
    bm_brass.free()
    bm_terra.free()
    bm_brass = bmesh.new()
    bm_terra = bmesh.new()
    def add_trim_band(target_bm, z0, z1, out_pad, thick):
        # Left side
        add_box(target_bm, -(1.20 + out_pad - thick * 0.5), 0.0, (z0 + z1) * 0.5, thick, 7.06, z1 - z0)
        # Right side split around doorway
        add_box(target_bm, (1.20 + out_pad - thick * 0.5), -2.185, (z0 + z1) * 0.5, thick, 2.71, z1 - z0)
        add_box(target_bm, (1.20 + out_pad - thick * 0.5), 2.185, (z0 + z1) * 0.5, thick, 2.71, z1 - z0)
        for sy in (1.0, -1.0):
            add_box(target_bm, 0.0, sy * (3.92 + out_pad - thick * 0.5), (z0 + z1) * 0.5, 1.62, thick, z1 - z0)
            for sx in (-1.0, 1.0):
                cx, cy = sx * 0.80, sy * 3.52
                segs = 14
                r_o = 0.40 + out_pad
                r_i = r_o - thick
                for k in range(segs):
                    a0 = (k / segs) * math.pi * 0.5
                    a1 = ((k + 1) / segs) * math.pi * 0.5
                    p = [
                        bm_xy := (cx + sx * math.cos(a0) * r_o, cy + sy * math.sin(a0) * r_o),
                        (cx + sx * math.cos(a1) * r_o, cy + sy * math.sin(a1) * r_o),
                        (cx + sx * math.cos(a1) * r_i, cy + sy * math.sin(a1) * r_i),
                        (cx + sx * math.cos(a0) * r_i, cy + sy * math.sin(a0) * r_i),
                    ]
                    vs_b = [target_bm.verts.new((x, y, z0)) for x, y in p]
                    vs_t = [target_bm.verts.new((x, y, z1)) for x, y in p]
                    target_bm.faces.new((vs_b[0], vs_b[1], vs_t[1], vs_t[0]))
                    target_bm.faces.new((vs_b[2], vs_b[3], vs_t[3], vs_t[2]))
                    target_bm.faces.new((vs_t[0], vs_t[1], vs_t[2], vs_t[3]))
                    target_bm.faces.new((vs_b[3], vs_b[2], vs_b[1], vs_b[0]))

    add_trim_band(bm_brass, 0.93, 1.00, 0.025, 0.045)
    add_trim_band(bm_brass, 1.66, 1.71, 0.028, 0.048)
    add_trim_band(bm_brass, 1.83, 1.89, 0.032, 0.052)
    add_trim_band(bm_terra, 1.71, 1.83, 0.018, 0.035)

    # Decorative recessed wainscoting raised moldings on exterior lower body
    for side_x in (-1.205, 1.205):
        ys = [-2.98, -1.68, -0.38, 0.92, 2.22] if side_x < 0 else [-2.98, -1.78, 1.78, 2.98]
        for yc in ys:
            pw = 1.02 if side_x < 0 else 0.92
            add_box(bm_mahog, side_x, yc, 1.56, 0.028, pw, 0.036)
            add_box(bm_mahog, side_x, yc, 1.12, 0.028, pw, 0.036)
            add_box(bm_mahog, side_x, yc - pw * 0.5, 1.34, 0.028, 0.036, 0.44)
            add_box(bm_mahog, side_x, yc + pw * 0.5, 1.34, 0.028, 0.036, 0.44)

    # Interior lower mahogany wainscoting lining (warm inside POV!)
    add_box(bm_mahog, -1.075, 0.0, 1.41, 0.03, 6.96, 0.90)
    add_box(bm_mahog, 1.075, -2.18, 1.41, 0.03, 2.66, 0.90)
    add_box(bm_mahog, 1.075, 2.18, 1.41, 0.03, 2.66, 0.90)
    for sy in (1.0, -1.0):
        add_box(bm_mahog, 0.0, sy * 3.79, 1.41, 1.58, 0.03, 0.90)

    # Brass "07" numberplate medallions centered cleanly inside wainscoting frames
    bm_num = bmesh.new()
    plates = [
        ((-1.216, -0.38, 1.34), 0.56, 0.28, "X-"),
        ((1.216, 1.78, 1.34), 0.50, 0.25, "X+"),
        ((1.216, -1.78, 1.34), 0.50, 0.25, "X+"),
        ((0.0, 3.932, 1.13), 0.48, 0.24, "Y+"),
        ((0.0, -3.932, 1.13), 0.48, 0.24, "Y-"),
    ]
    for (px, py, pz), pw_p, ph_p, nd in plates:
        add_rounded_uv_card(bm_num, (px, py, pz), pw_p, ph_p, nd)
        # Thin beveled brass backing plaque proud of enamel shell
        if nd == "X+":
            add_box(bm_brass, px - 0.008, py, pz, 0.014, pw_p + 0.036, ph_p + 0.036)
        elif nd == "X-":
            add_box(bm_brass, px + 0.008, py, pz, 0.014, pw_p + 0.036, ph_p + 0.036)
        elif nd == "Y+":
            add_box(bm_brass, px, py - 0.008, pz, pw_p + 0.036, 0.014, ph_p + 0.036)
        else:
            add_box(bm_brass, px, py + 0.008, pz, pw_p + 0.036, 0.014, ph_p + 0.036)

    link_mesh("LowerBody_Enamel", bm_enamel, M["enamel"], parent, uv_scale=0.62, bevel_w=0.015, bevel_seg=2)
    link_mesh("LowerBody_BrassTrim", bm_brass, M["brass"], parent, uv_scale=1.8, bevel_w=0.006, bevel_seg=2)
    link_mesh("LowerBody_TerraStripe", bm_terra, M["roof_terra"], parent, uv_scale=0.8, bevel_w=0.004, bevel_seg=1)
    link_mesh("LowerBody_MahoganyPanels", bm_mahog, M["mahogany"], parent, uv_scale=0.9, bevel_w=0.006, bevel_seg=2)
    link_mesh("LowerBody_NumberPlates", bm_num, M["number07"], parent, uv_mode="preserve")


# ---------------------------------------------------------------------------
# 4. Upper Cabin Walls (TRUE Recessed Arched Windows) + Sliding Doors
# ---------------------------------------------------------------------------
def build_upper_cabin(parent, M):
    bm_cream = bmesh.new()
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_transom = bmesh.new()
    bm_brass = bmesh.new()

    wall_x = 1.135
    wall_t = 0.11
    z_bot = 1.88
    z_hdr = 2.86
    z_top = 3.06

    # Left side (-X): 5 generous arched observation windows
    left_win_ys = [-2.70, -1.35, 0.0, 1.35, 2.70]
    win_w = 1.06
    # Continuous upper frieze header above windows
    add_box(bm_cream, -wall_x, 0.0, (z_hdr + z_top) * 0.5, wall_t, 7.06, z_top - z_hdr)
    # Corner & intermediate piers
    pier_spans_l = [(-3.53, -3.23), (-2.17, -1.88), (-0.82, -0.53), (0.53, 0.82), (1.88, 2.17), (3.23, 3.53)]
    for y0, y1 in pier_spans_l:
        add_box(bm_cream, -wall_x, (y0 + y1) * 0.5, (z_bot + z_hdr) * 0.5, wall_t, y1 - y0, z_hdr - z_bot)
    for yc in left_win_ys:
        add_arch_frame_window_x(bm_frame, bm_glass, bm_transom, -wall_x, yc, win_w, z_bot, z_hdr, 0.16, depth=wall_t + 0.02)

    # Right side (+X): 2 aft windows, center sliding doorway [-0.84, +0.84], 2 forward windows
    right_win_ys = [-2.78, -1.52, 1.52, 2.78]
    add_box(bm_cream, wall_x, 0.0, (z_hdr + z_top) * 0.5, wall_t, 7.06, z_top - z_hdr)
    pier_spans_r = [(-3.53, -3.30), (-2.26, -2.04), (-1.00, -0.84), (0.84, 1.00), (2.04, 2.26), (3.30, 3.53)]
    for y0, y1 in pier_spans_r:
        add_box(bm_cream, wall_x, (y0 + y1) * 0.5, (z_bot + z_hdr) * 0.5, wall_t, y1 - y0, z_hdr - z_bot)
    for yc in right_win_ys:
        add_arch_frame_window_x(bm_frame, bm_glass, bm_transom, wall_x, yc, 1.00, z_bot, z_hdr, 0.16, depth=wall_t + 0.02)

    # Doorway mahogany outer jambs & header
    add_box(bm_frame, wall_x, -0.86, 1.91, wall_t + 0.05, 0.07, 1.96)
    add_box(bm_frame, wall_x, 0.86, 1.91, wall_t + 0.05, 0.07, 1.96)
    add_box(bm_frame, wall_x, 0.0, 2.86, wall_t + 0.06, 1.80, 0.08)

    # Front (+Y) & Rear (-Y) bullnose curved windshields (3 panoramic windows!)
    for sy in (1.0, -1.0):
        # Upper curved frieze band
        add_box(bm_cream, 0.0, sy * 3.86, (z_hdr + z_top) * 0.5, 1.62, wall_t, z_top - z_hdr)
        # Curved corner cream frieze caps & rounded corner pillars
        for sx in (-1.0, 1.0):
            cx, cy = sx * 0.80, sy * 3.52
            segs = 14
            for k in range(segs):
                a0 = (k / segs) * math.pi * 0.5
                a1 = ((k + 1) / segs) * math.pi * 0.5
                r_o, r_i = 0.40, 0.29
                p = [
                    (cx + sx * math.cos(a0) * r_o, cy + sy * math.sin(a0) * r_o),
                    (cx + sx * math.cos(a1) * r_o, cy + sy * math.sin(a1) * r_o),
                    (cx + sx * math.cos(a1) * r_i, cy + sy * math.sin(a1) * r_i),
                    (cx + sx * math.cos(a0) * r_i, cy + sy * math.sin(a0) * r_i),
                ]
                vs_b = [bm_cream.verts.new((x, y, z_hdr)) for x, y in p]
                vs_t = [bm_cream.verts.new((x, y, z_top)) for x, y in p]
                bm_cream.faces.new((vs_b[0], vs_b[1], vs_t[1], vs_t[0]))
                bm_cream.faces.new((vs_b[2], vs_b[3], vs_t[3], vs_t[2]))
                bm_cream.faces.new((vs_t[0], vs_t[1], vs_t[2], vs_t[3]))
                bm_cream.faces.new((vs_b[3], vs_b[2], vs_b[1], vs_b[0]))
            # Curved corner glass window wrapping smoothly around tram bow/stern!
            for k in range(segs):
                a0 = (k / segs) * math.pi * 0.5
                a1 = ((k + 1) / segs) * math.pi * 0.5
                rg = 0.345
                p0 = (cx + sx * math.cos(a0) * rg, cy + sy * math.sin(a0) * rg)
                p1 = (cx + sx * math.cos(a1) * rg, cy + sy * math.sin(a1) * rg)
                vg = [
                    bm_glass.verts.new((p0[0], p0[1], z_bot + 0.04)),
                    bm_glass.verts.new((p1[0], p1[1], z_bot + 0.04)),
                    bm_glass.verts.new((p1[0], p1[1], z_hdr - 0.14)),
                    bm_glass.verts.new((p0[0], p0[1], z_hdr - 0.14)),
                ]
                bm_glass.faces.new(vg)
                vt = [
                    bm_transom.verts.new((p0[0], p0[1], z_hdr - 0.14)),
                    bm_transom.verts.new((p1[0], p1[1], z_hdr - 0.14)),
                    bm_transom.verts.new((p1[0], p1[1], z_hdr - 0.01)),
                    bm_transom.verts.new((p0[0], p0[1], z_hdr - 0.01)),
                ]
                bm_transom.faces.new(vt)
            # Corner cream solid mullion pillars flanking curved corners
            add_box(bm_cream, sx * 0.78, sy * 3.86, (z_bot + z_hdr) * 0.5, 0.14, wall_t, z_hdr - z_bot)
            # Slim vertical mahogany corner seal posts at both ends of curved glass arc (a=0 and a=pi/2)
            for end_a in (0.0, math.pi * 0.5):
                px = cx + sx * math.cos(end_a) * 0.345
                py = cy + sy * math.sin(end_a) * 0.345
                add_box(bm_frame, px, py, (z_bot + z_hdr) * 0.5, 0.05, 0.05, z_hdr - z_bot)
            # Sill, transom, and top arch trim curve rails sealing curved corner glazing
            for rz, tr in ((z_bot + 0.025, 0.04), (z_hdr - 0.14, 0.024), (z_hdr - 0.01, 0.032)):
                cpts = [
                    Vector((cx + sx * math.cos(a) * 0.345, cy + sy * math.sin(a) * 0.345, rz))
                    for a in [(i / segs) * math.pi * 0.5 for i in range(segs + 1)]
                ]
                add_tube_along_points(bm_frame, cpts, tr, seg=6)
        # Center windshield frame & glass
        add_box(bm_frame, 0.0, sy * 3.86, z_bot + 0.025, 1.50, wall_t + 0.07, 0.055)
        add_box(bm_frame, 0.0, sy * 3.86, z_hdr - 0.15, 1.44, wall_t + 0.02, 0.036)
        # Windshield center slim brass mullion + twin side frames
        add_box(bm_frame, -0.34, sy * 3.86, (z_bot + z_hdr) * 0.5, 0.055, wall_t + 0.02, z_hdr - z_bot)
        add_box(bm_frame, 0.34, sy * 3.86, (z_bot + z_hdr) * 0.5, 0.055, wall_t + 0.02, z_hdr - z_bot)
        add_box(bm_glass, 0.0, sy * 3.86, (z_bot + 0.05 + z_hdr - 0.15) * 0.5, 1.42, 0.014, z_hdr - z_bot - 0.20)
        add_box(bm_transom, 0.0, sy * 3.86, z_hdr - 0.075, 1.42, 0.014, 0.13)
        # Little brass windshield wiper arm on front bow
        if sy > 0:
            add_cyl(bm_brass, 0.0, 3.92, 1.94, 0.018, 0.04, seg=10, axis="Y")
            add_tube_along_points(bm_brass, [Vector((0.0, 3.93, 1.94)), Vector((-0.18, 3.93, 2.38))], 0.010, seg=6)
            add_tube_along_points(bm_brass, [Vector((-0.26, 3.93, 2.22)), Vector((-0.10, 3.93, 2.54))], 0.012, seg=6)

    # Exterior brass grab handrails beside boarding doors
    for sy_g in (-0.98, 0.98):
        pts = [
            Vector((1.20, sy_g, 1.12)),
            Vector((1.30, sy_g, 1.14)),
            Vector((1.30, sy_g, 2.18)),
            Vector((1.20, sy_g, 2.20)),
        ]
        add_tube_along_points(bm_brass, pts, 0.016, seg=8)

    # Sliding Double Doors (separate objects for future Three.js animation!)
    for dname, dy in (("Door_Left", -0.415), ("Door_Right", 0.415)):
        d_grp = new_empty(dname, (1.135, dy, 0), parent)
        bm_d_wood = bmesh.new()
        bm_d_panel = bmesh.new()
        bm_d_glass = bmesh.new()
        bm_d_brass = bmesh.new()
        # Door stiles and rails
        add_box(bm_d_wood, 0, -0.37, 1.90, 0.068, 0.09, 1.92)
        add_box(bm_d_wood, 0, 0.37, 1.90, 0.068, 0.09, 1.92)
        add_box(bm_d_wood, 0, 0, 0.99, 0.068, 0.83, 0.12)
        add_box(bm_d_wood, 0, 0, 1.86, 0.068, 0.83, 0.10)
        add_box(bm_d_wood, 0, 0, 2.81, 0.068, 0.83, 0.10)
        # Lower green enamel recessed kick panel
        add_box(bm_d_panel, 0, 0, 1.43, 0.042, 0.68, 0.78)
        # Upper glass door pane
        add_box(bm_d_glass, 0, 0, 2.34, 0.014, 0.66, 0.88)
        # Brass guard bars + pull handle
        add_box(bm_d_brass, 0.042, 0, 2.15, 0.016, 0.66, 0.018)
        add_box(bm_d_brass, 0.042, 0, 2.52, 0.016, 0.66, 0.018)
        hside = 0.28 if dy < 0 else -0.28
        add_tube_along_points(bm_d_brass, [Vector((0.04, hside, 1.72)), Vector((0.085, hside, 1.72)), Vector((0.085, hside, 1.98)), Vector((0.04, hside, 1.98))], 0.012, seg=6)
        link_mesh(f"{dname}_Frame", bm_d_wood, M["mahogany"], d_grp, uv_scale=1.1, bevel_w=0.008, bevel_seg=2)
        link_mesh(f"{dname}_Panel", bm_d_panel, M["enamel"], d_grp, uv_scale=0.9, bevel_w=0.005, bevel_seg=1)
        link_mesh(f"{dname}_Glass", bm_d_glass, M["glass"], d_grp, smooth=False)
        link_mesh(f"{dname}_Brass", bm_d_brass, M["brass"], d_grp, uv_scale=3.0)

    link_mesh("UpperCabin_CreamWalls", bm_cream, M["cream"], parent, uv_scale=0.72, bevel_w=0.012, bevel_seg=2)
    link_mesh("UpperCabin_MahoganyFrames", bm_frame, M["mahogany"], parent, uv_scale=1.0, bevel_w=0.008, bevel_seg=2)
    link_mesh("UpperCabin_Glass", bm_glass, M["glass"], parent, smooth=False)
    link_mesh("UpperCabin_AmberTransoms", bm_transom, M["clerestory_glow"], parent, smooth=False)
    link_mesh("UpperCabin_BrassHardware", bm_brass, M["brass"], parent, uv_scale=3.0)


# ---------------------------------------------------------------------------
# 5. Double-Deck Curved Clerestory Roof
# ---------------------------------------------------------------------------
def build_clerestory_roof(parent, M):
    bm_cream = bmesh.new()
    bm_terra = bmesh.new()
    bm_mahog = bmesh.new()
    bm_glow = bmesh.new()
    bm_copper = bmesh.new()

    # Overhanging lower roof eaves (rounded bullnose skirt with gentle curved crown!)
    # Hollow inner perimeter matches clerestory opening so interior looks up cleanly!
    eaves_outer = rounded_rect_pts(1.36, 4.24, 0.56, corner_seg=9)
    eaves_inner = rounded_rect_pts(0.68, 2.94, 0.24, corner_seg=9)
    add_extruded_ring_shell(bm_cream, eaves_outer, eaves_inner, 3.04, 3.16)

    # Terracotta standing-seam lower deck cap sloping slightly outward
    cap_outer = rounded_rect_pts(1.38, 4.26, 0.57, corner_seg=9)
    cap_inner = rounded_rect_pts(0.70, 2.98, 0.26, corner_seg=9)
    add_extruded_ring_shell(bm_terra, cap_outer, cap_inner, 3.16, 3.24)

    # Rolled copper rain gutter drip rail wrapping the lower roof perimeter
    g_pts = [Vector((x, y, 3.17)) for x, y in rounded_rect_pts(1.39, 4.27, 0.58, corner_seg=9)]
    add_tube_along_points(bm_copper, g_pts, 0.028, seg=8, closed=True)

    # Clerestory vertical monitor riser walls (solid front/rear bullnose, recessed vent windows on sides)
    cl_z0, cl_z1 = 3.22, 3.54
    for sx in (-1.0, 1.0):
        # Upper and lower clerestory sash rails
        add_box(bm_mahog, sx * 0.72, 0.0, cl_z0 + 0.03, 0.09, 5.42, 0.06)
        add_box(bm_mahog, sx * 0.72, 0.0, cl_z1 - 0.03, 0.09, 5.42, 0.06)
        # 5 glowing warm frosted clerestory windows per side + mullions
        for wi in range(5):
            wy = -2.0 + wi * 1.0
            add_box(bm_glow, sx * 0.715, wy, (cl_z0 + cl_z1) * 0.5, 0.02, 0.80, 0.22)
        for mi in range(6):
            my = -2.5 + mi * 1.0
            add_box(bm_mahog, sx * 0.725, my, (cl_z0 + cl_z1) * 0.5, 0.10, 0.16, cl_z1 - cl_z0)
    # Curved end bullnose caps of clerestory riser
    for sy in (1.0, -1.0):
        segs = 8
        pts = [Vector((math.sin(a) * 0.72, sy * (2.68 + math.cos(a) * 0.34), (cl_z0 + cl_z1) * 0.5))
               for a in [(-math.pi * 0.5 + math.pi * i / segs) for i in range(segs + 1)]]
        for i in range(segs):
            p0, p1 = pts[i], pts[i + 1]
            v0 = bm_mahog.verts.new((p0.x, p0.y, cl_z0))
            v1 = bm_mahog.verts.new((p1.x, p1.y, cl_z0))
            v2 = bm_mahog.verts.new((p1.x, p1.y, cl_z1))
            v3 = bm_mahog.verts.new((p0.x, p0.y, cl_z1))
            bm_mahog.faces.new((v0, v1, v2, v3))

    # Sculpted vaulted upper clerestory roof shell + SIGNATURE BRASS-RIBBED GLASS SKYLIGHT DOME
    bm_dome_glass = bmesh.new()
    bm_dome_brass = bmesh.new()
    segs_x = 10
    segs_y = 14
    half_w = 0.86
    half_l = 3.16
    top_rings = []
    bot_rings = []
    for j in range(segs_y + 1):
        ty = -1.0 + 2.0 * (j / segs_y)
        y = ty * half_l
        end_fade = math.sqrt(max(0.08, 1.0 - max(0.0, (abs(ty) - 0.72) / 0.28) ** 2))
        ring_t, ring_b = [], []
        for i in range(segs_x + 1):
            tx = -1.0 + 2.0 * (i / segs_x)
            x = tx * half_w * (0.68 + 0.32 * end_fade)
            arch = math.cos(tx * math.pi * 0.5) * 0.24 * end_fade
            ring_t.append((x, y, 3.55 + arch))
            ring_b.append((x, y, 3.50 + arch * 0.78))
        top_rings.append(ring_t)
        bot_rings.append(ring_b)

    # Mid-section Y in [-0.90, +1.85] becomes open soaring glass observation skylight dome!
    dome_y_min, dome_y_max = -0.90, 1.85
    for j in range(segs_y):
        y_mid = (top_rings[j][0][1] + top_rings[j + 1][0][1]) * 0.5
        if dome_y_min < y_mid < dome_y_max:
            continue
        for i in range(segs_x):
            tv0 = bm_terra.verts.new(top_rings[j][i])
            tv1 = bm_terra.verts.new(top_rings[j][i + 1])
            tv2 = bm_terra.verts.new(top_rings[j + 1][i + 1])
            tv3 = bm_terra.verts.new(top_rings[j + 1][i])
            bm_terra.faces.new((tv0, tv1, tv2, tv3))
            bv0 = bm_terra.verts.new(bot_rings[j][i + 1])
            bv1 = bm_terra.verts.new(bot_rings[j][i])
            bv2 = bm_terra.verts.new(bot_rings[j + 1][i])
            bv3 = bm_terra.verts.new(bot_rings[j + 1][i + 1])
            bm_terra.faces.new((bv0, bv1, bv2, bv3))
        # Side skirt walls
        for idx_s, flip in ((0, False), (-1, True)):
            p0, p1 = bot_rings[j][idx_s], top_rings[j][idx_s]
            p2, p3 = top_rings[j + 1][idx_s], bot_rings[j + 1][idx_s]
            vs = [bm_terra.verts.new(p) for p in (p0, p1, p2, p3)]
            bm_terra.faces.new(vs if not flip else vs[::-1])

    # Build soaring arched glass observation skylight dome (rises up to Z = 4.16m!)
    d_segs_x, d_segs_y = 20, 16
    d_rings = []
    for j in range(d_segs_y + 1):
        tv = j / d_segs_y
        y = dome_y_min + (dome_y_max - dome_y_min) * tv
        # Graceful gently crowned dome profile along length too
        len_arch = math.sin(tv * math.pi) * 0.14
        ring = []
        for i in range(d_segs_x + 1):
            tu = -1.0 + 2.0 * (i / d_segs_x)
            x = tu * 0.78
            z = 3.56 + math.cos(tu * math.pi * 0.5) * (0.46 + len_arch)
            ring.append(bm_dome_glass.verts.new((x, y, z)))
        d_rings.append(ring)
    for j in range(d_segs_y):
        for i in range(d_segs_x):
            bm_dome_glass.faces.new((d_rings[j][i], d_rings[j][i + 1], d_rings[j + 1][i + 1], d_rings[j + 1][i]))

    # Gleaming brushed-brass arched skylight ribs + longitudinal ridge spine + side curb rails
    for rj in range(6):
        tv = rj / 5.0
        y = dome_y_min + (dome_y_max - dome_y_min) * tv
        len_arch = math.sin(tv * math.pi) * 0.14
        rib = [
            Vector((tu * 0.79, y, 3.56 + math.cos(tu * math.pi * 0.5) * (0.47 + len_arch)))
            for tu in [(-1.0 + 2.0 * k / 18) for k in range(19)]
        ]
        add_tube_along_points(bm_dome_brass, rib, 0.024 if rj in (0, 5) else 0.017, seg=8)
        # Turned brass rosette bosses at rib-to-ridge & rib-to-side-rail intersections
        bmesh.ops.create_uvsphere(
            bm_dome_brass, u_segments=10, v_segments=6, radius=0.032,
            matrix=Matrix.Translation((0.0, y, 4.035 + len_arch))
        )
        for sx in (-1.0, 1.0):
            bmesh.ops.create_uvsphere(
                bm_dome_brass, u_segments=10, v_segments=6, radius=0.028,
                matrix=Matrix.Translation((sx * 0.785, y, 3.565))
            )
            mid_z = 3.56 + math.cos(0.45 / 0.78 * math.pi * 0.5) * (0.47 + len_arch)
            bmesh.ops.create_uvsphere(
                bm_dome_brass, u_segments=8, v_segments=6, radius=0.022,
                matrix=Matrix.Translation((sx * 0.45, y, mid_z))
            )
    # Crest ridge bar + side rails + brass finial crown balls
    spine = [
        Vector((0.0, dome_y_min + (dome_y_max - dome_y_min) * (k / 16), 4.035 + math.sin((k / 16) * math.pi) * 0.14))
        for k in range(17)
    ]
    add_tube_along_points(bm_dome_brass, spine, 0.022, seg=8)
    for sx in (-1.0, 1.0):
        add_tube_along_points(bm_dome_brass, [Vector((sx * 0.78, dome_y_min, 3.56)), Vector((sx * 0.78, dome_y_max, 3.56))], 0.024, seg=8)
        add_tube_along_points(bm_dome_brass, [
            Vector((sx * 0.45, dome_y_min + (dome_y_max - dome_y_min) * (k / 12), 3.56 + math.cos(0.45 / 0.78 * math.pi * 0.5) * (0.47 + math.sin((k / 12) * math.pi) * 0.14)))
            for k in range(13)
        ], 0.013, seg=8)
    for fy in (dome_y_min, (dome_y_min + dome_y_max) * 0.5, dome_y_max):
        fz = 4.05 + (0.14 if fy != dome_y_min and fy != dome_y_max else 0.0)
        bmesh.ops.create_uvsphere(bm_dome_brass, u_segments=12, v_segments=8, radius=0.045, matrix=Matrix.Translation((0, fy, fz + 0.03)))

    # Copper standing-seam ribs arching across remaining solid roof ends
    for ry in (-2.55, -1.75, 2.30, 2.80):
        rib_pts = [
            Vector((tx * half_w * 0.99, ry, 3.56 + math.cos(tx * math.pi * 0.5) * 0.242))
            for tx in [(-1.0 + 2.0 * k / 12) for k in range(13)]
        ]
        add_tube_along_points(bm_copper, rib_pts, 0.015, seg=8)

    link_mesh("Roof_CreamEaves", bm_cream, M["cream"], parent, uv_scale=0.65, bevel_w=0.016, bevel_seg=1)
    link_mesh("Roof_TerracottaCap", bm_terra, M["roof_terra"], parent, uv_scale=0.68, bevel_w=0.01, bevel_seg=1)
    link_mesh("Roof_ClerestoryFrames", bm_mahog, M["mahogany"], parent, uv_scale=1.1, bevel_w=0.006, bevel_seg=1)
    link_mesh("Roof_ClerestoryWindows", bm_glow, M["clerestory_glow"], parent, smooth=False)
    link_mesh("Roof_CopperTrim", bm_copper, M["copper"], parent, uv_scale=1.6)
    dome_glass_obj = link_mesh("Roof_SkylightGlass", bm_dome_glass, M["glass"], parent)
    sol_mod = dome_glass_obj.modifiers.new(name="Solidify", type="SOLIDIFY")
    sol_mod.thickness = 0.014
    sol_mod.offset = 0.0
    link_mesh("Roof_SkylightBrassRibs", bm_dome_brass, M["brass"], parent, uv_scale=2.8)


# ---------------------------------------------------------------------------
# 6. Roof Props (Pantograph, Luggage Rack, Signboards, Bell, Lanterns, Ivy)
# ---------------------------------------------------------------------------
def build_roof_props(parent, M):
    bm_iron = bmesh.new()
    bm_brass = bmesh.new()
    bm_copper = bmesh.new()
    bm_porc = bmesh.new()
    bm_oak = bmesh.new()

    # ---- Articulated Diamond Pantograph (atop solid front roof deck, clear of glass skylight dome!)
    py = 2.46
    pz = 3.79
    for ix in (-0.42, 0.42):
        for iy in (-0.36, 0.36):
            add_lathe_z(bm_porc, [(0.055, 0), (0.042, 0.03), (0.052, 0.055), (0.035, 0.08), (0.045, 0.11), (0.03, 0.13)], seg=12, center=(ix, py + iy, pz - 0.02))
    # Base mounting frame
    add_box(bm_iron, 0, py, pz + 0.12, 0.90, 0.78, 0.05)
    # Diamond scissor arms
    for sx in (-0.34, 0.34):
        p_bl = Vector((sx, py - 0.28, pz + 0.15))
        p_br = Vector((sx, py + 0.28, pz + 0.15))
        p_ml = Vector((sx, py - 0.68, pz + 0.56))
        p_mr = Vector((sx, py + 0.68, pz + 0.56))
        p_top = Vector((sx * 0.88, py, pz + 0.98))
        add_tube_along_points(bm_iron, [p_bl, p_ml, p_top], 0.018, seg=8)
        add_tube_along_points(bm_iron, [p_br, p_mr, p_top], 0.018, seg=8)
        # Joint knuckles
        for pt in (p_ml, p_mr, p_top):
            add_cyl(bm_brass, pt.x, pt.y, pt.z, 0.028, 0.06, seg=10, axis="X")
    # Horizontal cross bracing & collector bow pan
    add_cyl(bm_iron, 0, py - 0.68, pz + 0.56, 0.014, 0.70, seg=8, axis="X")
    add_cyl(bm_iron, 0, py + 0.68, pz + 0.56, 0.014, 0.70, seg=8, axis="X")
    bow_pts = [Vector((tx, py, pz + 1.00 - 0.04 * (abs(tx) > 0.55) * (abs(tx) - 0.55) * 4.0))
               for tx in [-0.78, -0.55, 0.0, 0.55, 0.78]]
    add_tube_along_points(bm_copper, bow_pts, 0.022, seg=8)
    add_tube_along_points(bm_copper, [p + Vector((0, 0.10, -0.02)) for p in bow_pts], 0.016, seg=8)

    # ---- Teak Slatted Luggage Rack (rear deck Y = -2.45 .. -0.95)
    rz = 3.74
    for rx_s in (-0.54, -0.32, -0.10, 0.12, 0.34, 0.54):
        add_box(bm_oak, rx_s, -1.70, rz + 0.04, 0.08, 1.48, 0.032)
    for ry_b in (-2.38, -1.70, -1.02):
        add_box(bm_iron, 0, ry_b, rz - 0.02, 1.24, 0.045, 0.10)
    # Brass protective surround rail
    rail_loop = [
        Vector((x, y, rz + 0.19))
        for x, y in rounded_rect_pts(0.60, 0.74, 0.14, corner_seg=5)
    ]
    rail_loop = [p + Vector((0, -1.70, 0)) for p in rail_loop]
    add_tube_along_points(bm_brass, rail_loop, 0.016, seg=8, closed=True)
    for px, py_p in [(-0.58, -2.30), (0.58, -2.30), (-0.58, -1.10), (0.58, -1.10), (-0.58, -1.70), (0.58, -1.70)]:
        add_cyl(bm_brass, px, py_p, rz + 0.11, 0.014, 0.16, seg=8, axis="Z")

    # 3 Vintage Stitched-Leather Suitcases (separate objects for distinct leather tints!)
    def build_suitcase(sname, pos, size, rot_z, mat_body):
        bm_s = bmesh.new()
        bm_st = bmesh.new()
        sx, sy, sz = size
        add_box(bm_s, 0, 0, sz * 0.5, sx, sy, sz)
        # Dual buckled leather straps & brass handle
        for dy in (-sy * 0.28, sy * 0.28):
            add_box(bm_st, 0, dy, sz * 0.5, sx + 0.022, 0.038, sz + 0.022)
        h_pts = [Vector((0, -0.07, sz)), Vector((0, -0.07, sz + 0.065)), Vector((0, 0.07, sz + 0.065)), Vector((0, 0.07, sz))]
        add_tube_along_points(bm_st, h_pts, 0.014, seg=6)
        s_grp = new_empty(sname, pos, parent)
        s_grp.rotation_euler = (0, 0, rot_z)
        link_mesh(f"{sname}_Body", bm_s, mat_body, s_grp, uv_scale=1.6, bevel_w=0.022, bevel_seg=3)
        link_mesh(f"{sname}_Straps", bm_st, M["brass"], s_grp, uv_scale=3.0)

    build_suitcase("RoofSuitcase_Main", (-0.12, -1.95, rz + 0.055), (0.64, 0.44, 0.24), 0.14, M["leather"])
    build_suitcase("RoofSuitcase_Top", (-0.08, -1.92, rz + 0.295), (0.48, 0.34, 0.18), -0.22, M["leather_tan"])
    build_suitcase("RoofSuitcase_Side", (0.28, -1.42, rz + 0.055), (0.42, 0.52, 0.22), 0.08, M["leather_dark"])

    # Woven Wicker Picnic Basket
    bm_wk = bmesh.new()
    add_box(bm_wk, -0.26, -1.35, rz + 0.17, 0.36, 0.28, 0.22)
    link_mesh("RoofWickerBasket", bm_wk, M["wicker"], parent, uv_scale=2.2, bevel_w=0.026, bevel_seg=3)

    # SIGNATURE Lush Cascading Wisteria Curtain (垂瀑紫藤花幕) draping from roof eaves!
    bm_leaf = bmesh.new()
    bm_wis_lav = bmesh.new()
    bm_wis_blush = bmesh.new()
    bm_wis_cream = bmesh.new()

    def add_leaf_blade(bm, pos, rot_euler, size=0.105):
        m = Matrix.Translation(pos) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        p_base = bm.verts.new(m @ Vector((0, 0, 0)))
        p_l = bm.verts.new(m @ Vector((-size * 0.54, size * 0.55, size * 0.14)))
        p_tip = bm.verts.new(m @ Vector((0, size * 1.48, -size * 0.18)))
        p_r = bm.verts.new(m @ Vector((size * 0.54, size * 0.55, size * 0.14)))
        p_mid = bm.verts.new(m @ Vector((0, size * 0.62, size * 0.02)))
        bm.faces.new((p_base, p_mid, p_l))
        bm.faces.new((p_base, p_r, p_mid))
        bm.faces.new((p_l, p_mid, p_tip))
        bm.faces.new((p_mid, p_r, p_tip))

    def add_cupped_floret(bm, center, scale=0.036, yaw=0.0, petals=5):
        """Sculpted tiny cupped multi-petal wisteria floret (no icosphere blobs)."""
        m = Matrix.Translation(center) @ Euler((0.18, 0.0, yaw), "XYZ").to_matrix().to_4x4()
        v_ctr = bm.verts.new(m @ Vector((0, 0, scale * 0.45)))
        for pk in range(petals):
            a0 = 2.0 * math.pi * pk / petals
            a_mid = a0 + math.pi / petals
            p_l = bm.verts.new(m @ Vector((math.cos(a0) * scale * 0.72, math.sin(a0) * scale * 0.72, -scale * 0.15)))
            p_tip = bm.verts.new(m @ Vector((math.cos(a_mid) * scale * 1.18, math.sin(a_mid) * scale * 1.18, -scale * 0.62)))
            p_r = bm.verts.new(m @ Vector((math.cos(a0 + 2.0 * math.pi / petals) * scale * 0.72, math.sin(a0 + 2.0 * math.pi / petals) * scale * 0.72, -scale * 0.15)))
            bm.faces.new((v_ctr, p_l, p_tip))
            bm.faces.new((v_ctr, p_tip, p_r))

    def add_wisteria_raceme(bm, top_pt, length=0.58, florets=13, out_sign=1.0, seed=0):
        """Gracefully tapering drooping cluster of sculpted cupped florets."""
        for fi in range(florets):
            t = fi / max(1, florets - 1)
            sway_y = math.sin(t * 2.6 + seed * 1.3) * 0.028
            ang = fi * 2.399 + seed * 0.7
            rad = (1.0 - t * 0.72) * 0.056
            fp = top_pt + Vector((out_sign * (0.045 + math.cos(ang) * rad), sway_y + math.sin(ang) * rad, -t * length))
            sc = 0.054 * (1.0 - t * 0.42)
            add_cupped_floret(bm, fp, scale=sc, yaw=ang, petals=5 if fi % 2 == 0 else 6)

    vine_paths = [
        # Right side (+X) 5 lush cascading drapes
        [Vector((0.55, -0.96, 3.84)), Vector((0.86, -1.00, 3.55)), Vector((1.18, -1.04, 3.22)), Vector((1.38, -1.08, 2.84)), Vector((1.43, -1.10, 2.42))],
        [Vector((0.56, -1.32, 3.82)), Vector((0.92, -1.36, 3.52)), Vector((1.24, -1.40, 3.16)), Vector((1.39, -1.42, 2.68))],
        [Vector((0.56, -1.68, 3.82)), Vector((0.90, -1.72, 3.52)), Vector((1.22, -1.76, 3.18)), Vector((1.36, -1.78, 2.66)), Vector((1.39, -1.80, 2.34))],
        [Vector((0.52, -2.06, 3.82)), Vector((0.88, -2.10, 3.52)), Vector((1.20, -2.14, 3.20)), Vector((1.37, -2.16, 2.82))],
        [Vector((0.46, -2.42, 3.82)), Vector((0.82, -2.46, 3.54)), Vector((1.14, -2.50, 3.22)), Vector((1.33, -2.54, 2.90))],
        # Left side (-X) 5 symmetric cascading drapes
        [Vector((-0.55, -0.98, 3.84)), Vector((-0.86, -1.02, 3.55)), Vector((-1.18, -1.06, 3.22)), Vector((-1.38, -1.10, 2.84)), Vector((-1.43, -1.12, 2.40))],
        [Vector((-0.56, -1.36, 3.82)), Vector((-0.90, -1.40, 3.50)), Vector((-1.22, -1.44, 3.16)), Vector((-1.39, -1.46, 2.66))],
        [Vector((-0.56, -1.74, 3.82)), Vector((-0.90, -1.78, 3.52)), Vector((-1.22, -1.82, 3.18)), Vector((-1.37, -1.86, 2.74)), Vector((-1.39, -1.88, 2.38))],
        [Vector((-0.52, -2.12, 3.82)), Vector((-0.88, -2.16, 3.52)), Vector((-1.18, -2.20, 3.22)), Vector((-1.35, -2.24, 2.84))],
        [Vector((-0.46, -2.46, 3.82)), Vector((-0.82, -2.50, 3.54)), Vector((-1.12, -2.54, 3.24))],
    ]
    wis_bms = (bm_wis_lav, bm_wis_blush, bm_wis_cream)
    for v_idx, vpts in enumerate(vine_paths):
        add_tube_along_points(bm_leaf, vpts, 0.013, seg=6)
        for p_idx in range(len(vpts) - 1):
            p0, p1 = vpts[p_idx], vpts[p_idx + 1]
            for s in (0.14, 0.42, 0.70, 0.94):
                pt = p0.lerp(p1, s)
                side_ang = (1 if (p_idx + int(s * 10) + v_idx) % 2 == 0 else -1)
                add_leaf_blade(bm_leaf, pt, (0.50 + 0.28 * side_ang, side_ang * 0.42, side_ang * 1.15 + v_idx * 0.55), size=0.118 - p_idx * 0.010)
            if p_idx >= 1:
                out_sign = 1.0 if vpts[p_idx].x > 0 else -1.0
                target_bm = wis_bms[(v_idx + p_idx) % 3]
                r_len = 0.50 if p_idx == 1 else (0.62 if p_idx == 2 else 0.42)
                add_wisteria_raceme(target_bm, p0.lerp(p1, 0.55), length=r_len, florets=13, out_sign=out_sign, seed=v_idx * 5 + p_idx)

    link_mesh("RoofIvy_Leaves", bm_leaf, M["leaf"], parent, uv_scale=3.0)
    link_mesh("RoofIvy_WisteriaLavender", bm_wis_lav, M["wisteria_lavender"], parent)
    link_mesh("RoofIvy_WisteriaBlush", bm_wis_blush, M["wisteria_blush"], parent)
    link_mesh("RoofIvy_WisteriaCream", bm_wis_cream, M["wisteria_cream"], parent)

    # ---- Glowing Front & Rear Destination Signboards ("潮光号 · 07 / SALTLIGHT LINE")
    bm_sb_frame = bmesh.new()
    bm_sb_card = bmesh.new()
    for sy in (1.0, -1.0):
        # Bracket struts resting atop lower eaves brow
        for sx in (-0.42, 0.42):
            add_box(bm_iron, sx, sy * 3.86, 3.24, 0.04, 0.08, 0.24)
        add_box(bm_sb_frame, 0.0, sy * 3.92, 3.38, 1.24, 0.09, 0.34)
        add_rounded_uv_card(bm_sb_card, (0.0, sy * 3.97, 3.38), 1.16, 0.29, "Y+" if sy > 0 else "Y-")
    link_mesh("Signboard_Frame", bm_sb_frame, M["brass"], parent, uv_scale=2.5, bevel_w=0.012, bevel_seg=2)
    link_mesh("Signboard_Face", bm_sb_card, M["signboard"], parent, uv_mode="preserve")

    # ---- Turned Brass Front Roof Bell on curved yoke (above front brow!)
    add_tube_along_points(bm_iron, [Vector((-0.14, 3.16, 3.28)), Vector((-0.14, 3.16, 3.60)), Vector((0.14, 3.16, 3.60)), Vector((0.14, 3.16, 3.28))], 0.018, seg=8)
    add_lathe_z(bm_brass, [(0.025, 0.24), (0.055, 0.20), (0.075, 0.13), (0.115, 0.05), (0.138, 0.0), (0.118, 0.0), (0.08, 0.08)], seg=20, center=(0, 3.16, 3.32))

    # ---- 6 Coastal Brass-and-Glass Eaves Lanterns on graceful curved iron scroll brackets
    bm_lglow = bmesh.new()
    for sx in (-1.0, 1.0):
        for ly in (-2.42, 0.0, 2.42):
            bx = sx * 1.38
            # Scroll bracket from lower eaves edge
            b_pts = [
                Vector((sx * 1.14, ly, 3.04)),
                Vector((sx * 1.36, ly, 3.04)),
                Vector((sx * 1.44, ly, 2.98)),
                Vector((sx * 1.44, ly, 2.86)),
            ]
            add_tube_along_points(bm_iron, b_pts, 0.013, seg=6)
            lx = sx * 1.44
            # Lantern brass cap & bottom finial
            add_lathe_z(bm_copper, [(0.11, 0.0), (0.075, 0.05), (0.025, 0.09), (0.012, 0.11)], seg=12, center=(lx, ly, 2.75))
            add_lathe_z(bm_brass, [(0.085, 0.0), (0.05, -0.03), (0.012, -0.08)], seg=12, center=(lx, ly, 2.57))
            # Glowing amber seeded glass globe
            add_lathe_z(bm_lglow, [(0.068, 0.0), (0.086, 0.06), (0.084, 0.12), (0.066, 0.18)], seg=14, center=(lx, ly, 2.57))
            # Delicate vertical brass guard wires
            for gk in range(4):
                ga = gk * math.pi * 0.5 + math.pi * 0.25
                gx, gy = lx + math.cos(ga) * 0.088, ly + math.sin(ga) * 0.088
                add_cyl(bm_brass, gx, gy, 2.66, 0.005, 0.18, seg=6, axis="Z")

    link_mesh("RoofProps_Iron", bm_iron, M["iron"], parent, uv_scale=2.2)
    link_mesh("RoofProps_Brass", bm_brass, M["brass"], parent, uv_scale=2.8)
    link_mesh("RoofProps_Copper", bm_copper, M["copper"], parent, uv_scale=2.6)
    link_mesh("RoofProps_Porcelain", bm_porc, M["porcelain"], parent, uv_scale=2.0)
    link_mesh("RoofProps_OakRack", bm_oak, M["oak"], parent, uv_scale=0.9, bevel_w=0.006, bevel_seg=2)
    link_mesh("RoofProps_LanternGlow", bm_lglow, M["lamp_glow"], parent)


# ---------------------------------------------------------------------------
# 7. Exterior Lights (Hooded Brass Headlight, Rear Taillights, Corner Markers)
# ---------------------------------------------------------------------------
def build_lights(parent, M):
    bm_brass = bmesh.new()
    bm_head = bmesh.new()
    bm_tail = bmesh.new()
    bm_refl = bmesh.new()
    bm_lens = bmesh.new()

    # Large hooded brass locomotive headlight on front (+Y) nose
    prof_housing = [
        (0.11, -0.22), (0.20, -0.18), (0.26, -0.06), (0.27, 0.06), (0.295, 0.08), (0.295, 0.12), (0.255, 0.12)
    ]
    rings = []
    seg = 32
    for r, yoff in prof_housing:
        ring = []
        for i in range(seg):
            a = 2.0 * math.pi * i / seg
            ring.append(bm_brass.verts.new((math.cos(a) * r, 4.02 + yoff, 1.48 + math.sin(a) * r)))
        rings.append(ring)
    for k in range(len(rings) - 1):
        for i in range(seg):
            ni = (i + 1) % seg
            bm_brass.faces.new((rings[k][i], rings[k][ni], rings[k + 1][ni], rings[k + 1][i]))
    bm_brass.faces.new(rings[0][::-1])

    # Hollow parabolic silver reflector bowl inside bezel
    refl_prof = [(0.02, -0.13), (0.09, -0.115), (0.16, -0.075), (0.215, -0.015), (0.246, 0.065), (0.252, 0.09)]
    r_rings = []
    for r, yoff in refl_prof:
        ring = [bm_refl.verts.new((math.cos(2.0 * math.pi * i / seg) * r, 4.02 + yoff, 1.48 + math.sin(2.0 * math.pi * i / seg) * r)) for i in range(seg)]
        r_rings.append(ring)
    for k in range(len(r_rings) - 1):
        for i in range(seg):
            ni = (i + 1) % seg
            bm_refl.faces.new((r_rings[k][ni], r_rings[k][i], r_rings[k + 1][i], r_rings[k + 1][ni]))

    # Central warm glowing bulb & brass collar inside parabolic bowl
    add_cyl(bm_brass, 0.0, 3.91, 1.48, 0.032, 0.07, seg=14, axis="Y")
    bmesh.ops.create_uvsphere(bm_head, u_segments=16, v_segments=12, radius=0.068,
                              matrix=Matrix.Translation((0, 3.98, 1.48)) @ Matrix.Diagonal((1.0, 1.25, 1.0, 1.0)))

    # 4 tiny brass bezel latch clips around outer headlight rim
    for a_clip in (0.785, 2.356, 3.927, 5.498):
        cx_c = math.cos(a_clip) * 0.296
        cz_c = 1.48 + math.sin(a_clip) * 0.296
        add_box(bm_brass, cx_c, 4.115, cz_c, 0.032, 0.065, 0.022, rot=(0, -a_clip, 0))

    # Proper curved upper brass visor hood matching outer bezel radius
    v_seg = 24
    r_in, r_out = 0.270, 0.296
    y_back, y_front_top = 4.10, 4.29
    rings_v = []
    for rad in (r_in, r_out):
        r_back, r_front = [], []
        for i in range(v_seg + 1):
            a = -0.10 + (math.pi + 0.20) * (i / v_seg)
            y_ext = y_back + (y_front_top - y_back) * max(0.0, math.sin(a)) ** 0.75
            px = math.cos(a) * rad
            pz = 1.48 + math.sin(a) * rad
            r_back.append(bm_brass.verts.new((px, y_back, pz)))
            r_front.append(bm_brass.verts.new((px, y_ext, pz)))
        rings_v.append((r_back, r_front))
    (ib, if_), (ob, of) = rings_v
    for i in range(v_seg):
        bm_brass.faces.new((ob[i], ob[i + 1], of[i + 1], of[i]))
        bm_brass.faces.new((if_[i], if_[i + 1], ib[i + 1], ib[i]))
        bm_brass.faces.new((of[i], of[i + 1], if_[i + 1], if_[i]))
        bm_brass.faces.new((ib[i], ib[i + 1], ob[i + 1], ob[i]))
    bm_brass.faces.new((ib[0], ob[0], of[0], if_[0]))
    bm_brass.faces.new((ob[-1], ib[-1], if_[-1], of[-1]))

    # Clear convex glass lens sitting proudly in front of reflector bowl
    bmesh.ops.create_uvsphere(bm_lens, u_segments=24, v_segments=14, radius=0.252,
                              matrix=Matrix.Translation((0, 4.10, 1.48)) @ Matrix.Diagonal((1.0, 0.24, 1.0, 1.0)))

    # Rear twin ruby taillights (-Y) + front amber marker lamps cleanly on straight brow (±0.62!)
    for sx in (-1.0, 1.0):
        add_cyl(bm_brass, sx * 0.74, -3.93, 1.38, 0.135, 0.08, seg=20, axis="Y")
        bmesh.ops.create_uvsphere(bm_tail, u_segments=16, v_segments=10, radius=0.105,
                                  matrix=Matrix.Translation((sx * 0.74, -3.97, 1.38)) @ Matrix.Diagonal((1.0, 0.45, 1.0, 1.0)))
        # Upper front amber marker jewels with recessed brass bezel collar (clear of corner frieze!)
        mx, my, mz = sx * 0.62, 3.925, 2.96
        add_cyl(bm_brass, mx, my, mz, 0.086, 0.068, seg=18, axis="Y")
        add_cyl(bm_brass, mx, my + 0.025, mz, 0.068, 0.03, seg=18, axis="Y")
        bmesh.ops.create_uvsphere(bm_head, u_segments=14, v_segments=10, radius=0.056,
                                  matrix=Matrix.Translation((mx, my + 0.036, mz)) @ Matrix.Diagonal((1.0, 0.55, 1.0, 1.0)))

    link_mesh("Lights_BrassHousings", bm_brass, M["brass"], parent, uv_scale=2.5)
    link_mesh("Lights_ReflectorBowl", bm_refl, M["reflector"], parent)
    link_mesh("Lights_HeadlightLens", bm_lens, M["glass"], parent)
    link_mesh("Lights_HeadlightGlow", bm_head, M["headlight_glow"], parent)
    link_mesh("Lights_TaillightsGlow", bm_tail, M["tail_glow"], parent)


# ---------------------------------------------------------------------------
# 8. Rich Cozy Interior (Oak Floor, Arched Ribs, Velvet Benches, Brass Poles,
#    Straps, Pendant Lamps, Driver Console, Sleeping Calico Cat & Sketchbook!)
# ---------------------------------------------------------------------------
def build_interior(parent, M):
    bm_oak = bmesh.new()
    bm_mahog = bmesh.new()
    bm_velvet = bmesh.new()
    bm_sage = bmesh.new()
    bm_brass = bmesh.new()
    bm_leather = bmesh.new()
    bm_lamp = bmesh.new()

    # Honey-oak planked interior floor
    fpts = rounded_rect_pts(1.10, 3.80, 0.30, corner_seg=7)
    add_extruded_solid_z(bm_oak, fpts, 0.935, 0.965)
    # Brass doorway threshold plate
    add_box(bm_brass, 1.06, 0.0, 0.968, 0.16, 1.72, 0.012)

    # Interior arched mahogany ceiling ribs nestled cleanly inside clerestory vault
    for ry in (-2.40, -1.44, -0.48, 0.48, 1.44, 2.40):
        pts = []
        for i in range(11):
            tx = -1.0 + 2.0 * (i / 10.0)
            x = tx * 0.69
            z = 3.46 + math.cos(tx * math.pi * 0.5) * 0.14
            pts.append(Vector((x, ry, z)))
        add_tube_along_points(bm_mahog, pts, 0.032, seg=7)

    # Longitudinal plush wooden benches
    def add_bench(x_wall_sign, y0, y1):
        yc = (y0 + y1) * 0.5
        length = y1 - y0
        x_seat = x_wall_sign * 0.80
        # Carved varnished mahogany apron base & vertical end armrests
        add_box(bm_mahog, x_seat, yc, 1.18, 0.44, length, 0.38)
        for ye in (y0 + 0.04, y1 - 0.04):
            add_box(bm_mahog, x_seat, ye, 1.48, 0.50, 0.06, 0.30)
        # Plump velvet seat cushion & reclined backrest cushion
        add_box(bm_velvet, x_seat - x_wall_sign * 0.02, yc, 1.42, 0.46, length - 0.10, 0.12)
        add_box(bm_velvet, x_wall_sign * 1.01, yc, 1.66, 0.11, length - 0.10, 0.42)

    # Left bench (continuous)
    add_bench(-1.0, -3.15, 2.65)
    # Right bench (split cleanly around sliding doorway [-0.88, +0.88])
    add_bench(1.0, -3.15, -0.92)
    add_bench(1.0, 0.92, 2.65)

    # 4 Vertical Brushed-Brass Stanchion Poles & Twin Overhead Grab Rails (wider aisle)
    for px, py_p in [(-0.58, -1.65), (-0.58, 1.65), (0.58, -1.02), (0.58, 1.02)]:
        add_cyl(bm_brass, px, py_p, 2.02, 0.019, 2.12, seg=12, axis="Z")
        add_cyl(bm_brass, px, py_p, 0.975, 0.048, 0.03, seg=12, axis="Z")
        add_cyl(bm_brass, px, py_p, 3.04, 0.044, 0.03, seg=12, axis="Z")
    for sx in (-0.58, 0.58):
        add_cyl(bm_brass, sx, 0.0, 2.66, 0.016, 5.55, seg=10, axis="Y")
        # Ceiling hanger brackets
        for hy in (-2.5, -1.25, 0.0, 1.25, 2.5):
            add_cyl(bm_brass, sx, hy, 2.86, 0.010, 0.40, seg=8, axis="Z")
        # Hanging stitched-leather passenger grab straps (slight organic sway angle!)
        for idx, sy_s in enumerate([-2.2, -1.45, -0.5, 0.5, 1.45, 2.2]):
            if sx > 0 and abs(sy_s) < 0.8:
                continue
            sway = math.sin(idx * 1.9 + sx) * 0.08
            top = Vector((sx, sy_s, 2.65))
            mid = Vector((sx + sway * 0.25, sy_s + sway * 0.35, 2.40))
            add_tube_along_points(bm_leather, [top, mid], 0.014, seg=6)
            # Brass hand ring at bottom
            ring_pts = [
                mid + Vector((math.cos(a) * 0.055, sway * 0.3, math.sin(a) * 0.055 - 0.055))
                for a in [2.0 * math.pi * k / 12 for k in range(12)]
            ]
            add_tube_along_points(bm_brass, ring_pts, 0.010, seg=6, closed=True)

    # 3 Warm Milk-Glass & Brass Ceiling Pendant Lamps (inside clerestory ceiling vault!)
    for ly in (-1.90, 0.0, 1.90):
        add_cyl(bm_brass, 0, ly, 3.48, 0.09, 0.05, seg=14, axis="Z")
        add_cyl(bm_brass, 0, ly, 3.26, 0.016, 0.42, seg=10, axis="Z")
        add_lathe_z(bm_brass, [(0.03, 0.08), (0.075, 0.04), (0.14, 0.0)], seg=16, center=(0, ly, 3.04))
        bmesh.ops.create_uvsphere(bm_lamp, u_segments=14, v_segments=10, radius=0.115,
                                  matrix=Matrix.Translation((0, ly, 2.98)))

    # Front Driver's Mahogany Control Console, Brass Throttle Drum & Gauge Dial
    add_box(bm_mahog, -0.06, 3.36, 1.38, 1.18, 0.42, 0.84)
    add_box(bm_oak, -0.06, 3.35, 1.81, 1.24, 0.46, 0.05)
    # Brass master controller cylinder & oak handle
    add_cyl(bm_brass, -0.34, 3.22, 1.48, 0.14, 0.96, seg=16, axis="Z")
    add_cyl(bm_oak, -0.34, 3.22, 1.98, 0.16, 0.05, seg=16, axis="Z")
    add_tube_along_points(bm_brass, [Vector((-0.34, 3.22, 2.01)), Vector((-0.34, 3.04, 2.07))], 0.015, seg=8)
    add_cyl(bm_oak, -0.34, 3.02, 2.11, 0.024, 0.11, seg=10, axis="Z")
    # Small brass desk bell
    add_lathe_z(bm_brass, [(0.055, 0), (0.052, 0.02), (0.038, 0.045), (0.01, 0.058)], seg=14, center=(0.24, 3.24, 1.84))
    # Pressure gauge bezel + crisp dial face angled toward driver/POV
    add_cyl(bm_brass, 0.02, 3.24, 1.94, 0.095, 0.05, seg=16, axis="Y")
    bm_gauge = bmesh.new()
    add_rounded_uv_card(bm_gauge, (0.02, 3.21, 1.94), 0.165, 0.165, "Y-")

    # Driver's wooden stool
    add_cyl(bm_mahog, -0.10, 2.86, 1.44, 0.17, 0.045, seg=16, axis="Z")
    add_cyl(bm_brass, -0.10, 2.86, 1.20, 0.03, 0.46, seg=10, axis="Z")
    add_cyl(bm_brass, -0.10, 2.86, 0.98, 0.18, 0.03, seg=14, axis="Z")

    # ---- Cozy Hero Easter Egg: Sleeping Calico Cat on a sage cushion (front-right bench!)
    cx, cy, cz = 0.78, 1.66, 1.50
    # Plump sage woven pillow
    bmesh.ops.create_uvsphere(bm_sage, u_segments=16, v_segments=12, radius=0.25,
                              matrix=Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((1.05, 1.25, 0.34, 1.0)))
    bm_cat = bmesh.new()
    bm_cat_nose = bmesh.new()
    # Curled soft body (25% plumper & clearer silhouette!)
    bmesh.ops.create_uvsphere(bm_cat, u_segments=18, v_segments=12, radius=0.168,
                              matrix=Matrix.Translation((cx, cy + 0.01, cz + 0.115)) @ Euler((0, 0, -0.35)).to_matrix().to_4x4() @ Matrix.Diagonal((0.92, 1.28, 0.68, 1.0)))
    # Tucked round head facing gently toward cabin interior / passenger POV
    hx, hy, hz = cx - 0.06, cy - 0.16, cz + 0.185
    bmesh.ops.create_uvsphere(bm_cat, u_segments=16, v_segments=12, radius=0.106,
                              matrix=Matrix.Translation((hx, hy, hz)) @ Matrix.Diagonal((1.05, 0.96, 0.92, 1.0)))
    # Two soft triangular ears
    for ex, ey_e in ((-0.055, -0.02), (0.048, 0.02)):
        add_cone(bm_cat, hx + ex, hy + ey_e, hz + 0.095, 0.038, 0.006, 0.082, seg=8, axis="Z")
    # Tiny dark nose button + soft sleepy eye dots
    bmesh.ops.create_uvsphere(bm_cat_nose, u_segments=8, v_segments=6, radius=0.014,
                              matrix=Matrix.Translation((hx - 0.072, hy - 0.072, hz - 0.005)))
    for ex_o, ey_o in ((-0.045, -0.088), (0.025, -0.092)):
        add_box(bm_cat_nose, hx + ex_o, hy + ey_o, hz + 0.022, 0.028, 0.008, 0.008, rot=(0, 0, -0.35))
    # Curled plush tail hugging paws
    tail_pts = [
        Vector((cx + 0.07, cy + 0.16, cz + 0.09)),
        Vector((cx - 0.07, cy + 0.19, cz + 0.085)),
        Vector((cx - 0.17, cy + 0.08, cz + 0.085)),
        Vector((cx - 0.16, cy - 0.07, cz + 0.09)),
    ]
    add_tube_along_points(bm_cat, tail_pts, 0.032, seg=7)

    # ---- Terracotta Potted Coastal Daisy on left window ledge & Leather Sketchbook on left bench
    bm_pot = bmesh.new()
    bm_soil = bmesh.new()
    bm_fl_leaf = bmesh.new()
    bm_fl_pet = bmesh.new()
    bm_fl_ctr = bmesh.new()
    px, py_f, pz_f = -1.03, 0.72, 1.94
    add_lathe_z(bm_pot, [(0.055, 0), (0.08, 0.12), (0.09, 0.13), (0.09, 0.155), (0.072, 0.155)], seg=16, center=(px, py_f, pz_f))
    add_cyl(bm_soil, px, py_f, pz_f + 0.13, 0.072, 0.02, seg=14, axis="Z")
    for k in range(5):
        a = k * 1.25
        m = Matrix.Translation((px + math.cos(a) * 0.045, py_f + math.sin(a) * 0.045, pz_f + 0.175)) @ Euler((0.4, 0.2, a)).to_matrix().to_4x4() @ Matrix.Diagonal((1.4, 0.7, 0.3, 1.0))
        bmesh.ops.create_icosphere(bm_fl_leaf, subdivisions=1, radius=0.04, matrix=m)
    add_cyl(bm_fl_leaf, px, py_f, pz_f + 0.21, 0.008, 0.14, seg=6, axis="Z")
    bmesh.ops.create_uvsphere(bm_fl_ctr, u_segments=10, v_segments=8, radius=0.026, matrix=Matrix.Translation((px, py_f, pz_f + 0.285)))
    for pk in range(7):
        pa = pk * 2.0 * math.pi / 7.0
        mp = Matrix.Translation((px + math.cos(pa) * 0.042, py_f + math.sin(pa) * 0.042, pz_f + 0.28)) @ Euler((0, 0, pa)).to_matrix().to_4x4() @ Matrix.Diagonal((1.6, 0.75, 0.28, 1.0))
        bmesh.ops.create_icosphere(bm_fl_pet, subdivisions=1, radius=0.02, matrix=mp)

    # Traveler's sketchbook + brass thermos on left bench
    bm_book = bmesh.new()
    bm_pages = bmesh.new()
    bx, by, bz = -0.78, 1.22, 1.495
    add_box(bm_book, bx, by, bz, 0.24, 0.30, 0.028, rot=(0, 0, 0.24))
    add_box(bm_pages, bx + 0.006, by, bz, 0.22, 0.28, 0.020, rot=(0, 0, 0.24))
    add_cyl(bm_brass, -0.82, 1.62, 1.60, 0.042, 0.22, seg=14, axis="Z")
    add_cyl(bm_mahog, -0.82, 1.62, 1.72, 0.046, 0.045, seg=14, axis="Z")

    link_mesh("Interior_OakFloorAndBases", bm_oak, M["oak"], parent, uv_scale=0.85, bevel_w=0.01, bevel_seg=2)
    link_mesh("Interior_MahoganyRibsAndDesk", bm_mahog, M["mahogany"], parent, uv_scale=1.0, bevel_w=0.01, bevel_seg=2)
    link_mesh("Interior_VelvetBenches", bm_velvet, M["velvet"], parent, uv_scale=1.35, bevel_w=0.032, bevel_seg=3)
    link_mesh("Interior_CatCushion", bm_sage, M["cushion_sage"], parent, uv_scale=2.2)
    link_mesh("Interior_BrassPolesAndRails", bm_brass, M["brass"], parent, uv_scale=2.8)
    link_mesh("Interior_LeatherStraps", bm_leather, M["leather"], parent, uv_scale=2.5)
    link_mesh("Interior_PendantLamps", bm_lamp, M["lamp_glow"], parent)
    link_mesh("Interior_GaugeDial", bm_gauge, M["gauge"], parent, uv_mode="preserve")
    link_mesh("Interior_CalicoCat", bm_cat, M["cat"], parent, uv_scale=3.0)
    link_mesh("Interior_CatNose", bm_cat_nose, M["cat_dark"], parent)
    link_mesh("Interior_FlowerPot", bm_pot, M["clay"], parent, uv_scale=3.5)
    link_mesh("Interior_FlowerSoil", bm_soil, M["soil"], parent)
    link_mesh("Interior_FlowerLeaves", bm_fl_leaf, M["leaf"], parent, uv_scale=3.0)
    link_mesh("Interior_FlowerPetals", bm_fl_pet, M["blossom_cream"], parent)
    link_mesh("Interior_FlowerCenter", bm_fl_ctr, M["flower_center"], parent)
    link_mesh("Interior_SketchbookCover", bm_book, M["leather_dark"], parent, uv_scale=2.4, bevel_w=0.005, bevel_seg=2)
    link_mesh("Interior_SketchbookPages", bm_pages, M["paper"], parent)


# ---------------------------------------------------------------------------
# 9. SIGNATURE Rear Open-Air Coastal Observation Deck (车尾露天观景台)
# ---------------------------------------------------------------------------
def build_rear_observation_deck(parent, M):
    bm_oak = bmesh.new()
    bm_mahog = bmesh.new()
    bm_brass = bmesh.new()
    bm_iron = bmesh.new()
    bm_terra = bmesh.new()
    bm_glow = bmesh.new()
    bm_leaf = bmesh.new()
    bm_pink = bmesh.new()

    # Extended curved oak veranda floor platform (Y = -3.82 .. -5.02)
    segs = 12
    deck_pts = [(-1.14, -3.80), (1.14, -3.80)]
    for i in range(segs + 1):
        a = (i / segs) * math.pi  # 0 (+X) -> pi (-X)
        deck_pts.append((math.cos(a) * 1.14, -4.18 - math.sin(a) * 0.88))
    add_extruded_solid_z(bm_oak, deck_pts, 0.72, 0.945)

    # Iron under-brackets supporting the balcony overhang
    for sx in (-0.78, 0.0, 0.78):
        add_box(bm_iron, sx, -4.22, 0.65, 0.09, 0.95, 0.14)

    # Curved brass & mahogany balcony railing (top rail Z = 1.84, lower rail Z = 1.06)
    rail_top_pts = []
    rail_mid_pts = []
    rail_bot_pts = []
    for i in range(segs + 1):
        a = (i / segs) * math.pi
        px = math.cos(a) * 1.08
        py = -4.18 - math.sin(a) * 0.82
        rail_top_pts.append(Vector((px, py, 1.84)))
        rail_mid_pts.append(Vector((px, py, 1.44)))
        rail_bot_pts.append(Vector((px, py, 1.06)))
    # Connect back to body ends
    rail_top_pts = [Vector((1.08, -3.80, 1.84))] + rail_top_pts + [Vector((-1.08, -3.80, 1.84))]
    rail_bot_pts = [Vector((1.08, -3.80, 1.06))] + rail_bot_pts + [Vector((-1.08, -3.80, 1.06))]
    add_tube_along_points(bm_mahog, rail_top_pts, 0.036, seg=6)
    add_tube_along_points(bm_brass, rail_bot_pts, 0.022, seg=6)
    add_tube_along_points(bm_brass, rail_mid_pts, 0.014, seg=6)

    # Vertical turned brass balusters + S-scroll filigree rings around the open veranda arc
    for i in range(segs + 1):
        a = (i / segs) * math.pi
        px = math.cos(a) * 1.08
        py = -4.18 - math.sin(a) * 0.82
        add_cyl(bm_brass, px, py, 1.45, 0.016, 0.84, seg=10, axis="Z")
        if i % 2 == 0 and 0 < i < segs:
            bmesh.ops.create_uvsphere(bm_brass, u_segments=10, v_segments=8, radius=0.032, matrix=Matrix.Translation((px, py, 1.44)))
        # Delicate S-scroll brass filigree between balusters
        if i < segs:
            a_next = ((i + 1) / segs) * math.pi
            scroll_pts = []
            for s_k in range(9):
                ts = s_k / 8.0
                am = a + (a_next - a) * ts
                rad_s = 1.08
                p_x = math.cos(am) * rad_s
                p_y = -4.18 - math.sin(am) * 0.82
                p_z = 1.44 + math.sin(ts * 2.0 * math.pi) * 0.16
                scroll_pts.append(Vector((p_x, p_y, p_z)))
            add_tube_along_points(bm_brass, scroll_pts, 0.0085, seg=6)

    # Twin slender turned brass veranda canopy columns + curved wrought-brass scroll brackets + lanterns
    for sx in (-0.98, 0.98):
        add_lathe_z(bm_brass, [(0.055, 0.0), (0.042, 0.08), (0.028, 0.16), (0.026, 2.02), (0.044, 2.08), (0.032, 2.16)], seg=12, center=(sx, -4.46, 0.94))
        # Decorative S-scroll knee bracket connecting column to veranda canopy
        br_pts = [
            Vector((sx, -4.46, 2.52)),
            Vector((sx, -4.34, 2.66)),
            Vector((sx, -4.18, 2.86)),
            Vector((sx, -4.08, 3.00)),
        ]
        add_tube_along_points(bm_brass, br_pts, 0.011, seg=6)
        # Hanging warm veranda coach lantern beside each column
        add_tube_along_points(bm_iron, [Vector((sx, -4.46, 2.74)), Vector((sx * 1.12, -4.58, 2.72)), Vector((sx * 1.12, -4.58, 2.58))], 0.012, seg=6)
        add_lathe_z(bm_brass, [(0.085, 0.0), (0.04, 0.05), (0.01, 0.08)], seg=12, center=(sx * 1.12, -4.58, 2.50))
        add_lathe_z(bm_glow, [(0.055, 0.0), (0.068, 0.06), (0.052, 0.13)], seg=12, center=(sx * 1.12, -4.58, 2.37))

    # Delicate coastal glass wind chime (furin) + fluttering cream tanzaku strip hanging under rear eaves!
    bm_furin_glass = bmesh.new()
    bm_tanzaku = bmesh.new()
    fx_ch, fy_ch = -0.34, -4.64
    add_cyl(bm_brass, fx_ch, fy_ch, 2.94, 0.004, 0.18, seg=6, axis="Z")
    add_lathe_z(bm_furin_glass, [(0.065, 0.0), (0.072, 0.045), (0.056, 0.095), (0.025, 0.12), (0.006, 0.125)], seg=16, center=(fx_ch, fy_ch, 2.73))
    add_cyl(bm_brass, fx_ch, fy_ch, 2.66, 0.003, 0.16, seg=6, axis="Z")
    # Gently curling paper strip (tanzaku) catching the sea breeze
    t_pts = [
        (fx_ch, fy_ch, 2.58), (fx_ch + 0.01, fy_ch - 0.02, 2.48),
        (fx_ch + 0.025, fy_ch - 0.055, 2.38), (fx_ch + 0.015, fy_ch - 0.095, 2.28),
    ]
    for ti in range(len(t_pts) - 1):
        p0, p1 = Vector(t_pts[ti]), Vector(t_pts[ti + 1])
        hw = 0.032
        v0 = bm_tanzaku.verts.new(p0 + Vector((-hw, 0, 0)))
        v1 = bm_tanzaku.verts.new(p0 + Vector((hw, 0, 0)))
        v2 = bm_tanzaku.verts.new(p1 + Vector((hw, 0, 0)))
        v3 = bm_tanzaku.verts.new(p1 + Vector((-hw, 0, 0)))
        bm_tanzaku.faces.new((v0, v1, v2, v3))

    # Curved overhanging veranda canopy roof (solid closed shell with copper edge trim!)
    c_segs_u, c_segs_v = 14, 6
    c_verts_t, c_verts_b = [], []
    for j in range(c_segs_v + 1):
        tv = j / c_segs_v
        y = -3.86 - tv * 1.04
        droop = (tv ** 1.4) * 0.14
        rt, rb = [], []
        for i in range(c_segs_u + 1):
            tu = -1.0 + 2.0 * (i / c_segs_u)
            x = tu * 1.24 * (1.0 - tv * 0.08)
            arch = math.cos(tu * math.pi * 0.5) * 0.16
            rt.append(bm_terra.verts.new((x, y, 3.13 + arch - droop)))
            rb.append(bm_terra.verts.new((x, y, 3.03 + arch - droop)))
        c_verts_t.append(rt)
        c_verts_b.append(rb)
    for j in range(c_segs_v):
        for i in range(c_segs_u):
            bm_terra.faces.new((c_verts_t[j][i], c_verts_t[j][i + 1], c_verts_t[j + 1][i + 1], c_verts_t[j + 1][i]))
            bm_terra.faces.new((c_verts_b[j][i + 1], c_verts_b[j][i], c_verts_b[j + 1][i], c_verts_b[j + 1][i + 1]))
        bm_terra.faces.new((c_verts_b[j][0], c_verts_t[j][0], c_verts_t[j + 1][0], c_verts_b[j + 1][0]))
        bm_terra.faces.new((c_verts_t[j][-1], c_verts_b[j][-1], c_verts_b[j + 1][-1], c_verts_t[j + 1][-1]))
    for i in range(c_segs_u):
        bm_terra.faces.new((c_verts_t[0][i], c_verts_b[0][i], c_verts_b[0][i + 1], c_verts_t[0][i + 1]))
        bm_terra.faces.new((c_verts_b[-1][i], c_verts_t[-1][i], c_verts_t[-1][i + 1], c_verts_b[-1][i + 1]))
    rear_rim = [v.co.copy() + Vector((0, -0.02, 0)) for v in c_verts_b[-1]]
    add_tube_along_points(bm_brass, rear_rim, 0.028, seg=8)

    # Decorative flower planter box resting atop curved rear railing + sculpted multi-petal blooms + "07" plaque!
    add_box(bm_mahog, 0.0, -4.96, 1.88, 0.74, 0.24, 0.18)
    for fi, fx in enumerate((-0.26, -0.10, 0.08, 0.25)):
        # Layered leaf sprigs
        for li in range(3):
            la = (li - 1) * 0.8 + fi * 0.35
            m_lf = Matrix.Translation((fx, -4.97 - li * 0.02, 1.99)) @ Euler((0.65, 0.25 * (li - 1), la), "XYZ").to_matrix().to_4x4()
            p0 = bm_leaf.verts.new(m_lf @ Vector((0, 0, 0)))
            pl = bm_leaf.verts.new(m_lf @ Vector((-0.055, -0.06, 0.02)))
            pt = bm_leaf.verts.new(m_lf @ Vector((0, -0.16, -0.04)))
            pr = bm_leaf.verts.new(m_lf @ Vector((0.055, -0.06, 0.02)))
            bm_leaf.faces.new((p0, pl, pt, pr))
        # Sculpted 5-petal cupped flower heads
        fc = Vector((fx + (fi % 2 - 0.5) * 0.04, -5.00, 2.08 + (fi % 2) * 0.02))
        m_fl = Matrix.Translation(fc) @ Euler((0.38, 0.0, fi * 1.1), "XYZ").to_matrix().to_4x4()
        vc = bm_pink.verts.new(m_fl @ Vector((0, 0, -0.01)))
        for pk in range(5):
            a0 = 2.0 * math.pi * pk / 5.0
            am = a0 + math.pi / 5.0
            vl = bm_pink.verts.new(m_fl @ Vector((math.cos(a0) * 0.035, math.sin(a0) * 0.035, 0.015)))
            vt = bm_pink.verts.new(m_fl @ Vector((math.cos(am) * 0.062, math.sin(am) * 0.062, 0.028)))
            vr = bm_pink.verts.new(m_fl @ Vector((math.cos(a0 + 2.0 * math.pi / 5.0) * 0.035, math.sin(a0 + 2.0 * math.pi / 5.0) * 0.035, 0.015)))
            bm_pink.faces.new((vc, vl, vt))
            bm_pink.faces.new((vc, vt, vr))
    bm_num_rear = bmesh.new()
    add_box(bm_brass, 0.0, -5.06, 1.56, 0.54, 0.03, 0.28)
    add_rounded_uv_card(bm_num_rear, (0.0, -5.085, 1.56), 0.48, 0.24, "Y-")

    link_mesh("RearDeck_OakFloor", bm_oak, M["oak"], parent, uv_scale=0.85, bevel_w=0.015, bevel_seg=1)
    link_mesh("RearDeck_MahoganyRail", bm_mahog, M["mahogany"], parent, uv_scale=1.2)
    link_mesh("RearDeck_BrassBalusters", bm_brass, M["brass"], parent, uv_scale=2.5)
    link_mesh("RearDeck_IronSupports", bm_iron, M["iron"], parent, uv_scale=1.8)
    link_mesh("RearDeck_CanopyRoof", bm_terra, M["roof_terra"], parent, uv_scale=0.8)
    link_mesh("RearDeck_LanternGlow", bm_glow, M["lamp_glow"], parent)
    link_mesh("RearDeck_FurinGlass", bm_furin_glass, M["furin_glass"], parent)
    link_mesh("RearDeck_FurinTanzaku", bm_tanzaku, M["paper"], parent, smooth=False)
    link_mesh("RearDeck_PlanterLeaves", bm_leaf, M["leaf"], parent)
    link_mesh("RearDeck_PlanterBlooms", bm_pink, M["wisteria_blush"], parent)
    link_mesh("RearDeck_NumberPlate", bm_num_rear, M["number07"], parent, uv_mode="preserve")


# ---------------------------------------------------------------------------
# Main Build & Export
# ---------------------------------------------------------------------------
def main():
    print("=== Generating procedural PBR textures ===")
    tex_paths = pbr_textures.generate_all(TEX_DIR)
    print(f"Texture sets ready in {TEX_DIR}")

    clear_scene()
    M = build_materials(tex_paths)

    tram_root = new_empty("TramRoot", (0, 0, 0))
    body_pivot = new_empty("BodyPivot", (0, 0, 0), tram_root)

    build_bogie("Bogie_Front", 2.18, tram_root, M)
    build_bogie("Bogie_Rear", -2.18, tram_root, M)
    build_underframe(body_pivot, M)
    build_lower_body(body_pivot, M)
    build_upper_cabin(body_pivot, M)
    build_clerestory_roof(body_pivot, M)
    build_roof_props(body_pivot, M)
    build_lights(body_pivot, M)
    build_interior(body_pivot, M)
    build_rear_observation_deck(body_pivot, M)

    deps = bpy.context.evaluated_depsgraph_get()
    total_tris = 0
    total_meshes = 0
    for obj in bpy.data.objects:
        if obj.type == "MESH":
            total_meshes += 1
            eo = obj.evaluated_get(deps)
            m = eo.to_mesh()
            m.calc_loop_triangles()
            total_tris += len(m.loop_triangles)
            eo.to_mesh_clear()
    print(f"Built tram: {total_meshes} mesh objects, {total_tris:,} triangles")

    os.makedirs(os.path.dirname(BLEND_OUT), exist_ok=True)
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT, compress=True)
    print(f"Saved compressed Blender source: {BLEND_OUT}")

    os.makedirs(os.path.dirname(GLB_OUT), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=GLB_OUT,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_tangents=False,
        export_materials="EXPORT",
        export_image_format="WEBP",
        export_image_quality=85,
        export_lights=False,
        export_cameras=False,
    )
    size_mb = os.path.getsize(GLB_OUT) / (1024 * 1024)
    print(f"Exported GLB: {GLB_OUT} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
