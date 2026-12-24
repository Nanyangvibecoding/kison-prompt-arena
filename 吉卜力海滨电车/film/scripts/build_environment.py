"""
Hero Coastal World & Track Architecture Builder for Saltlight Line (潮光号 · 30s Short Film).

Single source of truth for the curved viaduct spline (`track_point`, `track_tangent`,
`track_right`, `track_yaw`) shared by BOTH viaduct/rail geometry AND tram animation.

World zones along t in [0.0, 1.0] (constant rail-top elevation Z = 18.0 m, ocean Z = -28.0 m):
  - Zone A (t in [0.00..0.24] & [0.78..1.00]): Sculpted terraced sea-cliffs, Ghibli hillside village
    (lighthouse, station, bakery/villa/cafe clusters, windmill), 3 organic tree archetypes + meadow tufts.
  - Zone B (t in [0.34..0.52]): Soaring Emerald Falls gorge cliff with 3-tier plunging waterfall,
    backlit volumetric water spray plumes, prismatic rainbow arc, foreground mossy framing rocks.
  - Zone C (t in [0.54..0.76]): Unobstructed curved stone arch viaduct sweeping above molten-gold
    animated Ocean surface; colossal sculpted Cloud Whale gliding through sunset cumulus beyond.
  - Volumetric Cloud Sea & Towering Hero Cumulus Anvils (MESH_TO_VOLUME + VOLUME_DISPLACE).
  - Bounded local Atmospheric Haze box (AtmoHazeDomain) with Z & radial fade to zero.
  - Blue-hour swirling golden firefly bokeh river ribbon.
"""

import math
import random
import bmesh
import bpy
from mathutils import Vector, Matrix, Euler

import lookdev_shaders

RAIL_TOP_Z = 18.0
OCEAN_Z = -28.0
PIER_BOT_Z = -34.0
TRACK_HALF_GAUGE = 0.72
PANTOGRAPH_WIRE_Z = RAIL_TOP_Z + 4.79  # matches build_tram.py pantograph bow top Z_local=4.79m

# Waterfall core center (on inner side of curve near t=0.43)
WATERFALL_T = 0.43


# ---------------------------------------------------------------------------
# 1. Parametric Curved Viaduct Spline (Single Source of Truth)
# ---------------------------------------------------------------------------
def track_point(t: float) -> Vector:
    """Gentle sweeping S-curve (~265m long) with generous radii (R > 60m) at constant Z=18.0m."""
    x = -128.0 + 256.0 * t
    y = 28.0 * math.sin(math.pi * (1.85 * t - 0.42)) + 6.0 * math.sin(math.pi * t)
    return Vector((x, y, RAIL_TOP_Z))


def track_tangent(t: float) -> Vector:
    eps = 0.0005
    p0 = track_point(max(0.0, t - eps))
    p1 = track_point(min(1.0, t + eps))
    v = p1 - p0
    v.z = 0.0
    return v.normalized()


def track_right(t: float) -> Vector:
    tan = track_tangent(t)
    # Cross tangent with world +Z -> right-hand vector perpendicular to track
    return Vector((tan.y, -tan.x, 0.0)).normalized()


def track_yaw(t: float) -> float:
    """Blender Z-rotation aligning local +Y (tram front) with track_tangent(t)."""
    tan = track_tangent(t)
    return math.atan2(-tan.x, tan.y)


