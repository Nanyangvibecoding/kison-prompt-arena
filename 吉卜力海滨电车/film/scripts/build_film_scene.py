"""
Master Film Scene Assembly for Saltlight Line (潮光号 · 30s Cinematic Short Film).

Reuses final-optimized assets from assets/blend/*.blend, applies feature-film Cycles
look-dev shaders, constructs the full coastal viaduct world, animates 30s (720 frames
@ 24 fps) across 4 distinct wallpaper-grade hero shots:
  - Shot 1 (F1..192, KF 96):   Morning Break (破云) — Nishita cerulean morning + god rays
  - Shot 2 (F193..360, KF 276): Mist & Rainbow (水雾虹桥) — 3-tier waterfall + spray + rainbow
  - Shot 3 (F361..552, KF 468): Molten Gold & Cloud Whale (熔金鲸影) — Sunset mirror ocean + whale
  - Shot 4 (F553..720, KF 648): Blue-Hour Lanterns (星火潮光) — Twilight + lighthouse beam + fireflies

Saves compressed, fully-packed GPU-farm-ready .blend to:
  吉卜力海滨电车/film/saltlight_short.blend
"""

import os
import sys
import math
import bmesh
import bpy
from mathutils import Vector, Euler
from bpy_extras.object_utils import world_to_camera_view

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import lookdev_shaders
import build_environment as env

FILM_DIR = os.path.dirname(SCRIPT_DIR)
PROJECT_DIR = os.path.dirname(FILM_DIR)
BLEND_SRC_DIR = os.path.join(PROJECT_DIR, "assets", "blend")
FILM_BLEND_OUT = os.path.join(FILM_DIR, "saltlight_short.blend")


# ---------------------------------------------------------------------------
# 1. Clean Asset Append Helper
# ---------------------------------------------------------------------------
def append_blend_collection(filename, col_name):
    path = os.path.join(BLEND_SRC_DIR, filename)
    col = bpy.data.collections.new(col_name)
    bpy.context.scene.collection.children.link(col)
    with bpy.data.libraries.load(path, link=False) as (data_from, data_to):
        data_to.objects = list(data_from.objects)
    roots = []
    for obj in data_to.objects:
        if obj is None:
            continue
        col.objects.link(obj)
        if obj.parent is None:
            roots.append(obj)
    return col, roots


def find_by_prefix(objs, prefix):
    for o in objs:
        if o.name.startswith(prefix):
            return o
    return None


def import_all_assets():
    assets = {}
    _, roots = append_blend_collection("tram.blend", "Asset_Tram")
    assets["tram"] = find_by_prefix(roots, "TramRoot")

    _, roots = append_blend_collection("station.blend", "Asset_Station")
    assets["station"] = find_by_prefix(roots, "StationRoot")

    _, roots = append_blend_collection("lighthouse.blend", "Asset_Lighthouse")
    assets["lighthouse"] = find_by_prefix(roots, "LighthouseRoot")

    _, roots = append_blend_collection("windmill.blend", "Asset_Windmill")
    assets["windmill"] = find_by_prefix(roots, "WindmillRoot")

    _, roots = append_blend_collection("sky_whale.blend", "Asset_SkyWhale")
    assets["sky_whale"] = find_by_prefix(roots, "SkyWhaleRoot")

    _, roots = append_blend_collection("balloon.blend", "Asset_Balloon")
    assets["balloon"] = find_by_prefix(roots, "BalloonRoot")

    _, roots = append_blend_collection("town_houses.blend", "Asset_TownHouses")
    assets["houses"] = {
        "House_Bakery": find_by_prefix(roots, "House_Bakery"),
        "House_Villa": find_by_prefix(roots, "House_Villa"),
        "House_Cafe": find_by_prefix(roots, "House_Cafe"),
    }
    return assets


# ---------------------------------------------------------------------------
# 2. Keyframe Helpers
# ---------------------------------------------------------------------------
def key_interp_constant(id_block, data_path=None):
    ad = getattr(id_block, "animation_data", None)
    if not ad or not ad.action:
        return
    for fc in ad.action.fcurves:
        if data_path is None or fc.data_path == data_path:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"


def set_key(obj, path, frame, val, constant=False):
    parts = path.split(".")
    target = obj
    for p in parts[:-1]:
        target = getattr(target, p)
    setattr(target, parts[-1], val)
    obj.keyframe_insert(data_path=path, frame=frame)
    if constant:
        key_interp_constant(obj, path)


