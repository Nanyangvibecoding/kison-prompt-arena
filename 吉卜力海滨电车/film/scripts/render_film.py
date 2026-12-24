"""
Production GPU batch renderer for Saltlight Line (潮光号 · 30s Cinematic Short Film).

Designed for external Colab GPU (T4 / L4 / A100) and standard Linux/Windows GPU render
nodes running official Blender 4.0.2–4.3+ (with OpenImageDenoise / OptiX support).

Usage:
  # Dry-run check (device, denoiser, packed textures, shot cameras, frame count)
  blender --background --python 吉卜力海滨电车/film/scripts/render_film.py -- --shot all --dry-run

  # Render full 720-frame film (1920x1080, 256 spp, 16-bit RGBA PNG, auto resume)
  blender --background --python 吉卜力海滨电车/film/scripts/render_film.py -- --shot all

  # Render a single shot batch or custom range
  blender --background --python 吉卜力海滨电车/film/scripts/render_film.py -- --shot s03 --out-dir /content/drive/MyDrive/saltlight_frames
  blender --background --python 吉卜力海滨电车/film/scripts/render_film.py -- --start 1 --end 720 --step 24 --samples 128
"""

import os
import sys
import time
import argparse

SHOT_RANGES = {
    "s01": (1, 192),
    "s02": (193, 360),
    "s03": (361, 552),
    "s04": (553, 720),
    "all": (1, 720),
}

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
FILM_DIR = os.path.dirname(SCRIPT_DIR)
DEFAULT_BLEND = os.path.join(FILM_DIR, "saltlight_short.blend")
DEFAULT_OUT_DIR = os.path.join(FILM_DIR, "frames")


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser(description="Headless production renderer for saltlight_short.blend")
    p.add_argument("--blend", default=DEFAULT_BLEND, help="Path to saltlight_short.blend")
    p.add_argument("--out-dir", default=DEFAULT_OUT_DIR, help="Output directory for rendered frames")
    p.add_argument("--prefix", default="saltlight_", help="Output filename prefix")
    p.add_argument("--shot", choices=sorted(SHOT_RANGES.keys()), default="all", help="Shot preset range")
    p.add_argument("--start", type=int, default=None, help="Override start frame")
    p.add_argument("--end", type=int, default=None, help="Override end frame")
    p.add_argument("--step", type=int, default=1, help="Frame step increment")
    p.add_argument("--width", type=int, default=1920, help="Output width in pixels")
    p.add_argument("--height", type=int, default=1080, help="Output height in pixels")
    p.add_argument("--samples", type=int, default=256, help="Cycles max samples per pixel")
    p.add_argument("--adaptive-threshold", type=float, default=0.015, help="Cycles adaptive sampling noise threshold")
    p.add_argument("--vol-bounces", type=int, default=4, help="Cycles volume bounce count")
    p.add_argument("--vol-step", type=float, default=1.0, help="Cycles volume step rate")
    p.add_argument("--vol-max-steps", type=int, default=256, help="Cycles volume max steps")
    p.add_argument(
        "--device",
        choices=["auto", "optix", "cuda", "hip", "oneapi", "metal", "cpu"],
        default="auto",
        help="Compute device backend (auto tries OPTIX -> CUDA -> HIP -> ONEAPI -> METAL -> CPU)",
    )
    p.add_argument(
        "--denoiser",
        choices=["auto", "oidn", "optix", "none"],
        default="auto",
        help="Cycles denoiser selection",
    )
    p.add_argument(
        "--format",
        dest="img_format",
        choices=["png16", "png8", "exr16"],
        default="png16",
        help="Output image format",
    )
    p.add_argument("--no-motion-blur", action="store_true", help="Disable motion blur")
    p.add_argument("--no-resume", action="store_true", help="Re-render frames even if output file already exists")
    p.add_argument("--dry-run", action="store_true", help="Inspect config, devices, packing, and frame plan without rendering")
    return p.parse_args(argv)


