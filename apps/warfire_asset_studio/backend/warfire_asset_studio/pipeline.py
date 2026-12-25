from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import db
from .config import Settings
from .glb_inspect import inspect_glb, sha256_file
from .godot_verify import verify_glb
from .templates import load_templates, template_by_id

TOOLCHAIN_SIGNATURE = "was-p1-blender53-godot48"
WAIT_SECONDS = 0.15


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _safe_file(path: str | Path) -> Path:
    candidate = Path(path).resolve()
    if not candidate.exists():
        raise FileNotFoundError(f"任务输出不存在: {candidate}")
    return candidate


def normalize_params(params: dict[str, Any]) -> dict[str, Any]:
    result = dict(params or {})
    result.setdefault("template_id", "standard_humanoid_18")
    result.setdefault("auto_ground", True)
    result.setdefault("target_height", None)
    result.setdefault("actions", ["elbow_test"])
    result.pop("source_version", None)
    return result


def make_cache_key(operation: str, source_sha256: str, params: dict[str, Any]) -> str:
    payload = {
        "operation": operation,
        "source_sha256": source_sha256,
        "params": normalize_params(params),
        "toolchain": TOOLCHAIN_SIGNATURE,
    }
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def compact_inspection(report: dict[str, Any]) -> dict[str, Any]:
    return {
        "ok": bool(report.get("ok")),
        "sha256": report.get("sha256"),
        "bytes": report.get("bytes"),
        "summary": report.get("summary", {}),
        "bounds": report.get("bounds", {}),
        "topology": report.get("topology", {}),
        "normals": report.get("normals", {}),
        "materials": report.get("materials", {}),
        "rig": report.get("rig", {}),
        "animations": report.get("animations", {}),
        "checks": report.get("checks", []),
        "warnings": report.get("warnings", []),
        "errors": report.get("errors", []),
    }


class CancelledJob(Exception):
    pass


class StepRunner:
    def __init__(self, settings: Settings, job: dict[str, Any], emit: Callable[..., None]):
        self.settings = settings
        self.job = job
        self.job_id = job["id"]
        self.emit = emit
        checkpoint = job.get("checkpoint") or {}
        self.completed: dict[str, Any] = dict(checkpoint.get("completed") or {})
        self.data: dict[str, Any] = dict(checkpoint.get("data") or {})

    def _persist(self) -> None:
        db.update_job(
            self.settings,
            self.job_id,
            checkpoint_json=json.dumps({"completed": self.completed, "data": self.data}, ensure_ascii=False, separators=(",", ":")),
        )

    def _refresh_cancel(self) -> bool:
        current = db.get_job(self.settings, self.job_id)
        return bool(current and current.get("cancel_requested"))

    def run(
        self,
        name: str,
        *,
        progress: float,
        step: str,
        fn: Callable[[], dict[str, Any]],
        outputs: Callable[[dict[str, Any]], list[str]] | None = None,
    ) -> dict[str, Any]:
        if self._refresh_cancel():
            raise CancelledJob("用户取消任务")
        previous = self.completed.get(name)
        if isinstance(previous, dict):
            previous_outputs = [str(p) for p in previous.get("outputs", [])]
            if outputs is None and previous_outputs and all(Path(p).is_file() for p in previous_outputs):
                self.emit(
                    self.job_id,
                    event_type="cache_hit_step",
                    message=f"复用已完成步骤：{step}",
                    data={"step": step, "outputs": previous_outputs},
                    progress=progress,
                    step=step,
                )
                return previous
            if outputs is not None and previous_outputs and all(Path(p).is_file() for p in previous_outputs):
                self.emit(
                    self.job_id,
                    event_type="cache_hit_step",
                    message=f"复用已完成步骤：{step}",
                    data={"step": step, "outputs": previous_outputs},
                    progress=progress,
                    step=step,
                )
                return previous
        self.emit(self.job_id, event_type="step_started", message=f"开始：{step}", progress=progress, step=step)
        result = fn()
        result_outputs = [str(p) for p in (outputs(result) if outputs else result.get("outputs", []))]
        record = dict(result)
        record["outputs"] = result_outputs
        self.completed[name] = record
        self._persist()
        self.emit(
            self.job_id,
            event_type="step_completed",
            message=f"完成：{step}",
            data={"step": step, "outputs": result_outputs, **{k: v for k, v in result.items() if k in ("version", "cache_hit", "reused_existing_rig", "godot_ok", "checks_passed")}},
            progress=progress,
            step=step,
        )
        return record


