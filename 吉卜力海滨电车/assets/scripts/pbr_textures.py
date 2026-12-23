"""
Procedural PBR texture generator for Ghibli Coastal Tram (Saltlight Line / 潮光号).

Runs inside Blender's bundled Python (uses only numpy + stdlib struct/zlib, zero PIL dependency).
Produces lossless PNG texture sets in `out_dir`:
  - <name>_albedo.png  (sRGB RGB)
  - <name>_normal.png  (Non-Color tangent-space OpenGL normal: +X right, +Y up, +Z out)
  - <name>_orm.png     (Non-Color RGB: R = AO, G = Roughness, B = Metallic)

Every tileable texture uses periodic Fourier / wrapped value-noise so UV tiling has zero seams.
"""

import os
import struct
import zlib
import numpy as np


# ---------------------------------------------------------------------------
# Pure-Python lossless PNG writer (fast vectorized row assembly)
# ---------------------------------------------------------------------------
def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def save_png(path: str, arr_u8: np.ndarray) -> None:
    """Save HxWx3 (RGB) or HxWx4 (RGBA) uint8 array as lossless PNG."""
    arr_u8 = np.ascontiguousarray(arr_u8, dtype=np.uint8)
    h, w, c = arr_u8.shape
    color_type = 2 if c == 3 else 6
    filter_col = np.zeros((h, 1), dtype=np.uint8)
    raw = np.hstack([filter_col, arr_u8.reshape(h, w * c)]).tobytes()
    ihdr = struct.pack(">IIBBBBB", w, h, 8, color_type, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(raw, level=6))
        + _png_chunk(b"IEND", b"")
    )
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


def hex_to_rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.float32) / 255.0