# ---------------------------------------------------------------------------
# Collection & Geometry Utilities
# ---------------------------------------------------------------------------
def _get_col(name):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def _link_obj(name, bm, mat, col, smooth=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        for p in mesh.polygons:
            p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def _frame_mat(pos, tan, right):
    return Matrix((
        (right.x, tan.x, 0.0, pos.x),
        (right.y, tan.y, 0.0, pos.y),
        (0.0,     0.0,   1.0, pos.z),
        (0.0,     0.0,   0.0, 1.0),
    ))


def _sweep_profile(bm, profile_xz, ts, z_offset=0.0):
    """Sweep a closed 2D cross-section [(right_x, world_z_rel), ...] along track ts."""
    rings = []
    for t in ts:
        p = track_point(t)
        tan = track_tangent(t)
        rgt = track_right(t)
        ring = [bm.verts.new(p + rgt * rx + Vector((0, 0, rz + z_offset))) for rx, rz in profile_xz]
        rings.append(ring)
    m = len(profile_xz)
    for j in range(len(rings) - 1):
        r0, r1 = rings[j], rings[j + 1]
        for i in range(m):
            ni = (i + 1) % m
            bm.faces.new((r0[i], r1[i], r1[ni], r0[ni]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])


# ---------------------------------------------------------------------------
# 2. Curved Stone Arch Viaduct, Ballast, Sleepers, Rails & Catenary
# ---------------------------------------------------------------------------
def build_viaduct(col, wet_center):
    mat_stone = lookdev_shaders.make_viaduct_stone_mat(wet_center=wet_center, wet_radius=32.0)
    mat_ballast = lookdev_shaders.make_simple_env_mat("Env_Ballast", (0.24, 0.22, 0.20), rough=0.95, ao_dist=0.5, var=0.22)
    mat_sleeper = lookdev_shaders.make_simple_env_mat("Env_SleeperOak", (0.16, 0.105, 0.065), rough=0.82, ao_dist=0.4, var=0.18)
    mat_rail = lookdev_shaders.make_simple_env_mat("Env_RailSteel", (0.36, 0.38, 0.40), rough=0.24, metal=0.92, ao_dist=0.35, var=0.10)
    mat_wood = lookdev_shaders.make_simple_env_mat("Env_CatWood", (0.17, 0.11, 0.07), rough=0.78, ao_dist=0.6)
    mat_iron = lookdev_shaders.make_simple_env_mat("Env_CatIron", (0.14, 0.15, 0.17), rough=0.42, metal=0.84, ao_dist=0.4)
    mat_wire = lookdev_shaders.make_simple_env_mat("Env_CatWire", (0.08, 0.085, 0.09), rough=0.45, metal=0.80)
    mat_lamp = bpy.data.materials.new("Env_CatenaryLamp")
    mat_lamp.use_nodes = True
    bsdf_l = mat_lamp.node_tree.nodes["Principled BSDF"]
    bsdf_l.inputs["Base Color"].default_value = (1.0, 0.88, 0.62, 1.0)
    bsdf_l.inputs["Emission Color"].default_value = (1.0, 0.72, 0.32, 1.0)
    bsdf_l.inputs["Emission Strength"].default_value = 18.0

    # Continuous viaduct deck slab + chamfered coping curbs + low stone parapets
    n_seg = 128
    ts = [i / n_seg for i in range(n_seg + 1)]
    bm_stone = bmesh.new()

    deck_prof = [
        (-2.45, -1.35), (2.45, -1.35),
        (2.58, -0.50), (2.62, -0.22),
        (-2.62, -0.22), (-2.58, -0.50),
    ]
    _sweep_profile(bm_stone, deck_prof, ts)

    # Projecting stone cornice belt-course beneath parapet curbs
    cornice_prof = [
        (-2.72, -1.38), (2.72, -1.38),
        (2.72, -1.14), (-2.72, -1.14),
    ]
    _sweep_profile(bm_stone, cornice_prof, ts)

    # Left and right stone parapet curbs with chamfered cap ledges (height 0.56m)
    for sx in (-1.0, 1.0):
        px_in, px_out = sx * 2.08, sx * 2.48
        prof = sorted([(px_in, -0.24), (px_out, -0.24), (px_out, 0.36), (px_in, 0.36)],
                      key=lambda q: math.atan2(q[1] - 0.06, q[0] - sx * 2.28))
        _sweep_profile(bm_stone, prof, ts)
        cap_prof = sorted([(sx * 2.02, 0.34), (sx * 2.54, 0.34), (sx * 2.52, 0.48), (sx * 2.04, 0.48)],
                          key=lambda q: math.atan2(q[1] - 0.41, q[0] - sx * 2.28))
        _sweep_profile(bm_stone, cap_prof, ts)

    # 15 True Semicircular Stone Arches + Voussoirs + Keystones + Tapered Buttress Piers!
    n_arches = 15
    dt = 1.0 / n_arches
    spring_z = RAIL_TOP_Z - 7.8   # 10.2 m
    crown_z = RAIL_TOP_Z - 1.55   # 16.45 m
    arch_ry = crown_z - spring_z  # 6.25 m

    # Tapered stone piers plunging down into ocean bed (-34m)
    for k in range(n_arches + 1):
        tk = k * dt
        p = track_point(tk)
        tan = track_tangent(tk)
        rgt = track_right(tk)
        fm = _frame_mat(Vector((p.x, p.y, 0.0)), tan, rgt)
        # Buttressed stone pier shaft tapering subtly wider toward sea
        z_levels = [
            (PIER_BOT_Z, 3.35, 2.35),
            (OCEAN_Z + 12.0, 2.95, 1.85),
            (spring_z - 0.4, 2.65, 1.48),
            (spring_z + 0.15, 2.82, 1.66),  # capital cornice band
            (RAIL_TOP_Z - 1.15, 2.56, 1.38),
        ]
        rings = []
        for zl, hw_x, hl_y in z_levels:
            ring = [
                bm_stone.verts.new(fm @ Vector((-hw_x, -hl_y, zl))),
                bm_stone.verts.new(fm @ Vector((hw_x, -hl_y, zl))),
                bm_stone.verts.new(fm @ Vector((hw_x, hl_y, zl))),
                bm_stone.verts.new(fm @ Vector((-hw_x, hl_y, zl))),
            ]
            rings.append(ring)
        for j in range(len(rings) - 1):
            for i in range(4):
                ni = (i + 1) % 4
                bm_stone.faces.new((rings[j][i], rings[j][ni], rings[j + 1][ni], rings[j + 1][i]))
        bm_stone.faces.new(rings[-1])
        # Cute chamfered parapet pier cap blocks at deck level above each pier
        cap_m = Matrix.Translation(p + Vector((0, 0, 0.56))) @ Matrix(((rgt.x, tan.x, 0, 0), (rgt.y, tan.y, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
        for sx in (-2.28, 2.28):
            bmesh.ops.create_cube(bm_stone, size=1.0, matrix=cap_m @ Matrix.Translation((sx, 0, 0)) @ Matrix.Diagonal((0.68, 0.88, 0.28, 1.0)))

    # Sculpted semicircular arch spandrels + tightly fitted radial voussoir ring stones + keystone
    for k in range(n_arches):
        t0, t1 = k * dt, (k + 1) * dt
        p0, p1 = track_point(t0), track_point(t1)
        span_len = (p1 - p0).length
        u_margin = min(0.14, 1.38 / max(span_len, 4.0))
        clear_len = span_len * (1.0 - 2.0 * u_margin)
        n_arc = 24
        # Spandrel arch vault extrusion springing cleanly from pier faces
        prev_ring = None
        for i in range(n_arc + 1):
            a = math.pi * (i / n_arc)  # 0 (+tan) -> pi (-tan)
            u_clear = u_margin + (1.0 - 2.0 * u_margin) * (i / n_arc)
            tu = t0 + (t1 - t0) * u_clear
            z_intr = spring_z + math.sin(a) * arch_ry
            z_top = RAIL_TOP_Z - 1.25
            pc = track_point(tu)
            tan = track_tangent(tu)
            rgt = track_right(tu)
            hw = 2.38
            cur_ring = [
                bm_stone.verts.new(Vector((pc.x, pc.y, z_intr)) - rgt * hw),
                bm_stone.verts.new(Vector((pc.x, pc.y, z_intr)) + rgt * hw),
                bm_stone.verts.new(Vector((pc.x, pc.y, z_top)) + rgt * hw),
                bm_stone.verts.new(Vector((pc.x, pc.y, z_top)) - rgt * hw),
            ]
            if prev_ring is not None:
                for q in range(4):
                    nq = (q + 1) % 4
                    bm_stone.faces.new((prev_ring[q], cur_ring[q], cur_ring[nq], prev_ring[nq]))
            prev_ring = cur_ring

            # Tightly fitted radial carved stone voussoir blocks along arch rim (both faces)
            if 0 < i < n_arc:
                is_key = (i == n_arc // 2)
                v_h = 0.90 if is_key else 0.68
                v_w = (clear_len / n_arc) * (1.25 if is_key else 0.92)
                v_d = 0.22 if is_key else 0.14
                v_out = 0.42 if is_key else 0.34
                slope = math.atan2(math.pi * arch_ry * math.cos(a), clear_len)
                vm_base = (
                    Matrix(((rgt.x, tan.x, 0, pc.x), (rgt.y, tan.y, 0, pc.y), (0, 0, 1, z_intr), (0, 0, 0, 1)))
                    @ Matrix.Rotation(slope, 4, "X")
                )
                for sx in (-1.0, 1.0):
                    bmesh.ops.create_cube(
                        bm_stone, size=1.0,
                        matrix=vm_base @ Matrix.Translation((sx * (hw + v_d * 0.35), 0.0, v_out)) @ Matrix.Diagonal((v_d, v_w, v_h, 1.0))
                    )

    viaduct_obj = _link_obj("Viaduct_StoneArches", bm_stone, mat_stone, col, smooth=True)
    es_mod = viaduct_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es_mod.use_edge_angle = True
    es_mod.split_angle = math.radians(32.0)

    # Crushed gravel ballast bed
    bm_bal = bmesh.new()
    bal_prof = [(-1.95, -0.26), (1.95, -0.26), (1.58, -0.11), (-1.58, -0.11)]
    _sweep_profile(bm_bal, bal_prof, ts)
    _link_obj("Viaduct_Ballast", bm_bal, mat_ballast, col, smooth=True)

    # Weathered beveled oak railway sleepers spaced every ~0.72m
    bm_slp = bmesh.new()
    n_sleepers = 360
    for i in range(n_sleepers):
        ts_i = i / max(1, n_sleepers - 1)
        p = track_point(ts_i)
        tan = track_tangent(ts_i)
        rgt = track_right(ts_i)
        fm = _frame_mat(Vector((p.x, p.y, RAIL_TOP_Z - 0.135)), tan, rgt)
        bmesh.ops.create_cube(bm_slp, size=1.0, matrix=fm @ Matrix.Diagonal((2.26, 0.22, 0.11, 1.0)))
    _link_obj("Viaduct_Sleepers", bm_slp, mat_sleeper, col, smooth=False)

    # Twin gleaming steel rails (top surface EXACTLY at RAIL_TOP_Z = 18.00 m!)
    bm_rail = bmesh.new()
    for sx in (-TRACK_HALF_GAUGE, TRACK_HALF_GAUGE):
        r_prof = [
            (sx - 0.055, -0.10), (sx + 0.055, -0.10),
            (sx + 0.042, -0.025), (sx + 0.036, 0.0),
            (sx - 0.036, 0.0), (sx - 0.042, -0.025),
        ]
        _sweep_profile(bm_rail, r_prof, ts)
    _link_obj("Viaduct_Rails", bm_rail, mat_rail, col, smooth=False)

    # Vintage wooden & wrought-iron catenary poles along OUTER side (+2.46m — clears tram!)
    bm_pwood = bmesh.new()
    bm_piron = bmesh.new()
    bm_pwire = bmesh.new()
    bm_plamp = bmesh.new()
    pole_ts = [0.05 + i * 0.068 for i in range(14)]
    pole_tops = []
    for pt in pole_ts:
        p = track_point(pt)
        tan = track_tangent(pt)
        rgt = track_right(pt)
        base = p + rgt * 2.46
        fm = _frame_mat(Vector((base.x, base.y, RAIL_TOP_Z)), tan, rgt)
        # Tapered timber mast
        bmesh.ops.create_cone(bm_pwood, cap_ends=True, segments=10, radius1=0.14, radius2=0.095, depth=5.85,
                              matrix=fm @ Matrix.Translation((0, 0, 2.72)))
        # Iron base collar
        bmesh.ops.create_cone(bm_piron, cap_ends=True, segments=10, radius1=0.20, radius2=0.18, depth=0.45,
                              matrix=fm @ Matrix.Translation((0, 0, 0.05)))
        # Cantilever arm extending inward over track center
        bmesh.ops.create_cube(bm_piron, size=1.0,
                              matrix=fm @ Matrix.Translation((-1.32, 0.0, 5.05)) @ Matrix.Diagonal((2.75, 0.07, 0.08, 1.0)))
        # Diagonal brace strut
        bmesh.ops.create_cube(bm_piron, size=1.0,
                              matrix=fm @ Matrix.Translation((-0.78, 0.0, 4.55)) @ Matrix.Rotation(-0.62, 4, "Y") @ Matrix.Diagonal((1.75, 0.05, 0.05, 1.0)))
        # Porcelain insulator hanger drop + small warm hanging coastal lamp on arm!
        bmesh.ops.create_cone(bm_piron, cap_ends=True, segments=8, radius1=0.05, radius2=0.05, depth=0.24,
                              matrix=fm @ Matrix.Translation((-2.46, 0.0, 4.92)))
        bmesh.ops.create_uvsphere(bm_plamp, u_segments=10, v_segments=8, radius=0.13,
                                  matrix=fm @ Matrix.Translation((-1.62, 0.0, 4.78)))
        bmesh.ops.create_cone(bm_piron, cap_ends=True, segments=8, radius1=0.19, radius2=0.05, depth=0.11,
                              matrix=fm @ Matrix.Translation((-1.62, 0.0, 4.92)))
        pole_tops.append(Vector((p.x, p.y, PANTOGRAPH_WIRE_Z)))

    # Sagging catenary contact wire between consecutive poles
    for i in range(len(pole_tops) - 1):
        a, b = pole_tops[i], pole_tops[i + 1]
        steps = 8
        for s in range(steps):
            u0, u1 = s / steps, (s + 1) / steps
            sag0 = -0.18 * math.sin(u0 * math.pi)
            sag1 = -0.18 * math.sin(u1 * math.pi)
            q0 = a.lerp(b, u0) + Vector((0, 0, sag0))
            q1 = a.lerp(b, u1) + Vector((0, 0, sag1))
            mid = 0.5 * (q0 + q1)
            d = q1 - q0
            rot = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
            bmesh.ops.create_cone(bm_pwire, cap_ends=False, segments=5, radius1=0.018, radius2=0.018, depth=d.length,
                                  matrix=Matrix.Translation(mid) @ rot)

    _link_obj("Viaduct_CatenaryWood", bm_pwood, mat_wood, col)
    _link_obj("Viaduct_CatenaryIron", bm_piron, mat_iron, col)
    _link_obj("Viaduct_CatenaryWire", bm_pwire, mat_wire, col)
    _link_obj("Viaduct_CatenaryLamps", bm_plamp, mat_lamp, col)


# ---------------------------------------------------------------------------
# 3. Sculpted Layered Coastal Cliffs & Headlands (ZERO Cone Islands!)
# ---------------------------------------------------------------------------
def _fbm2(x, y, seed=0):
    val = 0.0
    amp = 0.5
    freq = 1.0
    for o in range(4):
        p = x * freq + seed * 3.17 + o * 1.9
        q = y * freq - seed * 2.41 + o * 2.7
        val += amp * (math.sin(p) * math.cos(q) + 0.5 * math.sin(p * 1.7 - q * 1.3)) / 1.5
        amp *= 0.48
        freq *= 2.08
    return val


def build_coastal_headland(name, center_xy, rx, ry, top_z, seed, mat, col, flat_radius=0.52,
                           cliff_step=True):
    """Sculpted rocky sea-cliff headland plunging smoothly beneath ocean (-34m) with terraced meadows."""
    bm = bmesh.new()
    rings = 14
    segs = 44
    grid_v = []
    cx, cy = center_xy

    # Center vertex
    v_ctr = bm.verts.new((cx, cy, top_z + _fbm2(0, 0, seed) * 1.2))
    for r_i in range(1, rings + 1):
        u = r_i / rings  # 0 center -> 1 plunged foot below ocean
        ring = []
        for s_i in range(segs):
            a = 2.0 * math.pi * s_i / segs
            # Organic coastline silhouette distortion
            lobe = 1.0 + 0.19 * _fbm2(math.cos(a) * 1.6, math.sin(a) * 1.6, seed + 5)
            lobe += 0.08 * math.sin(a * 5.0 + seed)
            if cliff_step:
                lobe += 0.06 * math.sin(a * 11.0 + seed * 1.7)
            rad_x = rx * u * lobe
            rad_y = ry * u * lobe

            # Height profile: gentle rolling meadow plateau -> steep craggy stratified cliff drop -> seabed flare!
            if u < flat_radius:
                z = top_z + _fbm2(math.cos(a) * u * 3.0, math.sin(a) * u * 3.0, seed) * 1.6
            elif u < 0.84:
                t_c = (u - flat_radius) / (0.84 - flat_radius)
                # Dramatic stepped geological strata drop
                drop = t_c ** 1.45
                if cliff_step:
                    drop += 0.055 * math.sin(t_c * 4.0 * math.pi)
                z = top_z * (1.0 - drop) + (OCEAN_Z - 2.0) * drop
                z += _fbm2(math.cos(a) * 4.2, math.sin(a) * 4.2, seed + int(u * 10)) * 3.2
                # Craggy rock jutting
                rad_x += 2.6 * _fbm2(math.cos(a) * 5.0, u * 4.0, seed + 12) * t_c
                rad_y += 2.6 * _fbm2(math.sin(a) * 5.0, u * 4.0, seed + 19) * t_c
            else:
                t_b = (u - 0.84) / 0.16
                z = (OCEAN_Z - 2.0) - t_b * 8.0
                rad_x *= (1.0 + t_b * 0.28)
                rad_y *= (1.0 + t_b * 0.28)

            ring.append(bm.verts.new((cx + math.cos(a) * rad_x, cy + math.sin(a) * rad_y, z)))
        grid_v.append(ring)

    # Cap top center
    for s_i in range(segs):
        ns = (s_i + 1) % segs
        bm.faces.new((v_ctr, grid_v[0][s_i], grid_v[0][ns]))
    for r_i in range(len(grid_v) - 1):
        for s_i in range(segs):
            ns = (s_i + 1) % segs
            bm.faces.new((grid_v[r_i][s_i], grid_v[r_i + 1][s_i], grid_v[r_i + 1][ns], grid_v[r_i][ns]))

    obj = _link_obj(name, bm, mat, col, smooth=True)
    return obj


# ---------------------------------------------------------------------------
# 4. 3 Organic Ghibli Tree Archetypes (ZERO Green Spheres or Cones!)
# ---------------------------------------------------------------------------
def _make_ghibli_tree_proto(name, archetype, bark_mat, leaf_mat, seed):
    """Build gnarled curved trunk + forked boughs + ~220-260 crisp 5-blade leaf sprigs (ZERO icosphere blobs!)."""
    rng = random.Random(seed)
    bm_bark = bmesh.new()
    bm_leaf = bmesh.new()

    def branch_tube(pts, r0, r1, seg=7):
        rings = []
        for idx, p in enumerate(pts):
            t = idx / max(1, len(pts) - 1)
            r = r0 * (1.0 - t) + r1 * t
            tan = (pts[min(len(pts) - 1, idx + 1)] - pts[max(0, idx - 1)]).normalized()
            up = Vector((0, 0, 1)) if abs(tan.z) < 0.9 else Vector((1, 0, 0))
            bn = tan.cross(up).normalized()
            nm = bn.cross(tan).normalized()
            rings.append([bm_bark.verts.new(p + nm * (math.cos(2 * math.pi * k / seg) * r) + bn * (math.sin(2 * math.pi * k / seg) * r)) for k in range(seg)])
        for j in range(len(rings) - 1):
            for k in range(seg):
                nk = (k + 1) % seg
                bm_bark.faces.new((rings[j][k], rings[j][nk], rings[j + 1][nk], rings[j + 1][k]))
        bm_bark.faces.new(rings[-1])

    def add_foliage_sprig(center, radius):
        """5-blade cupped diamond/ovoid leaf rosette catching crisp dappled sunlight."""
        base_rot = Euler((rng.uniform(-0.55, 0.55), rng.uniform(-0.55, 0.55), rng.uniform(0, 2.0 * math.pi))).to_matrix()
        for bi in range(5):
            az = 2.0 * math.pi * bi / 5.0 + rng.uniform(-0.28, 0.28)
            pitch = rng.uniform(-0.35, 0.58)
            b_len = radius * rng.uniform(0.68, 0.92)
            b_wid = radius * rng.uniform(0.36, 0.52)
            l_rot = base_rot @ Euler((pitch, rng.uniform(-0.32, 0.32), az)).to_matrix()
            p0 = center + l_rot @ Vector((0.0, 0.0, 0.0))
            p1 = center + l_rot @ Vector((-b_wid * 0.5, b_len * 0.45, b_wid * 0.14))
            p2 = center + l_rot @ Vector((0.0, b_len, -b_wid * 0.08))
            p3 = center + l_rot @ Vector((b_wid * 0.5, b_len * 0.45, b_wid * 0.14))
            bm_leaf.faces.new((bm_leaf.verts.new(p0), bm_leaf.verts.new(p1), bm_leaf.verts.new(p2), bm_leaf.verts.new(p3)))

    def scatter_sprigs_in_pad(center, rx, ry, rz, count, sprig_r):
        for _ in range(count):
            # Bias slightly toward outer shell for airy sunlit canopy silhouette with interior shadow depth
            ang = rng.uniform(0.0, 2.0 * math.pi)
            elev = rng.uniform(-0.78, 0.92)
            rad = rng.uniform(0.38, 1.0) ** 0.58
            ce = math.cos(max(-1.4, min(1.4, elev)))
            off = Vector((math.cos(ang) * ce * rx * rad, math.sin(ang) * ce * ry * rad, math.sin(elev) * rz * rad))
            add_foliage_sprig(center + off, sprig_r * rng.uniform(0.78, 1.25))

    h = 7.2 if archetype == 0 else (9.6 if archetype == 1 else 6.0)
    lean_x = rng.uniform(-0.85, 0.85)
    lean_y = rng.uniform(-0.65, 0.65)
    trunk = [
        Vector((0, 0, -0.35)),
        Vector((lean_x * 0.25, lean_y * 0.25, h * 0.28)),
        Vector((lean_x * 0.65, lean_y * 0.55, h * 0.56)),
        Vector((lean_x, lean_y * 0.85, h * 0.78)),
    ]
    r_base = 0.44 if archetype == 1 else 0.36
    branch_tube(trunk, r_base, r_base * 0.34, seg=8)

    if archetype in (0, 2):
        # Broad wind-swept coastal oak / camphor with 5 primary boughs + forked sub-branches + layered sprig umbrellas
        n_boughs = 5
        for bi in range(n_boughs):
            ang = 2.0 * math.pi * bi / n_boughs + rng.uniform(-0.30, 0.30)
            dist = rng.uniform(2.2, 3.5) if archetype == 0 else rng.uniform(1.8, 3.0)
            start = trunk[2].lerp(trunk[3], rng.uniform(0.18, 0.92))
            end = start + Vector((math.cos(ang) * dist, math.sin(ang) * dist, rng.uniform(1.1, 2.5)))
            mid = start.lerp(end, 0.5) + Vector((0, 0, rng.uniform(0.25, 0.65)))
            branch_tube([start, mid, end], 0.16, 0.06, seg=6)
            # Secondary fork exposing dark gnarled wood under canopy
            f_ang = ang + rng.choice((-0.52, 0.52))
            f_end = mid + Vector((math.cos(f_ang) * dist * 0.58, math.sin(f_ang) * dist * 0.58, rng.uniform(0.6, 1.4)))
            branch_tube([mid, f_end], 0.10, 0.04, seg=5)
            scatter_sprigs_in_pad(end + Vector((0, 0, 0.45)), 1.95, 1.85, 0.95, 28, 0.58)
            scatter_sprigs_in_pad(f_end + Vector((0, 0, 0.32)), 1.25, 1.20, 0.70, 14, 0.50)
        # Crown umbrella cap
        scatter_sprigs_in_pad(trunk[-1] + Vector((0, 0, 1.55)), 2.55, 2.40, 1.15, 42, 0.62)
    else:
        # Tall coastal cypress-pine with 6 tiered bough whorls & crisp needle/leaf sprays
        for ti in range(6):
            tt = ti / 5.0
            zt = h * (0.34 + tt * 0.68)
            rad = (2.6 - tt * 1.55) * rng.uniform(0.92, 1.14)
            cx = lean_x * tt
            cy = lean_y * tt
            n_arms = 4 if ti < 4 else 3
            for ai in range(n_arms):
                a = 2.0 * math.pi * ai / n_arms + ti * 0.9 + rng.uniform(-0.22, 0.22)
                b_start = Vector((cx, cy, zt - 0.15))
                b_end = Vector((cx + math.cos(a) * rad * 0.85, cy + math.sin(a) * rad * 0.85, zt + rng.uniform(-0.1, 0.45)))
                branch_tube([b_start, b_end], 0.11 * (1.0 - tt * 0.5), 0.035, seg=5)
                scatter_sprigs_in_pad(b_end + Vector((0, 0, 0.22)), rad * 0.58, rad * 0.54, 0.52, 11 if ti < 4 else 10, 0.52 * (1.0 - tt * 0.22))
        scatter_sprigs_in_pad(Vector((lean_x, lean_y, h + 0.55)), 0.95, 0.95, 0.90, 22, 0.44)

    # Combine bark (smooth) + leaf blades (crisp faceted shading for leafy specular breakup)
    bmesh.ops.recalc_face_normals(bm_bark, faces=bm_bark.faces)
    bmesh.ops.recalc_face_normals(bm_leaf, faces=bm_leaf.faces)
    for f in bm_bark.faces:
        f.material_index = 0
        f.smooth = True
    for f in bm_leaf.faces:
        f.material_index = 1
        f.smooth = False

    mesh_b = bpy.data.meshes.new(f"{name}_tmp")
    bm_leaf.to_mesh(mesh_b)
    bm_leaf.free()
    bm_bark.from_mesh(mesh_b)
    bpy.data.meshes.remove(mesh_b)

    mesh = bpy.data.meshes.new(name)
    bm_bark.to_mesh(mesh)
    bm_bark.free()
    mesh.materials.append(bark_mat)
    mesh.materials.append(leaf_mat)
    return mesh


def scatter_trees_on_headland(col, tree_meshes, center_xy, rx, ry, top_z, seed, count=18,
                              avoid_points=(), avoid_radius=7.5, flat_radius=0.52):
    rng = random.Random(seed)
    cx, cy = center_xy
    placed = 0
    for attempt in range(count * 8):
        if placed >= count:
            break
        ang = rng.uniform(0, 2.0 * math.pi)
        u = rng.uniform(0.14, max(0.20, flat_radius * 0.76))
        lobe = 1.0 + 0.16 * _fbm2(math.cos(ang) * 1.6, math.sin(ang) * 1.6, seed + 5)
        px = cx + math.cos(ang) * rx * u * lobe
        py = cy + math.sin(ang) * ry * u * lobe
        # Avoid track & buildings
        skip = False
        for ax, ay, ar in avoid_points:
            if math.hypot(px - ax, py - ay) < ar:
                skip = True
                break
        if skip:
            continue
        # Keep clear of viaduct spline corridor
        for ti in range(41):
            tp = track_point(ti / 40.0)
            if math.hypot(px - tp.x, py - tp.y) < avoid_radius:
                skip = True
                break
        if skip:
            continue
        pz = top_z + _fbm2(math.cos(ang) * u * 3.0, math.sin(ang) * u * 3.0, seed) * 1.1 - 0.75
        t_mesh = rng.choice(tree_meshes)
        obj = bpy.data.objects.new(f"Tree_{seed}_{placed}", t_mesh)
        sc = rng.uniform(0.78, 1.35)
        obj.location = (px, py, pz)
        obj.scale = (sc, sc, sc * rng.uniform(0.92, 1.16))
        obj.rotation_euler = (rng.uniform(-0.04, 0.04), rng.uniform(-0.04, 0.04), rng.uniform(0, 2.0 * math.pi))
        col.objects.link(obj)
        placed += 1


# ---------------------------------------------------------------------------
# 5. Volumetric Cloud Builder (MESH_TO_VOLUME + VOLUME_DISPLACE)
# ---------------------------------------------------------------------------
def _create_cloud_volume(name, puffs, col, mat, voxel_amount=48, disp_strength=2.8, noise_scale=2.2, seed=0):
    """Build organic multi-lobe volumetric cumulus bank (source mesh hidden from render)."""
    bm = bmesh.new()
    rng = random.Random(seed)
    for (px, py, pz), rx, ry, rz in puffs:
        res = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
        for v in res["verts"]:
            p = v.co
            wob = 1.0 + 0.14 * math.sin(p.x * 3.1 + seed) * math.cos(p.y * 2.8 + p.z * 3.5)
            # Slightly flatten cloud bottoms for authentic cumulus base!
            pz_l = p.z * rz * (0.58 if p.z < 0 else 1.10)
            v.co = Vector((px + p.x * rx * wob, py + p.y * ry * wob, pz + pz_l * wob))
    src = _link_obj(f"{name}_Src", bm, None, col, smooth=True)
    src.hide_render = True
    src.hide_viewport = True

    vol_data = bpy.data.volumes.new(f"{name}_Vol")
    vol_obj = bpy.data.objects.new(name, vol_data)
    col.objects.link(vol_obj)
    vol_obj.data.materials.append(mat)

    m1 = vol_obj.modifiers.new("M2V", "MESH_TO_VOLUME")
    m1.object = src
    m1.resolution_mode = "VOXEL_AMOUNT"
    m1.voxel_amount = voxel_amount
    m1.density = 1.45
    m1.interior_band_width = 0.8

    m2 = vol_obj.modifiers.new("VDisp", "VOLUME_DISPLACE")
    tex = bpy.data.textures.new(f"{name}_Tex", type="CLOUDS")
    tex.noise_scale = noise_scale
    tex.noise_depth = 4
    tex.noise_basis = "BLENDER_ORIGINAL"
    m2.texture = tex
    m2.strength = disp_strength
    m2.texture_mid_level = (0.45, 0.45, 0.45)
    m2.texture_sample_radius = 1.0
    return vol_obj


def build_clouds_and_haze(col):
    # Per-mood painterly luminous cloud shaders (zero dark absorption + Z sky-scatter emission)
    mat_hero_cloud_day = lookdev_shaders.make_cloud_volume_mat(
        "Env_CloudHero_Day", density=0.068, anisotropy=0.40,
        color=(1.0, 0.995, 0.985), ambient_bot=(0.72, 0.85, 0.99),
        ambient_top=(1.0, 0.99, 0.95), ambient_strength=0.024, z_min=28.0, z_max=92.0
    )
    mat_hero_cloud_sunset = lookdev_shaders.make_cloud_volume_mat(
        "Env_CloudHero_Sunset", density=0.080, anisotropy=0.46,
        color=(1.0, 0.92, 0.82), ambient_bot=(0.56, 0.34, 0.46),
        ambient_top=(1.0, 0.72, 0.46), ambient_strength=0.018, z_min=24.0, z_max=72.0
    )
    mat_sea_cloud_day = lookdev_shaders.make_cloud_volume_mat(
        "Env_CloudSea_Day", density=0.070, anisotropy=0.48,
        color=(1.0, 0.995, 0.985), ambient_bot=(0.72, 0.84, 0.98),
        ambient_top=(1.0, 0.99, 0.97), ambient_strength=0.012, z_min=-16.0, z_max=10.0
    )
    mat_sea_cloud_night = lookdev_shaders.make_cloud_volume_mat(
        "Env_CloudSea_Night", density=0.065, anisotropy=0.45,
        color=(0.55, 0.68, 0.92), ambient_bot=(0.05, 0.09, 0.22),
        ambient_top=(0.14, 0.20, 0.38), ambient_strength=0.004, z_min=-18.0, z_max=6.0
    )
    mat_mist = lookdev_shaders.make_cloud_volume_mat(
        "Env_WaterfallMist", density=0.032, anisotropy=0.58,
        color=(0.96, 0.995, 1.0), ambient_bot=(0.74, 0.90, 0.98),
        ambient_top=(1.0, 1.0, 1.0), ambient_strength=0.008, z_min=-18.0, z_max=28.0
    )

    shot_volumes = {"s01": [], "s02": [], "s03": [], "s04": []}

    # ---- Shot 1 (Cam_01 looks due WEST -X from (-41.7, -5.8, 23.8)) ----
    # Multi-scale 11-13 lobe Shinkai/Ghibli cauliflower cumulus separated cleanly from windmill & balloon
    shot_volumes["s01"].append(_create_cloud_volume(
        "Cloud_Hero_MorningAnvil_WestL",
        [
            ((-308, -134, 34), 26, 22, 16),
            ((-304, -116, 44), 30, 26, 20),
            ((-300, -96, 38),  28, 24, 18),
            ((-310, -76, 32),  22, 20, 14),
            ((-302, -58, 36),  18, 16, 13),
            ((-306, -122, 58), 22, 20, 19),
            ((-298, -100, 62), 25, 22, 22),
            ((-304, -80, 56),  20, 18, 18),
            ((-300, -108, 76), 19, 17, 17),
            ((-302, -92, 84),  15, 14, 15),
            ((-296, -128, 46), 18, 16, 15),
            ((-308, -68, 48),  16, 14, 14),
        ],
        col, mat_hero_cloud_day, voxel_amount=58, disp_strength=10.5, noise_scale=3.2, seed=11
    ))
    shot_volumes["s01"].append(_create_cloud_volume(
        "Cloud_Hero_MorningAnvil_WestR",
        [
            ((-302, 68, 32),  22, 19, 15),
            ((-298, 86, 40),  28, 24, 19),
            ((-304, 108, 36), 30, 26, 18),
            ((-300, 130, 32), 24, 21, 15),
            ((-296, 146, 30), 19, 17, 13),
            ((-300, 76, 54),  20, 18, 18),
            ((-296, 98, 60),  24, 21, 21),
            ((-302, 120, 52), 21, 19, 17),
            ((-298, 92, 76),  18, 16, 17),
            ((-302, 106, 84), 14, 13, 14),
            ((-306, 136, 46), 17, 15, 14),
        ],
        col, mat_hero_cloud_day, voxel_amount=58, disp_strength=10.5, noise_scale=3.2, seed=23
    ))
    for cname, puffs, sd in (
        ("CloudSea_S1_A", [((-96, -12, 2.5), 36, 26, 8.5), ((-74, -24, 0.5), 30, 22, 7.5), ((-124, -26, 1.5), 32, 24, 8.0)], 51),
        ("CloudSea_S1_B", [((-142, 22, 3.0), 40, 28, 9.0), ((-112, 32, 1.5), 34, 24, 7.5)], 53),
        ("CloudSea_S1_Far", [((-210, -25, 3.5), 54, 38, 12.0), ((-205, 38, 3.0), 50, 36, 11.0)], 57),
    ):
        shot_volumes["s01"].append(_create_cloud_volume(
            cname, puffs, col, mat_sea_cloud_day, voxel_amount=42, disp_strength=4.8, noise_scale=5.4, seed=sd
        ))

    # Compact bounded valley volume for Shot 1 crepuscular morning god rays (Z max = 23m -> upper sky stays crystal clear!)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-82.0, -16.0, 4.0))
    gr_vol = bpy.context.active_object
    gr_vol.name = "GodRay_MorningVolume"
    gr_vol.scale = (110.0, 70.0, 38.0)
    for c in list(gr_vol.users_collection):
        c.objects.unlink(gr_vol)
    col.objects.link(gr_vol)
    gr_vol.data.materials.append(lookdev_shaders.make_godray_volume_mat(density=0.0085))
    shot_volumes["s01"].append(gr_vol)

    # 4 narrow slatted diagonal cloud-blocker strips upstream along Shot 1 sun vector (rot=212 deg, elev=21 deg)
    # Opens a wide bright sunlit corridor squarely over the hero tram at (-74.2, 0.9, 20.0)!
    sun_dir_s1 = Vector((-0.495, -0.792, 0.358)).normalized()
    gobo_rot = sun_dir_s1.to_track_quat("Z", "Y").to_matrix().to_4x4() @ Matrix.Rotation(math.radians(35.0), 4, "Z")
    for gi, t_gobo in enumerate((0.06, 0.155, 0.275, 0.335)):
        base_pt = track_point(t_gobo) + sun_dir_s1 * 68.0
        bm_g = bmesh.new()
        bmesh.ops.create_cube(bm_g, size=1.0, matrix=Matrix.Diagonal((5.5, 18.0, 0.6, 1.0)))
        bmesh.ops.transform(bm_g, matrix=Matrix.Translation(base_pt) @ gobo_rot, verts=bm_g.verts)
        gobo = _link_obj(f"GodRay_Gobo_{gi + 1}", bm_g, None, col, smooth=False)
        gobo.visible_camera = False
        gobo.visible_diffuse = False
        gobo.visible_glossy = False
        gobo.visible_transmission = False
        gobo.visible_volume_scatter = False
        gobo.visible_shadow = True
        shot_volumes["s01"].append(gobo)

    # ---- Shot 2 (Cam_02 looks Northeast (+0.65, +0.75) toward Emerald Falls) ----
    shot_volumes["s02"].append(_create_cloud_volume(
        "Cloud_Hero_WaterfallBack_A",
        [
            ((78, 172, 58), 46, 28, 24),
            ((62, 166, 78), 32, 22, 22),
            ((98, 178, 46), 32, 22, 18),
            ((86, 170, 74), 24, 18, 20),
        ],
        col, mat_hero_cloud_day, voxel_amount=48, disp_strength=6.8, noise_scale=4.8, seed=43
    ))
    shot_volumes["s02"].append(_create_cloud_volume(
        "Cloud_Hero_WaterfallBack_B",
        [
            ((132, 158, 52), 42, 26, 22),
            ((148, 162, 70), 30, 20, 20),
            ((116, 164, 38), 28, 20, 16),
            ((136, 160, 68), 22, 18, 18),
        ],
        col, mat_hero_cloud_day, voxel_amount=48, disp_strength=6.6, noise_scale=4.8, seed=47
    ))
    shot_volumes["s02"].append(_create_cloud_volume(
        "CloudSea_S2_Gorge",
        [
            ((-24, 14, -14), 32, 24, 7.5),
            ((6, 12, -16), 34, 24, 8.0),
        ],
        col, mat_sea_cloud_day, voxel_amount=40, disp_strength=4.5, noise_scale=5.2, seed=59
    ))

    # ---- Shot 3 (Cam_03 looks NNE (+0.44, +0.90) — sweeping layered horizontal sunset strata!) ----
    shot_volumes["s03"].append(_create_cloud_volume(
        "Cloud_Hero_SunsetWhale_L",
        [
            ((34, 250, 34), 38, 18, 6.5),
            ((62, 242, 39), 34, 18, 8.0),
            ((88, 248, 36), 32, 16, 6.0),
            ((18, 258, 48), 30, 16, 6.5),
            ((48, 246, 52), 28, 17, 7.5),
            ((78, 244, 50), 26, 15, 6.0),
            ((38, 252, 64), 22, 14, 5.5),
            ((68, 240, 66), 20, 14, 6.5),
        ],
        col, mat_hero_cloud_sunset, voxel_amount=54, disp_strength=8.0, noise_scale=3.8, seed=31
    ))
    shot_volumes["s03"].append(_create_cloud_volume(
        "Cloud_Hero_SunsetWhale_R",
        [
            ((152, 174, 36), 34, 18, 6.5),
            ((178, 162, 40), 38, 18, 8.0),
            ((208, 150, 35), 36, 18, 6.5),
            ((164, 170, 52), 28, 16, 7.0),
            ((192, 156, 54), 30, 17, 7.5),
            ((222, 146, 48), 26, 15, 6.0),
            ((174, 164, 68), 22, 14, 6.0),
            ((204, 152, 66), 20, 14, 5.5),
            ((144, 180, 44), 24, 14, 5.5),
        ],
        col, mat_hero_cloud_sunset, voxel_amount=54, disp_strength=8.0, noise_scale=3.8, seed=37
    ))

    # ---- Shot 4 (Cam_04 looks East toward East Cape & Lighthouse) ----
    shot_volumes["s04"].append(_create_cloud_volume(
        "CloudSea_S4_East",
        [
            ((108, -36, -14), 36, 24, 8.0),
            ((142, -26, -12), 38, 26, 8.5),
            ((156, 28, -11), 36, 24, 8.0),
        ],
        col, mat_sea_cloud_night, voxel_amount=40, disp_strength=4.6, noise_scale=5.2, seed=61
    ))

    return shot_volumes, mat_mist


# ---------------------------------------------------------------------------
# 6. Zone B: Emerald Falls Gorge, 3-Tier Waterfall, Spray Plumes & Rainbow
# ---------------------------------------------------------------------------
def build_waterfall_zone(col, mat_cliff, mat_mist, tree_meshes):
    wp = track_point(WATERFALL_T)
    tan = track_tangent(WATERFALL_T)
    rgt = track_right(WATERFALL_T)
    # Place soaring cliff cleanly on inner side (-rgt) with >= 10m clearance from rail centerline!
    cliff_center = wp - rgt * 28.0 + tan * 4.0

    build_coastal_headland(
        "Cliff_EmeraldFalls", (cliff_center.x, cliff_center.y),
        rx=24.0, ry=24.0, top_z=52.0, seed=404, mat=mat_cliff, col=col, flat_radius=0.45, cliff_step=True
    )
    # Dramatic rocky buttress spur flanking left side of falls
    spur = wp - rgt * 20.0 - tan * 20.0
    build_coastal_headland(
        "Cliff_FallsSpur", (spur.x, spur.y),
        rx=15.0, ry=14.0, top_z=44.0, seed=419, mat=mat_cliff, col=col, flat_radius=0.35
    )

    scatter_trees_on_headland(
        col, tree_meshes, (cliff_center.x, cliff_center.y), 24.0, 24.0, 52.0,
        seed=441, count=14, avoid_radius=12.0, flat_radius=0.45
    )

    # 3-Tier Plunging Waterfall Ribbons curving off the cliff face right beside the viaduct!
    mat_wf = lookdev_shaders.make_waterfall_mat()
    wf_face = wp - rgt * 11.2
    fm = _frame_mat(Vector((wf_face.x, wf_face.y, 0.0)), tan, rgt)

    def add_cascade(name, y_off, x_out, z_top, z_bot, half_w, bulge, seed):
        bm = bmesh.new()
        uv_wf = bm.loops.layers.uv.verify()
        nx, nz = 12, 24
        grid = []
        for j in range(nz + 1):
            tv = j / nz  # 0 top -> 1 bottom
            z = z_top * (1.0 - tv) + z_bot * tv
            # Parabolic free-fall arc + smooth curved cliff crest tucking back into rock lip
            arc = bulge * math.sin(min(1.0, tv * 1.15) * math.pi * 0.5)
            x_lip = -3.0 * (1.0 - tv / 0.10) ** 2 if tv < 0.10 else 0.0
            row = []
            for i in range(nx + 1):
                tu = -1.0 + 2.0 * (i / nx)
                w_scale = 1.0 + tv * 0.35
                ly = y_off + tu * half_w * w_scale
                ripple = 0.28 * math.sin(tu * 9.0 + seed) * math.sin(tv * 16.0)
                lx = x_out + arc + x_lip + ripple
                row.append(bm.verts.new(fm @ Vector((lx, ly, z))))
            grid.append(row)
        for j in range(nz):
            v0, v1 = j / nz, (j + 1) / nz
            for i in range(nx):
                u0, u1 = i / nx, (i + 1) / nx
                f = bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
                for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                    loop[uv_wf].uv = uv
        return _link_obj(name, bm, mat_wf, col, smooth=True)

    # Main central cascade + 2 flanking stepped cascades
    add_cascade("Waterfall_Main", 0.0, -3.4, 50.5, -24.0, 3.8, 5.2, 1.0)
    add_cascade("Waterfall_Left", -6.8, -4.6, 45.0, -18.0, 1.9, 3.8, 2.3)
    add_cascade("Waterfall_Right", 6.2, -4.2, 42.5, -18.0, 2.2, 4.0, 3.7)

    # Backlit translucent mist framing the falls and viaduct base WITHOUT obscuring the hero tram!
    spray_pos = wp - rgt * 6.2
    plume_deck = _create_cloud_volume(
        "Waterfall_SprayPlume_Deck",
        [
            ((spray_pos.x, spray_pos.y, RAIL_TOP_Z - 3.2), 8.5, 9.5, 4.8),
            ((spray_pos.x + rgt.x * 3.2, spray_pos.y + rgt.y * 3.2, RAIL_TOP_Z - 0.8), 7.5, 8.2, 4.2),
            ((spray_pos.x - tan.x * 6.8, spray_pos.y - tan.y * 6.8, RAIL_TOP_Z - 2.0), 7.8, 8.5, 4.6),
        ],
        col, mat_mist, voxel_amount=44, disp_strength=3.6, noise_scale=2.6, seed=89
    )
    plume_base = _create_cloud_volume(
        "Waterfall_SprayPlume_Base",
        [
            ((wf_face.x + rgt.x * 4.0, wf_face.y + rgt.y * 4.0, -14.0), 16.0, 18.0, 10.0),
        ],
        col, mat_mist, voxel_amount=36, disp_strength=4.2, noise_scale=3.2, seed=97
    )
    spray_vols = [plume_deck, plume_base]

    # Ethereal Prismatic Rainbow Arc suspended cleanly in the mist behind/above the tram!
    mat_rb = lookdev_shaders.make_rainbow_mat()
    bm_rb = bmesh.new()
    uv_l = bm_rb.loops.layers.uv.verify()
    rb_ctr = wp + tan * 13.5 - rgt * 2.5 + Vector((0, 0, -1.5))
    rb_fm = _frame_mat(rb_ctr, tan, rgt)
    n_arc = 36
    r_in, r_out = 14.0, 19.2
    verts_in, verts_out = [], []
    for i in range(n_arc + 1):
        u = i / n_arc
        ang = math.radians(10.0 + 160.0 * u)
        # Span perpendicular to track so rainbow arches grandly over the viaduct!
        ca, sa = math.cos(ang), math.sin(ang)
        verts_in.append(bm_rb.verts.new(rb_fm @ Vector((ca * r_in, 0.0, sa * r_in))))
        verts_out.append(bm_rb.verts.new(rb_fm @ Vector((ca * r_out, 0.0, sa * r_out))))
    for i in range(n_arc):
        u0, u1 = i / n_arc, (i + 1) / n_arc
        f = bm_rb.faces.new((verts_in[i], verts_in[i + 1], verts_out[i + 1], verts_out[i]))
        for loop, uv in zip(f.loops, ((u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0))):
            loop[uv_l].uv = uv
    rb_obj = _link_obj("Waterfall_RainbowArc", bm_rb, mat_rb, col, smooth=True)
    # Pure optical dispersion: never cast shadows or block light!
    rb_obj.visible_shadow = False
    rb_obj.visible_diffuse = False
    rb_obj.visible_glossy = False
    rb_obj.visible_volume_scatter = False

    # Wet glistening waterfall center coords for viaduct stone shader
    wet_center = wp - rgt * 2.0
    wf_anchor = wf_face + Vector((0.0, 0.0, 24.0))
    return (wet_center.x, wet_center.y, RAIL_TOP_Z), spray_vols, wf_anchor, rb_obj


# ---------------------------------------------------------------------------
# 7. Ocean Surface (Animated Ocean Modifier)
# ---------------------------------------------------------------------------
def build_ocean(col):
    mat_ocean = lookdev_shaders.make_ocean_mat()
    bpy.ops.mesh.primitive_plane_add(size=1200.0, location=(-880.0, -880.0, OCEAN_Z))
    ocean = bpy.context.active_object
    ocean.name = "Env_OceanSurface"
    for c in list(ocean.users_collection):
        c.objects.unlink(ocean)
    col.objects.link(ocean)
    ocean.data.materials.append(mat_ocean)

    mod = ocean.modifiers.new("Ocean", "OCEAN")
    mod.geometry_mode = "GENERATE"
    mod.repeat_x = 9
    mod.repeat_y = 9
    mod.spatial_size = 240
    mod.resolution = 14
    mod.viewport_resolution = 6
    mod.wave_scale = 0.65
    mod.wave_scale_min = 0.05
    mod.choppiness = 0.72
    mod.wind_velocity = 6.5
    mod.depth = 60.0
    mod.time = 1.0
    mod.use_normals = True
    return ocean, mod


# ---------------------------------------------------------------------------
# 8. Blue-Hour Firefly Bokeh River Ribbon (Shot 4)
# ---------------------------------------------------------------------------
def build_firefly_ribbon(col):
    mat_ff = lookdev_shaders.make_firefly_mat()
    rng = random.Random(777)
    bm = bmesh.new()
    # Graceful swirling ribbon flanking Shot 4 viaduct curve (t in [0.69 .. 0.91])
    for i in range(210):
        t = rng.uniform(0.69, 0.91)
        p = track_point(t)
        rgt = track_right(t)
        side = rng.choice((-1.0, 1.0))
        lat = side * rng.uniform(2.6, 11.0)
        vert = rng.uniform(-1.2, 4.2) + math.sin(t * 24.0) * 0.9
        rad = rng.uniform(0.032, 0.068)
        pos = p + rgt * lat + Vector((0, 0, vert))
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=rad, matrix=Matrix.Translation(pos))
    # Close foreground dreamy bokeh orbs strictly in outer left/right/lower corners (never blocking lantern/veranda)
    for i in range(20):
        t = rng.uniform(0.755, 0.805)
        p = track_point(t)
        rgt = track_right(t)
        corner_pick = i % 3
        if corner_pick == 0:
            lat = rng.uniform(6.8, 10.6)
            vz = rng.uniform(0.8, 3.8)
        elif corner_pick == 1:
            lat = rng.uniform(-5.2, -2.6)
            vz = rng.uniform(0.4, 3.4)
        else:
            lat = rng.uniform(3.8, 8.2)
            vz = rng.uniform(-0.9, 1.4)
        pos = p + rgt * lat + Vector((0, 0, vz))
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=rng.uniform(0.045, 0.078), matrix=Matrix.Translation(pos))

    obj = _link_obj("BlueHour_Fireflies", bm, mat_ff, col, smooth=True)
    # Camera-ray-only eliminates Light-Tree specular/diffuse noise speckles in Shot 4!
    obj.visible_camera = True
    obj.visible_diffuse = False
    obj.visible_glossy = False
    obj.visible_transmission = False
    obj.visible_volume_scatter = False
    obj.visible_shadow = False
    return obj


# ---------------------------------------------------------------------------
# 9. Master World Assembly
# ---------------------------------------------------------------------------
def build_all(assets):
    """Build complete coastal world, place hero buildings & return handles for animation."""
    col_env = _get_col("Environment")
    col_clouds = _get_col("Volumetrics")
    col_flora = _get_col("Flora")

    bark_mat, leaf_mats = lookdev_shaders.make_ghibli_tree_mats()
    tree_meshes = [
        _make_ghibli_tree_proto("GhibliTree_Oak", 0, bark_mat, leaf_mats[0], 101),
        _make_ghibli_tree_proto("GhibliTree_Pine", 1, bark_mat, leaf_mats[1], 202),
        _make_ghibli_tree_proto("GhibliTree_Wind", 2, bark_mat, leaf_mats[2], 303),
    ]

    mat_cliff = lookdev_shaders.make_cliff_terrain_mat(sea_z=OCEAN_Z)

    # First build clouds & waterfall gorge so wet center is known for viaduct stone
    shot_volumes, mat_mist = build_clouds_and_haze(col_clouds)
    wet_center, spray_vols, wf_anchor, rb_obj = build_waterfall_zone(col_env, mat_cliff, mat_mist, tree_meshes)
    shot_volumes["s02"].extend(spray_vols)
    build_viaduct(col_env, wet_center)
    ocean, ocean_mod = build_ocean(col_env)
    fireflies = build_firefly_ribbon(col_env)

    # Zone A-West Headland (Saltlight Village — seen in Shot 1 background behind morning viaduct!)
    p_west = track_point(0.07)
    r_west = track_right(0.07)
    w_ctr = p_west - r_west * 24.0
    build_coastal_headland("Cliff_WestTown", (w_ctr.x, w_ctr.y), 38.0, 32.0, RAIL_TOP_Z - 0.1, 108, mat_cliff, col_env, flat_radius=0.58)
    # Forested rocky cliff abutment shoulder anchoring the west viaduct end into terrain
    build_coastal_headland("Cliff_WestAbutment", (-134.0, -28.0), 18.0, 15.0, RAIL_TOP_Z - 0.5, 121, mat_cliff, col_env, flat_radius=0.22)
    # Raised sunlit hillside terrace so terracotta roofs & windmill rise proudly above viaduct parapet in Shot 1!
    w_up_ctr = (w_ctr.x - 10.0, w_ctr.y + 8.0)
    build_coastal_headland("Cliff_WestUpper", w_up_ctr, 22.0, 18.0, RAIL_TOP_Z + 5.4, 115, mat_cliff, col_env, flat_radius=0.58)
    # Distant misty island stack in far Shot 1 left horizon
    build_coastal_headland("Cliff_FarWest", (-185.0, 128.0), 34.0, 26.0, 28.0, 199, mat_cliff, col_env, flat_radius=0.45)

    # Zone A-East Headland (Lighthouse Cape & Town — hero destination in Shot 4 & Shot 1 silhouette!)
    p_east = track_point(0.93)
    r_east = track_right(0.93)
    e_ctr = p_east - r_east * 22.0
    build_coastal_headland("Cliff_EastCape", (e_ctr.x, e_ctr.y), 42.0, 34.0, RAIL_TOP_Z + 0.2, 212, mat_cliff, col_env, flat_radius=0.58)
    # Upper lighthouse rocky promontory
    lh_ctr = Vector((e_ctr.x + 12.0, e_ctr.y + 12.0, RAIL_TOP_Z + 7.2))
    build_coastal_headland("Cliff_LighthousePromontory", (lh_ctr.x, lh_ctr.y), 16.0, 15.0, lh_ctr.z, 229, mat_cliff, col_env, flat_radius=0.52)

    # Place East Cape & West Village Hero Buildings
    avoid_e = [(lh_ctr.x, lh_ctr.y, 10.0)]
    if assets.get("lighthouse"):
        lh = assets["lighthouse"]
        lh.location = (lh_ctr.x, lh_ctr.y, lh_ctr.z - 0.6)
        lh.rotation_euler = (0, 0, math.radians(-115))
    if assets.get("station"):
        st = assets["station"]
        ps = track_point(0.89)
        rs = track_right(0.89)
        st.location = (ps.x - rs.x * 2.6, ps.y - rs.y * 2.6, RAIL_TOP_Z + 0.0)
        st.rotation_euler = (0, 0, track_yaw(0.89))
        avoid_e.append((st.location.x, st.location.y, 11.0))
    if assets.get("windmill"):
        wm = assets["windmill"]
        wm.location = (w_ctr.x - 14.0, w_ctr.y + 11.0, RAIL_TOP_Z + 4.8)
        wm.rotation_euler = (0, 0, math.radians(-115))

    # Arrange Ghibli hillside village houses on both West & East headlands
    def place_house(proto_root, name, loc, yaw_deg, scale=1.0):
        if not proto_root:
            return
        # Duplicate full hierarchy cleanly
        grp = bpy.data.objects.new(name, None)
        grp.location = loc
        grp.rotation_euler = (0, 0, math.radians(yaw_deg))
        grp.scale = (scale, scale, scale)
        col_env.objects.link(grp)
        for ch in proto_root.children_recursive:
            dup = ch.copy()
            dup.data = ch.data
            dup.parent = grp
            col_env.objects.link(dup)

    houses = assets.get("houses", {})
    west_placements = [
        ("House_Bakery", "West_Bakery_1", (w_ctr.x + 2.0, w_ctr.y + 6.0, RAIL_TOP_Z - 0.5), -20, 1.05),
        ("House_Villa",  "West_Villa_1",  (w_ctr.x - 10.0, w_ctr.y - 4.0, RAIL_TOP_Z - 0.6), 18, 1.0),
        ("House_Cafe",   "West_Cafe_1",   (w_ctr.x + 12.0, w_ctr.y - 2.0, RAIL_TOP_Z - 0.5), -45, 0.98),
        ("House_Bakery", "West_Bakery_2", (w_ctr.x - 4.0, w_ctr.y + 12.0, RAIL_TOP_Z + 4.4), 12, 0.96),
        ("House_Villa",  "West_Villa_2",  (w_ctr.x - 11.0, w_ctr.y + 3.0, RAIL_TOP_Z + 4.6), -35, 0.95),
    ]
    east_placements = [
        ("House_Villa",  "East_Villa_1",  (e_ctr.x - 8.0, e_ctr.y - 4.0, RAIL_TOP_Z - 0.4), 160, 1.08),
        ("House_Bakery", "East_Bakery_1", (e_ctr.x - 16.0, e_ctr.y + 6.0, RAIL_TOP_Z - 0.4), 140, 1.0),
        ("House_Cafe",   "East_Cafe_1",   (e_ctr.x + 2.0, e_ctr.y - 10.0, RAIL_TOP_Z - 0.5), 180, 1.02),
        ("House_Villa",  "East_Villa_2",  (e_ctr.x - 2.0, e_ctr.y + 12.0, RAIL_TOP_Z - 0.3), 125, 0.95),
    ]
    avoid_w = [(w_ctr.x - 14.0, w_ctr.y + 11.0, 9.5)]
    for key, nm, loc, yd, sc in west_placements:
        place_house(houses.get(key), nm, loc, yd, sc)
        avoid_w.append((loc[0], loc[1], 7.8))
    for key, nm, loc, yd, sc in east_placements:
        place_house(houses.get(key), nm, loc, yd, sc)
        avoid_e.append((loc[0], loc[1], 7.5))

    # Hide original template house roots so they don't appear at origin!
    for h_root in houses.values():
        if h_root:
            h_root.hide_render = True
            h_root.hide_viewport = True
            for ch in h_root.children_recursive:
                ch.hide_render = True
                ch.hide_viewport = True

    # Scatter lush Ghibli sprig-leaf trees cleanly inside headland flat plateaus (ZERO floating trunks!)
    scatter_trees_on_headland(col_flora, tree_meshes, (w_ctr.x, w_ctr.y), 38.0, 32.0, RAIL_TOP_Z - 0.1,
                              seed=501, count=22, avoid_points=avoid_w, avoid_radius=8.5, flat_radius=0.58)
    scatter_trees_on_headland(col_flora, tree_meshes, (-134.0, -28.0), 18.0, 15.0, RAIL_TOP_Z - 0.5,
                              seed=503, count=6, avoid_radius=4.5, flat_radius=0.42)
    scatter_trees_on_headland(col_flora, tree_meshes, w_up_ctr, 22.0, 18.0, RAIL_TOP_Z + 5.4,
                              seed=505, count=8, avoid_points=avoid_w, avoid_radius=9.5, flat_radius=0.58)
    scatter_trees_on_headland(col_flora, tree_meshes, (e_ctr.x, e_ctr.y), 42.0, 34.0, RAIL_TOP_Z + 0.2,
                              seed=509, count=24, avoid_points=avoid_e, avoid_radius=8.5, flat_radius=0.58)

    # Place colossal sculpted Cloud Whale gliding diagonally up-left with dramatic banking silhouette!
    if assets.get("sky_whale"):
        wh = assets["sky_whale"]
        wh.location = (105.0, 112.0, 37.0)
        wh.scale = (1.68, 1.68, 1.68)  # ~37m majestic Leviathan!
        wh.rotation_euler = (math.radians(12.0), math.radians(-10.0), math.radians(72.0))

    # Distant vintage hot air balloon floating cleanly in Shot 1's open cerulean sky corridor
    if assets.get("balloon"):
        bl = assets["balloon"]
        bl.location = (-178.0, -26.0, 37.0)
        bl.scale = (1.12, 1.12, 1.12)

    return {
        "ocean": ocean,
        "ocean_mod": ocean_mod,
        "shot_volumes": shot_volumes,
        "fireflies": fireflies,
        "waterfall_pos": wf_anchor,
        "rainbow_obj": rb_obj,
        "west_village_pos": Vector((w_ctr.x - 10.0, w_ctr.y + 8.0, RAIL_TOP_Z + 7.0)),
        "lighthouse_pos": Vector((lh_ctr.x, lh_ctr.y, lh_ctr.z + 16.45)),
        "east_town_pos": Vector((e_ctr.x, e_ctr.y, RAIL_TOP_Z + 2.5)),
    }