# ---------------------------------------------------------------------------
# 3. Unified 4-Mood World Shader (Nishita Morning/Noon/Sunset + Blue-Hour Sky)
# ---------------------------------------------------------------------------
def build_world_shader(scene):
    w = bpy.data.worlds.new("SaltlightWorld")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (960, 0)

    # ---- Branch A: Physical Nishita Sky (Shots 1, 2, 3) ----
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.name = "NishitaSky"
    sky.sky_type = "NISHITA"
    sky.sun_disc = True
    sky.sun_size = math.radians(1.1)
    sky.sun_intensity = 1.15
    sky.altitude = 120.0
    sky.location = (-360, 260)

    sky_hsv = nt.nodes.new("ShaderNodeHueSaturation")
    sky_hsv.name = "SkyHSV"
    sky_hsv.inputs["Hue"].default_value = 0.5
    sky_hsv.inputs["Saturation"].default_value = 1.0
    sky_hsv.inputs["Value"].default_value = 1.0
    sky_hsv.location = (-60, 260)

    bg_day = nt.nodes.new("ShaderNodeBackground")
    bg_day.name = "DayBg"
    bg_day.location = (220, 260)
    nt.links.new(sky.outputs["Color"], sky_hsv.inputs["Color"])
    nt.links.new(sky_hsv.outputs["Color"], bg_day.inputs["Color"])

    # ---- Branch B: Shinkai Blue-Hour Twilight Sky + Stars (Shot 4) ----
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-960, -240)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-740, -240)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    # Vertical twilight ramp: warm coral-peach horizon glow -> indigo -> deep sapphire zenith
    grad = nt.nodes.new("ShaderNodeValToRGB")
    grad.color_ramp.interpolation = "B_SPLINE"
    grad.location = (-460, -140)
    els = grad.color_ramp.elements
    els[0].position = 0.0
    els[0].color = (0.04, 0.06, 0.14, 1.0)    # sea-dark below horizon
    els[1].position = 0.55
    els[1].color = (0.012, 0.036, 0.14, 1.0)  # deep velvety Shinkai sapphire zenith
    e1 = grad.color_ramp.elements.new(0.025)
    e1.color = (0.96, 0.38, 0.16, 1.0)        # fading coral-peach afterglow right at horizon
    e2 = grad.color_ramp.elements.new(0.11)
    e2.color = (0.34, 0.18, 0.38, 1.0)        # violet-rose twilight belt
    e3 = grad.color_ramp.elements.new(0.22)
    e3.color = (0.045, 0.10, 0.28, 1.0)       # rich twilight cobalt
    nt.links.new(sep.outputs["Z"], grad.inputs["Fac"])

    # Twinkling subtle stars in upper sky (Z > 0.16)
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 210.0
    vor.location = (-720, -480)
    nt.links.new(tc.outputs["Generated"], vor.inputs["Vector"])

    st_r = nt.nodes.new("ShaderNodeValToRGB")
    st_r.location = (-480, -480)
    st_r.color_ramp.elements[0].position = 0.0
    st_r.color_ramp.elements[0].color = (1.0, 0.94, 0.84, 1.0)
    st_r.color_ramp.elements[1].position = 0.055
    st_r.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(vor.outputs["Distance"], st_r.inputs["Fac"])

    z_mask = nt.nodes.new("ShaderNodeMapRange")
    z_mask.inputs["From Min"].default_value = 0.16
    z_mask.inputs["From Max"].default_value = 0.42
    z_mask.location = (-480, -340)
    nt.links.new(sep.outputs["Z"], z_mask.inputs["Value"])

    mix_stars = nt.nodes.new("ShaderNodeMix")
    mix_stars.data_type = "RGBA"
    mix_stars.blend_type = "ADD"
    mix_stars.location = (-120, -220)
    nt.links.new(z_mask.outputs["Result"], mix_stars.inputs["Factor"])
    nt.links.new(grad.outputs["Color"], mix_stars.inputs[6])
    nt.links.new(st_r.outputs["Color"], mix_stars.inputs[7])

    bg_night = nt.nodes.new("ShaderNodeBackground")
    bg_night.name = "NightBg"
    bg_night.inputs["Strength"].default_value = 1.50
    bg_night.location = (220, -180)
    nt.links.new(mix_stars.outputs[2], bg_night.inputs["Color"])

    # Mix Day/Sunset Nishita <-> Blue Hour
    mix_val = nt.nodes.new("ShaderNodeValue")
    mix_val.name = "WorldNightMix"
    mix_val.outputs[0].default_value = 0.0
    mix_val.location = (220, 40)

    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.location = (620, 40)
    nt.links.new(mix_val.outputs[0], mix_sh.inputs["Fac"])
    nt.links.new(bg_day.outputs["Background"], mix_sh.inputs[1])
    nt.links.new(bg_night.outputs["Background"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])

    # ---- Keyframe 4 Distinct Lighting Moods (CONSTANT cuts!) ----
    # Empirically verified Blender 4.0.2 Nishita azimuth: sun_dir_xy = (sin(rot), cos(rot)).
    moods = [
        # (frame, elev_deg, rot_deg, air, dust, ozone, sun_int, day_str, night_mix, exposure, sky_sat)
        (1,   21.0, 212.0, 1.05, 0.28, 5.2, 1.18, 0.44, 0.0, -0.30, 1.28),  # Shot 1: Crisp Shinkai Morning Break
        (193, 25.0,  86.0, 1.05, 0.45, 4.2, 1.12, 0.34, 0.0, -0.48, 1.24),  # Shot 2: Sunlit Summer Waterfall Spray
        (361,  2.6,  29.0, 1.60, 2.25, 2.9, 1.45, 0.42, 0.0, -0.25, 1.12),  # Shot 3: Molten Gold Sunset Horizon
        (553,  2.0,  29.0, 1.50, 2.00, 2.0, 1.00, 0.35, 1.0,  0.22, 1.00),  # Shot 4: Velvety Shinkai Blue Hour
    ]
    for f, el, rot, air, dust, oz, si, ds, nm, exp, sat in moods:
        sky.sun_elevation = math.radians(el)
        sky.keyframe_insert("sun_elevation", frame=f)
        sky.sun_rotation = math.radians(rot)
        sky.keyframe_insert("sun_rotation", frame=f)
        sky.air_density = air
        sky.keyframe_insert("air_density", frame=f)
        sky.dust_density = dust
        sky.keyframe_insert("dust_density", frame=f)
        sky.ozone_density = oz
        sky.keyframe_insert("ozone_density", frame=f)
        sky.sun_intensity = si
        sky.keyframe_insert("sun_intensity", frame=f)
        sky_hsv.inputs["Saturation"].default_value = sat
        sky_hsv.inputs["Saturation"].keyframe_insert("default_value", frame=f)
        bg_day.inputs["Strength"].default_value = ds
        bg_day.inputs["Strength"].keyframe_insert("default_value", frame=f)
        mix_val.outputs[0].default_value = nm
        mix_val.outputs[0].keyframe_insert("default_value", frame=f)
        scene.view_settings.exposure = exp
        scene.view_settings.keyframe_insert("exposure", frame=f)

    # Set CONSTANT interpolation on world shader & exposure keyframes
    if w.node_tree.animation_data and w.node_tree.animation_data.action:
        for fc in w.node_tree.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"
    key_interp_constant(scene, "view_settings.exposure")