# ---------------------------------------------------------------------------
# Seamless periodic noise helpers
# ---------------------------------------------------------------------------
def periodic_value_noise(h: int, w: int, fy: int, fx: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    grid = rng.random((fy, fx), dtype=np.float32)
    y = np.linspace(0, fy, h, endpoint=False, dtype=np.float32)
    x = np.linspace(0, fx, w, endpoint=False, dtype=np.float32)
    yi = np.floor(y).astype(np.int32)
    xi = np.floor(x).astype(np.int32)
    ty = y - yi
    tx = x - xi
    # Quintic smoothstep for C2 continuity
    sy = ty * ty * ty * (ty * (ty * 6.0 - 15.0) + 10.0)
    sx = tx * tx * tx * (tx * (tx * 6.0 - 15.0) + 10.0)
    y0 = yi % fy
    y1 = (yi + 1) % fy
    x0 = xi % fx
    x1 = (xi + 1) % fx

    g00 = grid[np.ix_(y0, x0)]
    g10 = grid[np.ix_(y0, x1)]
    g01 = grid[np.ix_(y1, x0)]
    g11 = grid[np.ix_(y1, x1)]

    sx2 = sx[None, :]
    sy2 = sy[:, None]
    nx0 = g00 + (g10 - g00) * sx2
    nx1 = g01 + (g11 - g01) * sx2
    return nx0 + (nx1 - nx0) * sy2


def fbm_periodic(h: int, w: int, base_fy: int, base_fx: int, octaves: int, seed: int, persistence: float = 0.5) -> np.ndarray:
    out = np.zeros((h, w), dtype=np.float32)
    amp = 1.0
    total = 0.0
    fy, fx = base_fy, base_fx
    for i in range(octaves):
        out += periodic_value_noise(h, w, min(fy, h // 2), min(fx, w // 2), seed + i * 97) * amp
        total += amp
        amp *= persistence
        fy *= 2
        fx *= 2
    return out / total


def height_to_normal(height: np.ndarray, strength: float = 2.0) -> np.ndarray:
    """
    Compute OpenGL tangent-space normal map (+X right, +Y up, +Z out) from periodic heightfield.
    Note: image row 0 is TOP (V=1 in OpenGL / Blender), so increasing row index goes DOWN (-Y).
    """
    # Sobel periodic gradients
    hm = np.roll(height, 1, axis=1)
    hp = np.roll(height, -1, axis=1)
    hu = np.roll(height, 1, axis=0)   # V+ (up in texture space)
    hd = np.roll(height, -1, axis=0)  # V- (down in texture space)

    h_ul = np.roll(hu, 1, axis=1)
    h_ur = np.roll(hu, -1, axis=1)
    h_dl = np.roll(hd, 1, axis=1)
    h_dr = np.roll(hd, -1, axis=1)

    dhdx = ((h_ur + 2.0 * hp + h_dr) - (h_ul + 2.0 * hm + h_dl)) * 0.25
    dhdy = ((h_ul + 2.0 * hu + h_ur) - (h_dl + 2.0 * hd + h_dr)) * 0.25

    nx = -dhdx * strength
    ny = -dhdy * strength
    nz = np.ones_like(height, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    n = np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=-1)
    return np.clip((n * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)


def save_pbr_set(out_dir: str, name: str, albedo: np.ndarray, height: np.ndarray,
                 ao: np.ndarray, roughness: np.ndarray, metallic: np.ndarray,
                 normal_strength: float = 2.5) -> dict:
    """Save albedo, normal, and ORM maps and return paths."""
    a_u8 = np.clip(albedo * 255.0, 0, 255).astype(np.uint8)
    n_u8 = height_to_normal(height, strength=normal_strength)
    orm = np.stack([
        np.clip(ao, 0.0, 1.0),
        np.clip(roughness, 0.04, 1.0),
        np.clip(metallic, 0.0, 1.0),
    ], axis=-1)
    orm_u8 = np.clip(orm * 255.0, 0, 255).astype(np.uint8)

    paths = {
        "albedo": os.path.join(out_dir, f"{name}_albedo.png"),
        "normal": os.path.join(out_dir, f"{name}_normal.png"),
        "orm": os.path.join(out_dir, f"{name}_orm.png"),
    }
    save_png(paths["albedo"], a_u8)
    save_png(paths["normal"], n_u8)
    save_png(paths["orm"], orm_u8)
    return paths


def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / (edge1 - edge0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _coords(sz: int):
    v = np.linspace(0, 1, sz, endpoint=False, dtype=np.float32)
    u = np.linspace(0, 1, sz, endpoint=False, dtype=np.float32)
    return np.meshgrid(u, v)


# ---------------------------------------------------------------------------
# 1. Deep Ghibli Cedar-Pine Lacquered Enamel (Lower body shell)
# ---------------------------------------------------------------------------
def gen_enamel_green(out_dir: str, sz: int = 512) -> dict:
    u, v = _coords(sz)
    base = hex_to_rgb("#21523f")
    highlight = hex_to_rgb("#2e6a52")
    deep = hex_to_rgb("#143629")
    patina = hex_to_rgb("#3e5d49")

    # Subtle painterly brush texture + macro lacquer clouding
    macro = fbm_periodic(sz, sz, 4, 4, 4, seed=101)
    brush = fbm_periodic(sz, sz, 6, 48, 3, seed=102, persistence=0.55)
    speck = fbm_periodic(sz, sz, 32, 32, 2, seed=103)

    # Fine vertical tongue-and-groove wainscoting planks (8 planks across tile)
    plank_n = 8
    pu = (u * plank_n) % 1.0
    pid = np.floor(u * plank_n).astype(np.int32)
    rng = np.random.default_rng(11)
    plank_tint = rng.uniform(-0.045, 0.045, plank_n).astype(np.float32)[pid]
    groove = 1.0 - _smoothstep(0.0, 0.055, pu) + _smoothstep(0.945, 1.0, pu)
    bevel_lip = _smoothstep(0.05, 0.14, pu) * (1.0 - _smoothstep(0.86, 0.95, pu))

    # Subtle horizontal riveted trim bands near top/bottom of tile
    rivet_y = np.minimum(np.abs(v - 0.10), np.abs(v - 0.90))
    rivet_x = ((u * 16.0) % 1.0) - 0.5
    rivet_d = np.sqrt((rivet_x / 16.0) ** 2 + rivet_y ** 2)
    rivet = 1.0 - _smoothstep(0.008, 0.015, rivet_d)
    seam_h = np.exp(-((np.minimum(np.abs(v - 0.04), np.abs(v - 0.96))) / 0.008) ** 2)

    # Combine height
    height = 0.55 + bevel_lip * 0.25 - groove * 0.42 - seam_h * 0.25 + rivet * 0.35 + (brush - 0.5) * 0.06 + (macro - 0.5) * 0.05

    albedo = np.ones((sz, sz, 3), dtype=np.float32) * base
    albedo += (macro[..., None] - 0.5) * (highlight - deep) * 0.75
    albedo += (brush[..., None] - 0.5) * 0.035
    albedo += plank_tint[..., None] * np.array([0.85, 1.05, 0.92], dtype=np.float32)
    # Warm gentle patina near seams & grooves
    albedo = albedo * (1.0 - groove[..., None] * 0.42 - seam_h[..., None] * 0.28)
    albedo = albedo * (1.0 - rivet[..., None] * 0.12) + rivet[..., None] * patina * 0.18
    # Soft sunlit upper/edge lift
    albedo += (speck[..., None] - 0.5) * 0.018

    ao = np.clip(1.0 - groove * 0.48 - seam_h * 0.28 + rivet * 0.06, 0.35, 1.0)
    # Glossy vintage enamel lacquer (0.30-0.44), slightly rougher inside grooves
    roughness = np.clip(0.32 + macro * 0.09 + brush * 0.05 + groove * 0.26 + seam_h * 0.18 - rivet * 0.06, 0.22, 0.78)
    metallic = np.clip(0.06 + rivet * 0.35, 0.0, 0.55)

    return save_pbr_set(out_dir, "enamel_green", albedo, height, ao, roughness, metallic, normal_strength=4.2)


# ---------------------------------------------------------------------------
# 2. Warm Parchment-Cream Painted Beadboard (Upper cabin walls)
# ---------------------------------------------------------------------------
def gen_cream_wood(out_dir: str, sz: int = 512) -> dict:
    u, v = _coords(sz)
    base = hex_to_rgb("#efe2c6")
    warm = hex_to_rgb("#f7eed8")
    aged = hex_to_rgb("#cfbc9a")

    grain = fbm_periodic(sz, sz, 4, 36, 4, seed=201, persistence=0.52)
    macro = fbm_periodic(sz, sz, 4, 4, 3, seed=202)
    brush = fbm_periodic(sz, sz, 28, 6, 2, seed=203)

    # Fine vertical beadboard grooves (12 boards)
    bn = 12
    bu = (u * bn) % 1.0
    bid = np.floor(u * bn).astype(np.int32)
    rng = np.random.default_rng(22)
    btint = rng.uniform(-0.028, 0.028, bn).astype(np.float32)[bid]
    groove = 1.0 - _smoothstep(0.0, 0.07, bu) + _smoothstep(0.93, 1.0, bu)
    crown = np.sin(np.clip(bu, 0, 1) * np.pi) * 0.15

    height = 0.55 + crown - groove * 0.36 + (grain - 0.5) * 0.08 + (brush - 0.5) * 0.03

    albedo = base + (macro[..., None] - 0.5) * (warm - aged) * 0.55
    albedo += (grain[..., None] - 0.5) * 0.045
    albedo += btint[..., None]
    albedo = albedo * (1.0 - groove[..., None] * 0.24) + groove[..., None] * aged * 0.05

    ao = np.clip(1.0 - groove * 0.42, 0.45, 1.0)
    roughness = np.clip(0.46 + macro * 0.10 + (1.0 - grain) * 0.06 + groove * 0.20, 0.34, 0.78)
    metallic = np.zeros_like(ao)

    return save_pbr_set(out_dir, "cream_wood", albedo, height, ao, roughness, metallic, normal_strength=3.6)


# ---------------------------------------------------------------------------
# 3. Honey-Oak / Weathered Teak Planks (Floor, luggage rack, chassis trim)
# ---------------------------------------------------------------------------
def gen_oak_wood(out_dir: str, sz: int = 512) -> dict:
    u, v = _coords(sz)
    c_light = hex_to_rgb("#a8703f")
    c_mid = hex_to_rgb("#88542c")
    c_dark = hex_to_rgb("#543018")

    # 6 horizontal planks across V with staggered butt joints
    pn = 6
    pv = (v * pn) % 1.0
    pid = np.floor(v * pn).astype(np.int32)
    rng = np.random.default_rng(33)
    plank_shift = rng.uniform(0.0, 1.0, pn).astype(np.float32)[pid]
    plank_tone = rng.uniform(-0.14, 0.14, pn).astype(np.float32)[pid]

    u_shifted = (u + plank_shift) % 1.0
    # Seam along V edges and staggered U butt joint
    seam_v = 1.0 - _smoothstep(0.0, 0.042, pv) + _smoothstep(0.958, 1.0, pv)
    seam_u = np.exp(-((np.minimum(u_shifted, 1.0 - u_shifted)) / 0.0045) ** 2)
    seam = np.clip(seam_v + seam_u * 0.85, 0.0, 1.0)

    # Periodic wavy oak wood rings elongated along U
    warp = fbm_periodic(sz, sz, 6, 4, 4, seed=301) * 0.8
    ring_coord = (v * 26.0 + pid * 3.7 + warp * 4.5 + np.sin(u * 2 * np.pi * 2.0 + pid) * 0.4)
    rings = 0.5 + 0.5 * np.sin(ring_coord * 2.0 * np.pi)
    rings = rings ** 0.72
    fibers = fbm_periodic(sz, sz, 48, 4, 3, seed=302, persistence=0.55)
    macro = fbm_periodic(sz, sz, 4, 4, 3, seed=303)

    # Brass/iron peg dots flanking butt joints
    peg_d = np.sqrt(((u_shifted - 0.018) / 1.0) ** 2 + ((pv - 0.25) / pn) ** 2)
    peg_d2 = np.sqrt(((u_shifted - 0.018) / 1.0) ** 2 + ((pv - 0.75) / pn) ** 2)
    pegs = (1.0 - _smoothstep(0.005, 0.009, peg_d)) + (1.0 - _smoothstep(0.005, 0.009, peg_d2))
    pegs = np.clip(pegs, 0.0, 1.0)

    # Irregular wood knots & fine coastal wear scratches
    knots = np.zeros((sz, sz), dtype=np.float32)
    for ku, kv, kr in ((0.22, 0.25, 0.032), (0.68, 0.58, 0.026), (0.43, 0.84, 0.028), (0.85, 0.16, 0.022)):
        du = np.minimum(np.abs(u - ku), 1.0 - np.abs(u - ku))
        dv = np.minimum(np.abs(v - kv), 1.0 - np.abs(v - kv)) * 1.9
        kd = np.sqrt(du * du + dv * dv)
        knots = np.maximum(knots, 1.0 - _smoothstep(kr * 0.25, kr, kd))
    scratch = np.clip((fbm_periodic(sz, sz, 24, 3, 2, seed=309) - 0.84) * 5.0, 0.0, 1.0)

    grain = rings * 0.62 + fibers * 0.38
    height = 0.58 + grain * 0.14 - seam * 0.46 - pegs * 0.08 - knots * 0.18 - scratch * 0.06

    albedo = c_mid * (1.0 - grain[..., None]) + c_light * grain[..., None]
    albedo = np.clip(albedo + plank_tone[..., None] * np.array([0.85, 0.65, 0.42], dtype=np.float32), 0.05, 0.95)
    albedo += (macro[..., None] - 0.5) * 0.07
    albedo = albedo * (1.0 - knots[..., None] * 0.48) + knots[..., None] * c_dark * 0.12
    albedo = albedo * (1.0 - seam[..., None] * 0.62) + seam[..., None] * c_dark * 0.18
    albedo = albedo * (1.0 - pegs[..., None] * 0.55) + scratch[..., None] * 0.06

    ao = np.clip(1.0 - seam * 0.64 - (1.0 - rings) * 0.09 - pegs * 0.25 - knots * 0.28, 0.22, 1.0)
    roughness = np.clip(0.42 + (1.0 - grain) * 0.18 + macro * 0.10 + seam * 0.32 + scratch * 0.18, 0.30, 0.90)
    metallic = np.zeros_like(ao)

    return save_pbr_set(out_dir, "oak_wood", albedo, height, ao, roughness, metallic, normal_strength=4.5)


# ---------------------------------------------------------------------------
# 4. Varnished Mahogany Trim (Window frames, doors, armrests, driver console)
# ---------------------------------------------------------------------------
def gen_mahogany_trim(out_dir: str, sz: int = 512) -> dict:
    u, v = _coords(sz)
    c_hi = hex_to_rgb("#6e3924")
    c_lo = hex_to_rgb("#431f13")
    warp = fbm_periodic(sz, sz, 4, 4, 3, seed=401)
    # Soft silky longitudinal grain aligned smoothly with minimal contrast striping
    rings = 0.5 + 0.5 * np.sin((u * 14.0 + warp * 2.2) * 2.0 * np.pi)
    fibers = fbm_periodic(sz, sz, 6, 64, 3, seed=402, persistence=0.55)
    grain = rings * 0.28 + fibers * 0.72
    macro = fbm_periodic(sz, sz, 3, 3, 3, seed=403)

    height = 0.5 + grain * 0.08 + (macro - 0.5) * 0.03
    albedo = c_lo * (1.0 - grain[..., None]) + c_hi * grain[..., None]
    albedo += (macro[..., None] - 0.5) * 0.04
    ao = np.clip(0.90 + grain * 0.10, 0.76, 1.0)
    roughness = np.clip(0.28 + (1.0 - grain) * 0.14 + macro * 0.06, 0.22, 0.50)
    metallic = np.full_like(ao, 0.02)

    return save_pbr_set(out_dir, "mahogany_trim", albedo, height, ao, roughness, metallic, normal_strength=1.5)


# ---------------------------------------------------------------------------
# 5. Brushed Antique Brass (Belt rail, headlight, poles, pantograph accents)
# ---------------------------------------------------------------------------
def gen_antique_brass(out_dir: str, sz: int = 512) -> dict:
    u, v = _coords(sz)
    bright = hex_to_rgb("#ecc262")
    mid = hex_to_rgb("#d49e3a")
    tarnish = hex_to_rgb("#6e5225")

    brush = fbm_periodic(sz, sz, 64, 4, 3, seed=501, persistence=0.6)
    cloud = fbm_periodic(sz, sz, 4, 4, 4, seed=502)
    fine = fbm_periodic(sz, sz, 32, 32, 2, seed=503)

    height = 0.5 + (brush - 0.5) * 0.10 + (fine - 0.5) * 0.04
    albedo = mid * (0.75 + brush[..., None] * 0.28)
    albedo = albedo * (1.0 - np.clip((cloud[..., None] - 0.55) * 1.4, 0.0, 0.42)) + np.clip((cloud[..., None] - 0.55) * 1.4, 0.0, 0.42) * tarnish
    albedo = albedo * 0.85 + bright * 0.15 * np.clip((0.55 - cloud[..., None]) * 2.0, 0.0, 1.0)

    ao = np.clip(0.84 + (1.0 - cloud) * 0.16, 0.65, 1.0)
    roughness = np.clip(0.20 + brush * 0.12 + np.clip(cloud - 0.45, 0.0, 1.0) * 0.28, 0.16, 0.52)
    metallic = np.clip(0.94 - np.clip(cloud - 0.6, 0.0, 1.0) * 0.25, 0.72, 0.96)

    return save_pbr_set(out_dir, "antique_brass", albedo, height, ao, roughness, metallic, normal_strength=1.8)


# ---------------------------------------------------------------------------
# 6. Weathered Terracotta & Standing-Seam Roof (Clerestory roof & belt stripe)
# ---------------------------------------------------------------------------
def gen_roof_terracotta(out_dir: str, sz: int = 512) -> dict:
    u, v = _coords(sz)
    base = hex_to_rgb("#b85337")
    warm = hex_to_rgb("#cf6e48")
    weathered = hex_to_rgb("#823724")
    moss_hint = hex_to_rgb("#5e6a4a")

    macro = fbm_periodic(sz, sz, 4, 4, 4, seed=601)
    streak = fbm_periodic(sz, sz, 4, 24, 3, seed=602)
    grit = fbm_periodic(sz, sz, 32, 32, 3, seed=603)

    # Standing-seam ribs along V (8 ribs across U)
    rn = 8
    ru = (u * rn) % 1.0
    rib = np.exp(-((np.minimum(ru, 1.0 - ru)) / 0.048) ** 2)
    rib_edge = np.exp(-((np.minimum(np.abs(ru - 0.06), np.abs(ru - 0.94))) / 0.025) ** 2)

    height = 0.45 + rib * 0.48 - rib_edge * 0.08 + (grit - 0.5) * 0.08 + (streak - 0.5) * 0.05

    albedo = base + (macro[..., None] - 0.5) * (warm - weathered) * 0.7
    albedo = albedo * (1.0 - streak[..., None] * 0.16) + streak[..., None] * weathered * 0.14
    albedo = albedo + rib[..., None] * (warm - base) * 0.35
    moss_mask = np.clip((macro - 0.68) * 3.0, 0.0, 1.0) * rib_edge * 0.45
    albedo = albedo * (1.0 - moss_mask[..., None]) + moss_mask[..., None] * moss_hint

    ao = np.clip(1.0 - rib_edge * 0.35 - (1.0 - grit) * 0.08, 0.48, 1.0)
    roughness = np.clip(0.56 + macro * 0.16 + grit * 0.10 - rib * 0.08, 0.44, 0.88)
    metallic = np.clip(0.08 + rib * 0.14, 0.0, 0.28)

    return save_pbr_set(out_dir, "roof_terracotta", albedo, height, ao, roughness, metallic, normal_strength=4.8)


# ---------------------------------------------------------------------------
# 7. Cast Dark Iron (Bogies, wheels, cowcatcher, lantern brackets, pantograph)
# ---------------------------------------------------------------------------
def gen_iron_bogie(out_dir: str, sz: int = 512) -> dict:
    u, v = _coords(sz)
    dark = hex_to_rgb("#262d32")
    mid = hex_to_rgb("#3b444b")
    rust = hex_to_rgb("#73412b")

    pit = fbm_periodic(sz, sz, 24, 24, 4, seed=701, persistence=0.6)
    macro = fbm_periodic(sz, sz, 4, 4, 4, seed=702)
    rust_m = np.clip((macro - 0.56) * 2.4, 0.0, 1.0) * np.clip(pit * 1.3, 0.0, 1.0)

    height = 0.5 + (pit - 0.5) * 0.24 + (macro - 0.5) * 0.12
    albedo = dark * (1.0 - pit[..., None]) + mid * pit[..., None]
    albedo = albedo * (1.0 - rust_m[..., None] * 0.55) + rust_m[..., None] * rust * 0.55

    ao = np.clip(0.75 + pit * 0.25, 0.5, 1.0)
    roughness = np.clip(0.40 + (1.0 - pit) * 0.20 + rust_m * 0.30, 0.32, 0.88)
    metallic = np.clip(0.84 - rust_m * 0.52, 0.2, 0.90)

    return save_pbr_set(out_dir, "iron_bogie", albedo, height, ao, roughness, metallic, normal_strength=3.4)


# ---------------------------------------------------------------------------
# 8. Quilted Terracotta Velvet Seat Fabric (Interior benches)
# ---------------------------------------------------------------------------
def gen_velvet_seat(out_dir: str, sz: int = 512) -> dict:
    u, v = _coords(sz)
    base = hex_to_rgb("#b94e34")
    hi = hex_to_rgb("#d67252")
    deep = hex_to_rgb("#7b2c1d")

    # Fine woven crosshatch
    weave_u = 0.5 + 0.5 * np.sin(u * 96.0 * 2.0 * np.pi)
    weave_v = 0.5 + 0.5 * np.sin(v * 96.0 * 2.0 * np.pi)
    weave = weave_u * 0.5 + weave_v * 0.5

    # Vertical plush pleated/ribbed vintage tram seat channels (8 ribs)
    rn = 8
    ru = (u * rn) % 1.0
    pleat = np.sin(ru * np.pi) ** 0.55
    seam = 1.0 - _smoothstep(0.0, 0.08, ru) + _smoothstep(0.92, 1.0, ru)
    nap = fbm_periodic(sz, sz, 12, 12, 3, seed=801)

    height = 0.35 + pleat * 0.45 - seam * 0.22 + (weave - 0.5) * 0.12 + (nap - 0.5) * 0.08

    albedo = deep * (1.0 - pleat[..., None]) + base * pleat[..., None]
    albedo = albedo * (0.90 + weave[..., None] * 0.14)
    albedo += np.clip((pleat[..., None] - 0.72) * 1.8, 0.0, 1.0) * (hi - base) * 0.55
    albedo += (nap[..., None] - 0.5) * 0.06

    ao = np.clip(0.55 + pleat * 0.45 - seam * 0.25, 0.35, 1.0)
    roughness = np.clip(0.76 + (1.0 - nap) * 0.16 + seam * 0.10, 0.68, 0.96)
    metallic = np.zeros_like(ao)

    return save_pbr_set(out_dir, "velvet_seat", albedo, height, ao, roughness, metallic, normal_strength=4.6)


# ---------------------------------------------------------------------------
# 9. Saddle-Brown Stitched Leather (Luggage, hanging straps)
# ---------------------------------------------------------------------------
def gen_leather_luggage(out_dir: str, sz: int = 512) -> dict:
    u, v = _coords(sz)
    base = hex_to_rgb("#824824")
    hi = hex_to_rgb("#a86538")
    dark = hex_to_rgb("#4f2812")
    stitch_col = hex_to_rgb("#e9d2a2")

    pebble = fbm_periodic(sz, sz, 48, 48, 3, seed=901, persistence=0.6)
    crease = fbm_periodic(sz, sz, 6, 6, 3, seed=902)

    # Border stitch lines along V=0.06 and V=0.94
    on_line = (np.exp(-((v - 0.06) / 0.008) ** 2) + np.exp(-((v - 0.94) / 0.008) ** 2))
    dash = (np.sin(u * 40.0 * 2.0 * np.pi) > 0.1).astype(np.float32)
    stitch = np.clip(on_line * dash, 0.0, 1.0)

    height = 0.5 + (pebble - 0.5) * 0.24 + (crease - 0.5) * 0.12 + stitch * 0.18
    albedo = base + (crease[..., None] - 0.5) * (hi - dark) * 0.65
    albedo = albedo * (0.90 + pebble[..., None] * 0.18)
    albedo = albedo * (1.0 - stitch[..., None]) + stitch[..., None] * stitch_col

    ao = np.clip(0.84 + pebble * 0.16, 0.65, 1.0)
    roughness = np.clip(0.42 + (1.0 - pebble) * 0.16 + crease * 0.10 + stitch * 0.25, 0.34, 0.85)
    metallic = np.zeros_like(ao)

    return save_pbr_set(out_dir, "leather_luggage", albedo, height, ao, roughness, metallic, normal_strength=3.6)


# ---------------------------------------------------------------------------
# 10. Woven Wicker Basket (Roof prop)
# ---------------------------------------------------------------------------
def gen_wicker(out_dir: str, sz: int = 256) -> dict:
    u, v = _coords(sz)
    light = hex_to_rgb("#d2a669")
    dark = hex_to_rgb("#8c5f2d")
    nx, ny = 12, 16
    cell_x = np.floor(u * nx).astype(np.int32)
    cell_y = np.floor(v * ny).astype(np.int32)
    checker = (cell_x + cell_y) % 2
    fu = (u * nx) % 1.0
    fv = (v * ny) % 1.0
    h_horiz = np.sin(fv * np.pi) * (0.7 + 0.3 * np.sin(fu * np.pi))
    h_vert = np.sin(fu * np.pi) * (0.7 + 0.3 * np.sin(fv * np.pi))
    height = np.where(checker == 0, h_horiz, h_vert)
    noise = fbm_periodic(sz, sz, 16, 16, 2, seed=1001)
    height = height * 0.85 + noise * 0.15

    albedo = dark * (1.0 - height[..., None]) + light * height[..., None]
    ao = np.clip(0.40 + height * 0.62, 0.30, 1.0)
    roughness = np.clip(0.72 + (1.0 - height) * 0.18, 0.62, 0.94)
    metallic = np.zeros_like(ao)
    return save_pbr_set(out_dir, "wicker", albedo, height, ao, roughness, metallic, normal_strength=5.0)


# ---------------------------------------------------------------------------
# 11. Calico/Ginger Cat Coat (Cozy interior passenger cat)
# ---------------------------------------------------------------------------
def gen_cat_coat(out_dir: str, sz: int = 256) -> dict:
    u, v = _coords(sz)
    cream = hex_to_rgb("#f5ead6")
    ginger = hex_to_rgb("#d97e38")
    cocoa = hex_to_rgb("#5a3b2a")

    patches1 = fbm_periodic(sz, sz, 3, 3, 3, seed=1101)
    patches2 = fbm_periodic(sz, sz, 4, 4, 3, seed=1102)
    fur = fbm_periodic(sz, sz, 48, 12, 2, seed=1103)

    g_mask = _smoothstep(0.42, 0.56, patches1)
    c_mask = _smoothstep(0.66, 0.78, patches2)
    albedo = cream * (1.0 - g_mask[..., None]) + ginger * g_mask[..., None]
    albedo = albedo * (1.0 - c_mask[..., None] * 0.85) + cocoa * (c_mask[..., None] * 0.85)
    albedo *= (0.90 + fur[..., None] * 0.16)

    height = 0.5 + (fur - 0.5) * 0.25
    ao = np.clip(0.86 + fur * 0.14, 0.72, 1.0)
    roughness = np.clip(0.80 + (1.0 - fur) * 0.14, 0.72, 0.96)
    metallic = np.zeros_like(ao)
    return save_pbr_set(out_dir, "cat_coat", albedo, height, ao, roughness, metallic, normal_strength=2.2)


# ---------------------------------------------------------------------------
# 12. Terracotta Clay Pot & Coastal Leaf (Small cozy accents)
# ---------------------------------------------------------------------------
def gen_clay_pot(out_dir: str, sz: int = 256) -> dict:
    u, v = _coords(sz)
    base = hex_to_rgb("#c76946")
    hi = hex_to_rgb("#df8660")
    salt = hex_to_rgb("#d9cdb8")
    grit = fbm_periodic(sz, sz, 24, 24, 3, seed=1201)
    rings = 0.5 + 0.5 * np.sin(v * 20.0 * 2.0 * np.pi)
    macro = fbm_periodic(sz, sz, 4, 4, 3, seed=1202)
    height = 0.5 + (grit - 0.5) * 0.18 + (rings - 0.5) * 0.08
    albedo = base + (macro[..., None] - 0.5) * (hi - base) * 1.4
    albedo = albedo * 0.92 + salt * np.clip((macro[..., None] - 0.65) * 1.4, 0.0, 0.25)
    ao = np.clip(0.82 + grit * 0.18, 0.68, 1.0)
    roughness = np.clip(0.76 + grit * 0.14, 0.66, 0.94)
    metallic = np.zeros_like(ao)
    return save_pbr_set(out_dir, "clay_pot", albedo, height, ao, roughness, metallic, normal_strength=2.5)


def gen_leaf(out_dir: str, sz: int = 256) -> dict:
    u, v = _coords(sz)
    base = hex_to_rgb("#3e7d45")
    tip = hex_to_rgb("#68a957")
    vein_col = hex_to_rgb("#2e5f34")
    # Center midrib and diagonal leaf veins
    midrib = np.exp(-((np.abs(u - 0.5)) / 0.025) ** 2)
    diag = np.exp(-((np.abs(((v - np.abs(u - 0.5) * 0.85) * 8.0) % 1.0 - 0.5)) / 0.08) ** 2)
    noise = fbm_periodic(sz, sz, 8, 8, 3, seed=1301)
    height = 0.5 + midrib * 0.35 + diag * 0.14 + (noise - 0.5) * 0.08
    albedo = base + (noise[..., None] * 0.7 + np.clip(v[..., None] - 0.3, 0.0, 1.0) * 0.3) * (tip - base)
    albedo = albedo * (1.0 - midrib[..., None] * 0.2) + midrib[..., None] * vein_col * 0.2
    ao = np.clip(0.82 + height * 0.18, 0.65, 1.0)
    roughness = np.clip(0.42 + (1.0 - noise) * 0.18, 0.35, 0.68)
    metallic = np.zeros_like(ao)
    return save_pbr_set(out_dir, "coastal_leaf", albedo, height, ao, roughness, metallic, normal_strength=2.4)


# ---------------------------------------------------------------------------
# 13-15. Hand-Troweled Ghibli Lime Plaster Stucco (Cream / Peach / Sage)
# ---------------------------------------------------------------------------
def _gen_stucco(out_dir: str, name: str, base_hex: str, hi_hex: str, lo_hex: str, seed: int, sz: int = 256) -> dict:
    u, v = _coords(sz)
    base = hex_to_rgb(base_hex)
    hi = hex_to_rgb(hi_hex)
    lo = hex_to_rgb(lo_hex)
    trowel = fbm_periodic(sz, sz, 6, 8, 4, seed=seed, persistence=0.56)
    grit = fbm_periodic(sz, sz, 24, 24, 3, seed=seed + 17)
    damp_grad = fbm_periodic(sz, sz, 3, 3, 3, seed=seed + 31)
    # Subtle irregular vertical coastal rain-wash streaks & hairline crazing
    streaks = np.clip((fbm_periodic(sz, sz, 2, 18, 3, seed=seed + 53) - 0.56) * 2.2, 0.0, 1.0)
    scuff = np.clip((fbm_periodic(sz, sz, 10, 10, 2, seed=seed + 71) - 0.72) * 3.0, 0.0, 1.0)
    height = 0.5 + (trowel - 0.5) * 0.24 + (grit - 0.5) * 0.16 - scuff * 0.12
    albedo = base + (trowel[..., None] - 0.5) * (hi - lo) * 0.78
    albedo = albedo * (0.91 + damp_grad[..., None] * 0.10) + (grit[..., None] - 0.5) * 0.04
    albedo = albedo * (1.0 - streaks[..., None] * 0.14) + streaks[..., None] * lo * 0.08
    albedo = albedo * (1.0 - scuff[..., None] * 0.10)
    ao = np.clip(0.82 + trowel * 0.12 + grit * 0.06 - streaks * 0.10 - scuff * 0.12, 0.55, 1.0)
    roughness = np.clip(0.74 + (1.0 - trowel) * 0.14 + grit * 0.08 + streaks * 0.10, 0.62, 0.96)
    metallic = np.zeros_like(ao)
    return save_pbr_set(out_dir, name, albedo, height, ao, roughness, metallic, normal_strength=2.8)


# ---------------------------------------------------------------------------
# 16. Mediterranean / Ghibli Barrel Clay Roof Tiles
# ---------------------------------------------------------------------------
def gen_roof_tiles(out_dir: str, sz: int = 384) -> dict:
    u, v = _coords(sz)
    cols, rows = 8, 6
    cu = (u * cols) % 1.0
    cv = (v * rows) % 1.0
    cid = np.floor(u * cols).astype(np.int32)
    rid = np.floor(v * rows).astype(np.int32)
    # Stagger every other row by half tile
    cu_s = ((u * cols + (rid % 2) * 0.5) % 1.0)
    barrel = np.sin(cu_s * np.pi) ** 0.72
    overlap_lip = _smoothstep(0.0, 0.12, cv)
    shadow_edge = 1.0 - _smoothstep(0.86, 1.0, cv)

    rng = np.random.default_rng(1601)
    tile_tone = rng.uniform(-0.22, 0.16, (rows, cols)).astype(np.float32)[rid, cid]
    weath = fbm_periodic(sz, sz, 6, 6, 4, seed=1602)
    streak = fbm_periodic(sz, sz, 3, 22, 3, seed=1603)
    moss = np.clip((weath - 0.56) * 2.5, 0.0, 1.0) * (1.0 - barrel * 0.85) * 0.68

    base = hex_to_rgb("#b34a2e")
    hi = hex_to_rgb("#d46f46")
    deep = hex_to_rgb("#542012")
    moss_col = hex_to_rgb("#4e6138")

    height = 0.25 + barrel * 0.55 + overlap_lip * 0.22 - (1.0 - shadow_edge) * 0.20 + (weath - 0.5) * 0.09
    albedo = base * (0.76 + barrel[..., None] * 0.34)
    albedo += np.clip((barrel[..., None] - 0.7) * 1.4, 0.0, 1.0) * (hi - base) * 0.42
    albedo += tile_tone[..., None] * np.array([0.85, 0.55, 0.35], dtype=np.float32)
    albedo = albedo * (0.60 + overlap_lip[..., None] * 0.40)
    albedo *= (0.86 + streak[..., None] * 0.22)
    albedo = albedo * (1.0 - moss[..., None]) + moss[..., None] * moss_col
    trough = 1.0 - np.clip(barrel * 1.35, 0.0, 1.0)
    albedo = albedo * (1.0 - trough[..., None] * 0.46) + trough[..., None] * deep * 0.20

    ao = np.clip(0.38 + barrel * 0.48 + overlap_lip * 0.22, 0.24, 1.0)
    roughness = np.clip(0.62 + (1.0 - barrel) * 0.22 + weath * 0.14 - (1.0 - streak) * 0.06, 0.48, 0.96)
    metallic = np.zeros_like(ao)
    return save_pbr_set(out_dir, "roof_tiles", albedo, height, ao, roughness, metallic, normal_strength=5.6)


# ---------------------------------------------------------------------------
# 17. Beveled Coastal Ashlar Limestone Masonry
# ---------------------------------------------------------------------------
def gen_stone_masonry(out_dir: str, sz: int = 384) -> dict:
    u, v = _coords(sz)
    rows, cols = 6, 4
    rid = np.floor(v * rows).astype(np.int32)
    u_s = (u * cols + (rid % 2) * 0.5) % cols
    cid = np.floor(u_s).astype(np.int32)
    fu = u_s % 1.0
    fv = (v * rows) % 1.0

    edge_u = np.minimum(fu, 1.0 - fu)
    edge_v = np.minimum(fv, 1.0 - fv)
    mortar = 1.0 - (_smoothstep(0.025, 0.075, edge_u) * _smoothstep(0.035, 0.095, edge_v))

    rng = np.random.default_rng(1701)
    stone_tone = rng.uniform(-0.08, 0.08, (rows, cols)).astype(np.float32)[rid, cid]
    chip = fbm_periodic(sz, sz, 16, 16, 4, seed=1702, persistence=0.58)
    lichen = np.clip((fbm_periodic(sz, sz, 5, 5, 3, seed=1703) - 0.62) * 2.4, 0.0, 1.0)

    base = hex_to_rgb("#cfc4b2")
    mortar_c = hex_to_rgb("#7e7466")
    lichen_c = hex_to_rgb("#6e8458")

    height = 0.65 * (1.0 - mortar) + (chip - 0.5) * 0.16 * (1.0 - mortar) + mortar * 0.15
    albedo = base + stone_tone[..., None] + (chip[..., None] - 0.5) * 0.12
    albedo = albedo * (1.0 - lichen[..., None] * 0.30) + lichen[..., None] * lichen_c * 0.30
    albedo = albedo * (1.0 - mortar[..., None]) + mortar[..., None] * mortar_c

    ao = np.clip(1.0 - mortar * 0.58 - (1.0 - chip) * 0.10, 0.30, 1.0)
    roughness = np.clip(0.76 + mortar * 0.16 + (1.0 - chip) * 0.10, 0.64, 0.96)
    metallic = np.zeros_like(ao)
    return save_pbr_set(out_dir, "stone_masonry", albedo, height, ao, roughness, metallic, normal_strength=4.6)


# ---------------------------------------------------------------------------
# 18. Lighthouse Maritime Red & White Horizontal Masonry Stripes
# ---------------------------------------------------------------------------
def gen_lighthouse_stripe(out_dir: str, sz: int = 256) -> dict:
    u, v = _coords(sz)
    white = hex_to_rgb("#f4ede0")
    red = hex_to_rgb("#c74632")
    # 4 crisp painted bands along V
    band = np.floor(v * 4.0).astype(np.int32) % 2
    band_edge = np.abs(((v * 4.0) % 1.0) - 0.5)
    blend = _smoothstep(0.47, 0.50, np.abs(((v * 2.0) % 1.0) - 0.5))
    trowel = fbm_periodic(sz, sz, 10, 10, 3, seed=1801)
    weath = fbm_periodic(sz, sz, 4, 12, 3, seed=1802)

    albedo = np.where(band[..., None] == 0, white, red).astype(np.float32)
    albedo *= (0.90 + trowel[..., None] * 0.14)
    albedo *= (1.0 - np.clip((weath[..., None] - 0.58) * 0.6, 0.0, 0.18))
    # Subtle horizontal mortar groove lines
    course = 1.0 - _smoothstep(0.0, 0.04, (v * 16.0) % 1.0) + _smoothstep(0.96, 1.0, (v * 16.0) % 1.0)
    height = 0.55 - course * 0.16 + (trowel - 0.5) * 0.16
    ao = np.clip(0.92 - course * 0.22 + (trowel - 0.5) * 0.10, 0.55, 1.0)
    roughness = np.clip(0.56 + (1.0 - trowel) * 0.18 + course * 0.16, 0.44, 0.88)
    metallic = np.zeros_like(ao)
    return save_pbr_set(out_dir, "lighthouse_stripe", albedo, height, ao, roughness, metallic, normal_strength=2.8)


# ---------------------------------------------------------------------------
# 19. Woven Cream Linen Sailcloth (Windmill sails & cafe awnings)
# ---------------------------------------------------------------------------
def gen_linen_sail(out_dir: str, sz: int = 256) -> dict:
    u, v = _coords(sz)
    base = hex_to_rgb("#f4ead4")
    warm = hex_to_rgb("#e0cca4")
    wx = 0.5 + 0.5 * np.sin(u * 80.0 * 2.0 * np.pi)
    wy = 0.5 + 0.5 * np.sin(v * 80.0 * 2.0 * np.pi)
    weave = wx * 0.5 + wy * 0.5
    seam = np.exp(-((((v * 4.0) % 1.0) - 0.0) / 0.02) ** 2)
    macro = fbm_periodic(sz, sz, 4, 4, 3, seed=1901)
    height = 0.5 + (weave - 0.5) * 0.20 + seam * 0.28 + (macro - 0.5) * 0.08
    albedo = base * (0.92 + weave[..., None] * 0.10)
    albedo = albedo * (1.0 - seam[..., None] * 0.14) + (macro[..., None] - 0.5) * (warm - base) * 0.8
    ao = np.clip(0.84 + weave * 0.16 - seam * 0.20, 0.55, 1.0)
    roughness = np.clip(0.80 + (1.0 - weave) * 0.12, 0.70, 0.96)
    metallic = np.zeros_like(ao)
    return save_pbr_set(out_dir, "linen_sail", albedo, height, ao, roughness, metallic, normal_strength=2.6)


# ---------------------------------------------------------------------------
# 20. Striped Vintage Hot-Air Balloon Gore Fabric
# ---------------------------------------------------------------------------
def gen_balloon_fabric(out_dir: str, sz: int = 384) -> dict:
    u, v = _coords(sz)
    palette = np.array([
        hex_to_rgb("#cf5b40"),  # coral terracotta
        hex_to_rgb("#f7ebd2"),  # sunlit cream
        hex_to_rgb("#357e82"),  # coastal teal
        hex_to_rgb("#e5a93e"),  # warm ochre gold
    ], dtype=np.float32)
    n_gores = 8
    gid = np.floor(u * n_gores).astype(np.int32) % 4
    gu = (u * n_gores) % 1.0
    puff = np.sin(gu * np.pi) ** 0.55
    seam = 1.0 - _smoothstep(0.0, 0.06, gu) + _smoothstep(0.94, 1.0, gu)
    h_seam = np.exp(-((((v * 6.0) % 1.0)) / 0.025) ** 2)
    ripstop = (0.5 + 0.5 * np.sin(u * 96 * 2 * np.pi)) * 0.5 + (0.5 + 0.5 * np.sin(v * 96 * 2 * np.pi)) * 0.5

    albedo = palette[gid]
    # Cream decorative equatorial band
    band = ((v > 0.44) & (v < 0.56)).astype(np.float32)
    albedo = albedo * (1.0 - band[..., None] * 0.85) + band[..., None] * hex_to_rgb("#f6e7c6") * 0.85
    albedo *= (0.86 + puff[..., None] * 0.18 - seam[..., None] * 0.25 - h_seam[..., None] * 0.12)
    albedo *= (0.94 + ripstop[..., None] * 0.08)

    height = 0.35 + puff * 0.48 - seam * 0.25 - h_seam * 0.10 + ripstop * 0.06
    ao = np.clip(0.58 + puff * 0.42 - seam * 0.28, 0.38, 1.0)
    roughness = np.clip(0.62 + (1.0 - puff) * 0.16 + seam * 0.18, 0.48, 0.90)
    metallic = np.zeros_like(ao)
    return save_pbr_set(out_dir, "balloon_fabric", albedo, height, ao, roughness, metallic, normal_strength=4.0)


# ---------------------------------------------------------------------------
# 21. Serene Cloud-Sea Whale Skin (Indigo Dorsal -> Pearlescent Seafoam Belly)
# ---------------------------------------------------------------------------
def gen_whale_skin(out_dir: str, sz: int = 384) -> dict:
    u, v = _coords(sz)
    dorsal = hex_to_rgb("#2c587c")
    mid = hex_to_rgb("#4d8ba6")
    belly = hex_to_rgb("#e8e4d8")
    spot_col = hex_to_rgb("#9ee8f0")

    grad = _smoothstep(0.25, 0.78, v)
    albedo = belly * (1.0 - grad[..., None]) + dorsal * grad[..., None]
    dapple = fbm_periodic(sz, sz, 6, 8, 4, seed=2101)
    albedo += (dapple[..., None] - 0.5) * (mid - dorsal) * 0.85
    # Ventral throat grooves on lower belly (v < 0.34)
    grooves = (np.sin(u * 28.0 * 2.0 * np.pi) * 0.5 + 0.5) * (1.0 - _smoothstep(0.22, 0.38, v))
    # Subtle starlight speckles on back
    specks = np.clip((fbm_periodic(sz, sz, 24, 24, 2, seed=2102) - 0.72) * 3.8, 0.0, 1.0) * grad
    albedo = albedo * (1.0 - specks[..., None] * 0.55) + specks[..., None] * spot_col * 0.55

    height = 0.5 + (dapple - 0.5) * 0.14 - grooves * 0.28 + specks * 0.08
    ao = np.clip(0.84 + dapple * 0.16 - grooves * 0.28, 0.45, 1.0)
    roughness = np.clip(0.32 + (1.0 - dapple) * 0.16 + grooves * 0.14, 0.22, 0.62)
    metallic = np.full_like(ao, 0.04)
    return save_pbr_set(out_dir, "whale_skin", albedo, height, ao, roughness, metallic, normal_strength=2.6)


def generate_all(out_dir: str) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    return {
        "enamel_green": gen_enamel_green(out_dir, 320),
        "cream_wood": gen_cream_wood(out_dir, 320),
        "oak_wood": gen_oak_wood(out_dir, 320),
        "mahogany_trim": gen_mahogany_trim(out_dir, 256),
        "antique_brass": gen_antique_brass(out_dir, 256),
        "roof_terracotta": gen_roof_terracotta(out_dir, 320),
        "iron_bogie": gen_iron_bogie(out_dir, 256),
        "velvet_seat": gen_velvet_seat(out_dir, 256),
        "leather_luggage": gen_leather_luggage(out_dir, 256),
        "wicker": gen_wicker(out_dir, 256),
        "cat_coat": gen_cat_coat(out_dir, 256),
        "clay_pot": gen_clay_pot(out_dir, 128),
        "coastal_leaf": gen_leaf(out_dir, 128),
        # World hero textures
        "stucco_cream": _gen_stucco(out_dir, "stucco_cream", "#f2e5cb", "#fbf3e0", "#cfc0a3", 1301, 256),
        "stucco_peach": _gen_stucco(out_dir, "stucco_peach", "#e3b390", "#f4cfb0", "#bd8666", 1401, 256),
        "stucco_sage": _gen_stucco(out_dir, "stucco_sage", "#b9cebc", "#d2e3d4", "#8ea796", 1501, 256),
        "roof_tiles": gen_roof_tiles(out_dir, 384),
        "stone_masonry": gen_stone_masonry(out_dir, 384),
        "lighthouse_stripe": gen_lighthouse_stripe(out_dir, 256),
        "linen_sail": gen_linen_sail(out_dir, 256),
        "balloon_fabric": gen_balloon_fabric(out_dir, 384),
        "whale_skin": gen_whale_skin(out_dir, 384),
    }


if __name__ == "__main__":
    import sys
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    target = args[0] if args else "/tmp/tram_textures"
    res = generate_all(target)
    print(f"Generated {len(res)} PBR texture sets in {target}")
