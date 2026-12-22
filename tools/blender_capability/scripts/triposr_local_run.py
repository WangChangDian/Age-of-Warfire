#!/usr/bin/env python3
"""Local isolated TripoSR feasibility runner (BLD-CAP-03, no uploads).

Runs inside the isolated ~/.warfire/env/image-to-3d-triposr/venv with the
pinned TripoSR source checkout and local weights.  Writes only to the
evidence image_to_3d/outputs directory; does not modify art_assets or repo
binary content.
"""

from __future__ import annotations

import argparse
import json
import os
import resource
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True)
    parser.add_argument("--weights-dir", required=True)
    parser.add_argument("--code-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--device", default="cpu", choices=["cpu", "mps"])
    parser.add_argument("--mc-resolution", type=int, default=128)
    parser.add_argument("--chunk-size", type=int, default=4096)
    parser.add_argument("--render-views", type=int, default=0)
    args = parser.parse_args()

    sys.path.insert(0, args.code_dir)
    import torch
    import trimesh
    import tsr
    from tsr.system import TSR

    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    metrics = {
        "schema_version": "bld-cap-03-triposr-run-v1",
        "image": str(Path(args.image).resolve()),
        "weights_dir": str(Path(args.weights_dir).resolve()),
        "code_dir": str(Path(args.code_dir).resolve()),
        "requested_device": args.device,
        "mc_resolution": args.mc_resolution,
        "chunk_size": args.chunk_size,
        "torch_version": torch.__version__,
        "torch_mps_available": bool(torch.backends.mps.is_available()),
        "tsr_module": getattr(tsr, "__file__", None),
        "stages": {},
        "outputs": {},
    }

    device = args.device
    if device == "mps" and not torch.backends.mps.is_available():
        device = "cpu"
        metrics["device_note"] = "requested mps but unavailable; fell back to cpu"
    metrics["actual_device"] = device

    t0 = time.time()
    model = TSR.from_pretrained(
        args.weights_dir,
        config_name="config.yaml",
        weight_name="model.ckpt",
    )
    model.renderer.set_chunk_size(args.chunk_size)
    try:
        model.to(device)
    except Exception as exc:
        metrics["device_error"] = repr(exc)
        if device != "cpu":
            device = "cpu"
            metrics["actual_device"] = "cpu"
            metrics["device_note"] = "moved model to CPU after device error"
            model.to("cpu")
        else:
            raise
    metrics["stages"]["load_model_s"] = round(time.time() - t0, 3)

    image = Image.open(args.image).convert("RGB")
    image_np = np.array(image)
    metrics["input"] = {"size": list(image.size), "mode": image.mode, "array_shape": list(image_np.shape), "background_corner_rgb": [int(x) for x in image_np[0, 0, :3]]}

    t1 = time.time()
    with torch.no_grad():
        scene_codes = model([image], device=device)
    metrics["stages"]["inference_s"] = round(time.time() - t1, 3)
    metrics["scene_codes"] = {"shape": list(scene_codes.shape), "dtype": str(scene_codes.dtype), "device": str(scene_codes.device)}

    t2 = time.time()
    meshes = model.extract_mesh(scene_codes, True, resolution=args.mc_resolution)
    metrics["stages"]["extract_mesh_s"] = round(time.time() - t2, 3)
    mesh = meshes[0]
    metrics["mesh_before_export"] = {
        "vertices": int(len(mesh.vertices)),
        "faces": int(len(mesh.faces)),
        "triangles": int(len(mesh.faces)),  # marching cubes output is all triangles
        "is_watertight": bool(mesh.is_watertight),
        "is_winding_consistent": bool(mesh.is_winding_consistent),
        "euler_number": int(mesh.euler_number),
        "components": int(len(mesh.split(only_watertight=False))) if len(mesh.vertices) < 500000 else None,
        "bounds": mesh.bounds.tolist() if mesh.bounds is not None else None,
        "extents": mesh.extents.tolist() if mesh.extents is not None else None,
        "has_vertex_colors": getattr(mesh.visual, "kind", None) == "vertex",
        "visual_kind": getattr(mesh.visual, "kind", None),
        "uv": None,
    }
    # Detect UV map presence on trimesh (TripoSR does not produce UVs by default).
    try:
        uv = mesh.visual.uv
        metrics["mesh_before_export"]["uv"] = {"present": uv is not None, "count": int(len(uv)) if uv is not None else 0}
    except Exception as exc:
        metrics["mesh_before_export"]["uv"] = {"present": False, "error": repr(exc)}

    t3 = time.time()
    obj_path = out_dir / "triposr_mesh.obj"
    mesh.export(str(obj_path))
    glb_path = out_dir / "triposr_mesh.glb"
    try:
        mesh.export(str(glb_path))
    except Exception as exc:
        metrics["outputs"]["glb_error"] = repr(exc)
    metrics["stages"]["export_s"] = round(time.time() - t3, 3)

    for label, p in [("obj", obj_path), ("glb", glb_path)]:
        if p.is_file():
            import hashlib

            h = hashlib.sha256()
            with p.open("rb") as f:
                for c in iter(lambda: f.read(1 << 20), b""):
                    h.update(c)
            metrics["outputs"][label] = {"path": str(p), "bytes": p.stat().st_size, "sha256": h.hexdigest()}

    if args.render_views > 0:
        try:
            t4 = time.time()
            with torch.no_grad():
                renders = model.render(scene_codes, n_views=args.render_views, return_type="pil", height=256, width=256)
            frames = renders[0]
            sheet = Image.new("RGB", (256 * len(frames), 256), (30, 34, 38))
            for i, im in enumerate(frames):
                sheet.paste(im, (256 * i, 0))
            preview_path = out_dir / "triposr_render_views.png"
            sheet.save(preview_path)
            metrics["stages"]["render_views_s"] = round(time.time() - t4, 3)
            metrics["outputs"]["render_views"] = {"path": str(preview_path), "bytes": preview_path.stat().st_size, "size": [sheet.width, sheet.height], "views": args.render_views}
        except Exception as exc:
            metrics["render_views_error"] = repr(exc)

    metrics["peak_rss_bytes_macos"] = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    metrics["peak_rss_mb"] = round(metrics["peak_rss_bytes_macos"] / (1024 * 1024), 1)
    metrics["total_s"] = round(time.time() - t0, 3)
    metrics_path = out_dir / "triposr_metrics.json"
    metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print("TRIPOSR_LOCAL_OK " + json.dumps({"mesh_vertices": metrics["mesh_before_export"]["vertices"], "mesh_faces": metrics["mesh_before_export"]["faces"], "device": metrics["actual_device"], "inference_s": metrics["stages"]["inference_s"], "extract_s": metrics["stages"]["extract_mesh_s"], "total_s": metrics["total_s"], "peak_rss_mb": metrics["peak_rss_mb"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