def _inspection_step(settings: Settings, step: StepRunner, source_glb: Path, job_dir: Path, name: str, progress: float) -> dict[str, Any]:
    out = job_dir / f"{name}.json"

    def action() -> dict[str, Any]:
        report = inspect_glb(source_glb)
        _write_json(out, report)
        if not report.get("ok"):
            raise RuntimeError("模型检查未通过: " + "；".join(report.get("errors") or [r.get("detail", "") for r in report.get("checks", []) if r.get("status") == "fail"]))
        return {"report_path": str(out), "inspection": compact_inspection(report)}

    return step.run(name, progress=progress, step="模型检查", fn=action, outputs=lambda r: [r["report_path"]])


def _godot_step(
    settings: Settings,
    step: StepRunner,
    *,
    glb: Path,
    job_dir: Path,
    mode: str,
    progress: float,
    expected_bones: int,
    expected_action: str,
    require_bend: bool,
) -> dict[str, Any]:
    report_path = job_dir / "godot_verify.json"

    def action() -> dict[str, Any]:
        report = verify_glb(
            godot_path=settings.godot_path,
            glb_path=glb,
            out_dir=job_dir / "godot",
            mode=mode,
            expected_bones=expected_bones,
            expected_action=expected_action,
            require_bend=require_bend,
        )
        _write_json(report_path, report)
        if not report.get("ok"):
            raise RuntimeError("Godot 校验失败: " + "；".join(report.get("errors") or ["未知错误"]))
        return {"report_path": str(report_path), "godot_ok": True, "godot_result": report.get("godot_result", {})}

    return step.run("godot_verify", progress=progress, step="Godot 导入验证", fn=action, outputs=lambda r: [r["report_path"]])


def _copy_staged(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def _publish_version(
    settings: Settings,
    *,
    asset: dict[str, Any],
    source_version: dict[str, Any],
    operation: str,
    cache_key: str,
    job_id: str,
    staged_glb: Path,
    manifest_payload: dict[str, Any],
    artifacts: dict[str, Path],
) -> dict[str, Any]:
    asset_id = asset["id"]
    version = db.next_version(settings, asset_id)
    version_dir = settings.workspace_root / "versions" / asset_id / version
    version_dir.parent.mkdir(parents=True, exist_ok=True)
    temp_dir = version_dir.parent / f".{version}.tmp-{job_id}"
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir(parents=True)
    glb_name = "model.glb" if operation == "rig" else "export.glb"
    glb_target = temp_dir / glb_name
    shutil.copy2(staged_glb, glb_target)
    files: list[dict[str, Any]] = []
    for label, src in artifacts.items():
        src_path = Path(src)
        if not src_path.is_file():
            continue
        rel = f"reports/{src_path.name}" if label not in {"editable_blend"} else src_path.name
        dst = temp_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_path, dst)
        files.append({"role": label, "path": rel, "sha256": sha256_file(dst), "bytes": dst.stat().st_size})
    glb_sha = sha256_file(glb_target)
    manifest = {
        "schema_version": 1,
        "asset_id": asset_id,
        "asset_name": asset.get("name"),
        "kind": asset.get("kind"),
        "version": version,
        "operation": operation,
        "parent_version": source_version.get("version"),
        "source_sha256": source_version.get("source_sha256"),
        "cache_key": cache_key,
        "created_at": _now(),
        "glb": {"path": glb_name, "sha256": glb_sha, "bytes": glb_target.stat().st_size},
        "files": files,
        "producer": {"toolchain": TOOLCHAIN_SIGNATURE, "job_id": job_id},
        "quality": {"technical_passed": True, "manual_art_review_required": True},
        "formal_gameplay_asset": False,
        "manual_art_review_required": True,
        "manual_art_review_status": "pending",
        **manifest_payload,
    }
    manifest_path = temp_dir / "manifest.json"
    _write_json(manifest_path, manifest)
    if version_dir.exists():
        raise RuntimeError(f"版本目录已存在且拒绝覆盖: {version_dir}")
    temp_dir.rename(version_dir)
    # DB row points at the atomically published directory.
    db.add_version(
        settings,
        asset_id=asset_id,
        version=version,
        operation=operation,
        parent_version=source_version.get("version"),
        state="published",
        source_sha256=source_version.get("source_sha256", ""),
        cache_key=cache_key,
        glb_path=str(version_dir / glb_name),
        manifest_path=str(version_dir / "manifest.json"),
        report_path=str(version_dir / "manifest.json"),
    )
    db.update_asset(settings, asset_id, status="ready")
    published_dir = settings.workspace_root / "published" / asset_id
    published_dir.mkdir(parents=True, exist_ok=True)
    published_pointer = published_dir / f"{version}.json"
    _write_json(published_pointer, {
        "asset_id": asset_id,
        "version": version,
        "path": str(version_dir),
        "manifest": str(version_dir / "manifest.json"),
        "glb": str(version_dir / glb_name),
        "glb_sha256": glb_sha,
        "published_at": _now(),
    })
    return {"version": version, "glb_path": str(version_dir / glb_name), "manifest_path": str(version_dir / "manifest.json"), "version_dir": str(version_dir), "manifest": manifest}


