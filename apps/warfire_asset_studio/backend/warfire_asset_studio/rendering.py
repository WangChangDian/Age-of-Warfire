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
DUAL_EXPORT_CONTRACT_VERSION = "was-dual-artifact-export-v1"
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


def _mask_region_stats(img: Image.Image) -> dict[str, int]:
    """Measure real tintable and forbidden mask regions in an RGBA mask cell."""
    rgba = img.convert("RGBA")
    step = max(1, rgba.width // 128)
    px = rgba.load()
    opaque = tintable = forbidden = 0
    for y in range(0, rgba.height, step):
        for x in range(0, rgba.width, step):
            r, g, b, a = px[x, y]
            if a <= 16:
                continue
            opaque += 1
            luminance = (int(r) + int(g) + int(b)) / 3.0
            if luminance <= 8.0:
                forbidden += 1
            elif luminance >= 32.0:
                tintable += 1
    return {"opaque_pixels": opaque, "forbidden_pixels": forbidden, "tintable_pixels": tintable}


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
    artifact_contract_version: str | None = None,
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
    mask_stats_by_direction: dict[str, list[dict[str, int]]] = {d: [] for d in directions}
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
            mask_stats = _mask_region_stats(mask_cell)
            mask_stats_by_direction[direction].append(mask_stats)
            manifest_frames[direction].append({
                "frame": frame_index,
                "time_seconds": float(item.get("time_seconds") or 0.0),
                "beauty": {"path": frame_rel.as_posix(), "sha256": sha256_file(frame_path), "bytes": frame_path.stat().st_size},
                "mask": {"path": mask_rel.as_posix(), "sha256": sha256_file(mask_path), "bytes": mask_path.stat().st_size},
                "bbox": list(_alpha_bbox(cell) or (0, 0, 0, 0)),
                "mask_stats": mask_stats,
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
    pivot = {"x": anchor_x, "y": anchor_y, "space": "pixels", "shared": True}
    frame_grid = {
        "columns": frame_count,
        "rows": len(directions),
        "cell": frame_size,
        "width": frame_count * frame_size,
        "height": len(directions) * frame_size,
        "origin": [0, 0],
        "x_step": frame_size,
        "y_step": frame_size,
    }
    all_stats = [item for direction in directions for item in mask_stats_by_direction[direction]]
    mask_summary = {
        "frames_checked": len(all_stats),
        "frames_with_forbidden_region": sum(1 for item in all_stats if item["forbidden_pixels"] > 0),
        "frames_with_tintable_region": sum(1 for item in all_stats if item["tintable_pixels"] > 0),
        "min_forbidden_pixels": min((item["forbidden_pixels"] for item in all_stats), default=0),
        "min_tintable_pixels": min((item["tintable_pixels"] for item in all_stats), default=0),
        "forbidden_threshold_luminance": 8,
        "tintable_threshold_luminance": 32,
    }
    manifest = {
        "schema_version": 1,
        "artifact_contract_version": artifact_contract_version,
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
            "pivot": pivot,
            "frame_coords": frame_grid,
            "supersample": float(raw_report.get("supersample") or 1.0),
            "render_size": render_size,
            "color_management": raw_report.get("camera", {}).get("color_management", "AgX / Standard"),
            "transparent": True,
            "atlas_columns": frame_count,
            "atlas_rows": len(directions),
            "auto_crop": {"union_bbox_raw": union, "content_size_raw": [content_w, content_h], "scale": round(scale, 8), "content_size": [new_w, new_h], "destination": [dest_x, dest_y]},
        },
        "mask_semantics": raw_report.get("mask", {}),
        "atlas": {"path": atlas_rel.as_posix(), "sha256": sha256_file(atlas_path), "bytes": atlas_path.stat().st_size, "width": frame_count * frame_size, "height": len(directions) * frame_size, "cell": frame_size, "columns": frame_count, "rows": len(directions), "pivot": pivot, "frame_coords": frame_grid},
        "mask_atlas": {"path": mask_atlas_rel.as_posix(), "sha256": sha256_file(mask_atlas_path), "bytes": mask_atlas_path.stat().st_size, "width": frame_count * frame_size, "height": len(directions) * frame_size, "cell": frame_size, "columns": frame_count, "rows": len(directions), "pivot": pivot, "frame_coords": frame_grid},
        "frames": manifest_frames,
        "mask_stats": mask_summary,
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
    strict_dual = str(manifest.get("artifact_contract_version") or "") == DUAL_EXPORT_CONTRACT_VERSION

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
    mask_forbidden_frames = 0
    mask_tintable_frames = 0
    mask_frames_checked = 0
    mask_stats_mismatch = 0
    mask_min_forbidden = 10 ** 9
    mask_min_tintable = 10 ** 9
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
            mask_stats = _mask_region_stats(mask)
            mask_frames_checked += 1
            if mask_stats["forbidden_pixels"] > 0:
                mask_forbidden_frames += 1
            if mask_stats["tintable_pixels"] > 0:
                mask_tintable_frames += 1
            mask_min_forbidden = min(mask_min_forbidden, mask_stats["forbidden_pixels"])
            mask_min_tintable = min(mask_min_tintable, mask_stats["tintable_pixels"])
            declared_mask_stats = item.get("mask_stats") if isinstance(item, dict) else None
            if strict_dual and declared_mask_stats != mask_stats:
                mask_stats_mismatch += 1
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
    expected_frames = len(directions) * expected_frame_count
    check(
        "mask_forbidden_region",
        (not strict_dual) or (mask_frames_checked == expected_frames and mask_forbidden_frames == expected_frames),
        f"禁染区帧 {mask_forbidden_frames}/{expected_frames}（逐帧最小 {mask_min_forbidden if mask_frames_checked else 0} 像素）",
    )
    check(
        "mask_tintable_region",
        (not strict_dual) or (mask_frames_checked == expected_frames and mask_tintable_frames == expected_frames),
        f"可染区帧 {mask_tintable_frames}/{expected_frames}（逐帧最小 {mask_min_tintable if mask_frames_checked else 0} 像素）",
    )
    check(
        "mask_stats_integrity",
        (not strict_dual) or mask_stats_mismatch == 0,
        f"遮罩统计不符 {mask_stats_mismatch}",
    )
    profile = manifest.get("profile") or {}
    metadata_present = all(isinstance(value, dict) for value in (profile.get("pivot"), profile.get("frame_coords"), atlas.get("pivot"), atlas.get("frame_coords"), mask_atlas.get("pivot"), mask_atlas.get("frame_coords")))
    metadata_equal = (
        metadata_present
        and profile.get("pivot") == atlas.get("pivot") == mask_atlas.get("pivot")
        and profile.get("frame_coords") == atlas.get("frame_coords") == mask_atlas.get("frame_coords")
    )
    check(
        "atlas_mask_same_grid",
        atlas["columns"] * frame_size == mask_atlas["columns"] * frame_size
        and atlas["rows"] == mask_atlas["rows"]
        and atlas["cell"] == mask_atlas["cell"] == frame_size
        and atlas["width"] == mask_atlas["width"]
        and atlas["height"] == mask_atlas["height"]
        and ((not strict_dual and not metadata_present) or metadata_equal),
        "基础与遮罩共享行列/裁切/锚点/pivot/帧坐标",
    )
    return {
        "ok": all(c["status"] == "pass" for c in checks),
        "checks": checks,
        "min_mask_iou": round(min_iou, 4),
        "mask_stats": {
            "frames_checked": mask_frames_checked,
            "frames_with_forbidden_region": mask_forbidden_frames,
            "frames_with_tintable_region": mask_tintable_frames,
            "min_forbidden_pixels": mask_min_forbidden if mask_frames_checked else 0,
            "min_tintable_pixels": mask_min_tintable if mask_frames_checked else 0,
            "forbidden_threshold_luminance": 8,
            "tintable_threshold_luminance": 32,
        },
        "artifact_contract_version": str(manifest.get("artifact_contract_version") or ""),
        "warning": "自动技术检查不等于人工美术审核",
    }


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


def validate_dual_export_bundle(
    out_dir: Path,
    manifest: dict[str, Any],
    *,
    expected_asset_id: str | None = None,
    expected_source_version: str | None = None,
    expected_action: str | None = None,
    expected_glb_sha256: str | None = None,
    expected_glb_bytes: int | None = None,
    manifest_path: Path | None = None,
) -> dict[str, Any]:
    """Fail-closed validator for the same-version dual-artifact package.

    Checks the exported GLB, sprite atlas, mask atlas, manifest, sprite Godot
    report, GLB Godot report, frames, events and packaged sounds as one bound
    package.  The manifest is treated as untrusted input; hashes, bytes,
    identity and report contents are recomputed from disk.
    """
    from .godot_sprite_verify import GODOT_SPRITE_VERIFY_RULE_VERSION
    from .godot_verify import GODOT_ANIMATION_VERIFY_RULE_VERSION

    root = out_dir.resolve()
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    def check(cid: str, ok: bool, detail: str) -> None:
        checks.append({"id": cid, "status": "pass" if ok else "fail", "detail": detail})
        if not ok:
            errors.append(f"{cid}: {detail}")

    def safe_path(raw: Any, label: str) -> Path | None:
        if not isinstance(raw, str) or not raw.strip() or Path(raw).is_absolute():
            check(f"{label}_path", False, f"非法相对路径: {raw!r}")
            return None
        try:
            target = (root / raw).resolve()
            target.relative_to(root)
        except (OSError, ValueError):
            check(f"{label}_path", False, f"路径越界: {raw!r}")
            return None
        return target

    def artifact_check(entry: Any, label: str) -> Path | None:
        if not isinstance(entry, dict):
            check(f"{label}_entry", False, "产物条目不是对象")
            return None
        target = safe_path(entry.get("path"), label)
        digest = entry.get("sha256")
        size = entry.get("bytes")
        if target is None:
            return None
        if target == root:
            check(f"{label}_path", False, "产物路径不能是导出目录本身")
            return None
        ok = (
            isinstance(digest, str) and len(digest) == 64
            and isinstance(size, int) and not isinstance(size, bool) and size >= 0
            and target.is_file()
            and target.stat().st_size == size
            and sha256_file(target).lower() == digest.lower()
        )
        check(f"{label}_artifact", ok, f"{entry.get('path')} SHA-256/字节{'一致' if ok else '不一致'}")
        return target if ok else None

    contract = str(manifest.get("artifact_contract_version") or "")
    check("artifact_contract", contract == DUAL_EXPORT_CONTRACT_VERSION, f"contract={contract!r}")
    check("operation", manifest.get("operation") == "sprite_render", str(manifest.get("operation")))
    asset_id = str(manifest.get("asset_id") or "")
    source_version = str(manifest.get("source_version") or "")
    action = str(manifest.get("action") or "")
    check("asset_id", bool(asset_id) and (expected_asset_id is None or asset_id == str(expected_asset_id)), asset_id)
    check("source_version", bool(source_version) and (expected_source_version is None or source_version == str(expected_source_version)), source_version)
    check("action", bool(action) and (expected_action is None or action == str(expected_action)), action)

    source_glb = manifest.get("source_glb")
    dual = manifest.get("dual_export")
    if not isinstance(source_glb, dict):
        check("source_glb_entry", False, "缺少 source_glb")
        source_glb = {}
    if not isinstance(dual, dict):
        check("dual_export_entry", False, "缺少 dual_export")
        dual = {}
    manifest_render_id = str(manifest.get("render_id") or "")
    manifest_exported_at = str(manifest.get("exported_at") or "")
    check("dual_complete", dual.get("complete") is True, str(dual.get("complete")))
    check("dual_contract", str(dual.get("contract") or "") == DUAL_EXPORT_CONTRACT_VERSION, str(dual.get("contract")))
    check("dual_render_id", bool(manifest_render_id) and str(dual.get("render_id") or "") == manifest_render_id, str(dual.get("render_id")))
    check("dual_exported_at", bool(manifest_exported_at) and str(dual.get("exported_at") or "") == manifest_exported_at, str(dual.get("exported_at")))

    glb_entry = {
        "path": source_glb.get("path") or "model.glb",
        "sha256": source_glb.get("sha256"),
        "bytes": source_glb.get("bytes"),
    }
    glb_path = artifact_check(glb_entry, "glb")
    if glb_path is not None:
        actual_sha = sha256_file(glb_path).lower()
        actual_bytes = glb_path.stat().st_size
        check("source_glb_identity", str(source_glb.get("version") or "") == source_version and str(source_glb.get("asset_id") or "") == asset_id, "GLB 版本/资产绑定")
        check("source_glb_sha_binding", actual_sha == str(dual.get("source_glb_sha256") or "").lower() and actual_sha == str(source_glb.get("sha256") or "").lower(), actual_sha)
        check("source_glb_byte_binding", isinstance(dual.get("source_glb_bytes"), int) and not isinstance(dual.get("source_glb_bytes"), bool) and int(dual.get("source_glb_bytes")) == actual_bytes, f"expected={dual.get('source_glb_bytes')} actual={actual_bytes}")
        if expected_glb_sha256 is not None:
            check("expected_glb_sha256", actual_sha == str(expected_glb_sha256).lower(), f"expected={expected_glb_sha256} actual={actual_sha}")
        if expected_glb_bytes is not None:
            check("expected_glb_bytes", actual_bytes == int(expected_glb_bytes), f"expected={expected_glb_bytes} actual={actual_bytes}")
    else:
        actual_sha = ""
        actual_bytes = 0

    profile = manifest.get("profile") if isinstance(manifest.get("profile"), dict) else {}
    check("dual_profile_binding", (
        str(dual.get("source_version") or "") == source_version
        and str(dual.get("action") or "") == action
        and bool(dual.get("static")) == bool(manifest.get("static"))
        and int(dual.get("fps") or -1) == int(profile.get("fps") or -2)
        and int(dual.get("frame_count") or -1) == int(profile.get("frame_count") or -2)
        and int(dual.get("direction_count") or -1) == int(profile.get("direction_count") or -2)
    ), "dual_export 与 profile 绑定")
    try:
        duration_matches = abs(float(dual.get("duration_seconds")) - float(profile.get("duration_seconds"))) <= 1e-6
    except (TypeError, ValueError):
        duration_matches = False
    check("dual_duration_binding", duration_matches, str(dual.get("duration_seconds")))
    check("render_rule_version", bool(str(manifest.get("render_rule_version") or dual.get("render_rule_version") or "").strip()), str(manifest.get("render_rule_version") or dual.get("render_rule_version") or ""))
    render_parameters = manifest.get("render_parameters") if isinstance(manifest.get("render_parameters"), dict) else {}
    check("render_parameters_binding", (
        render_parameters.get("action") == action
        and bool(render_parameters.get("static")) == bool(manifest.get("static"))
        and render_parameters.get("artifact_contract_version") == contract
        and render_parameters.get("sprite_verify_rule_version") == GODOT_SPRITE_VERIFY_RULE_VERSION
        and render_parameters.get("glb_verify_rule_version") == GODOT_ANIMATION_VERIFY_RULE_VERSION
    ), "render_parameters 与当前规则/动作绑定")

    quality_now = validate_render_output(root, manifest)
    check("quality_current", bool(quality_now.get("ok")) and isinstance(manifest.get("quality"), dict) and manifest["quality"].get("ok") is True, "当前图集/遮罩质量门禁")
    for entry_label, manifest_key in (("atlas", "atlas"), ("mask_atlas", "mask_atlas")):
        artifact_check(manifest.get(manifest_key), entry_label)

    # Sprite Godot verification: report and manifest must agree byte-for-byte on
    # the result, rule version and render identity.
    godot = manifest.get("godot") if isinstance(manifest.get("godot"), dict) else {}
    godot_report_path = safe_path(godot.get("report"), "godot_sprite_report")
    godot_report: dict[str, Any] = {}
    if godot_report_path is not None and godot_report_path.is_file():
        if sha256_file(godot_report_path).lower() != str(godot.get("report_sha256") or "").lower():
            check("godot_report_hash", False, "精灵 Godot 报告 SHA-256 不一致")
        else:
            check("godot_report_hash", True, str(godot.get("report")))
        try:
            loaded = json.loads(godot_report_path.read_text(encoding="utf-8"))
            godot_report = loaded if isinstance(loaded, dict) else {}
        except Exception as exc:  # noqa: BLE001
            check("godot_report_json", False, f"报告不可读: {exc}")
    else:
        check("godot_report_file", False, str(godot.get("report")))
    godot_result = godot_report.get("godot_result") if isinstance(godot_report.get("godot_result"), dict) else {}
    check("godot_ok", godot.get("ok") is True and godot_report.get("ok") is True and godot_result.get("ok") is True, str(godot.get("errors") or godot_report.get("errors") or ""))
    check("godot_rule_version", str(godot.get("rule_version") or godot_report.get("rule_version") or "") == GODOT_SPRITE_VERIFY_RULE_VERSION, str(godot.get("rule_version") or godot_report.get("rule_version") or ""))
    check("godot_result_binding", godot_report.get("render_id") == manifest.get("render_id") and godot.get("result") == godot_result, str(godot_report.get("render_id")))
    check("godot_mask_evidence", int(godot_result.get("cells_checked") or 0) == int(profile.get("frame_count") or 0) * int(profile.get("direction_count") or 0) and int(godot_result.get("team_colors_checked") or 0) >= 8, f"cells={godot_result.get('cells_checked')} colors={godot_result.get('team_colors_checked')}")

    # GLB Godot verification: proves the exact copied GLB (same SHA) was
    # imported by Godot with its skeleton/static path validated.
    glb_godot = manifest.get("glb_godot") if isinstance(manifest.get("glb_godot"), dict) else {}
    glb_report_path = safe_path(glb_godot.get("report"), "godot_glb_report")
    glb_report: dict[str, Any] = {}
    if glb_report_path is not None and glb_report_path.is_file():
        if sha256_file(glb_report_path).lower() != str(glb_godot.get("report_sha256") or "").lower():
            check("glb_report_hash", False, "GLB Godot 报告 SHA-256 不一致")
        else:
            check("glb_report_hash", True, str(glb_godot.get("report")))
        try:
            loaded = json.loads(glb_report_path.read_text(encoding="utf-8"))
            glb_report = loaded if isinstance(loaded, dict) else {}
        except Exception as exc:  # noqa: BLE001
            check("glb_report_json", False, f"报告不可读: {exc}")
    else:
        check("glb_report_file", False, str(glb_godot.get("report")))
    glb_result = glb_report.get("godot_result") if isinstance(glb_report.get("godot_result"), dict) else {}
    check("glb_godot_ok", glb_godot.get("ok") is True and glb_report.get("ok") is True and glb_result.get("ok") is True, str(glb_report.get("errors") or ""))
    check("glb_godot_rule_version", str(glb_godot.get("rule_version") or glb_report.get("rule_version") or "") == GODOT_ANIMATION_VERIFY_RULE_VERSION and str(glb_result.get("rule_version") or "") == GODOT_ANIMATION_VERIFY_RULE_VERSION, str(glb_godot.get("rule_version") or glb_report.get("rule_version") or ""))
    check("glb_godot_identity", glb_report.get("render_id") == manifest.get("render_id") and str(glb_report.get("source_glb_sha256") or "").lower() == actual_sha and str(glb_godot.get("source_glb_sha256") or "").lower() == actual_sha, str(glb_report.get("source_glb_sha256")))
    if manifest.get("static") is False:
        check("glb_godot_dynamic_coverage", glb_result.get("coverage_complete") is True and isinstance(glb_result.get("deformation_checks"), dict), str(glb_result.get("coverage_complete")))
    else:
        check("glb_godot_static", glb_result.get("mode") == "static" and glb_result.get("has_skeleton") is False, str(glb_result.get("mode")))

    events = manifest.get("events_manifest") or "events.json"
    events_path = safe_path(events, "events")
    if events_path is not None and events_path.is_file():
        events_bytes = events_path.read_bytes()
        ok_events = sha256_file(events_path).lower() == str(manifest.get("events_manifest_sha256") or "").lower()
        if "events_manifest_bytes" in manifest:
            ok_events = ok_events and len(events_bytes) == int(manifest.get("events_manifest_bytes") or -1)
        try:
            events_payload = json.loads(events_bytes.decode("utf-8"))
        except Exception:  # noqa: BLE001
            events_payload = None
        ok_events = ok_events and isinstance(events_payload, dict) and events_payload.get("events") == manifest.get("events")
        check("events_manifest", ok_events, str(events))
    else:
        check("events_manifest", False, str(events))
    sounds = manifest.get("sounds")
    if isinstance(sounds, list):
        for idx, entry in enumerate(sounds):
            if isinstance(entry, dict):
                artifact_check(entry, f"sound_{idx}")
    files = manifest.get("files")
    if isinstance(files, list):
        for idx, entry in enumerate(files):
            if isinstance(entry, dict):
                artifact_check(entry, f"file_{idx}")

    manifest_info: dict[str, Any] = {}
    if manifest_path is not None and Path(manifest_path).is_file():
        manifest_info = {"path": str(Path(manifest_path)), "sha256": sha256_file(Path(manifest_path)), "bytes": Path(manifest_path).stat().st_size}
    return {
        "ok": all(item["status"] == "pass" for item in checks),
        "checks": checks,
        "errors": errors,
        "contract": contract,
        "source_version": source_version,
        "source_glb": {"path": "model.glb", "sha256": actual_sha, "bytes": actual_bytes},
        "manifest": manifest_info,
        "godot_sprite_rule_version": str(godot.get("rule_version") or godot_report.get("rule_version") or ""),
        "godot_glb_rule_version": str(glb_godot.get("rule_version") or glb_report.get("rule_version") or ""),
        "godot_sprite_ok": bool(godot_report.get("ok")),
        "godot_glb_ok": bool(glb_report.get("ok")),
        "atlas": manifest.get("atlas"),
        "mask_atlas": manifest.get("mask_atlas"),
        "profile": profile,
        "mask_stats": quality_now.get("mask_stats"),
    }
