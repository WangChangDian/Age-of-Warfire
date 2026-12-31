"""Extract an exact rest record from an editable Blender source file.

This is an artifact-recovery fallback only.  The GLB node transforms, hierarchy
and inverse bind matrices remain authoritative and are cross-checked by the
pipeline before the recovered record is accepted.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True

import bpy

HERE = Path(__file__).resolve().parent
BACKEND_DIR = HERE.parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _load_bone_edit_helpers():
    spec = importlib.util.spec_from_file_location("was_bone_edit_helpers", HERE / "bone_edit.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载 bone_edit.py 辅助函数")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_args() -> Path:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    if len(args) != 2 or args[0] != "--config":
        raise SystemExit("usage: blender -b --python extract_rest_record.py -- --config <json>")
    return Path(args[1]).resolve()


def main() -> int:
    config_path = parse_args()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    report_path = Path(cfg["report_json"]).resolve()
    report: dict[str, object] = {"ok": False, "tool": "blender_extract_rest_record", "blender_version": bpy.app.version_string}
    try:
        blend = Path(cfg["blend"]).resolve()
        if not blend.is_file():
            raise RuntimeError(f"editable.blend 不存在: {blend}")
        helpers = _load_bone_edit_helpers()
        bpy.ops.wm.open_mainfile(filepath=str(blend))
        arm = helpers.choose_armature()
        template = cfg.get("template") if isinstance(cfg.get("template"), dict) else {}
        topology = template.get("joint_topology") if isinstance(template.get("joint_topology"), dict) else {}
        connection_hints = cfg.get("connection_hints") or topology.get("connections") or {}
        if not isinstance(connection_hints, dict):
            connection_hints = {}
        embedded = helpers._parse_embedded_rest(arm)
        if isinstance(embedded, dict) and embedded.get("schema_version") == 2:
            helpers._validate_record_against_armature(arm, embedded)
            record = embedded
            source = "editable_blend_embedded_v2"
            estimated = bool(embedded.get("estimated"))
        else:
            legacy_v1 = embedded if isinstance(embedded, dict) and embedded.get("schema_version") == 1 else None
            record = helpers._record_from_armature(
                arm,
                legacy_v1=legacy_v1,
                connection_hints=connection_hints,
                template_id=cfg.get("template_id") or template.get("id"),
                template_version=cfg.get("template_version") or template.get("version"),
                provenance="editable_blend_unverified",
                source_sha256=str(cfg.get("source_sha256") or "") or None,
            )
            record["estimated"] = True
            record["provenance"] = "editable_blend_unverified"
            helpers.refresh_record_hashes(record)
            helpers._validate_record_against_armature(arm, record)
            source = "editable_blend_rest_bones_unverified"
            estimated = True
        report.update({
            "ok": True,
            "blend": str(blend),
            "armature": arm.name,
            "source": source,
            "estimated": estimated,
            "rest_record": record,
            "rest_record_sha256": helpers.record_sha256(record),
        })
    except Exception as exc:  # noqa: BLE001
        report.update({"ok": False, "error": str(exc), "traceback": traceback.format_exc()[-3000:]})
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WAS_EXTRACT_REST_" + ("OK" if report.get("ok") else "FAIL"), flush=True)
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