def _source_asset(settings: Settings, job: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], Path]:
    asset_id = job.get("asset_id")
    if not asset_id:
        raise RuntimeError("任务缺少 asset_id")
    asset = db.get_asset(settings, asset_id)
    if not asset:
        raise RuntimeError(f"资产不存在: {asset_id}")
    source_version = None
    requested = (job.get("params") or {}).get("source_version")
    if requested:
        source_version = db.get_version(settings, asset_id, requested)
    if source_version is None:
        source_version = db.source_version(settings, asset_id)
    if not source_version or not source_version.get("glb_path"):
        raise RuntimeError("资产没有可用源文件")
    source_glb = Path(source_version["glb_path"])
    if not source_glb.is_file():
        raise RuntimeError(f"源 GLB 不存在: {source_glb}")
    return asset, source_version, source_glb


def execute_job(settings: Settings, job: dict[str, Any], emit: Callable[..., None]) -> dict[str, Any]:
    asset, source_version, source_glb = _source_asset(settings, job)
    job_id = job["id"]
    params = dict(job.get("params") or {})
    job_dir = settings.workspace_root / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    steps = StepRunner(settings, job, emit)
    kind = str(asset.get("kind", "")).lower()
    job_type = job.get("type")

    if job_type == "inspect":
        inspect_res = _inspection_step(settings, steps, source_glb, job_dir, "source_inspect", 30)
        db.update_version(settings, asset["id"], source_version["version"], report_path=inspect_res["report_path"])
        db.update_asset(settings, asset["id"], status="inspected" if inspect_res["inspection"]["ok"] else "inspection_failed")
        return {"asset_id": asset["id"], "version": source_version["version"], "report_path": inspect_res["report_path"], "inspection": inspect_res["inspection"]}

    if job_type == "static_export":
        if kind in {"humanoid", "unit", "character"}:
            raise RuntimeError("人形资产需要绑定，不使用静态导出")
        cache_key = make_cache_key("static_export", source_version.get("source_sha256", ""), params)
        cached = db.find_cached_version(settings, asset["id"], cache_key)
        if cached:
            emit(job_id, event_type="cache_hit", message=f"命中缓存版本 {cached['version']}", data={"version": cached["version"], "cache_key": cache_key}, progress=98, step="缓存命中")
            return {"asset_id": asset["id"], "version": cached["version"], "cache_hit": True, "glb_path": cached.get("glb_path"), "manifest_path": cached.get("manifest_path")}
        inspect_res = _inspection_step(settings, steps, source_glb, job_dir, "source_inspect", 15)
        inspection = inspect_res["inspection"]
        if inspection.get("rig", {}).get("has_skin"):
            raise RuntimeError("静态导出仅支持无蒙皮资产")
        staged = job_dir / "staging" / "export.glb"

        def stage_export() -> dict[str, Any]:
            _copy_staged(source_glb, staged)
            if sha256_file(staged) != sha256_file(source_glb):
                raise RuntimeError("静态复制后哈希不一致")
            return {"glb_path": str(staged), "sha256": sha256_file(staged), "rig_skipped": True, "actions_skipped": True}

        export_res = steps.run("stage_export", progress=35, step="静态导出（跳过绑骨与动作）", fn=stage_export, outputs=lambda r: [r["glb_path"]])
        inspect_out = job_dir / "result_inspect.json"
        inspect_res2 = steps.run(
            "inspect_result",
            progress=55,
            step="导出文件检查",
            fn=lambda: (lambda r: (_write_json(inspect_out, r), {"report_path": str(inspect_out), "inspection": compact_inspection(r)})[1])(inspect_glb(staged)),
            outputs=lambda r: [r["report_path"]],
        )
        if not inspect_res2["inspection"].get("ok"):
            raise RuntimeError("静态导出文件检查未通过")
        godot_res = _godot_step(
            settings, steps, glb=staged, job_dir=job_dir, mode="static", progress=78,
            expected_bones=0, expected_action="", require_bend=False,
        )
        publish_manifest = {"inspection": inspect_res2["inspection"], "godot": {"ok": True, "result": godot_res.get("godot_result", {})}, "rig_skipped": True, "actions_skipped": True}

        def publish() -> dict[str, Any]:
            return _publish_version(
                settings, asset=asset, source_version=source_version, operation="static_export", cache_key=cache_key,
                job_id=job_id, staged_glb=staged, manifest_payload=publish_manifest,
                artifacts={"inspect_report": Path(inspect_out), "godot_report": Path(godot_res["report_path"])},
            )

        pub = steps.run("publish", progress=94, step="发布静态版本", fn=publish, outputs=lambda r: [r["manifest_path"], r["glb_path"]])
        return {"asset_id": asset["id"], "version": pub["version"], "cache_hit": False, "glb_path": pub["glb_path"], "manifest_path": pub["manifest_path"], "rig_skipped": True, "godot_ok": True}

    if job_type != "rig":
        raise RuntimeError(f"不支持的 P1 任务类型: {job_type}")

    if kind in {"building", "static", "environment"}:
        raise RuntimeError("静态资产跳过骨骼绑定，请使用静态导出任务")
    templates = load_templates(settings.templates_path)
    template_id = str(params.get("template_id") or "standard_humanoid_18")
    try:
        template = template_by_id(template_id, settings.templates_path)
    except KeyError as exc:
        raise RuntimeError(str(exc)) from exc
    normalized = normalize_params(params)
    cache_key = make_cache_key("rig", source_version.get("source_sha256", ""), normalized)
    cached = db.find_cached_version(settings, asset["id"], cache_key)
    if cached:
        emit(job_id, event_type="cache_hit", message=f"命中缓存版本 {cached['version']}", data={"version": cached["version"], "cache_key": cache_key}, progress=98, step="缓存命中")
        return {"asset_id": asset["id"], "version": cached["version"], "cache_hit": True, "glb_path": cached.get("glb_path"), "manifest_path": cached.get("manifest_path")}

    inspect_res = _inspection_step(settings, steps, source_glb, job_dir, "source_inspect", 12)
    source_report = _read_json(Path(inspect_res["report_path"]))
    if not source_report.get("ok"):
        raise RuntimeError("源模型检查未通过，不能进入绑定")
    has_skin = bool(source_report.get("rig", {}).get("has_skin"))
    reuse = has_skin and not bool(params.get("force_rebind", False))
    staged_glb = job_dir / "staging" / "rigged.glb"
    staged_glb.parent.mkdir(parents=True, exist_ok=True)
    bind_report_path = job_dir / "bind_report.json"
    editable_blend = job_dir / "editable.blend"

    if reuse:
        def reuse_existing() -> dict[str, Any]:
            _copy_staged(source_glb, staged_glb)
            return {"reused_existing_rig": True, "glb_path": str(staged_glb), "source_bones": source_report["rig"].get("joint_count", 0), "source_actions": source_report.get("animations", {}).get("names", [])}

        bind_res = steps.run("reuse_existing_rig", progress=38, step="复用已有骨架与蒙皮", fn=reuse_existing, outputs=lambda r: [r["glb_path"]])
        expected_bones = int(source_report["rig"].get("joint_count") or 18)
        available_actions = source_report.get("animations", {}).get("names") or []
        expected_action = str(params.get("expected_action") or (available_actions[0] if available_actions else ""))
        require_bend = expected_action == "elbow_test"
        rig_details = {"reused_existing_rig": True, "bones": expected_bones, "template_id": None, "template_version": None}
    else:
        script_path = Path(__file__).resolve().parent / "blender_scripts" / "bind_template.py"
        config_path = job_dir / "bind_config.json"
        config = {
            "input_glb": str(source_glb),
            "output_glb": str(staged_glb),
            "source_blend": str(editable_blend),
            "report_json": str(bind_report_path),
            "template": template,
            "auto_ground": bool(normalized.get("auto_ground", True)),
            "target_height": normalized.get("target_height"),
            "source_sha256": source_version.get("source_sha256"),
        }
        _write_json(config_path, config)

        def blender_bind() -> dict[str, Any]:
            if not settings.blender_path or not Path(settings.blender_path).is_file():
                raise RuntimeError(f"Blender 不可用: {settings.blender_path}")
            cmd = [settings.blender_path, "--background", "--factory-startup", "--python", str(script_path), "--", "--config", str(config_path)]
            proc = subprocess.run(cmd, cwd=str(job_dir), text=True, capture_output=True, timeout=240)
            (job_dir / "blender_stdout.log").write_text(proc.stdout or "", encoding="utf-8")
            (job_dir / "blender_stderr.log").write_text(proc.stderr or "", encoding="utf-8")
            report = _read_json(bind_report_path) if bind_report_path.is_file() else {"ok": False, "error": "Blender 未生成 bind_report.json"}
            if proc.returncode != 0 or not report.get("ok"):
                raise RuntimeError(report.get("error") or (proc.stderr or proc.stdout or "Blender 绑定失败")[-800:])
            return {"glb_path": str(staged_glb), "bind_report_path": str(bind_report_path), "editable_blend": str(editable_blend) if editable_blend.is_file() else None, "bones": report.get("armature", {}).get("bones", 0), "weights": report.get("weights", []), "deformation": report.get("deformation_check", {}), "reused_existing_rig": False}

        bind_res = steps.run("blender_bind", progress=38, step="模板绑定与自动权重", fn=blender_bind, outputs=lambda r: [r["glb_path"], r["bind_report_path"]] + ([r["editable_blend"]] if r.get("editable_blend") else []))
        expected_bones = int(bind_res.get("bones") or len(template.get("bones", [])))
        expected_action = str(params.get("expected_action") or "elbow_test")
        require_bend = True
        rig_details = {"reused_existing_rig": False, "bones": expected_bones, "template_id": template.get("id"), "template_version": template.get("version")}

    result_inspect_path = job_dir / "result_inspect.json"

    def inspect_result_action() -> dict[str, Any]:
        r = inspect_glb(staged_glb)
        _write_json(result_inspect_path, r)
        if not r.get("ok"):
            raise RuntimeError("绑定产物检查未通过")
        if not r.get("rig", {}).get("has_skin"):
            raise RuntimeError("绑定产物缺少骨架/蒙皮")
        if r.get("rig", {}).get("unweighted_vertices", 0) != 0:
            raise RuntimeError("绑定产物存在未绑定顶点")
        return {"report_path": str(result_inspect_path), "inspection": compact_inspection(r)}

    result_inspect = steps.run("inspect_result", progress=56, step="检查绑定产物", fn=inspect_result_action, outputs=lambda r: [r["report_path"]])
    godot_res = _godot_step(
        settings, steps, glb=staged_glb, job_dir=job_dir, mode="rig", progress=78,
        expected_bones=expected_bones, expected_action=expected_action, require_bend=require_bend,
    )
    actions = result_inspect["inspection"].get("animations", {}).get("names", [])
    manifest_payload = {
        "inspection": result_inspect["inspection"],
        "rig": rig_details,
        "actions": actions,
        "godot": {"ok": True, "result": godot_res.get("godot_result", {})},
    }
    artifacts = {
        "inspect_report": result_inspect_path,
        "godot_report": Path(godot_res["report_path"]),
    }
    if bind_report_path.is_file():
        artifacts["bind_report"] = bind_report_path
    if editable_blend.is_file():
        artifacts["editable_blend"] = editable_blend

    def publish() -> dict[str, Any]:
        return _publish_version(
            settings, asset=asset, source_version=source_version, operation="rig", cache_key=cache_key,
            job_id=job_id, staged_glb=staged_glb, manifest_payload=manifest_payload, artifacts=artifacts,
        )

    pub = steps.run("publish", progress=94, step="发布绑定版本", fn=publish, outputs=lambda r: [r["manifest_path"], r["glb_path"]])
    return {
        "asset_id": asset["id"],
        "version": pub["version"],
        "cache_hit": False,
        "glb_path": pub["glb_path"],
        "manifest_path": pub["manifest_path"],
        "reused_existing_rig": reuse,
        "godot_ok": True,
        "actions": actions,
    }


