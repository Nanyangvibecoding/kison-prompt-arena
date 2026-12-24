"""
Non-destructive Cycles keyframe preview renderer & R1/R2 side-by-side comparison builder.

Usage (via Blender Python):
  blender --background --python render_keyframes.py -- \\
    --blend /path/to/saltlight_short.blend \\
    --frames 96,276,468,648 \\
    --width 1024 --height 576 \\
    --samples 48 --vol-bounces 2 --vol-step 2.2 \\
    --out-dir /path/to/artifacts --tag r1

Comparison sheet mode (pure Python + numpy):
  python3 render_keyframes.py --compare r1 r2 --out-dir /path/to/artifacts
"""

import os
import sys
import time
import struct
import zlib
import argparse
import numpy as np

SHOT_NAMES = {
    96:  "s01_morning",
    276: "s02_waterfall",
    468: "s03_dusk_whale",
    648: "s04_bluehour",
}


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--blend", default="")
    p.add_argument("--frames", default="96,276,468,648")
    p.add_argument("--width", type=int, default=1024)
    p.add_argument("--height", type=int, default=576)
    p.add_argument("--samples", type=int, default=48)
    p.add_argument("--vol-bounces", type=int, default=2)
    p.add_argument("--vol-step", type=float, default=2.2)
    p.add_argument("--vol-max-steps", type=int, default=96)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--tag", default="r1")
    p.add_argument("--compare", nargs=2, default=None, help="Compare two tags, e.g. --compare r1 r2")
    return p.parse_args(argv)


def render_frames(args):
    import bpy
    bpy.ops.wm.open_mainfile(filepath=args.blend)
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = 0.028
    s.cycles.samples = args.samples
    s.cycles.volume_bounces = args.vol_bounces
    s.cycles.volume_step_rate = args.vol_step
    s.cycles.volume_max_steps = args.vol_max_steps
    s.cycles.max_bounces = 6
    s.cycles.diffuse_bounces = 2
    s.cycles.glossy_bounces = 2
    s.cycles.transmission_bounces = 4
    s.cycles.transparent_max_bounces = 6
    s.cycles.sample_clamp_direct = 8.0
    s.cycles.sample_clamp_indirect = 2.5
    s.render.use_motion_blur = False
    s.render.resolution_x = args.width
    s.render.resolution_y = args.height
    s.render.resolution_percentage = 100
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.render.image_settings.color_depth = "8"

    # Safe denoiser check (apt Blender 4.0.2 has empty denoiser enum)
    try:
        s.cycles.use_denoising = True
        s.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        s.cycles.use_denoising = False

    os.makedirs(args.out_dir, exist_ok=True)
    frames = [int(x.strip()) for x in args.frames.split(",") if x.strip()]

    # Sort timeline markers so headless camera binding is guaranteed exact
    markers = sorted(s.timeline_markers, key=lambda m: m.frame)

    for f in frames:
        s.frame_set(f)
        # Explicitly select the active marker camera for frame f
        active_cam = None
        for m in markers:
            if m.frame <= f and m.camera is not None:
                active_cam = m.camera
        if active_cam is not None:
            s.camera = active_cam

        slug = SHOT_NAMES.get(f, f"f{f:04d}")
        out_path = os.path.join(args.out_dir, f"film_kf_{args.tag}_{slug}.png")
        s.render.filepath = out_path
        t0 = time.time()
        print(f"[RENDER] tag={args.tag} frame={f} cam={s.camera.name if s.camera else 'None'} -> {out_path}", flush=True)
        bpy.ops.render.render(write_still=True)
        print(f"[DONE] frame={f} elapsed={time.time() - t0:.1f}s", flush=True)


# ---------------------------------------------------------------------------
# Pure-Python PNG reader/writer for Side-by-Side Comparison Sheets
# ---------------------------------------------------------------------------
def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)


