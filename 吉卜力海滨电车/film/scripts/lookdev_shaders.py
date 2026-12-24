"""
Feature-film Cycles Look-Dev Shader Library for Saltlight Line (潮光号 · 30s Short Film).

Blender 4.0.2 verified Principled BSDF & Mix node sockets:
- Upgrades all imported asset materials with:
    * Cycles ray-traced Ambient Occlusion in crevices/corners/under-eaves
    * World/Object-space 2-scale procedural breakup (eliminates UV tiling & factory-new look)
    * Geometry Pointiness edge wear & patina on metals/enamel/mahogany
    * Lower-Z sea-spray/dampness gradient on stone & lower chassis
    * Architectural Fresnel thin glass (preserves 100% warm interior light transmission!)
    * Botanical SSS + Translucent backlit glow on leaves, blossoms & wisteria
    * Sculpted Humpback Whale shader (slate-indigo -> pearl ventral pleats, wet coat, subtle stars)
- Provides dedicated hero environment shaders (viaduct stone w/ waterfall wetness,
  stratified coastal cliffs & Ghibli meadows, molten-gold Ocean, volumetric clouds,
  bounded atmospheric haze w/ smooth Z+radial fade, waterfall, mist, rainbow, fireflies).
"""

import bpy


# ---------------------------------------------------------------------------
# Node Graph Helpers (Blender 4.0.2)
# ---------------------------------------------------------------------------
def _mix_rgba(nt, blend="MULTIPLY", factor=0.5, loc=(0, 0)):
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    m.blend_type = blend
    m.clamp_factor = True
    m.inputs["Factor"].default_value = factor
    m.location = loc
    return m


def _mix_float(nt, factor=0.5, loc=(0, 0)):
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type = "FLOAT"
    m.clamp_factor = True
    m.inputs["Factor"].default_value = factor
    m.location = loc
    return m


def _find_principled(nt):
    for n in nt.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    return None


def _find_output(nt):
    for n in nt.nodes:
        if n.type == "OUTPUT_MATERIAL":
            return n
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (900, 0)
    return out


# ---------------------------------------------------------------------------
# 1. Architectural Thin Fresnel Glass (Never blocks interior cabin lights!)
# ---------------------------------------------------------------------------
def _convert_to_arch_glass(mat, tint=(0.86, 0.94, 0.98), rough=0.035, refl_cap=0.78):
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)

    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    trans.inputs["Color"].default_value = (*tint, 1.0)
    trans.location = (0, 120)

    gloss = nt.nodes.new("ShaderNodeBsdfGlossy")
    gloss.inputs["Color"].default_value = (0.97, 0.98, 1.0, 1.0)
    gloss.inputs["Roughness"].default_value = rough
    gloss.location = (0, -80)

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.16
    lw.location = (-240, 180)

    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.use_clamp = True
    mul.inputs[1].default_value = refl_cap
    mul.location = (-40, 220)
    nt.links.new(lw.outputs["Fresnel"], mul.inputs[0])

    # Disable shadow casting on thin glass via Light Path so interior warmth pours out freely
    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.location = (-240, -180)

    mix_g = nt.nodes.new("ShaderNodeMixShader")
    mix_g.location = (220, 40)
    nt.links.new(mul.outputs["Value"], mix_g.inputs["Fac"])
    nt.links.new(trans.outputs["BSDF"], mix_g.inputs[1])
    nt.links.new(gloss.outputs["BSDF"], mix_g.inputs[2])

    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.location = (380, 40)
    nt.links.new(lp.outputs["Is Shadow Ray"], mix_sh.inputs["Fac"])
    nt.links.new(mix_g.outputs["Shader"], mix_sh.inputs[1])
    nt.links.new(trans.outputs["BSDF"], mix_sh.inputs[2])

    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    mat.blend_method = "BLEND"