# ---------------------------------------------------------------------------
# 4. Tram Practical Lights + Lighthouse Volumetric Fresnel Beam
# ---------------------------------------------------------------------------
def build_practical_lights(assets, env_handles):
    tram = assets["tram"]
    col = bpy.data.collections.new("Lights")
    bpy.context.scene.collection.children.link(col)

    # 3 Warm 2600K Interior Cabin Pendant Point Lights (spill out through thin Fresnel glass!)
    interior_lights = []
    for idx, ly in enumerate((-1.85, 0.0, 1.85)):
        ld = bpy.data.lights.new(f"Tram_CabinLight_{idx}", "POINT")
        ld.color = (1.0, 0.68, 0.30)
        ld.shadow_soft_size = 0.22
        lo = bpy.data.objects.new(f"Tram_CabinLight_{idx}", ld)
        lo.location = (0.0, ly, 2.75)
        lo.parent = tram
        col.objects.link(lo)
        interior_lights.append(ld)

    # Rear Open Veranda Warm Coach Lantern Light
    vd = bpy.data.lights.new("Tram_VerandaLight", "POINT")
    vd.color = (1.0, 0.70, 0.32)
    vd.shadow_soft_size = 0.18
    vo = bpy.data.objects.new("Tram_VerandaLight", vd)
    vo.location = (0.0, -4.45, 2.38)
    vo.parent = tram
    col.objects.link(vo)

    # Front Headlight Spot Cone illuminating wet rails & mist ahead
    hd = bpy.data.lights.new("Tram_HeadlightSpot", "SPOT")
    hd.color = (1.0, 0.84, 0.52)
    hd.spot_size = math.radians(38.0)
    hd.spot_blend = 0.48
    hd.shadow_soft_size = 0.16
    ho = bpy.data.objects.new("Tram_HeadlightSpot", hd)
    ho.location = (0.0, 4.25, 1.48)
    ho.rotation_euler = (math.radians(82.0), 0.0, 0.0)  # points forward along +Y gently downward
    ho.parent = tram
    col.objects.link(ho)

    # Animate tram practical light intensities by shot
    for f, cab_e, ver_e, head_e in (
        (1,   180.0,  60.0,   400.0),   # Morning subtle cabin warmth
        (193, 240.0,  90.0,   600.0),   # Waterfall mist glow
        (361, 950.0, 480.0,  2200.0),   # Molten dusk glowing amber windows
        (553, 1050.0, 560.0,  850.0),   # Blue hour cozy hero lantern spill (no blown station wall!)
    ):
        for ld in interior_lights:
            ld.energy = cab_e
            ld.keyframe_insert("energy", frame=f)
            key_interp_constant(ld, "energy")
        vd.energy = ver_e
        vd.keyframe_insert("energy", frame=f)
        key_interp_constant(vd, "energy")
        hd.energy = head_e
        hd.keyframe_insert("energy", frame=f)
        key_interp_constant(hd, "energy")

    # Lighthouse Sweeping Volumetric Golden Fresnel Beam!
    lh = assets.get("lighthouse")
    beacon = None
    if lh:
        for ch in lh.children_recursive:
            if ch.name.startswith("LighthouseBeacon") and ch.type == "EMPTY":
                beacon = ch
                break
    if beacon is not None:
        lh_beacon_world = env_handles["lighthouse_pos"]
        beam_target_world = Vector((210.0, -35.0, 30.0))
        d_world = (beam_target_world - lh_beacon_world).normalized()
        lh_rot_inv = Euler((0.0, 0.0, math.radians(-115.0))).to_matrix().inverted()
        d_local = (lh_rot_inv @ d_world).normalized()

        bd = bpy.data.lights.new("LighthouseBeamSpot", "SPOT")
        bd.color = (1.0, 0.84, 0.50)
        bd.spot_size = math.radians(15.0)
        bd.spot_blend = 0.42
        bd.shadow_soft_size = 0.75
        bo = bpy.data.objects.new("LighthouseBeamSpot", bd)
        bo.location = (0.0, 0.0, 0.0)
        bo.rotation_euler = d_local.to_track_quat("-Z", "Y").to_euler()
        bo.parent = beacon
        col.objects.link(bo)

        # Volumetric tapered searchlight cone aligned identically along spot -Z axis
        bm_cone = bmesh.new()
        bmesh.ops.create_cone(
            bm_cone, cap_ends=True, cap_tris=False, segments=24,
            radius1=0.75, radius2=17.5, depth=140.0,
            matrix=Euler((0.0, 0.0, 0.0)).to_matrix().to_4x4(),
        )
        for v in bm_cone.verts:
            v.co.z += 70.0  # apex radius 0.75 at Z=0.0, far radius 17.5 at Z=140.0
        bmesh.ops.recalc_face_normals(bm_cone, faces=bm_cone.faces)
        mesh_cone = bpy.data.meshes.new("LighthouseBeamCone")
        bm_cone.to_mesh(mesh_cone)
        bm_cone.free()
        for p in mesh_cone.polygons:
            p.use_smooth = True
        cone_obj = bpy.data.objects.new("LighthouseBeamCone", mesh_cone)
        cone_obj.data.materials.append(lookdev_shaders.make_beacon_cone_mat(density=0.022))
        cone_obj.location = (0.0, 0.0, 0.0)
        cone_obj.rotation_euler = (math.pi, 0.0, 0.0)  # local +Z fade aligns to spot -Z
        cone_obj.parent = bo
        cone_obj.visible_shadow = False
        cone_obj.visible_diffuse = False
        cone_obj.visible_glossy = False
        col.objects.link(cone_obj)
        env_handles["shot_volumes"]["s04"].append(cone_obj)
        env_handles["beacon_spot_obj"] = bo

        for f, e_val in ((1, 0.0), (193, 0.0), (361, 0.0), (553, 1200000.0)):
            bd.energy = e_val
            bd.keyframe_insert("energy", frame=f)
            key_interp_constant(bd, "energy")

        # Gentle sweep across twilight sky during Shot 4 (aims across tram frame at KF 648!)
        beacon.rotation_euler = (0, 0, math.radians(-18.0))
        beacon.keyframe_insert("rotation_euler", frame=553)
        beacon.rotation_euler = (0, 0, math.radians(0.0))
        beacon.keyframe_insert("rotation_euler", frame=648)
        beacon.rotation_euler = (0, 0, math.radians(20.0))
        beacon.keyframe_insert("rotation_euler", frame=720)

    # Isolate Cloud Whale strictly to Shot 3 so it never photobombs Shot 2!
    if assets.get("sky_whale"):
        wh_root = assets["sky_whale"]
        env_handles["shot_volumes"]["s03"].append(wh_root)
        env_handles["shot_volumes"]["s03"].extend(wh_root.children_recursive)

    # Zero-cost per-shot visibility toggling for clouds, spray, god-ray volume, gobos, whale & beam cone
    shot_vis = {
        "s01": [(1, False), (193, True)],
        "s02": [(1, True), (193, False), (361, True)],
        "s03": [(1, True), (361, False), (553, True)],
        "s04": [(1, True), (553, False)],
    }
    for key, kf_list in shot_vis.items():
        for obj in env_handles["shot_volumes"].get(key, ()):
            for fr, hid in kf_list:
                obj.hide_render = hid
                obj.keyframe_insert("hide_render", frame=fr)
                obj.hide_viewport = hid
                obj.keyframe_insert("hide_viewport", frame=fr)
            key_interp_constant(obj, "hide_render")
            key_interp_constant(obj, "hide_viewport")

    # Toggle fireflies visible ONLY in Shot 4 (blue hour)
    ff = env_handles.get("fireflies")
    if ff:
        for f, hid in ((1, True), (552, True), (553, False)):
            ff.hide_render = hid
            ff.keyframe_insert("hide_render", frame=f)
            ff.hide_viewport = hid
            ff.keyframe_insert("hide_viewport", frame=f)
        key_interp_constant(ff, "hide_render")
        key_interp_constant(ff, "hide_viewport")

    # Toggle delicate whale starlight speckles only softly in dusk (0.0 in day)
    w_mat = bpy.data.materials.get("Mat_WhaleSkin")
    if w_mat and w_mat.use_nodes:
        bv = w_mat.node_tree.nodes.get("BioEmissionStrength")
        if bv:
            bv.outputs[0].default_value = 0.0
            bv.outputs[0].keyframe_insert("default_value", frame=1)
            bv.outputs[0].default_value = 0.85
            bv.outputs[0].keyframe_insert("default_value", frame=361)
            key_interp_constant(w_mat.node_tree, 'nodes["BioEmissionStrength"].outputs[0].default_value')


