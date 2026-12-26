from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__, db
from .config import Settings, load_settings
from .environment import effective_tool_path, probe_environment
from .godot_verify import verify_glb
from .importer import ImportRejected, import_glb_bytes
from .pipeline import JobRunner, compact_inspection


def _settings(args: argparse.Namespace) -> Settings:
    return load_settings(
        workspace_root=args.workspace,
        db_path=args.db,
        blender_path=getattr(args, "blender", None),
        godot_path=getattr(args, "godot", None),
    )


def _print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def cmd_probe(args: argparse.Namespace) -> int:
    _print_json(probe_environment(_settings(args)))
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    settings = _settings(args)
    path = Path(args.glb).expanduser().resolve()
    if not path.is_file():
        print(f"文件不存在: {path}", file=sys.stderr)
        return 2
    try:
        result = import_glb_bytes(
            settings, path.read_bytes(), filename=path.name, name=args.name or path.stem,
            kind=args.kind, civilization=args.civilization, unit_type=args.unit_type,
            tags=[x.strip() for x in (args.tags or "").split(",") if x.strip()],
        )
    except ImportRejected as exc:
        print(json.dumps({"ok": False, "error": str(exc), "inspection": compact_inspection(exc.report) if exc.report else None}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    asset = result["asset"]
    _print_json({
        "ok": True,
        "deduplicated": result["deduplicated"],
        "asset_id": asset["id"],
        "name": asset["name"],
        "kind": asset["kind"],
        "source_version": "v0001",
        "inspection": compact_inspection(result["inspection"]),
    })
    return 0


def cmd_assets(args: argparse.Namespace) -> int:
    settings = _settings(args)
    db.init_db(settings)
    _print_json(db.list_assets(settings, args.query))
    return 0


def cmd_jobs(args: argparse.Namespace) -> int:
    settings = _settings(args)
    db.init_db(settings)
    _print_json(db.list_jobs(settings, state=args.state, asset_id=args.asset))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    settings = _settings(args)
    db.init_db(settings)
    asset = db.get_asset(settings, args.asset_id)
    if not asset:
        print(f"资产不存在: {args.asset_id}", file=sys.stderr)
        return 2
    job_type = args.type or ("static_export" if asset.get("kind") in {"building", "static", "environment"} else "rig")
    params: dict[str, Any] = {}
    if job_type == "rig":
        params["template_id"] = args.template
        params["auto_ground"] = not args.no_auto_ground
        if args.target_height is not None:
            params["target_height"] = args.target_height
    db.recover_interrupted_jobs(settings)
    job = db.create_job(settings, asset_id=args.asset_id, type=job_type, params=params)
    db.update_job(settings, job["id"], state="running", started_at=db.utc_now())
    runner = JobRunner(settings)
    runner._run(db.get_job(settings, job["id"]) or job)
    final = db.get_job(settings, job["id"]) or {}
    _print_json({"ok": final.get("state") == "passed", "job_id": final.get("id"), "state": final.get("state"), "error": final.get("error_message"), "result": final.get("result")})
    return 0 if final.get("state") == "passed" else 1


def cmd_status(args: argparse.Namespace) -> int:
    settings = _settings(args)
    db.init_db(settings)
    job = db.get_job(settings, args.job_id)
    if not job:
        print(f"任务不存在: {args.job_id}", file=sys.stderr)
        return 2
    job["events"] = db.job_events(settings, args.job_id)
    _print_json(job)
    return 0


def cmd_verify_godot(args: argparse.Namespace) -> int:
    settings = _settings(args)
    report = verify_glb(
        godot_path=effective_tool_path(settings, "godot_path"), glb_path=args.glb, out_dir=args.out,
        mode=args.mode, expected_bones=args.bones, expected_action=args.action,
        require_bend=(args.mode == "rig" and not args.no_bend_check),
    )
    _print_json({"ok": report.get("ok"), "report": report})
    return 0 if report.get("ok") else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="warfire-asset-studio", description="Warfire Asset Studio V1.0 独立 CLI（免费本地路线）")
    parser.add_argument("--version", action="version", version=f"Warfire Asset Studio {__version__}")
    parser.add_argument("--workspace", type=Path, default=None, help="本地工作区（默认 build/warfire_asset_studio_workspace）")
    parser.add_argument("--db", type=Path, default=None, help="SQLite 文件路径")
    parser.add_argument("--blender", default=None, help="Blender 可执行文件路径")
    parser.add_argument("--godot", default=None, help="Godot 可执行文件路径")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("probe", help="只读检测本地工具与环境")
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser("import", help="导入 GLB（原件只读、检查并登记 v0001）")
    p.add_argument("glb")
    p.add_argument("--name", default=None)
    p.add_argument("--kind", default="humanoid")
    p.add_argument("--civilization", default=None)
    p.add_argument("--unit-type", default=None)
    p.add_argument("--tags", default="")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("assets", help="列出资产")
    p.add_argument("--query", default=None)
    p.set_defaults(func=cmd_assets)

    p = sub.add_parser("jobs", help="列出任务")
    p.add_argument("--state", default=None)
    p.add_argument("--asset", default=None)
    p.set_defaults(func=cmd_jobs)

    p = sub.add_parser("run", help="执行检查/绑定/静态导出")
    p.add_argument("asset_id")
    p.add_argument("--type", choices=["inspect", "rig", "static_export"], default=None)
    p.add_argument("--template", default="standard_humanoid_18")
    p.add_argument("--target-height", type=float, default=None)
    p.add_argument("--no-auto-ground", action="store_true")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("status", help="查看任务状态与事件")
    p.add_argument("job_id")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("verify-godot", help="用 Godot 4.8 headless 验证 GLB")
    p.add_argument("glb")
    p.add_argument("--mode", choices=["rig", "static"], default="rig")
    p.add_argument("--out", type=Path, default=Path("build/warfire_asset_studio_cli_verify"))
    p.add_argument("--bones", type=int, default=18)
    p.add_argument("--action", default="elbow_test")
    p.add_argument("--no-bend-check", action="store_true")
    p.set_defaults(func=cmd_verify_godot)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