# ---------------------------------------------------------------------------
# 2. Botanical SSS + Backlit Translucent Shader Upgrade
# ---------------------------------------------------------------------------
def _upgrade_botanical(mat, sss_w=0.42, trans_fac=0.28, hue_var=0.06):
    if not mat.use_nodes:
        return
    nt = mat.node_tree
    bsdf = _find_principled(nt)
    out = _find_output(nt)
    if not bsdf:
        return

    # Inject subtle world-space brightness/warmth variation
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-720, 420)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.9
    noise.inputs["Detail"].default_value = 4.0
    noise.location = (-520, 420)
    nt.links.new(geom.outputs["Position"], noise.inputs["Vector"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Hue"].default_value = 0.5
    hsv.inputs["Saturation"].default_value = 1.08
    hsv.location = (-80, 320)

    map_v = nt.nodes.new("ShaderNodeMapRange")
    map_v.inputs["From Min"].default_value = 0.25
    map_v.inputs["From Max"].default_value = 0.75
    map_v.inputs["To Min"].default_value = 1.0 - hue_var * 2.2
    map_v.inputs["To Max"].default_value = 1.0 + hue_var * 2.2
    map_v.location = (-300, 420)
    nt.links.new(noise.outputs["Fac"], map_v.inputs["Value"])
    nt.links.new(map_v.outputs["Result"], hsv.inputs["Value"])

    bc_inp = bsdf.inputs["Base Color"]
    if bc_inp.is_linked:
        src = bc_inp.links[0].from_socket
        nt.links.new(src, hsv.inputs["Color"])
    else:
        hsv.inputs["Color"].default_value = tuple(bc_inp.default_value)
    nt.links.new(hsv.outputs["Color"], bc_inp)

    bsdf.inputs["Subsurface Weight"].default_value = sss_w
    bsdf.inputs["Subsurface Scale"].default_value = 0.08
    bsdf.inputs["Roughness"].default_value = 0.44
    bsdf.inputs["Coat Weight"].default_value = 0.14
    bsdf.inputs["Coat Roughness"].default_value = 0.30

    # Add backlit Translucent BSDF mix so sunlight through canopy/wisteria glows warmly
    transl = nt.nodes.new("ShaderNodeBsdfTranslucent")
    transl.location = (260, -280)
    nt.links.new(hsv.outputs["Color"], transl.inputs["Color"])

    mix_s = nt.nodes.new("ShaderNodeMixShader")
    mix_s.inputs["Fac"].default_value = trans_fac
    mix_s.location = (580, 0)
    nt.links.new(bsdf.outputs["BSDF"], mix_s.inputs[1])
    nt.links.new(transl.outputs["BSDF"], mix_s.inputs[2])
    nt.links.new(mix_s.outputs["Shader"], out.inputs["Surface"])


# ---------------------------------------------------------------------------
# 3. Sculpted Humpback Cloud-Sea Whale Look-Dev Shader
# ---------------------------------------------------------------------------
def _upgrade_whale_skin(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (860, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (500, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # UV Y encodes dorsal(0.95) -> ventral pleats(0.05)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-980, 220)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-780, 260)
    nt.links.new(tc.outputs["UV"], sep.inputs["Vector"])

    # Organic breakup noise warping countershading boundary
    n_warp = nt.nodes.new("ShaderNodeTexNoise")
    n_warp.inputs["Scale"].default_value = 0.24
    n_warp.inputs["Detail"].default_value = 6.0
    n_warp.inputs["Roughness"].default_value = 0.58
    n_warp.location = (-780, 40)
    nt.links.new(tc.outputs["Object"], n_warp.inputs["Vector"])

    add_w = nt.nodes.new("ShaderNodeMath")
    add_w.operation = "MULTIPLY_ADD"
    add_w.inputs[1].default_value = 0.16
    add_w.location = (-560, 220)
    nt.links.new(n_warp.outputs["Fac"], add_w.inputs[0])
    nt.links.new(sep.outputs["Y"], add_w.inputs[2])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-360, 260)
    els = ramp.color_ramp.elements
    els[0].position = 0.16
    els[0].color = (0.64, 0.62, 0.56, 1.0)   # warm pearl-ivory ventral pleats
    els[1].position = 0.62
    els[1].color = (0.020, 0.052, 0.105, 1.0)  # deep velvety slate-indigo dorsal
    e_mid = ramp.color_ramp.elements.new(0.42)
    e_mid.color = (0.075, 0.165, 0.265, 1.0)   # misty sea-blue flank transition
    nt.links.new(add_w.outputs["Value"], ramp.inputs["Fac"])

    # Fine pale ancient scars/mottling along flanks & flippers
    n_mottle = nt.nodes.new("ShaderNodeTexNoise")
    n_mottle.inputs["Scale"].default_value = 0.85
    n_mottle.inputs["Detail"].default_value = 8.0
    n_mottle.inputs["Roughness"].default_value = 0.62
    n_mottle.location = (-780, -220)
    nt.links.new(tc.outputs["Object"], n_mottle.inputs["Vector"])

    mr = nt.nodes.new("ShaderNodeValToRGB")
    mr.location = (-520, -200)
    mr.color_ramp.elements[0].position = 0.62
    mr.color_ramp.elements[0].color = (0, 0, 0, 1)
    mr.color_ramp.elements[1].position = 0.78
    mr.color_ramp.elements[1].color = (0.28, 0.28, 0.28, 1)
    nt.links.new(n_mottle.outputs["Fac"], mr.inputs["Fac"])

    mix_scar = _mix_rgba(nt, "SCREEN", 0.35, (-80, 220))
    mix_scar.inputs[7].default_value = (0.58, 0.68, 0.76, 1.0)
    nt.links.new(mr.outputs["Color"], mix_scar.inputs["Factor"])
    nt.links.new(ramp.outputs["Color"], mix_scar.inputs[6])

    # Cycles AO for deep throat pleat crease shading
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 2
    ao.inputs["Distance"].default_value = 1.6
    ao.location = (-100, 460)
    nt.links.new(mix_scar.outputs[2], ao.inputs["Color"])

    mix_ao = _mix_rgba(nt, "MULTIPLY", 0.58, (180, 240))
    nt.links.new(mix_scar.outputs[2], mix_ao.inputs[6])
    nt.links.new(ao.outputs["AO"], mix_ao.inputs[7])
    nt.links.new(mix_ao.outputs[2], bsdf.inputs["Base Color"])

    # Roughness breakup & moist cloud-dew coat
    rmap = nt.nodes.new("ShaderNodeMapRange")
    rmap.inputs["From Min"].default_value = 0.25
    rmap.inputs["From Max"].default_value = 0.75
    rmap.inputs["To Min"].default_value = 0.24
    rmap.inputs["To Max"].default_value = 0.44
    rmap.location = (80, -40)
    nt.links.new(n_mottle.outputs["Fac"], rmap.inputs["Value"])
    nt.links.new(rmap.outputs["Result"], bsdf.inputs["Roughness"])

    bsdf.inputs["Subsurface Weight"].default_value = 0.22
    bsdf.inputs["Subsurface Scale"].default_value = 0.35
    bsdf.inputs["Coat Weight"].default_value = 0.28
    bsdf.inputs["Coat Roughness"].default_value = 0.20
    bsdf.inputs["Specular IOR Level"].default_value = 0.50

    # Fine organic skin bump
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.14
    bump.inputs["Distance"].default_value = 0.08
    bump.location = (220, -240)
    nt.links.new(n_mottle.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Ultra-delicate starlight flank speckles (animatable BioEmissionStrength, default 0.0!)
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 2.6
    vor.location = (-560, -440)
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])

    star_r = nt.nodes.new("ShaderNodeValToRGB")
    star_r.location = (-320, -440)
    star_r.color_ramp.elements[0].position = 0.0
    star_r.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
    star_r.color_ramp.elements[1].position = 0.085
    star_r.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(vor.outputs["Distance"], star_r.inputs["Fac"])

    bio_val = nt.nodes.new("ShaderNodeValue")
    bio_val.name = "BioEmissionStrength"
    bio_val.outputs[0].default_value = 0.0
    bio_val.location = (-100, -520)

    bio_mul = nt.nodes.new("ShaderNodeMath")
    bio_mul.operation = "MULTIPLY"
    bio_mul.location = (160, -460)
    nt.links.new(star_r.outputs["Color"], bio_mul.inputs[0])
    nt.links.new(bio_val.outputs[0], bio_mul.inputs[1])

    bsdf.inputs["Emission Color"].default_value = (0.58, 0.88, 1.0, 1.0)
    nt.links.new(bio_mul.outputs["Value"], bsdf.inputs["Emission Strength"])


# ---------------------------------------------------------------------------
# 4. General PBR Weathering, AO, World-Space Breakup & Edge Wear Upgrade
# ---------------------------------------------------------------------------
def _inject_weathering(mat, ao_dist=0.75, ao_fac=0.45, color_var=0.11, rough_var=0.14,
                       edge_wear=0.0, is_metal=False, wet_bottom=False, wet_z_top=1.6):
    if not mat.use_nodes:
        return
    nt = mat.node_tree
    bsdf = _find_principled(nt)
    if not bsdf:
        return

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-960, 420)

    # 2-scale object/world noise kills periodic UV tiling & uniform factory look
    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.inputs["Scale"].default_value = 0.35
    n_macro.inputs["Detail"].default_value = 5.0
    n_macro.inputs["Roughness"].default_value = 0.62
    n_macro.location = (-720, 440)
    nt.links.new(geom.outputs["Position"], n_macro.inputs["Vector"])

    n_micro = nt.nodes.new("ShaderNodeTexNoise")
    n_micro.inputs["Scale"].default_value = 2.6
    n_micro.inputs["Detail"].default_value = 6.0
    n_micro.inputs["Roughness"].default_value = 0.65
    n_micro.location = (-720, 220)
    nt.links.new(geom.outputs["Position"], n_micro.inputs["Vector"])

    mix_n = _mix_float(nt, 0.42, (-500, 360))
    nt.links.new(n_macro.outputs["Fac"], mix_n.inputs[2])
    nt.links.new(n_micro.outputs["Fac"], mix_n.inputs[3])

    # ---- Base Color breakup ----
    bc_inp = bsdf.inputs["Base Color"]
    if bc_inp.is_linked:
        src_c = bc_inp.links[0].from_socket
    else:
        rgb_n = nt.nodes.new("ShaderNodeRGB")
        rgb_n.outputs[0].default_value = tuple(bc_inp.default_value)
        rgb_n.location = (-500, 560)
        src_c = rgb_n.outputs[0]

    # Tonal variation
    mr_c = nt.nodes.new("ShaderNodeMapRange")
    mr_c.inputs["From Min"].default_value = 0.25
    mr_c.inputs["From Max"].default_value = 0.75
    mr_c.inputs["To Min"].default_value = 1.0 - color_var
    mr_c.inputs["To Max"].default_value = 1.0 + color_var
    mr_c.location = (-320, 380)
    nt.links.new(mix_n.outputs[0], mr_c.inputs["Value"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = 1.02
    hsv.location = (-120, 480)
    nt.links.new(src_c, hsv.inputs["Color"])
    nt.links.new(mr_c.outputs["Result"], hsv.inputs["Value"])
    cur_c = hsv.outputs["Color"]

    # Pointiness edge wear (brightened polished edges on metals, subtle warm chip on enamel/wood)
    if edge_wear > 0.0:
        pt_ramp = nt.nodes.new("ShaderNodeValToRGB")
        pt_ramp.location = (-360, 660)
        pt_ramp.color_ramp.elements[0].position = 0.515
        pt_ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
        pt_ramp.color_ramp.elements[1].position = 0.575
        pt_ramp.color_ramp.elements[1].color = (edge_wear, edge_wear, edge_wear, 1)
        nt.links.new(geom.outputs["Pointiness"], pt_ramp.inputs["Fac"])

        wear_mix = _mix_rgba(nt, "SCREEN" if is_metal else "MIX", 0.5, (60, 560))
        wear_mix.inputs[7].default_value = (0.94, 0.84, 0.58, 1.0) if is_metal else (0.58, 0.50, 0.40, 1.0)
        nt.links.new(pt_ramp.outputs["Color"], wear_mix.inputs["Factor"])
        nt.links.new(cur_c, wear_mix.inputs[6])
        cur_c = wear_mix.outputs[2]

    # Cycles ray-traced AO darkening inside corners, under eaves, sills & bogies
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 2
    ao.inputs["Distance"].default_value = ao_dist
    ao.location = (-120, 740)

    ao_mix = _mix_rgba(nt, "MULTIPLY", ao_fac, (160, 540))
    nt.links.new(cur_c, ao_mix.inputs[6])
    nt.links.new(ao.outputs["AO"], ao_mix.inputs[7])
    cur_c = ao_mix.outputs[2]

    # Optional lower-Z dampness/sea-spray band
    if wet_bottom:
        tc_o = nt.nodes.new("ShaderNodeTexCoord")
        tc_o.location = (-960, 120)
        sep_o = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep_o.location = (-740, 120)
        nt.links.new(tc_o.outputs["Object"], sep_o.inputs["Vector"])
        z_mr = nt.nodes.new("ShaderNodeMapRange")
        z_mr.inputs["From Min"].default_value = 0.0
        z_mr.inputs["From Max"].default_value = wet_z_top
        z_mr.inputs["To Min"].default_value = 0.68
        z_mr.inputs["To Max"].default_value = 1.0
        z_mr.location = (-480, 120)
        nt.links.new(sep_o.outputs["Z"], z_mr.inputs["Value"])
        bot_mix = _mix_rgba(nt, "MULTIPLY", 0.55, (280, 420))
        nt.links.new(cur_c, bot_mix.inputs[6])
        nt.links.new(z_mr.outputs["Result"], bot_mix.inputs[7])
        cur_c = bot_mix.outputs[2]

    nt.links.new(cur_c, bc_inp)

    # ---- Roughness breakup + grime is more matte inside AO crevices ----
    r_inp = bsdf.inputs["Roughness"]
    if r_inp.is_linked:
        src_r = r_inp.links[0].from_socket
    else:
        val_r = nt.nodes.new("ShaderNodeValue")
        val_r.outputs[0].default_value = float(r_inp.default_value)
        val_r.location = (-360, -140)
        src_r = val_r.outputs[0]

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.inputs["From Min"].default_value = 0.25
    mr_r.inputs["From Max"].default_value = 0.75
    mr_r.inputs["To Min"].default_value = -rough_var
    mr_r.inputs["To Max"].default_value = rough_var
    mr_r.location = (-320, 40)
    nt.links.new(mix_n.outputs[0], mr_r.inputs["Value"])

    add_r = nt.nodes.new("ShaderNodeMath")
    add_r.operation = "ADD"
    add_r.use_clamp = True
    add_r.location = (-60, 0)
    nt.links.new(src_r, add_r.inputs[0])
    nt.links.new(mr_r.outputs["Result"], add_r.inputs[1])

    # Crevice grime boosts roughness slightly
    inv_ao = nt.nodes.new("ShaderNodeMath")
    inv_ao.operation = "SUBTRACT"
    inv_ao.inputs[0].default_value = 1.0
    inv_ao.location = (-60, 140)
    nt.links.new(ao.outputs["AO"], inv_ao.inputs[1])

    mul_gr = nt.nodes.new("ShaderNodeMath")
    mul_gr.operation = "MULTIPLY_ADD"
    mul_gr.use_clamp = True
    mul_gr.inputs[1].default_value = 0.22
    mul_gr.location = (120, 40)
    nt.links.new(inv_ao.outputs["Value"], mul_gr.inputs[0])
    nt.links.new(add_r.outputs["Value"], mul_gr.inputs[2])
    nt.links.new(mul_gr.outputs["Value"], r_inp)


def upgrade_asset_materials():
    """Apply cohesive feature-film Cycles shader upgrades across all loaded asset materials."""
    for mat in bpy.data.materials:
        n = mat.name
        if n in ("Mat_TramGlass", "Mat_LanternGlass"):
            _convert_to_arch_glass(mat, tint=(0.90, 0.96, 1.0), rough=0.032, refl_cap=0.72)
        elif n == "Mat_FurinGlass":
            _convert_to_arch_glass(mat, tint=(0.74, 0.94, 0.98), rough=0.025, refl_cap=0.80)
        elif n == "Mat_FresnelPrism":
            _convert_to_arch_glass(mat, tint=(0.95, 0.98, 1.0), rough=0.05, refl_cap=0.85)
        elif n == "Mat_WhaleSkin":
            _upgrade_whale_skin(mat)
        elif any(k in n for k in ("CoastalLeaf", "Wisteria", "Blossom")):
            _upgrade_botanical(mat, sss_w=0.45, trans_fac=0.30, hue_var=0.06)
        elif n == "Mat_LinenSail" or n == "Mat_AwningCoral":
            _upgrade_botanical(mat, sss_w=0.18, trans_fac=0.18, hue_var=0.04)
        elif n == "Mat_WarmLampGlow":
            bsdf = _find_principled(mat.node_tree)
            if bsdf:
                bsdf.inputs["Emission Color"].default_value = (1.0, 0.72, 0.30, 1.0)
                bsdf.inputs["Emission Strength"].default_value = 9.5
        elif n == "Mat_HeadlightGlow":
            bsdf = _find_principled(mat.node_tree)
            if bsdf:
                bsdf.inputs["Emission Color"].default_value = (1.0, 0.84, 0.50, 1.0)
                bsdf.inputs["Emission Strength"].default_value = 18.0
        elif n == "Mat_WindowGlow":
            bsdf = _find_principled(mat.node_tree)
            if bsdf:
                bsdf.inputs["Emission Color"].default_value = (1.0, 0.68, 0.28, 1.0)
                bsdf.inputs["Emission Strength"].default_value = 6.5
        elif n == "Mat_ClerestoryGlass":
            bsdf = _find_principled(mat.node_tree)
            if bsdf:
                bsdf.inputs["Emission Color"].default_value = (1.0, 0.66, 0.24, 1.0)
                bsdf.inputs["Emission Strength"].default_value = 2.6
                bsdf.inputs["Alpha"].default_value = 0.82
        elif n == "Mat_BeaconGlow":
            bsdf = _find_principled(mat.node_tree)
            if bsdf:
                bsdf.inputs["Emission Color"].default_value = (1.0, 0.86, 0.48, 1.0)
                bsdf.inputs["Emission Strength"].default_value = 26.0
        elif n == "Mat_TailRedGlow":
            bsdf = _find_principled(mat.node_tree)
            if bsdf:
                bsdf.inputs["Emission Color"].default_value = (1.0, 0.16, 0.08, 1.0)
                bsdf.inputs["Emission Strength"].default_value = 6.5
        elif n == "Mat_Signboard":
            bsdf = _find_principled(mat.node_tree)
            if bsdf:
                bsdf.inputs["Emission Strength"].default_value = 0.65
        elif n in ("Mat_ReflectorSilver", "Mat_DarkEye", "Mat_ClockFace", "Mat_StationSign",
                   "Mat_NumberPlate07", "Mat_GaugeDial"):
            continue
        elif n in ("Mat_AntiqueBrass", "Mat_CopperTrim", "Mat_VerdigrisCopper"):
            _inject_weathering(mat, ao_dist=0.55, ao_fac=0.45, color_var=0.10, rough_var=0.16,
                               edge_wear=0.38, is_metal=True)
        elif n in ("Mat_CastIron", "Mat_WheelSteel"):
            _inject_weathering(mat, ao_dist=0.65, ao_fac=0.55, color_var=0.12, rough_var=0.18,
                               edge_wear=0.34, is_metal=True, wet_bottom=True, wet_z_top=1.0)
        elif n in ("Mat_EnamelGreen",):
            _inject_weathering(mat, ao_dist=0.65, ao_fac=0.45, color_var=0.09, rough_var=0.14,
                               edge_wear=0.26, is_metal=False, wet_bottom=True, wet_z_top=1.4)
        elif n in ("Mat_MahoganyTrim", "Mat_OakWood", "Mat_CreamWood"):
            _inject_weathering(mat, ao_dist=0.65, ao_fac=0.46, color_var=0.11, rough_var=0.14,
                               edge_wear=0.22, is_metal=False)
        elif any(k in n for k in ("Stone", "Stucco", "Roof", "Lighthouse")):
            _inject_weathering(mat, ao_dist=1.45, ao_fac=0.52, color_var=0.14, rough_var=0.16,
                               edge_wear=0.18, is_metal=False, wet_bottom=True, wet_z_top=2.8)
        elif n.startswith("Mat_"):
            _inject_weathering(mat, ao_dist=0.6, ao_fac=0.38, color_var=0.08, rough_var=0.10)


# ---------------------------------------------------------------------------
# 5. Dedicated Hero Environment Shaders
# ---------------------------------------------------------------------------
def make_viaduct_stone_mat(wet_center=(0.0, 0.0, 18.0), wet_radius=30.0):
    """World-space limestone ashlar + AO soffits + upward moss + waterfall glistening wetness."""
    mat = bpy.data.materials.new("Env_ViaductStone")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1180, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (820, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1320, 180)
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_n.location = (-1080, 440)
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    # Horizontal ashlar brick courses on every wall & pier: Brick uses Vector.X (horizontal) & Vector.Y (vertical rows!)
    sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_p.location = (-1080, 260)
    nt.links.new(geom.outputs["Position"], sep_p.inputs["Vector"])
    sum_xy = nt.nodes.new("ShaderNodeMath")
    sum_xy.operation = "ADD"
    sum_xy.location = (-920, 300)
    nt.links.new(sep_p.outputs["X"], sum_xy.inputs[0])
    nt.links.new(sep_p.outputs["Y"], sum_xy.inputs[1])
    cmb_br = nt.nodes.new("ShaderNodeCombineXYZ")
    cmb_br.location = (-780, 280)
    nt.links.new(sum_xy.outputs["Value"], cmb_br.inputs["X"])
    nt.links.new(sep_p.outputs["Z"], cmb_br.inputs["Y"])

    n_warp = nt.nodes.new("ShaderNodeTexNoise")
    n_warp.inputs["Scale"].default_value = 0.22
    n_warp.inputs["Detail"].default_value = 4.0
    n_warp.location = (-1080, 80)
    nt.links.new(geom.outputs["Position"], n_warp.inputs["Vector"])

    mix_pos = nt.nodes.new("ShaderNodeMix")
    mix_pos.data_type = "VECTOR"
    mix_pos.inputs["Factor"].default_value = 0.045
    mix_pos.location = (-660, 240)
    nt.links.new(cmb_br.outputs["Vector"], mix_pos.inputs[4])
    nt.links.new(n_warp.outputs["Color"], mix_pos.inputs[5])

    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.5
    brick.inputs["Scale"].default_value = 0.68
    brick.inputs["Mortar Size"].default_value = 0.025
    brick.inputs["Mortar Smooth"].default_value = 0.35
    brick.inputs["Color1"].default_value = (0.30, 0.25, 0.19, 1.0)
    brick.inputs["Color2"].default_value = (0.19, 0.155, 0.125, 1.0)
    brick.inputs["Mortar"].default_value = (0.07, 0.06, 0.05, 1.0)
    brick.inputs["Brick Width"].default_value = 1.25
    brick.inputs["Row Height"].default_value = 0.52
    brick.location = (-480, 220)
    nt.links.new(mix_pos.outputs[1], brick.inputs["Vector"])

    # Macro weathering streaks & lichen breakup
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.inputs["Scale"].default_value = 0.09
    n_mac.inputs["Detail"].default_value = 7.0
    n_mac.inputs["Roughness"].default_value = 0.65
    n_mac.location = (-640, -100)
    nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

    n_fine = nt.nodes.new("ShaderNodeTexNoise")
    n_fine.inputs["Scale"].default_value = 2.8
    n_fine.inputs["Detail"].default_value = 8.0
    n_fine.location = (-640, -340)
    nt.links.new(geom.outputs["Position"], n_fine.inputs["Vector"])

    stone_var = _mix_rgba(nt, "MULTIPLY", 0.55, (-360, 160))
    nt.links.new(brick.outputs["Color"], stone_var.inputs[6])
    r_var = nt.nodes.new("ShaderNodeMapRange")
    r_var.inputs["From Min"].default_value = 0.25
    r_var.inputs["From Max"].default_value = 0.75
    r_var.inputs["To Min"].default_value = 0.66
    r_var.inputs["To Max"].default_value = 1.18
    r_var.location = (-520, -20)
    nt.links.new(n_mac.outputs["Fac"], r_var.inputs["Value"])
    nt.links.new(r_var.outputs["Result"], stone_var.inputs[7])

    # Lush upward-facing coastal moss growing in crevices & ledges
    moss_r = nt.nodes.new("ShaderNodeMapRange")
    moss_r.inputs["From Min"].default_value = 0.54
    moss_r.inputs["From Max"].default_value = 0.85
    moss_r.location = (-560, 480)
    nt.links.new(sep_n.outputs["Z"], moss_r.inputs["Value"])

    moss_mul = nt.nodes.new("ShaderNodeMath")
    moss_mul.operation = "MULTIPLY"
    moss_mul.use_clamp = True
    moss_mul.location = (-360, 440)
    nt.links.new(moss_r.outputs["Result"], moss_mul.inputs[0])
    nt.links.new(n_mac.outputs["Fac"], moss_mul.inputs[1])

    moss_ramp = nt.nodes.new("ShaderNodeValToRGB")
    moss_ramp.location = (-180, 440)
    moss_ramp.color_ramp.elements[0].position = 0.24
    moss_ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    moss_ramp.color_ramp.elements[1].position = 0.50
    moss_ramp.color_ramp.elements[1].color = (0.72, 0.72, 0.72, 1)
    nt.links.new(moss_mul.outputs["Value"], moss_ramp.inputs["Fac"])

    mix_moss = _mix_rgba(nt, "MIX", 0.5, (40, 260))
    mix_moss.inputs[7].default_value = (0.12, 0.24, 0.08, 1.0)
    nt.links.new(moss_ramp.outputs["Color"], mix_moss.inputs["Factor"])
    nt.links.new(stone_var.outputs[2], mix_moss.inputs[6])

    # Deep Cycles AO in arch soffits & pier recesses
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 2
    ao.inputs["Distance"].default_value = 2.6
    ao.location = (40, 500)

    ao_mix = _mix_rgba(nt, "MULTIPLY", 0.62, (260, 300))
    nt.links.new(mix_moss.outputs[2], ao_mix.inputs[6])
    nt.links.new(ao.outputs["AO"], ao_mix.inputs[7])

    # Waterfall glistening wet stone zone around wet_center
    vec_dist = nt.nodes.new("ShaderNodeVectorMath")
    vec_dist.operation = "DISTANCE"
    vec_dist.inputs[1].default_value = tuple(wet_center)
    vec_dist.location = (-360, -520)
    nt.links.new(geom.outputs["Position"], vec_dist.inputs[0])

    wet_mr = nt.nodes.new("ShaderNodeMapRange")
    wet_mr.inputs["From Min"].default_value = wet_radius * 0.45
    wet_mr.inputs["From Max"].default_value = wet_radius
    wet_mr.inputs["To Min"].default_value = 1.0
    wet_mr.inputs["To Max"].default_value = 0.0
    wet_mr.location = (-120, -520)
    nt.links.new(vec_dist.outputs["Value"], wet_mr.inputs["Value"])

    # Darken wet stone ×0.56
    wet_dark = _mix_rgba(nt, "MULTIPLY", 0.0, (480, 260))
    wet_dark.inputs[7].default_value = (0.48, 0.52, 0.56, 1.0)
    nt.links.new(wet_mr.outputs["Result"], wet_dark.inputs["Factor"])
    nt.links.new(ao_mix.outputs[2], wet_dark.inputs[6])
    nt.links.new(wet_dark.outputs[2], bsdf.inputs["Base Color"])

    # Roughness: dry rough masonry (0.72..0.92) -> wet glistening mirror stone (0.12..0.22)
    r_dry = nt.nodes.new("ShaderNodeMapRange")
    r_dry.inputs["To Min"].default_value = 0.68
    r_dry.inputs["To Max"].default_value = 0.94
    r_dry.location = (220, -100)
    nt.links.new(n_fine.outputs["Fac"], r_dry.inputs["Value"])

    r_wet = _mix_float(nt, 0.0, (480, -120))
    r_wet.inputs[3].default_value = 0.14
    nt.links.new(wet_mr.outputs["Result"], r_wet.inputs["Factor"])
    nt.links.new(r_dry.outputs["Result"], r_wet.inputs[2])
    nt.links.new(r_wet.outputs[0], bsdf.inputs["Roughness"])

    # Wet glossy sheen coat
    coat_m = nt.nodes.new("ShaderNodeMath")
    coat_m.operation = "MULTIPLY"
    coat_m.inputs[1].default_value = 0.72
    coat_m.location = (480, -280)
    nt.links.new(wet_mr.outputs["Result"], coat_m.inputs[0])
    nt.links.new(coat_m.outputs["Value"], bsdf.inputs["Coat Weight"])
    bsdf.inputs["Coat Roughness"].default_value = 0.08

    # Masonry + micro rock bump
    b_mix = nt.nodes.new("ShaderNodeMath")
    b_mix.operation = "MULTIPLY_ADD"
    b_mix.inputs[1].default_value = 0.65
    b_mix.location = (220, -340)
    nt.links.new(brick.outputs["Fac"], b_mix.inputs[0])
    nt.links.new(n_fine.outputs["Fac"], b_mix.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.55
    bump.inputs["Distance"].default_value = 0.12
    bump.location = (520, -400)
    nt.links.new(b_mix.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def make_simple_env_mat(name, color, rough=0.5, metal=0.0, ao_dist=0.9, var=0.14, coat=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if coat > 0:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.12
    _inject_weathering(mat, ao_dist=ao_dist, ao_fac=0.50, color_var=var, rough_var=0.14,
                       edge_wear=0.25 if metal > 0.5 else 0.0, is_metal=metal > 0.5)
    return mat


def make_cliff_terrain_mat(sea_z=-28.0, wet_center=None, wet_radius=34.0):
    """Stratified coastal sandstone/basalt cliff rock + lush Ghibli emerald meadow grass."""
    mat = bpy.data.materials.new("Env_CoastalCliff")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1180, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (820, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1320, 120)
    sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_p.location = (-1080, 60)
    nt.links.new(geom.outputs["Position"], sep_p.inputs["Vector"])
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_n.location = (-1080, 340)
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    # Stratified warped rock bands along Z
    n_rock = nt.nodes.new("ShaderNodeTexNoise")
    n_rock.inputs["Scale"].default_value = 0.08
    n_rock.inputs["Detail"].default_value = 9.0
    n_rock.inputs["Roughness"].default_value = 0.65
    n_rock.location = (-1080, -180)
    nt.links.new(geom.outputs["Position"], n_rock.inputs["Vector"])

    n_det = nt.nodes.new("ShaderNodeTexNoise")
    n_det.inputs["Scale"].default_value = 0.95
    n_det.inputs["Detail"].default_value = 8.0
    n_det.location = (-1080, -420)
    nt.links.new(geom.outputs["Position"], n_det.inputs["Vector"])

    strata_v = nt.nodes.new("ShaderNodeMath")
    strata_v.operation = "MULTIPLY_ADD"
    strata_v.inputs[1].default_value = 0.22
    strata_v.location = (-820, -40)
    nt.links.new(sep_p.outputs["Z"], strata_v.inputs[0])
    nt.links.new(n_rock.outputs["Fac"], strata_v.inputs[2])

    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Z"
    wave.inputs["Scale"].default_value = 0.14
    wave.inputs["Distortion"].default_value = 14.5
    wave.inputs["Detail"].default_value = 6.0
    wave.location = (-820, -260)
    nt.links.new(geom.outputs["Position"], wave.inputs["Vector"])

    # Blend strata wave (0.45) with macro rock noise (0.55) for craggy coastal granite (no zebra stripes!)
    strata_mix = _mix_float(nt, 0.55, (-680, -220))
    nt.links.new(wave.outputs["Fac"], strata_mix.inputs[2])
    nt.links.new(n_rock.outputs["Fac"], strata_mix.inputs[3])

    rock_ramp = nt.nodes.new("ShaderNodeValToRGB")
    rock_ramp.location = (-520, -180)
    els = rock_ramp.color_ramp.elements
    els[0].position = 0.18
    els[0].color = (0.14, 0.125, 0.115, 1.0)   # dark wet coastal slate
    els[1].position = 0.82
    els[1].color = (0.42, 0.34, 0.26, 1.0)     # warm sunlit ochre-limestone cliff
    e_m = rock_ramp.color_ramp.elements.new(0.50)
    e_m.color = (0.28, 0.23, 0.19, 1.0)
    nt.links.new(strata_mix.outputs[0], rock_ramp.inputs["Fac"])

    # Painterly Ghibli meadow grass (emerald shadows -> warm golden-green crests)
    grass_ramp = nt.nodes.new("ShaderNodeValToRGB")
    grass_ramp.location = (-560, 120)
    ge = grass_ramp.color_ramp.elements
    ge[0].position = 0.25
    ge[0].color = (0.065, 0.20, 0.065, 1.0)    # lush deep clover green
    ge[1].position = 0.78
    ge[1].color = (0.24, 0.42, 0.11, 1.0)      # sunlit meadow golden-green
    nt.links.new(n_rock.outputs["Fac"], grass_ramp.inputs["Fac"])

    # Slope blend mask (upward faces -> grass, steep cliffs -> rock)
    slope_mr = nt.nodes.new("ShaderNodeMapRange")
    slope_mr.inputs["From Min"].default_value = 0.46
    slope_mr.inputs["From Max"].default_value = 0.72
    slope_mr.location = (-560, 340)
    nt.links.new(sep_n.outputs["Z"], slope_mr.inputs["Value"])

    # Perturb slope line with rock noise for organic grassy ledges
    slope_add = nt.nodes.new("ShaderNodeMath")
    slope_add.operation = "MULTIPLY_ADD"
    slope_add.inputs[1].default_value = 0.32
    slope_add.use_clamp = True
    slope_add.location = (-360, 340)
    nt.links.new(n_det.outputs["Fac"], slope_add.inputs[0])
    nt.links.new(slope_mr.outputs["Result"], slope_add.inputs[2])

    mix_rg = _mix_rgba(nt, "MIX", 0.5, (-140, 120))
    nt.links.new(slope_add.outputs["Value"], mix_rg.inputs["Factor"])
    nt.links.new(rock_ramp.outputs["Color"], mix_rg.inputs[6])
    nt.links.new(grass_ramp.outputs["Color"], mix_rg.inputs[7])

    # Cycles AO for deep rocky overhangs
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 2
    ao.inputs["Distance"].default_value = 3.8
    ao.location = (-140, 420)
    ao_mix = _mix_rgba(nt, "MULTIPLY", 0.55, (140, 200))
    nt.links.new(mix_rg.outputs[2], ao_mix.inputs[6])
    nt.links.new(ao.outputs["AO"], ao_mix.inputs[7])

    # Sea-level wet spray band darkening near ocean
    sea_mr = nt.nodes.new("ShaderNodeMapRange")
    sea_mr.inputs["From Min"].default_value = sea_z + 0.5
    sea_mr.inputs["From Max"].default_value = sea_z + 10.0
    sea_mr.inputs["To Min"].default_value = 0.38
    sea_mr.inputs["To Max"].default_value = 1.0
    sea_mr.location = (140, -60)
    nt.links.new(sep_p.outputs["Z"], sea_mr.inputs["Value"])

    sea_mix = _mix_rgba(nt, "MULTIPLY", 0.72, (380, 180))
    nt.links.new(ao_mix.outputs[2], sea_mix.inputs[6])
    nt.links.new(sea_mr.outputs["Result"], sea_mix.inputs[7])
    nt.links.new(sea_mix.outputs[2], bsdf.inputs["Base Color"])

    # Roughness: velvety grass (0.82) vs crisp rock/wet sea band
    r_base = _mix_float(nt, 0.5, (420, -140))
    r_base.inputs[2].default_value = 0.86
    r_base.inputs[3].default_value = 0.76
    nt.links.new(slope_add.outputs["Value"], r_base.inputs["Factor"])

    r_wet = _mix_float(nt, 0.0, (620, -140))
    r_wet.inputs[2].default_value = 0.16
    nt.links.new(sea_mr.outputs["Result"], r_wet.inputs["Factor"])
    nt.links.new(r_base.outputs[0], r_wet.inputs[3])
    nt.links.new(r_wet.outputs[0], bsdf.inputs["Roughness"])

    # Bump from blended rock strata + fine craggy detail
    b_add = nt.nodes.new("ShaderNodeMath")
    b_add.operation = "MULTIPLY_ADD"
    b_add.inputs[1].default_value = 0.65
    b_add.location = (220, -340)
    nt.links.new(strata_mix.outputs[0], b_add.inputs[0])
    nt.links.new(n_det.outputs["Fac"], b_add.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.68
    bump.inputs["Distance"].default_value = 0.45
    bump.location = (500, -360)
    nt.links.new(b_add.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def make_ocean_mat():
    """Deep reflective coastal sea turning into molten liquid gold at low sunset angles."""
    mat = bpy.data.materials.new("Env_Ocean")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (760, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (420, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Base Color"].default_value = (0.012, 0.044, 0.078, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.032
    bsdf.inputs["IOR"].default_value = 1.333
    bsdf.inputs["Specular IOR Level"].default_value = 0.65
    bsdf.inputs["Coat Weight"].default_value = 0.35
    bsdf.inputs["Coat Roughness"].default_value = 0.025

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-740, -180)
    n_swell = nt.nodes.new("ShaderNodeTexNoise")
    n_swell.inputs["Scale"].default_value = 0.065
    n_swell.inputs["Detail"].default_value = 5.0
    n_swell.inputs["Roughness"].default_value = 0.48
    n_swell.location = (-480, -100)
    nt.links.new(geom.outputs["Position"], n_swell.inputs["Vector"])

    n_rip = nt.nodes.new("ShaderNodeTexNoise")
    n_rip.inputs["Scale"].default_value = 0.38
    n_rip.inputs["Detail"].default_value = 7.0
    n_rip.inputs["Roughness"].default_value = 0.52
    n_rip.location = (-480, -320)
    nt.links.new(geom.outputs["Position"], n_rip.inputs["Vector"])

    # World-space stretched swell noise layers eliminate Ocean Modifier periodic tile grid
    map_sw1 = nt.nodes.new("ShaderNodeMapping")
    map_sw1.inputs["Scale"].default_value = (0.55, 2.1, 1.0)
    map_sw1.location = (-600, -480)
    nt.links.new(geom.outputs["Position"], map_sw1.inputs["Vector"])
    n_mac1 = nt.nodes.new("ShaderNodeTexNoise")
    n_mac1.inputs["Scale"].default_value = 0.022
    n_mac1.inputs["Detail"].default_value = 6.0
    n_mac1.location = (-400, -480)
    nt.links.new(map_sw1.outputs["Vector"], n_mac1.inputs["Vector"])

    map_sw2 = nt.nodes.new("ShaderNodeMapping")
    map_sw2.inputs["Scale"].default_value = (0.70, 1.8, 1.0)
    map_sw2.location = (-600, -700)
    nt.links.new(geom.outputs["Position"], map_sw2.inputs["Vector"])
    n_mac2 = nt.nodes.new("ShaderNodeTexNoise")
    n_mac2.inputs["Scale"].default_value = 0.11
    n_mac2.inputs["Detail"].default_value = 7.0
    n_mac2.location = (-400, -700)
    nt.links.new(map_sw2.outputs["Vector"], n_mac2.inputs["Vector"])

    add_w = nt.nodes.new("ShaderNodeMath")
    add_w.operation = "MULTIPLY_ADD"
    add_w.inputs[1].default_value = 0.35
    add_w.location = (-200, -180)
    nt.links.new(n_rip.outputs["Fac"], add_w.inputs[0])
    nt.links.new(n_swell.outputs["Fac"], add_w.inputs[2])

    add_m1 = nt.nodes.new("ShaderNodeMath")
    add_m1.operation = "MULTIPLY_ADD"
    add_m1.inputs[1].default_value = 0.65
    add_m1.location = (-180, -420)
    nt.links.new(n_mac1.outputs["Fac"], add_m1.inputs[0])
    nt.links.new(add_w.outputs["Value"], add_m1.inputs[2])

    add_m2 = nt.nodes.new("ShaderNodeMath")
    add_m2.operation = "MULTIPLY_ADD"
    add_m2.inputs[1].default_value = 0.40
    add_m2.location = (-10, -320)
    nt.links.new(n_mac2.outputs["Fac"], add_m2.inputs[0])
    nt.links.new(add_m1.outputs["Value"], add_m2.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.30
    bump.inputs["Distance"].default_value = 0.28
    bump.location = (160, -200)
    nt.links.new(add_m2.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def make_cloud_volume_mat(name="Env_CloudVolume", density=0.08, anisotropy=0.40,
                          color=(1.0, 0.995, 0.985), ambient_bot=(0.64, 0.78, 0.96),
                          ambient_top=(1.0, 0.98, 0.94), ambient_strength=0.016,
                          z_min=20.0, z_max=85.0):
    """Painterly luminous Ghibli volumetric cloud shader: zero dark absorption + crisp billow remap + Z sky-scatter."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (640, 0)

    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    pv.location = (320, 0)
    pv.inputs["Color"].default_value = (*color, 1.0)
    pv.inputs["Anisotropy"].default_value = anisotropy
    pv.inputs["Absorption Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(pv.outputs["Volume"], out.inputs["Volume"])

    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "density"
    attr.location = (-480, 80)

    # Contrast remap sharpens fuzzy cotton edges into hand-painted Ghibli/Shinkai cumulus billows!
    mr_d = nt.nodes.new("ShaderNodeMapRange")
    mr_d.clamp = True
    mr_d.inputs["From Min"].default_value = 0.14
    mr_d.inputs["From Max"].default_value = 0.52
    mr_d.inputs["To Min"].default_value = 0.0
    mr_d.inputs["To Max"].default_value = 1.0
    mr_d.location = (-260, 80)
    nt.links.new(attr.outputs["Fac"], mr_d.inputs["Value"])

    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = density
    mul.location = (-20, 100)
    nt.links.new(mr_d.outputs["Result"], mul.inputs[0])
    nt.links.new(mul.outputs["Value"], pv.inputs["Density"])

    # Painterly multi-scatter sky-light approximation via Z-height ambient glow
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-680, -200)
    sep_z = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_z.location = (-480, -200)
    nt.links.new(geom.outputs["Position"], sep_z.inputs["Vector"])

    mr_z = nt.nodes.new("ShaderNodeMapRange")
    mr_z.clamp = True
    mr_z.inputs["From Min"].default_value = z_min
    mr_z.inputs["From Max"].default_value = z_max
    mr_z.inputs["To Min"].default_value = 0.0
    mr_z.inputs["To Max"].default_value = 1.0
    mr_z.location = (-280, -200)
    nt.links.new(sep_z.outputs["Z"], mr_z.inputs["Value"])

    mix_amb = _mix_rgba(nt, "MIX", 0.5, (-40, -180))
    mix_amb.inputs[6].default_value = (*ambient_bot, 1.0)
    mix_amb.inputs[7].default_value = (*ambient_top, 1.0)
    nt.links.new(mr_z.outputs["Result"], mix_amb.inputs["Factor"])
    nt.links.new(mix_amb.outputs[2], pv.inputs["Emission Color"])

    em_mul = nt.nodes.new("ShaderNodeMath")
    em_mul.operation = "MULTIPLY"
    em_mul.inputs[1].default_value = ambient_strength
    em_mul.location = (-20, -40)
    nt.links.new(mr_d.outputs["Result"], em_mul.inputs[0])
    nt.links.new(em_mul.outputs["Value"], pv.inputs["Emission Strength"])

    mat.cycles.volume_step_rate = 2.0
    return mat


def make_godray_volume_mat(density=0.011):
    """Compact bounded valley volume for Shot 1 crepuscular morning god rays (camera rays only!)."""
    mat = bpy.data.materials.new("Env_GodRayVolume")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (760, 0)

    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    pv.location = (480, 0)
    pv.inputs["Color"].default_value = (1.0, 0.95, 0.86, 1.0)
    pv.inputs["Anisotropy"].default_value = 0.78
    pv.inputs["Absorption Color"].default_value = (0.92, 0.95, 1.0, 1.0)
    nt.links.new(pv.outputs["Volume"], out.inputs["Volume"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-560, 80)
    grad = nt.nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "QUADRATIC_SPHERE"
    grad.location = (-260, 160)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Location"].default_value = (-1.0, -1.0, -1.0)
    mapping.inputs["Scale"].default_value = (2.0, 2.0, 2.0)
    mapping.location = (-420, 160)
    nt.links.new(tc.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], grad.inputs["Vector"])

    # Soft falloff fades to zero before box walls
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = density
    mul.location = (40, 120)
    nt.links.new(grad.outputs["Fac"], mul.inputs[0])

    # Camera rays only so bounce rays never ray-march fog cube or create volume fireflies
    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.location = (40, -100)
    cam_mul = nt.nodes.new("ShaderNodeMath")
    cam_mul.operation = "MULTIPLY"
    cam_mul.location = (260, 80)
    nt.links.new(mul.outputs["Value"], cam_mul.inputs[0])
    nt.links.new(lp.outputs["Is Camera Ray"], cam_mul.inputs[1])
    nt.links.new(cam_mul.outputs["Value"], pv.inputs["Density"])

    mat.cycles.volume_step_rate = 6.0
    mat.cycles.volume_sampling = "EQUIANGULAR"
    return mat


def make_beacon_cone_mat(density=0.022):
    """Volumetric golden Fresnel lighthouse searchlight cone with radial + distance fade (camera rays only!)."""
    mat = bpy.data.materials.new("Env_LighthouseBeamVol")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (860, 0)

    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    pv.location = (580, 0)
    pv.inputs["Color"].default_value = (1.0, 0.86, 0.52, 1.0)
    pv.inputs["Anisotropy"].default_value = 0.72
    pv.inputs["Emission Color"].default_value = (1.0, 0.78, 0.36, 1.0)
    nt.links.new(pv.outputs["Volume"], out.inputs["Volume"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-720, 80)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-520, 80)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    # Fade from lighthouse tip (gen Z=0 -> strong) to far end (gen Z=1 -> 0)
    z_fade = nt.nodes.new("ShaderNodeMapRange")
    z_fade.inputs["From Min"].default_value = 0.0
    z_fade.inputs["From Max"].default_value = 0.96
    z_fade.inputs["To Min"].default_value = 1.0
    z_fade.inputs["To Max"].default_value = 0.0
    z_fade.location = (-280, 220)
    nt.links.new(sep.outputs["Z"], z_fade.inputs["Value"])

    # Soft radial fade from cone axis (0.5, 0.5)
    dx = nt.nodes.new("ShaderNodeMath")
    dx.operation = "SUBTRACT"
    dx.inputs[1].default_value = 0.5
    dx.location = (-340, -60)
    nt.links.new(sep.outputs["X"], dx.inputs[0])
    dy = nt.nodes.new("ShaderNodeMath")
    dy.operation = "SUBTRACT"
    dy.inputs[1].default_value = 0.5
    dy.location = (-340, -220)
    nt.links.new(sep.outputs["Y"], dy.inputs[0])
    cmb = nt.nodes.new("ShaderNodeCombineXYZ")
    cmb.location = (-160, -140)
    nt.links.new(dx.outputs["Value"], cmb.inputs["X"])
    nt.links.new(dy.outputs["Value"], cmb.inputs["Y"])
    vlen = nt.nodes.new("ShaderNodeVectorMath")
    vlen.operation = "LENGTH"
    vlen.location = (0, -140)
    nt.links.new(cmb.outputs["Vector"], vlen.inputs[0])
    r_fade = nt.nodes.new("ShaderNodeMapRange")
    r_fade.inputs["From Min"].default_value = 0.0
    r_fade.inputs["From Max"].default_value = 0.45
    r_fade.inputs["To Min"].default_value = 1.0
    r_fade.inputs["To Max"].default_value = 0.0
    r_fade.location = (140, -140)
    nt.links.new(vlen.outputs["Value"], r_fade.inputs["Value"])

    env_m = nt.nodes.new("ShaderNodeMath")
    env_m.operation = "MULTIPLY"
    env_m.location = (160, 120)
    nt.links.new(z_fade.outputs["Result"], env_m.inputs[0])
    nt.links.new(r_fade.outputs["Result"], env_m.inputs[1])

    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.location = (160, -280)

    d_mul = nt.nodes.new("ShaderNodeMath")
    d_mul.operation = "MULTIPLY"
    d_mul.inputs[1].default_value = density
    d_mul.location = (280, 100)
    nt.links.new(env_m.outputs["Value"], d_mul.inputs[0])

    d_cam = nt.nodes.new("ShaderNodeMath")
    d_cam.operation = "MULTIPLY"
    d_cam.location = (430, 80)
    nt.links.new(d_mul.outputs["Value"], d_cam.inputs[0])
    nt.links.new(lp.outputs["Is Camera Ray"], d_cam.inputs[1])
    nt.links.new(d_cam.outputs["Value"], pv.inputs["Density"])

    # Gentle atmospheric glow emission inside beam cone so it cuts through twilight cleanly
    e_mul = nt.nodes.new("ShaderNodeMath")
    e_mul.operation = "MULTIPLY"
    e_mul.inputs[1].default_value = 0.072
    e_mul.location = (280, -100)
    nt.links.new(env_m.outputs["Value"], e_mul.inputs[0])

    e_cam = nt.nodes.new("ShaderNodeMath")
    e_cam.operation = "MULTIPLY"
    e_cam.location = (430, -120)
    nt.links.new(e_mul.outputs["Value"], e_cam.inputs[0])
    nt.links.new(lp.outputs["Is Camera Ray"], e_cam.inputs[1])
    nt.links.new(e_cam.outputs["Value"], pv.inputs["Emission Strength"])

    mat.cycles.volume_step_rate = 5.0
    mat.cycles.volume_sampling = "EQUIANGULAR"
    return mat


def make_waterfall_mat():
    """Streaky sunlit plunging waterfall cascade with foamy ribbons, translucent sheen & feathered UV edges."""
    mat = bpy.data.materials.new("Env_Waterfall")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (880, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (520, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-920, 120)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (2.8, 2.8, 0.16)
    mapping.location = (-700, 120)
    nt.links.new(tc.outputs["Object"], mapping.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.2
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.65
    noise.location = (-460, 120)
    nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-180, 220)
    els = ramp.color_ramp.elements
    els[0].position = 0.28
    els[0].color = (0.34, 0.68, 0.78, 1.0)
    els[1].position = 0.66
    els[1].color = (0.96, 0.99, 1.0, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.08
    bsdf.inputs["Coat Weight"].default_value = 0.85
    bsdf.inputs["Coat Roughness"].default_value = 0.04
    bsdf.inputs["Emission Color"].default_value = (0.85, 0.95, 1.0, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 0.45

    a_mr = nt.nodes.new("ShaderNodeMapRange")
    a_mr.inputs["From Min"].default_value = 0.18
    a_mr.inputs["From Max"].default_value = 0.68
    a_mr.inputs["To Min"].default_value = 0.36
    a_mr.inputs["To Max"].default_value = 0.94
    a_mr.location = (-160, -60)
    nt.links.new(noise.outputs["Fac"], a_mr.inputs["Value"])

    # Feather waterfall sides (UV.X) and top crest (UV.Y) so cascades never show rectangular borders
    sep_uv = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_uv.location = (-700, -180)
    nt.links.new(tc.outputs["UV"], sep_uv.inputs["Vector"])

    fx = nt.nodes.new("ShaderNodeValToRGB")
    fx.color_ramp.interpolation = "EASE"
    fx.location = (-440, -180)
    fx.color_ramp.elements[0].position = 0.0
    fx.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    fx.color_ramp.elements[1].position = 1.0
    fx.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
    fx1 = fx.color_ramp.elements.new(0.16)
    fx1.color = (1.0, 1.0, 1.0, 1.0)
    fx2 = fx.color_ramp.elements.new(0.84)
    fx2.color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(sep_uv.outputs["X"], fx.inputs["Fac"])

    fy = nt.nodes.new("ShaderNodeValToRGB")
    fy.color_ramp.interpolation = "EASE"
    fy.location = (-440, -400)
    fy.color_ramp.elements[0].position = 0.0
    fy.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    fy.color_ramp.elements[1].position = 0.07
    fy.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(sep_uv.outputs["Y"], fy.inputs["Fac"])

    mul_xy = nt.nodes.new("ShaderNodeMath")
    mul_xy.operation = "MULTIPLY"
    mul_xy.location = (-120, -280)
    nt.links.new(fx.outputs["Color"], mul_xy.inputs[0])
    nt.links.new(fy.outputs["Color"], mul_xy.inputs[1])

    mul_a = nt.nodes.new("ShaderNodeMath")
    mul_a.operation = "MULTIPLY"
    mul_a.location = (180, -120)
    nt.links.new(a_mr.outputs["Result"], mul_a.inputs[0])
    nt.links.new(mul_xy.outputs["Value"], mul_a.inputs[1])
    nt.links.new(mul_a.outputs["Value"], bsdf.inputs["Alpha"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.38
    bump.inputs["Distance"].default_value = 0.25
    bump.location = (180, -300)
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    mat.blend_method = "BLEND"
    return mat


def make_rainbow_mat():
    """Soft prismatic ethereal rainbow arc (pure optical dispersion, zero shadows)."""
    mat = bpy.data.materials.new("Env_Rainbow")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (740, 0)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-780, 120)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-560, 120)
    nt.links.new(tc.outputs["UV"], sep.inputs["Vector"])

    # Spectral gradient along UV.y (inner violet -> outer red)
    spec = nt.nodes.new("ShaderNodeValToRGB")
    spec.color_ramp.interpolation = "B_SPLINE"
    spec.location = (-280, 260)
    els = spec.color_ramp.elements
    els[0].position = 0.12
    els[0].color = (0.48, 0.34, 0.96, 1.0)
    els[1].position = 0.88
    els[1].color = (1.0, 0.30, 0.24, 1.0)
    for pos, col in (
        (0.26, (0.28, 0.56, 1.0, 1.0)),
        (0.42, (0.26, 0.90, 0.72, 1.0)),
        (0.58, (0.62, 0.96, 0.36, 1.0)),
        (0.74, (1.0, 0.80, 0.26, 1.0)),
    ):
        e = spec.color_ramp.elements.new(pos)
        e.color = col
    nt.links.new(sep.outputs["Y"], spec.inputs["Fac"])

    # Smooth feathering at radial edges (UV.y) and arc ends (UV.x)
    fy = nt.nodes.new("ShaderNodeValToRGB")
    fy.color_ramp.interpolation = "EASE"
    fy.location = (-280, 20)
    fy.color_ramp.elements[0].position = 0.0
    fy.color_ramp.elements[0].color = (0, 0, 0, 1)
    fy.color_ramp.elements[1].position = 1.0
    fy.color_ramp.elements[1].color = (0, 0, 0, 1)
    e_c1 = fy.color_ramp.elements.new(0.28)
    e_c1.color = (1, 1, 1, 1)
    e_c2 = fy.color_ramp.elements.new(0.72)
    e_c2.color = (1, 1, 1, 1)
    nt.links.new(sep.outputs["Y"], fy.inputs["Fac"])

    fx = nt.nodes.new("ShaderNodeValToRGB")
    fx.color_ramp.interpolation = "EASE"
    fx.location = (-280, -200)
    fx.color_ramp.elements[0].position = 0.0
    fx.color_ramp.elements[0].color = (0, 0, 0, 1)
    fx.color_ramp.elements[1].position = 1.0
    fx.color_ramp.elements[1].color = (0, 0, 0, 1)
    ex1 = fx.color_ramp.elements.new(0.22)
    ex1.color = (1, 1, 1, 1)
    ex2 = fx.color_ramp.elements.new(0.78)
    ex2.color = (1, 1, 1, 1)
    nt.links.new(sep.outputs["X"], fx.inputs["Fac"])

    mul_f = nt.nodes.new("ShaderNodeMath")
    mul_f.operation = "MULTIPLY"
    mul_f.location = (20, -60)
    nt.links.new(fy.outputs["Color"], mul_f.inputs[0])
    nt.links.new(fx.outputs["Color"], mul_f.inputs[1])

    mul_op = nt.nodes.new("ShaderNodeMath")
    mul_op.operation = "MULTIPLY"
    mul_op.inputs[1].default_value = 0.42
    mul_op.location = (200, -60)
    nt.links.new(mul_f.outputs["Value"], mul_op.inputs[0])

    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    trans.location = (200, 160)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 3.2
    em.location = (200, 280)
    nt.links.new(spec.outputs["Color"], em.inputs["Color"])

    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.location = (480, 100)
    nt.links.new(mul_op.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(em.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])

    mat.blend_method = "BLEND"
    return mat


def make_firefly_mat():
    mat = bpy.data.materials.new("Env_Firefly")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 0.78, 0.34, 1.0)
    em.inputs["Strength"].default_value = 42.0
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_ghibli_tree_mats():
    bark = make_simple_env_mat("Env_TreeBark", (0.20, 0.14, 0.095), rough=0.88, ao_dist=1.1, var=0.18)
    foliage_mats = []
    for idx, col in enumerate(((0.10, 0.27, 0.09), (0.14, 0.33, 0.10), (0.19, 0.36, 0.085))):
        m = bpy.data.materials.new(f"Env_TreeFoliage_{idx}")
        m.use_nodes = True
        bsdf = m.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = (*col, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.52
        _upgrade_botanical(m, sss_w=0.48, trans_fac=0.34, hue_var=0.07)
        foliage_mats.append(m)
    return bark, foliage_mats