# ---------------------------------------------------------------------------
# 5. Animate Tram, Wheels, Windmill, Whale & Ocean
# ---------------------------------------------------------------------------
def animate_scene(assets, env_handles):
    tram = assets["tram"]
    # Gather wheels for smooth rolling rotation
    wheels = [o for o in tram.children_recursive if "_Wheel_" in o.name and o.type == "EMPTY"]

    shot_ranges = [
        (1,   192, 0.14, 0.28),  # Shot 1: Crossing west viaduct out of village
        (193, 360, 0.37, 0.47),  # Shot 2: Entering Emerald Falls spray & rainbow
        (361, 552, 0.56, 0.68),  # Shot 3: Sweeping sunset sea span facing Cloud Whale
        (553, 720, 0.76, 0.87),  # Shot 4: Arriving toward glowing East Cape lighthouse
    ]
    dist_accum = 0.0
    prev_p = None
    for f0, f1, t0, t1 in shot_ranges:
        for step in range(9):
            u = step / 8.0
            fr = int(round(f0 + (f1 - f0) * u))
            t = t0 + (t1 - t0) * u
            p = env.track_point(t)
            yaw = env.track_yaw(t)
            # Subtle organic rail sway
            roll = math.sin(fr * 0.12) * 0.008
            tram.location = (p.x, p.y, p.z)
            tram.rotation_euler = (0.0, roll, yaw)
            tram.keyframe_insert("location", frame=fr)
            tram.keyframe_insert("rotation_euler", frame=fr)

            if prev_p is not None and step > 0:
                dist_accum += (p - prev_p).length
            prev_p = p
            wheel_ang = -dist_accum / 0.36
            for w_obj in wheels:
                w_obj.rotation_euler = (wheel_ang, 0.0, 0.0)
                w_obj.keyframe_insert("rotation_euler", frame=fr)

    # Set linear/constant jumps between shots on tram position so cuts are clean
    if tram.animation_data and tram.animation_data.action:
        for fc in tram.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
                if kp.co[0] in (192, 360, 552):
                    kp.interpolation = "CONSTANT"

    # Windmill rotating sails
    wm = assets.get("windmill")
    if wm:
        for ch in wm.children_recursive:
            if ch.name.startswith("WindmillBlades") and ch.type == "EMPTY":
                ch.rotation_euler = (0.0, 0.0, 0.0)
                ch.keyframe_insert("rotation_euler", frame=1)
                ch.rotation_euler = (0.0, math.radians(540.0), 0.0)
                ch.keyframe_insert("rotation_euler", frame=720)
                break

    # Cloud Whale gentle soaring arc forward along snout heading (-0.95, +0.31, +0.22)
    wh = assets.get("sky_whale")
    if wh:
        tail = next((c for c in wh.children_recursive if c.name.startswith("WhaleTail") and c.type == "EMPTY"), None)
        wh.location = (116.0, 108.5, 34.5)
        wh.keyframe_insert("location", frame=361)
        wh.location = (105.0, 112.0, 37.0)
        wh.keyframe_insert("location", frame=468)
        wh.location = (93.5, 115.8, 39.8)
        wh.keyframe_insert("location", frame=552)
        if tail:
            for fr, ang in ((361, -9.0), (415, 5.0), (468, 14.0), (520, 4.0), (552, -8.0)):
                tail.rotation_euler = (math.radians(ang), 0.0, 0.0)
                tail.keyframe_insert("rotation_euler", frame=fr)

    # Ocean Modifier animated gentle swell
    om = env_handles["ocean_mod"]
    om.time = 1.0
    om.keyframe_insert("time", frame=1)
    om.time = 16.0
    om.keyframe_insert("time", frame=720)