def configure_device(scene, requested):
    import bpy
    prefs = bpy.context.preferences
    cycles_addon = prefs.addons.get("cycles")
    if cycles_addon is None:
        scene.cycles.device = "CPU"
        return "CPU (cycles addon unavailable)", []

    cprefs = cycles_addon.preferences
    if requested == "cpu":
        scene.cycles.device = "CPU"
        cprefs.compute_device_type = "NONE"
        return "CPU", []

    candidates = (
        ["OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"]
        if requested == "auto"
        else [requested.upper()]
    )
    for backend in candidates:
        try:
            cprefs.compute_device_type = backend
            cprefs.refresh_devices()
            gpu_devices = [d for d in cprefs.devices if d.type == backend]
            if gpu_devices:
                # Enable GPU devices only; disable CPU so slow CPU tiles do not stall GPU rendering.
                for d in cprefs.devices:
                    d.use = (d.type == backend)
                scene.cycles.device = "GPU"
                names = [d.name for d in gpu_devices]
                return backend, names
        except Exception:
            continue

    # Safe fallback to CPU if no compatible GPU backend was found.
    try:
        cprefs.compute_device_type = "NONE"
    except Exception:
        pass
    scene.cycles.device = "CPU"
    return "CPU (fallback: no GPU backend detected)", []


def configure_denoiser(scene, requested):
    if requested == "none":
        scene.cycles.use_denoising = False
        return "NONE"

    order = (
        ["OPENIMAGEDENOISE", "OPTIX"]
        if requested == "auto"
        else (["OPENIMAGEDENOISE"] if requested == "oidn" else ["OPTIX"])
    )
    for dn in order:
        try:
            scene.cycles.use_denoising = True
            scene.cycles.denoiser = dn
            if hasattr(scene.cycles, "denoising_input_passes"):
                try:
                    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
                except Exception:
                    pass
            if dn == "OPENIMAGEDENOISE" and hasattr(scene.cycles, "denoising_prefilter"):
                try:
                    scene.cycles.denoising_prefilter = "ACCURATE"
                except Exception:
                    pass
            return dn
        except Exception:
            continue

    scene.cycles.use_denoising = False
    return "NONE (unavailable in this Blender build)"


def configure_format(scene, img_format):
    iset = scene.render.image_settings
    if img_format == "png16":
        iset.file_format = "PNG"
        iset.color_mode = "RGBA"
        iset.color_depth = "16"
        return ".png"
    elif img_format == "png8":
        iset.file_format = "PNG"
        iset.color_mode = "RGBA"
        iset.color_depth = "8"
        return ".png"
    else:  # exr16
        iset.file_format = "OPEN_EXR"
        iset.color_mode = "RGBA"
        iset.color_depth = "16"
        try:
            iset.exr_codec = "ZIP"
        except Exception:
            pass
        return ".exr"


def camera_for_frame(markers, frame):
    active_cam = None
    for m in markers:
        if m.frame <= frame and m.camera is not None:
            active_cam = m.camera
    return active_cam