class JobRunner:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="was-job-runner", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)
        self._thread = None

    def _claim_next(self) -> dict[str, Any] | None:
        with db.get_conn(self.settings) as conn:
            row = conn.execute(
                "SELECT id FROM jobs WHERE state='queued' ORDER BY created_at ASC, id ASC LIMIT 1"
            ).fetchone()
            if not row:
                return None
            job_id = row["id"]
            cur = conn.execute(
                "UPDATE jobs SET state='running', started_at=?, step='启动任务', progress=1, error_code=NULL, error_message=NULL "
                "WHERE id=? AND state='queued'",
                (_now(), job_id),
            )
            conn.commit()
            if cur.rowcount != 1:
                return None
        return db.get_job(self.settings, job_id)

    def _loop(self) -> None:
        while not self._stop.is_set():
            if db.get_setting(self.settings, "queue_paused", False):
                time.sleep(WAIT_SECONDS)
                continue
            job = self._claim_next()
            if job is None:
                time.sleep(WAIT_SECONDS)
                continue
            self._run(job)

    def _run(self, job: dict[str, Any]) -> None:
        job_id = job["id"]
        db.append_event(self.settings, job_id, event_type="started", message="任务开始执行", step="启动任务", progress=2)
        try:
            result = execute_job(self.settings, job, self.emit)
            db.update_job(
                self.settings,
                job_id,
                state="passed",
                progress=100.0,
                step="已完成",
                result_json=json.dumps(result, ensure_ascii=False, separators=(",", ":")),
                finished_at=_now(),
            )
            self.emit(job_id, event_type="completed", message="任务已完成", data={"result": result}, progress=100.0, step="已完成")
        except CancelledJob as exc:
            db.update_job(
                self.settings, job_id, state="cancelled", error_code="cancelled", error_message=str(exc),
                finished_at=_now(), step="已取消",
            )
            self.emit(job_id, event_type="cancelled", message="任务已取消", level="warning", data={"error": str(exc)}, progress=0.0, step="已取消")
        except Exception as exc:  # noqa: BLE001
            message = str(exc) or type(exc).__name__
            db.update_job(
                self.settings, job_id, state="failed", error_code=type(exc).__name__,
                error_message=message[:2000], finished_at=_now(), step="失败",
            )
            self.emit(job_id, event_type="failed", message=f"任务失败：{message[:800]}", level="error", data={"error": message[:2000]}, step="失败")

    def emit(
        self,
        job_id: str,
        *,
        event_type: str,
        message: str,
        level: str = "info",
        data: dict[str, Any] | None = None,
        progress: float | None = None,
        step: str | None = None,
    ) -> None:
        db.append_event(self.settings, job_id, event_type=event_type, message=message, level=level, data=data, progress=progress, step=step)