# ---------------------------------------------------------------------------
# 6. 4 Wallpaper-Grade Cinematic Cameras & Timeline Markers
# ---------------------------------------------------------------------------
def _make_cam(name, col, lens, fstop, loc, target):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_start = 0.2
    cd.clip_end = 2600.0
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = fstop
    cd.dof.aperture_blades = 0
    cd.dof.focus_distance = (Vector(target) - Vector(loc)).length
    co = bpy.data.objects.new(name, cd)
    co.location = loc
    d = Vector(target) - Vector(loc)
    co.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(co)
    return co, cd


def build_cameras(scene):
    col = bpy.data.collections.new("Cameras")
    scene.collection.children.link(col)

    def tram_at(t):
        return env.track_point(t), env.track_tangent(t), env.track_right(t)

    # Shot 1 (KF 96 -> t=0.21): Elevated sea-side 3/4 view diagonally across sweeping arches, cloud sea below, West village + windmill + cumulus above!
    p1, tan1, rgt1 = tram_at(0.21)
    cam1, cd1 = _make_cam(
        "Cam_01_Morning", col, lens=28.0, fstop=4.8,
        loc=p1 + tan1 * 23.0 + rgt1 * 24.0 + Vector((0, 0, 5.8)),
        target=p1 - tan1 * 10.0 - rgt1 * 4.5 + Vector((0, 0, 1.0))
    )
    for fr, t_off in ((1, 0.14), (96, 0.21), (192, 0.28)):
        pi, ti, ri = tram_at(t_off)
        loc_i = pi + ti * 23.0 + ri * 24.0 + Vector((0, 0, 5.8))
        tgt_i = pi - ti * 10.0 - ri * 4.5 + Vector((0, 0, 1.0))
        cam1.location = loc_i
        cam1.rotation_euler = (tgt_i - loc_i).to_track_quat("-Z", "Y").to_euler()
        cam1.keyframe_insert("location", frame=fr)
        cam1.keyframe_insert("rotation_euler", frame=fr)
        cd1.dof.focus_distance = (pi - loc_i).length
        cd1.dof.keyframe_insert("focus_distance", frame=fr)

    # Shot 2 (KF 276 -> t=0.42): Heroic tram foreground + wet rails + soaring 3-tier waterfall & rainbow!
    p2, tan2, rgt2 = tram_at(0.42)
    cam2, cd2 = _make_cam(
        "Cam_02_Waterfall", col, lens=26.0, fstop=4.2,
        loc=p2 - tan2 * 23.5 + rgt2 * 17.5 + Vector((0, 0, 3.0)),
        target=p2 + tan2 * 5.0 - rgt2 * 4.5 + Vector((0, 0, 10.2))
    )
    for fr, t_off in ((193, 0.37), (276, 0.42), (360, 0.47)):
        pi, ti, ri = tram_at(t_off)
        loc_i = pi - ti * 23.5 + ri * 17.5 + Vector((0, 0, 3.0))
        tgt_i = pi + ti * 5.0 - ri * 4.5 + Vector((0, 0, 10.2))
        cam2.location = loc_i
        cam2.rotation_euler = (tgt_i - loc_i).to_track_quat("-Z", "Y").to_euler()
        cam2.keyframe_insert("location", frame=fr)
        cam2.keyframe_insert("rotation_euler", frame=fr)
        cd2.dof.focus_distance = (pi - loc_i).length
        cd2.dof.keyframe_insert("focus_distance", frame=fr)

    # Shot 3 (KF 468 -> t=0.627): Sweeping sunset ocean mirror, silhouetted arches, colossal Cloud Whale soaring upper-right!
    aim_dir_3 = Vector((
        math.sin(math.radians(26.0)),
        math.cos(math.radians(26.0)),
        math.sin(math.radians(-2.2)),
    ))
    p3, tan3, rgt3 = tram_at(0.627)
    loc3 = p3 + rgt3 * 44.0 + tan3 * 5.0 + Vector((0, 0, 5.0))
    cam3, cd3 = _make_cam(
        "Cam_03_DuskWhale", col, lens=40.0, fstop=4.5,
        loc=loc3,
        target=loc3 + aim_dir_3 * 120.0
    )
    for fr, t_off in ((361, 0.56), (468, 0.627), (552, 0.68)):
        pi, ti, ri = tram_at(t_off)
        loc_i = pi + ri * 44.0 + ti * 5.0 + Vector((0, 0, 5.0))
        tgt_i = loc_i + aim_dir_3 * 120.0
        cam3.location = loc_i
        cam3.rotation_euler = (tgt_i - loc_i).to_track_quat("-Z", "Y").to_euler()
        cam3.keyframe_insert("location", frame=fr)
        cam3.keyframe_insert("rotation_euler", frame=fr)
        cd3.dof.focus_distance = (pi - loc_i).length
        cd3.dof.keyframe_insert("focus_distance", frame=fr)

    # Shot 4 (KF 648 -> t=0.822): Rear veranda + supporting arch chase view toward glowing East Cape town & lighthouse beam!
    p4, tan4, rgt4 = tram_at(0.822)
    cam4, cd4 = _make_cam(
        "Cam_04_BlueHour", col, lens=30.0, fstop=2.6,
        loc=p4 - tan4 * 15.8 + rgt4 * 10.6 + Vector((0, 0, 3.8)),
        target=Vector((114.0, -5.0, 26.5))
    )
    for fr, t_off in ((553, 0.76), (648, 0.822), (720, 0.87)):
        pi, ti, ri = tram_at(t_off)
        loc_i = pi - ti * 15.8 + ri * 10.6 + Vector((0, 0, 3.8))
        tgt_i = Vector((114.0, -5.0, 26.5)) + (pi - p4) * 0.25
        cam4.location = loc_i
        cam4.rotation_euler = (tgt_i - loc_i).to_track_quat("-Z", "Y").to_euler()
        cam4.keyframe_insert("location", frame=fr)
        cam4.keyframe_insert("rotation_euler", frame=fr)
        cd4.dof.focus_distance = (pi - loc_i).length
        cd4.dof.keyframe_insert("focus_distance", frame=fr)

    # Bind Timeline Markers for automatic camera switching
    for fr, mname, cam in (
        (1,   "S01_Morning",   cam1),
        (193, "S02_Waterfall", cam2),
        (361, "S03_DuskWhale", cam3),
        (553, "S04_BlueHour",  cam4),
    ):
        mk = scene.timeline_markers.new(mname, frame=fr)
        mk.camera = cam

    scene.camera = cam1
    return (cam1, cam2, cam3, cam4)


