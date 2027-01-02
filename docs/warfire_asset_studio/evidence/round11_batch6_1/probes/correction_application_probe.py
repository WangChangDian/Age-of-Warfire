from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from warfire_asset_studio import skeleton_retarget
from warfire_asset_studio.glb_inspect import read_glb, sha256_file

OUT_DIR = Path(__file__).resolve().parent
SOURCE = Path(
    "/Users/wangchangdian/Desktop/gitee/Age-of-Warfire/WarfireAssetStudio/测试GLB模型/"
    "古埃及/士兵/Meshy_AI_textured_mesh_20261228_animate.glb"
)
PREVIEW = OUT_DIR / "artifacts" / "retarget_preview_v0002.glb"


def main() -> None:
    report = json.loads((OUT_DIR / "mapping_report.json").read_text(encoding="utf-8"))
    correction = report.get("correction") or {}
    rows = {}
    for label, path in (("source", SOURCE), ("preview", PREVIEW)):
        raw, doc, blob, _chunks = read_glb(path)
        skeleton = skeleton_retarget._Skeleton(doc)
        hips_node = report["roles"]["hips"]["node_index"]
        generated_channels = {}
        for animation in doc.get("animations", []) or []:
            name = str(animation.get("name") or "")
            if name.startswith("was_retarget_"):
                generated_channels[name] = dict(Counter(
                    str(channel.get("target", {}).get("path") or "")
                    for channel in animation.get("channels", []) or []
                ))
        rows[label] = {
            "file": str(path),
            "sha256": sha256_file(path),
            "bytes": len(raw),
            "mesh_y_bounds_m": list(skeleton_retarget._mesh_y_bounds(doc)),
            "hips_world_position_m": skeleton.position[hips_node],
            "scene_root_nodes": doc.get("scenes", [{}])[doc.get("scene", 0)].get("nodes", []),
            "root_node": (
                doc["nodes"][doc["scenes"][doc.get("scene", 0)]["nodes"][0]]
                if doc.get("scenes", [{}])[doc.get("scene", 0)].get("nodes") else {}
            ),
            "generated_channel_paths": generated_channels,
            "animations": [str(item.get("name") or "") for item in doc.get("animations", []) or []],
        }
    declared = {
        "target_height_m": correction.get("target_height_m"),
        "height_scale": correction.get("height_scale"),
        "declared_scaled_height_m": correction.get("scaled_height_m"),
        "declared_scaled_hip_height_m": correction.get("scaled_hip_height_m"),
        "ground_offset_m": correction.get("ground_offset_m"),
        "root_yaw_deg": correction.get("root_yaw_deg"),
    }
    source_bounds = rows["source"]["mesh_y_bounds_m"]
    preview_bounds = rows["preview"]["mesh_y_bounds_m"]
    source_hips = rows["source"]["hips_world_position_m"]
    preview_hips = rows["preview"]["hips_world_position_m"]
    out = {
        "declared_correction": declared,
        "source": rows["source"],
        "preview": rows["preview"],
        "measured": {
            "source_height_from_mesh_bounds_m": round(source_bounds[1] - source_bounds[0], 6),
            "preview_height_from_mesh_bounds_m": round(preview_bounds[1] - preview_bounds[0], 6),
            "height_scale_actually_applied_to_preview": round(
                (preview_bounds[1] - preview_bounds[0]) / (source_bounds[1] - source_bounds[0]), 6
            ),
            "preview_hips_y_m": round(float(preview_hips[1]), 6),
            "hips_y_change_m": round(float(preview_hips[1]) - float(source_hips[1]), 6),
        },
        "checks": {
            "declared_target_height_is_1_8": correction.get("target_height_m") == 1.8,
            "declared_scaled_height_is_1_8": correction.get("scaled_height_m") == 1.8,
            "preview_height_matches_declared_scaled_height": abs(
                (preview_bounds[1] - preview_bounds[0]) - float(correction.get("scaled_height_m") or 0)
            ) <= 0.005,
            "preview_scaled_from_source": abs(
                (preview_bounds[1] - preview_bounds[0]) / (source_bounds[1] - source_bounds[0]) - 1.0
            ) > 0.005,
            "preview_hips_scaled_to_declared": abs(
                float(preview_hips[1]) - float(correction.get("scaled_hip_height_m") or 0)
            ) <= 0.005,
            "new_clips_have_scale_or_translation_channels": any(
                any(path in {"scale", "translation"} for path in paths)
                for paths in rows["preview"]["generated_channel_paths"].values()
            ),
        },
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    (OUT_DIR / "correction_application_probe.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