def load_png_rgb(path):
    """Load non-interlaced 8-bit RGB/RGBA PNG into HxWx3 uint8 numpy array."""
    with open(path, "rb") as f:
        data = f.read()
    pos = 8
    idat = bytearray()
    w = h = color_type = 0
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        ctype = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            w, h, bit_depth, color_type, comp, filt, interlace = struct.unpack(">IIBBBBB", chunk)
            assert bit_depth == 8 and interlace == 0, f"Unsupported PNG format in {path}"
        elif ctype == b"IDAT":
            idat.extend(chunk)
        elif ctype == b"IEND":
            break
    ch = 3 if color_type == 2 else (4 if color_type == 6 else 1)
    raw = zlib.decompress(bytes(idat))
    stride = w * ch
    out = np.zeros((h, stride), dtype=np.uint8)
    idx = 0
    for y in range(h):
        ft = raw[idx]
        idx += 1
        row = np.frombuffer(raw, dtype=np.uint8, count=stride, offset=idx).astype(np.int32)
        idx += stride
        prev = out[y - 1].astype(np.int32) if y > 0 else np.zeros(stride, dtype=np.int32)
        if ft == 0:
            recon = row
        elif ft == 1:
            recon = row.copy()
            for x in range(ch, stride):
                recon[x] = (recon[x] + recon[x - ch]) & 255
        elif ft == 2:
            recon = (row + prev) & 255
        elif ft == 3:
            recon = row.copy()
            for x in range(stride):
                a = recon[x - ch] if x >= ch else 0
                recon[x] = (recon[x] + ((a + prev[x]) >> 1)) & 255
        elif ft == 4:
            recon = row.copy()
            for x in range(stride):
                a = recon[x - ch] if x >= ch else 0
                b = prev[x]
                c = prev[x - ch] if x >= ch else 0
                recon[x] = (recon[x] + _paeth(a, b, c)) & 255
        else:
            raise ValueError(f"Unknown PNG filter {ft}")
        out[y] = recon.astype(np.uint8)
    arr = out.reshape((h, w, ch))
    return arr[:, :, :3] if ch >= 3 else np.repeat(arr, 3, axis=2)


def save_png_rgb(path, arr_u8):
    arr_u8 = np.ascontiguousarray(arr_u8, dtype=np.uint8)
    h, w, _ = arr_u8.shape
    raw = np.hstack([np.zeros((h, 1), dtype=np.uint8), arr_u8.reshape(h, w * 3)]).tobytes()
    def chunk(tag, d):
        return struct.pack(">I", len(d)) + tag + d + struct.pack(">I", zlib.crc32(tag + d) & 0xFFFFFFFF)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def _resize_nn(img, new_h, new_w):
    yi = (np.linspace(0, img.shape[0] - 1, new_h)).astype(np.int32)
    xi = (np.linspace(0, img.shape[1] - 1, new_w)).astype(np.int32)
    return img[np.ix_(yi, xi)]


def build_comparisons(args):
    t1, t2 = args.compare
    for f, slug in SHOT_NAMES.items():
        p1 = os.path.join(args.out_dir, f"film_kf_{t1}_{slug}.png")
        p2 = os.path.join(args.out_dir, f"film_kf_{t2}_{slug}.png")
        if not (os.path.exists(p1) and os.path.exists(p2)):
            continue
        im1 = load_png_rgb(p1)
        im2 = load_png_rgb(p2)
        target_h = min(max(im1.shape[0], im2.shape[0]), 640)
        w1 = int(im1.shape[1] * (target_h / im1.shape[0]))
        w2 = int(im2.shape[1] * (target_h / im2.shape[0]))
        im1 = _resize_nn(im1, target_h, w1)
        im2 = _resize_nn(im2, target_h, w2)
        sep = np.full((target_h, 6, 3), 240, dtype=np.uint8)
        sheet = np.hstack([im1, sep, im2])
        out_p = os.path.join(args.out_dir, f"film_compare_{t1}_{t2}_{slug}.png")
        save_png_rgb(out_p, sheet)
        print(f"[COMPARE] saved {out_p} ({sheet.shape[1]}x{sheet.shape[0]})")


def main():
    args = parse_args()
    if args.compare:
        build_comparisons(args)
    else:
        render_frames(args)


if __name__ == "__main__":
    main()