def verify_shot_projections(scene, assets, env_handles):
    """Print exact NDC (u, v, depth) projections of every shot's hero landmarks at keyframe."""
    print("=== SHOT PROJECTION VERIFICATION ===")
    checks = [
        (96, "Cam_01_Morning", [
            ("Tram",          lambda: assets["tram"].matrix_world.translation + Vector((0, 0, 2.0))),
            ("WestVillage",   lambda: env_handles["west_village_pos"]),
            ("Windmill",      lambda: assets["windmill"].matrix_world.translation + Vector((0, 0, 8.0))),
            ("Balloon",       lambda: assets["balloon"].matrix_world.translation),
            ("CumulusWestL",  lambda: Vector((-302.0, -95.0, 58.0))),
            ("CumulusWestR",  lambda: Vector((-298.0, 95.0, 56.0))),
            ("CloudSea_S1",   lambda: Vector((-96.0, -12.0, 2.5))),
        ]),
        (276, "Cam_02_Waterfall", [
            ("Tram",          lambda: assets["tram"].matrix_world.translation + Vector((0, 0, 2.0))),
            ("Waterfall",     lambda: env_handles["waterfall_pos"]),
            ("RainbowTop",    lambda: (lambda rb: sum((rb.matrix_world @ v.co for v in rb.data.vertices), Vector()) / max(1, len(rb.data.vertices)) + Vector((0, 0, 6.0)))(env_handles["rainbow_obj"]) if env_handles.get("rainbow_obj") else env_handles["waterfall_pos"]),
            ("SprayDeck",     lambda: env.track_point(env.WATERFALL_T) + Vector((0, 0, 2.0))),
            ("BackCloudA",    lambda: Vector((78.0, 172.0, 58.0))),
        ]),
        (468, "Cam_03_DuskWhale", [
            ("Tram",          lambda: assets["tram"].matrix_world.translation + Vector((0, 0, 2.0))),
            ("CloudWhale",    lambda: assets["sky_whale"].matrix_world.translation),
            ("SunsetCloudL",  lambda: Vector((74.0, 238.0, 42.0))),
            ("SunsetCloudR",  lambda: Vector((186.0, 156.0, 46.0))),
            ("OceanMid",      lambda: Vector((110.0, 280.0, env.OCEAN_Z))),
        ]),
        (648, "Cam_04_BlueHour", [
            ("Tram",          lambda: assets["tram"].matrix_world.translation + Vector((0, 0, 2.0))),
            ("EastTown",      lambda: env_handles["east_town_pos"]),
            ("Lighthouse",    lambda: env_handles["lighthouse_pos"]),
            ("BeamMid",       lambda: env_handles["beacon_spot_obj"].matrix_world @ Vector((0, 0, -65.0)) if env_handles.get("beacon_spot_obj") else Vector((210.0, -35.0, 30.0))),
        ]),
    ]
    warn_count = 0
    for fr, cam_name, items in checks:
        scene.frame_set(fr)
        bpy.context.view_layer.update()
        cam = bpy.data.objects.get(cam_name)
        scene.camera = cam
        print(f"--- KF {fr} ({cam_name}) cam_loc={tuple(round(c, 1) for c in cam.location)} ---")
        for label, fn in items:
            pt = fn()
            co = world_to_camera_view(scene, cam, pt)
            ok = (0.06 <= co.x <= 0.94) and (0.06 <= co.y <= 0.94) and (co.z > 0.0)
            tag = "OK  " if ok else "WARN"
            if not ok:
                warn_count += 1
            print(f"  [{tag}] {label:14s} u={co.x:+.3f} v={co.y:+.3f} depth={co.z:6.1f}m  world={tuple(round(c, 1) for c in pt)}")
    print(f"=== PROJECTION SUMMARY: {warn_count} warning(s) ===")


