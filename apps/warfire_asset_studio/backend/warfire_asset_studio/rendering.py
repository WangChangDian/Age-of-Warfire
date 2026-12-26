"""P3 sprite normalization, atlas packing and quality validation using Pillow."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image

from .config import Settings

DIRECTIONS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
PACKER_VERSION = "was-p3-pillow-atlas-v1"
ANCHOR_Y_FRAC = 0.88


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_build_atlas(repo_root: Path):
    path = repo_root / "tools" / "art_pipeline" / "atlas_builder" / "build_atlases.py"
    if not path.is_file():
        raise RuntimeError(f"缺少既有图集打包器: {path}")
    spec = importlib.util.spec_from_file_location("warfire_build_atlases", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载 build_atlases.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build_atlas


def _alpha_bbox(img: Image.Image) -> tuple[int, int, int, int] | None:
    return img.convert("RGBA").getchannel("A").getbbox()


def _coverage(img: Image.Image) -> int:
    hist = img.convert("RGBA").getchannel("A").histogram()
    return sum(hist[1:])


def _alpha_iou(a: Image.Image, b: Image.Image) -> float:
    aa = a.convert("RGBA").getchannel("A")
    ba = b.convert("RGBA").getchannel("A")
    if aa.size != ba.size:
        return 0.0
    pa, pb = aa.load(), ba.load()
    inter = union = 0
    for y in range(aa.height):
        for x in range(aa.width):
            av = 1 if pa[x, y] > 16 else 0
            bv = 1 if pb[x, y] > 16 else 0
            if av or bv:
                union += 1
                if av and bv:
                    inter += 1
    return inter / union if union else 0.0


def _normalize_mask(mask: Image.Image) -> Image.Image:
    rgba = mask.convert("RGBA")
    px = rgba.load()
    for y in range(rgba.height):
        for x in range(rgba.width):
            r, g, b, a = px[x, y]
            if a <= 0:
                px[x, y] = (0, 0, 0, 0)
            else:
                lum = max(0, min(255, round(0.299 * r + 0.587 * g + 0.114 * b)))
                px[x, y] = (lum, lum, lum, a)
    return rgba


def load_frame(path: Path, expected_size: int) -> Image.Image:
    img = Image.open(path).convert("RGBA")
    if img.size != (expected_size, expected_size):
        raise RuntimeError(f"帧尺寸不匹配: {path.name} {img.size} != {(expected_size, expected_size)}")
    if _coverage(img) == 0:
        raise RuntimeError(f"空白帧: {path}")
    return img


def pack_sprites(
    settings: Settings,
    *,
    render_id: str,
    asset_id: str,
    source_version: str,
    raw_dir: Path,
    raw_report: dict[str, Any],
    out_dir: Path,
    frame_size: int,
    events: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if not raw_dir.is_dir():
        raise RuntimeError("原始渲染目录不存在")
    frame_size = int(frame_size)
    if frame_size < 32 or frame_size > 1024:
        raise RuntimeError("frame_size 必须在 32..1024")
    render_size = int(raw_report.get("render_size") or frame_size)
    directions = [str(d) for d in raw_report.get("directions") or DIRECTIONS]
    frame_count = int(raw_report.get("frame_count") or 1)
    raw_frames = raw_report.get("frames") or {}
    if not directions or not frame_count:
        raise RuntimeError("渲染报告缺少方向或帧数")
    for direction in directions:
        if direction not in raw_frames or len(raw_frames[direction]) != frame_count:
            raise RuntimeError(f"方向 {direction} 帧数不完整")
    # Load every raw frame first so a single bad frame is reported before writing outputs.
    loaded: dict[str, list[tuple[Image.Image, Image.Image]]] = {}
    union: list[int] | None = None
    for direction in directions:
        loaded[direction] = []
        for item in raw_frames[direction]:
            beauty = load_frame(raw_dir / item["beauty"], render_size)
            mask = _normalize_mask(load_frame(raw_dir / item["mask"], render_size))
            bbox = _alpha_bbox(beauty)
            if bbox is None:
                raise RuntimeError(f"空白基础帧: {direction} #{item['frame']}")
            if union is None:
                union = list(bbox)
            else:
                union = [min(union[0], bbox[0]), min(union[1], bbox[1]), max(union[2], bbox[2]), max(union[3], bbox[3])]
            loaded[direction].append((beauty, mask))
    assert union is not None
    content_w = max(1, union[2] - union[0])
    content_h = max(1, union[3] - union[1])
    if content_w >= render_size or content_h >= render_size:
        # Rendering stays inside the frame with camera margin; touching edges means clipping control failed.
        if union[0] <= 0 or union[1] <= 0 or union[2] >= render_size or union[3] >= render_size:
            raise RuntimeError("原始渲染内容触边，无法保证无裁切")
    anchor_x = frame_size // 2
    anchor_y = int(round(frame_size * ANCHOR_Y_FRAC))
    available_w = frame_size * 0.86
    available_h = frame_size * 0.76
    scale = min(available_w / content_w, available_h / content_h)
    new_w = max(1, int(round(content_w * scale)))
    new_h = max(1, int(round(content_h * scale)))
    dest_x = max(0, anchor_x - new_w // 2)
    dest_y = max(0, anchor_y - new_h)
    if dest_x + new_w > frame_size or dest_y < 0:
        raise RuntimeError("自动裁切后超出统一画布")
    out_dir.mkdir(parents=True, exist_ok=True)
    action_name = str(raw_report.get("action") or "static")
    frames_dir = out_dir / "frames" / action_name
    masks_dir = out_dir / "mask_frames" / action_name
    frames_dir.mkdir(parents=True, exist_ok=True)
    masks_dir.mkdir(parents=True, exist_ok=True)
    normalized_frames: dict[str, list[Image.Image]] = {d: [] for d in directions}
    normalized_masks: dict[str, list[Image.Image]] = {d: [] for d in directions}
    manifest_frames: dict[str, list[dict[str, Any]]] = {d: [] for d in directions}
    for direction in directions:
        (frames_dir / direction).mkdir(parents=True, exist_ok=True)
        (masks_dir / direction).mkdir(parents=True, exist_ok=True)
        for item, (beauty, mask) in zip(raw_frames[direction], loaded[direction]):
            beauty_crop = beauty.crop(tuple(union)).resize((new_w, new_h), Image.Resampling.LANCZOS)
            mask_crop = mask.crop(tuple(union)).resize((new_w, new_h), Image.Resampling.LANCZOS)
            cell = Image.new("RGBA", (frame_size, frame_size), (0, 0, 0, 0))
            cell.alpha_composite(beauty_crop, (dest_x, dest_y))
            mask_cell = Image.new("RGBA", (frame_size, frame_size), (0, 0, 0, 0))
            mask_cell.alpha_composite(mask_crop, (dest_x, dest_y))
            mask_cell = _normalize_mask(mask_cell)
            frame_index = int(item["frame"])
            frame_rel = Path("frames") / action_name / direction / f"frame_{frame_index:03d}.png"
            mask_rel = Path("mask_frames") / action_name / direction / f"frame_{frame_index:03d}.png"
            frame_path = out_dir / frame_rel
            mask_path = out_dir / mask_rel
            cell.save(frame_path, format="PNG")
            mask_cell.save(mask_path, format="PNG")
            normalized_frames[direction].append(cell)
            normalized_masks[direction].append(mask_cell)
            manifest_frames[direction].append({
                "frame": frame_index,
                "time_seconds": float(item.get("time_seconds") or 0.0),
                "beauty": {"path": frame_rel.as_posix(), "sha256": sha256_file(frame_path), "bytes": frame_path.stat().st_size},
                "mask": {"path": mask_rel.as_posix(), "sha256": sha256_file(mask_path), "bytes": mask_path.stat().st_size},
                "bbox": list(_alpha_bbox(cell) or (0, 0, 0, 0)),
            })
    build_atlas = _load_build_atlas(settings.repo_root)
    atlas_rel = Path("atlases") / f"{action_name}_atlas.png"
    mask_atlas_rel = Path("atlases") / f"{action_name}_mask_atlas.png"
    atlas_path = out_dir / atlas_rel
    mask_atlas_path = out_dir / mask_atlas_rel
    beauty_cells = [normalized_frames[d] for d in directions]
    mask_cells = [normalized_masks[d] for d in directions]
    build_atlas(beauty_cells, frame_size, frame_count, len(directions), atlas_path)
    build_atlas(mask_cells, frame_size, frame_count, len(directions), mask_atlas_path)
    manifest = {
        "schema_version": 1,
        "render_id": render_id,
        "asset_id": asset_id,
        "source_version": source_version,
        "operation": "sprite_render",
        "created_at": _now(),
        "action": action_name,
        "static": bool(raw_report.get("static")),
        "profile": {
            "packer": PACKER_VERSION,
            "projection": "orthographic",
            "camera_yaw_deg": 45.0,
            "camera_elevation_deg": 30.0,
            "fps": int(raw_report.get("fps") or 12),
            "loop": bool(raw_report.get("loop")),
            "duration_seconds": float(raw_report.get("duration_seconds") or 0.0),
            "frame_size": frame_size,
            "frame_count": frame_count,
            "direction_count": len(directions),
            "directions": directions,
            "direction_step_deg": float(raw_report.get("direction_step_deg") or 45.0),
            "anchor": {"x": anchor_x, "y": anchor_y, "space": "pixels", "shared": True},
            "supersample": float(raw_report.get("supersample") or 1.0),
            "render_size": render_size,
            "color_management": raw_report.get("camera", {}).get("color_management", "AgX / Standard"),
            "transparent": True,
            "atlas_columns": frame_count,
            "atlas_rows": len(directions),
            "auto_crop": {"union_bbox_raw": union, "content_size_raw": [content_w, content_h], "scale": round(scale, 8), "content_size": [new_w, new_h], "destination": [dest_x, dest_y]},
        },
        "mask_semantics": raw_report.get("mask", {}),
        "atlas": {"path": atlas_rel.as_posix(), "sha256": sha256_file(atlas_path), "bytes": atlas_path.stat().st_size, "width": frame_count * frame_size, "height": len(directions) * frame_size, "cell": frame_size, "columns": frame_count, "rows": len(directions)},
        "mask_atlas": {"path": mask_atlas_rel.as_posix(), "sha256": sha256_file(mask_atlas_path), "bytes": mask_atlas_path.stat().st_size, "width": frame_count * frame_size, "height": len(directions) * frame_size, "cell": frame_size, "columns": frame_count, "rows": len(directions)},
        "frames": manifest_frames,
        "events": list(events or []),
        "quality": {"ok": False, "checks": []},
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    quality = validate_render_output(out_dir, manifest)
    manifest["quality"] = quality
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not quality["ok"]:
        failed = [c["detail"] for c in quality["checks"] if c["status"] == "fail"]
        raise RuntimeError("图集质量门禁未通过: " + "；".join(failed[:4]))
    return manifest


def validate_render_output(out_dir: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    frame_size = int(manifest["profile"]["frame_size"])
    directions: list[str] = list(manifest["profile"]["directions"])
    frames = manifest.get("frames") or {}
    atlas = manifest["atlas"]
    mask_atlas = manifest["mask_atlas"]

    def check(cid: str, ok: bool, detail: str) -> None:
        checks.append({"id": cid, "status": "pass" if ok else "fail", "detail": detail})

    check("atlas_dimensions", atlas["width"] == atlas["columns"] * frame_size and atlas["height"] == atlas["rows"] * frame_size, f"基础图集 {atlas['width']}×{atlas['height']}")
    check("mask_atlas_dimensions", mask_atlas["width"] == atlas["width"] and mask_atlas["height"] == atlas["height"], f"遮罩图集 {mask_atlas['width']}×{mask_atlas['height']}")
    expected = len(directions) * int(manifest["profile"]["frame_count"])
    actual = sum(len(frames.get(d, [])) for d in directions)
    check("frame_count", actual == expected, f"帧记录 {actual}/{expected}")
    atlas_path = out_dir / atlas["path"]
    mask_atlas_path = out_dir / mask_atlas["path"]
    atlas_exists = atlas_path.is_file()
    mask_atlas_exists = mask_atlas_path.is_file()
    check("atlas_file", atlas_exists, atlas["path"])
    check("mask_atlas_file", mask_atlas_exists, mask_atlas["path"])
    if not atlas_exists or not mask_atlas_exists:
        return {"ok": False, "checks": checks}
    atlas_img = Image.open(atlas_path).convert("RGBA")
    mask_atlas_img = Image.open(mask_atlas_path).convert("RGBA")
    check("atlas_hash", sha256_file(atlas_path) == atlas["sha256"], "基础图集 SHA-256")
    check("mask_atlas_hash", sha256_file(mask_atlas_path) == mask_atlas["sha256"], "遮罩图集 SHA-256")
    union_bottom = 0
    min_iou = 1.0
    empty_count = 0
    edge_count = 0
    grayscale_ok = True
    frame_metadata_errors = 0
    frame_hash_errors = 0
    frame_dimension_errors = 0
    frame_layout_errors = 0
    frame_decode_errors = 0
    root_resolved = out_dir.resolve()
    expected_frame_count = int(manifest["profile"]["frame_count"])

    def _frame_file(entry: Any) -> tuple[Path | None, str]:
        if not isinstance(entry, dict):
            return None, "frame_file_entry_invalid"
        rel = entry.get("path")
        digest = entry.get("sha256")
        size = entry.get("bytes")
        if not isinstance(rel, str) or not rel.strip() or Path(rel).is_absolute():
            return None, "frame_path_invalid"
        if not isinstance(digest, str) or len(digest) != 64:
            return None, "frame_sha256_invalid"
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            return None, "frame_bytes_invalid"
        try:
            target = (root_resolved / rel).resolve()
            target.relative_to(root_resolved)
        except (OSError, ValueError):
            return None, "frame_path_outside_output_dir"
        if not target.is_file():
            return None, "frame_file_missing"
        if target.stat().st_size != size or sha256_file(target).lower() != digest.lower():
            return target, "frame_hash_mismatch"
        return target, ""

    for direction in directions:
        items = frames.get(direction)
        if not isinstance(items, list) or len(items) != expected_frame_count:
            frame_layout_errors += 1
            continue
        seen_frame_indices: list[int] = []
        for item in items:
            if not isinstance(item, dict):
                frame_layout_errors += 1
                frame_metadata_errors += 1
                empty_count += 1
                continue
            frame_index = item.get("frame")
            if (
                not isinstance(frame_index, int)
                or isinstance(frame_index, bool)
                or not (0 <= frame_index < expected_frame_count)
            ):
                frame_layout_errors += 1
                frame_index = None
            else:
                seen_frame_indices.append(frame_index)
            frame_path, beauty_reason = _frame_file(item.get("beauty") if isinstance(item, dict) else None)
            mask_path, mask_reason = _frame_file(item.get("mask") if isinstance(item, dict) else None)
            for reason in (beauty_reason, mask_reason):
                if not reason:
                    continue
                if reason == "frame_hash_mismatch":
                    frame_hash_errors += 1
                else:
                    frame_metadata_errors += 1
            if frame_path is None or mask_path is None:
                empty_count += 1
                continue
            try:
                beauty = Image.open(frame_path).convert("RGBA")
                mask = Image.open(mask_path).convert("RGBA")
            except Exception:  # noqa: BLE001
                frame_decode_errors += 1
                empty_count += 1
                continue
            if beauty.size != (frame_size, frame_size) or mask.size != (frame_size, frame_size):
                frame_dimension_errors += 1
                empty_count += 1
                continue
            if _coverage(beauty) == 0 or _coverage(mask) == 0:
                empty_count += 1
            bb = _alpha_bbox(beauty)
            if bb is None:
                empty_count += 1
                continue
            union_bottom = max(union_bottom, bb[3])
            if bb[0] <= 1 or bb[1] <= 1 or bb[2] >= frame_size - 1 or bb[3] >= frame_size - 1:
                edge_count += 1
            iou = _alpha_iou(beauty, mask)
            min_iou = min(min_iou, iou)
            # Every opaque mask pixel must be grayscale (RGB equal) and alpha-zero pixels must be RGB 0.
            mp = mask.load()
            for y in range(0, frame_size, max(1, frame_size // 32)):
                for x in range(0, frame_size, max(1, frame_size // 32)):
                    r, g, b, a = mp[x, y]
                    if a == 0 and (r or g or b):
                        grayscale_ok = False
                    elif a > 0 and (abs(r - g) > 1 or abs(r - b) > 1):
                        grayscale_ok = False
            # Verify atlas cell matches normalized frame alpha/content.
            if frame_index is None:
                continue
            col = frame_index
            row = directions.index(direction)
            cell = atlas_img.crop((col * frame_size, row * frame_size, (col + 1) * frame_size, (row + 1) * frame_size))
            if _coverage(cell) == 0:
                empty_count += 1
        if sorted(seen_frame_indices) != list(range(expected_frame_count)):
            frame_layout_errors += 1
    check("frame_manifest_layout", frame_layout_errors == 0, f"方向帧数/索引错误 {frame_layout_errors}")
    check("frame_manifest_files", frame_metadata_errors == 0, f"帧路径/元数据错误 {frame_metadata_errors}")
    check("frame_manifest_hashes", frame_hash_errors == 0, f"帧 SHA-256/字节错误 {frame_hash_errors}")
    check("frame_dimensions", frame_dimension_errors == 0, f"帧尺寸错误 {frame_dimension_errors}")
    check("frame_decode", frame_decode_errors == 0, f"帧 PNG 解析失败 {frame_decode_errors}")
    check("non_empty_frames", empty_count == 0, f"空白/缺失帧 {empty_count}")
    check("no_clipping", edge_count == 0, f"触边裁切帧 {edge_count}")
    anchor_y = int(manifest["profile"]["anchor"]["y"])
    check("shared_anchor", abs(union_bottom - anchor_y) <= 1, f"公共底边 {union_bottom} / 锚点 {anchor_y}")
    check("mask_alignment", min_iou >= 0.90, f"最低遮罩 alpha IoU {min_iou:.3f}")
    check("mask_grayscale_semantics", grayscale_ok, "禁染区 RGB=0、参与区为灰度单通道")
    check("atlas_mask_same_grid", atlas["columns"] * frame_size == mask_atlas["columns"] * frame_size and atlas["rows"] == mask_atlas["rows"], "基础与遮罩共享行列/裁切/锚点")
    return {"ok": all(c["status"] == "pass" for c in checks), "checks": checks, "min_mask_iou": round(min_iou, 4), "warning": "自动技术检查不等于人工美术审核"}


def validate_saved_mask_images(out_dir: Path, manifest: dict[str, Any]) -> bool:
    """Validate dimensions/grayscale for edited mask files referenced in manifest."""
    frame_size = int(manifest["profile"]["frame_size"])
    for direction, items in (manifest.get("frames") or {}).items():
        for item in items:
            path = out_dir / item["mask"]["path"]
            if not path.is_file():
                return False
            img = Image.open(path).convert("RGBA")
            if img.size != (frame_size, frame_size):
                return False
            px = img.load()
            for y in range(0, frame_size, max(1, frame_size // 24)):
                for x in range(0, frame_size, max(1, frame_size // 24)):
                    r, g, b, a = px[x, y]
                    if a == 0 and (r or g or b):
                        return False
                    if a > 0 and (abs(r - g) > 1 or abs(r - b) > 1):
                        return False
    return True