def main():
    import bpy

    args = parse_args()
    blend_path = os.path.abspath(args.blend)
    if not os.path.exists(blend_path):
        raise FileNotFoundError(f"Blend file not found: {blend_path}")

    bpy.ops.wm.open_mainfile(filepath=blend_path)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"

    backend, gpu_names = configure_device(scene, args.device)
    denoiser = configure_denoiser(scene, args.denoiser)
    ext = configure_format(scene, args.img_format)

    scene.render.resolution_x = args.width
    scene.render.resolution_y = args.height
    scene.render.resolution_percentage = 100
    scene.render.use_file_extension = False
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = args.adaptive_threshold
    scene.cycles.samples = args.samples
    scene.cycles.volume_bounces = args.vol_bounces
    scene.cycles.volume_step_rate = args.vol_step
    scene.cycles.volume_max_steps = args.vol_max_steps
    if args.no_motion_blur:
        scene.render.use_motion_blur = False
    else:
        scene.render.use_motion_blur = True
        try:
            scene.cycles.motion_blur_position = "START"
        except Exception:
            pass

    preset_start, preset_end = SHOT_RANGES[args.shot]
    f_start = args.start if args.start is not None else preset_start
    f_end = args.end if args.end is not None else preset_end
    if args.step < 1 or f_start > f_end:
        raise ValueError(f"Invalid frame range: start={f_start} end={f_end} step={args.step}")
    frames = list(range(f_start, f_end + 1, args.step))

    out_dir = os.path.abspath(args.out_dir)
    markers = sorted(scene.timeline_markers, key=lambda m: m.frame)

    unpacked = [
        img.name
        for img in bpy.data.images
        if img.source in ("FILE", "SEQUENCE", "MOVIE") and img.packed_file is None
    ]
    zero_sz = [
        img.name
        for img in bpy.data.images
        if img.source == "FILE" and (img.size[0] == 0 or img.size[1] == 0)
    ]

    print("=== SALTLIGHT SHORT FILM RENDER CONFIG ===", flush=True)
    print(f"  Blender     : {bpy.app.version_string}", flush=True)
    print(f"  Blend       : {blend_path}", flush=True)
    print(f"  Scene       : {scene.name} ({scene.render.fps} fps, {scene.view_settings.view_transform} / {scene.view_settings.look})", flush=True)
    print(f"  Output      : {out_dir} ({args.prefix}####{ext}, {args.img_format})", flush=True)
    print(f"  Resolution  : {args.width}x{args.height}", flush=True)
    print(f"  Samples     : {args.samples} spp (adaptive threshold={args.adaptive_threshold})", flush=True)
    print(f"  Volumetrics : bounces={args.vol_bounces} step_rate={args.vol_step} max_steps={args.vol_max_steps}", flush=True)
    print(f"  Motion Blur : {scene.render.use_motion_blur} (shutter={scene.render.motion_blur_shutter}, pos={getattr(scene.cycles, 'motion_blur_position', 'N/A')})", flush=True)
    print(f"  Device      : {backend}" + (f" -> {gpu_names}" if gpu_names else ""), flush=True)
    print(f"  Denoiser    : {denoiser}", flush=True)
    print(f"  Packing     : libs={len(bpy.data.libraries)} images={len(bpy.data.images)} unpacked={len(unpacked)} zero_size={len(zero_sz)}", flush=True)
    if unpacked:
        print(f"  [WARN] Unpacked images: {unpacked}", flush=True)
    if zero_sz:
        print(f"  [WARN] Zero-size images: {zero_sz}", flush=True)
    print(f"  Frames      : {f_start}..{f_end} (step={args.step}, count={len(frames)}, resume={not args.no_resume})", flush=True)
    print("  Shot Markers:", flush=True)
    for m in markers:
        print(f"    F{m.frame:3d} -> {m.name:14s} cam={m.camera.name if m.camera else 'None'}", flush=True)

    if args.dry_run:
        to_skip = 0
        for fr in frames:
            fp = os.path.join(out_dir, f"{args.prefix}{fr:04d}{ext}")
            if (not args.no_resume) and os.path.exists(fp) and os.path.getsize(fp) > 1024:
                to_skip += 1
        print(f"[DRY-RUN] pending={len(frames) - to_skip} skipped={to_skip} total={len(frames)}", flush=True)
        return

    os.makedirs(out_dir, exist_ok=True)
    t_batch = time.time()
    rendered = 0
    skipped = 0
    render_times = []

    for idx, fr in enumerate(frames, start=1):
        out_path = os.path.join(out_dir, f"{args.prefix}{fr:04d}{ext}")
        if (not args.no_resume) and os.path.exists(out_path) and os.path.getsize(out_path) > 1024:
            skipped += 1
            print(f"[SKIP] [{idx}/{len(frames)}] frame={fr:04d} exists ({os.path.getsize(out_path)} B): {out_path}", flush=True)
            continue

        scene.frame_set(fr)
        active_cam = camera_for_frame(markers, fr)
        if active_cam is not None:
            scene.camera = active_cam
        scene.render.filepath = out_path

        t0 = time.time()
        cam_name = scene.camera.name if scene.camera else "None"
        bpy.ops.render.render(write_still=True)
        dt = time.time() - t0
        rendered += 1
        render_times.append(dt)
        avg = sum(render_times) / len(render_times)
        remaining = len(frames) - idx
        eta = avg * remaining
        print(f"[{idx}/{len(frames)}] frame={fr:04d} cam={cam_name} elapsed={dt:.1f}s eta={eta:.0f}s -> {out_path}", flush=True)

    print(
        f"=== DONE: rendered={rendered} skipped={skipped} total={len(frames)} wall={time.time() - t_batch:.1f}s ===",
        flush=True,
    )


if __name__ == "__main__":
    main()