# ---------------------------------------------------------------------------
# 7. Compositor & Production Cycles Settings
# ---------------------------------------------------------------------------
def setup_compositor(scene):
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()

    rl = nt.nodes.new("CompositorNodeRLayers")
    rl.location = (-860, 0)

    # Parallel HDR-clamped glow branch prevents ultra-bright Nishita sun_disc
    # (10,000+ radiance) from producing a hard circular FOG_GLOW kernel cutoff.
    sep = nt.nodes.new("CompositorNodeSeparateColor")
    sep.location = (-640, -180)
    nt.links.new(rl.outputs["Image"], sep.inputs["Image"])

    comb = nt.nodes.new("CompositorNodeCombineColor")
    comb.location = (-240, -180)
    for idx, ch in enumerate(("Red", "Green", "Blue")):
        clamp_n = nt.nodes.new("CompositorNodeMath")
        clamp_n.operation = "MINIMUM"
        clamp_n.inputs[1].default_value = 5.5
        clamp_n.location = (-440, -80 - idx * 110)
        nt.links.new(sep.outputs[ch], clamp_n.inputs[0])
        nt.links.new(clamp_n.outputs["Value"], comb.inputs[ch])
    nt.links.new(sep.outputs["Alpha"], comb.inputs["Alpha"])

    glare = nt.nodes.new("CompositorNodeGlare")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "HIGH"
    glare.threshold = 1.15
    glare.size = 8
    glare.mix = 1.0  # pure glow pass
    glare.location = (-20, -180)
    nt.links.new(comb.outputs["Image"], glare.inputs["Image"])

    glow_add = nt.nodes.new("CompositorNodeMixRGB")
    glow_add.blend_type = "ADD"
    glow_add.inputs["Fac"].default_value = 0.32
    glow_add.location = (200, 0)
    nt.links.new(rl.outputs["Image"], glow_add.inputs[1])
    nt.links.new(glare.outputs["Image"], glow_add.inputs[2])

    cb = nt.nodes.new("CompositorNodeColorBalance")
    cb.correction_method = "LIFT_GAMMA_GAIN"
    cb.lift = (0.985, 0.992, 1.015)   # delicate cool shadow depth
    cb.gamma = (1.00, 1.00, 1.00)
    cb.gain = (1.03, 1.01, 0.98)      # gentle sunlit warmth
    cb.location = (400, 0)
    nt.links.new(glow_add.outputs["Image"], cb.inputs["Image"])

    ld = nt.nodes.new("CompositorNodeLensdist")
    ld.use_fit = True
    ld.inputs["Distortion"].default_value = -0.008
    ld.inputs["Dispersion"].default_value = 0.003
    ld.location = (640, 0)
    nt.links.new(cb.outputs["Image"], ld.inputs["Image"])

    comp = nt.nodes.new("CompositorNodeComposite")
    comp.location = (880, 0)
    nt.links.new(ld.outputs["Image"], comp.inputs["Image"])


def setup_render_settings(scene):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015
    scene.cycles.samples = 256
    scene.cycles.sample_clamp_direct = 10.0
    scene.cycles.sample_clamp_indirect = 3.0
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.volume_bounces = 4
    scene.cycles.volume_step_rate = 1.0
    scene.cycles.volume_preview_step_rate = 2.0
    scene.cycles.volume_max_steps = 256
    try:
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        scene.cycles.use_denoising = False

    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.frame_start = 1
    scene.frame_end = 720
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.45
    scene.cycles.motion_blur_position = "START"
    scene.render.filepath = "//frames/saltlight_"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "16"

    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Punchy"
    scene.view_settings.exposure = -0.35


# ---------------------------------------------------------------------------
# Main Build Entry Point
# ---------------------------------------------------------------------------
def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "SaltlightShort_30s"

    print("=== 1. Appending final-optimized Blender assets ===")
    assets = import_all_assets()

    print("=== 2. Upgrading Cycles look-dev shaders ===")
    lookdev_shaders.upgrade_asset_materials()

    print("=== 3. Building hero coastal world & volumetrics ===")
    env_handles = env.build_all(assets)

    print("=== 4. Setting up 4-mood sky, lights, cameras & timeline ===")
    build_world_shader(scene)
    build_practical_lights(assets, env_handles)
    animate_scene(assets, env_handles)
    build_cameras(scene)
    setup_compositor(scene)
    setup_render_settings(scene)
    verify_shot_projections(scene, assets, env_handles)
    scene.frame_set(96)

    os.makedirs(FILM_DIR, exist_ok=True)
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass
    bpy.ops.wm.save_as_mainfile(filepath=FILM_BLEND_OUT, compress=True)
    sz_mb = os.path.getsize(FILM_BLEND_OUT) / (1024 * 1024)
    print(f"=== SAVED: {FILM_BLEND_OUT} ({sz_mb:.2f} MB) ===")


if __name__ == "__main__":
    main()
