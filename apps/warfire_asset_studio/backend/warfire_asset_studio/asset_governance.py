"""Content-addressed governance for built-in and declared coverage samples.

The catalog in ``resources/test_asset_ledger.json`` is the machine-readable
record of known test/acceptance samples.  Every evaluation re-hashes the
actual files, verifies the recorded SHA-256/byte count, rejects duplicate
content across paths/categories, checks provenance/authorization and uses a
content-addressed diagnostic cache.  A changed file can never inherit an old
diagnostic or coverage eligibility.

Ordinary user imports are deliberately outside this gate.  An asset enters
the gate only when it is explicitly registered as a coverage sample, tagged
as one, or a batch declares ``coverage_mode``.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import db
from .config import Settings
from .glb_inspect import inspect_glb, sha256_file

LEDGER_SCHEMA_VERSION = 1
DIAGNOSTIC_RULE_VERSION = "was-test-asset-diagnostics-v1"
BINDING_DIAGNOSIS_RULE_VERSION = "was-binding-diagnosis-v1"
BINDING_DIAGNOSIS_JOB_TYPE = "binding_diagnosis"
BINDING_DIAGNOSIS_REPORT_TOOL = "was_binding_diagnosis"
DEFAULT_LEDGER_PATH = Path(__file__).resolve().parents[2] / "resources" / "test_asset_ledger.json"
DEFAULT_ASSET_ROOT = "WarfireAssetStudio/测试GLB模型"

COVERAGE_TAG_MARKERS = {
    "delivery_coverage",
    "acceptance_sample",
    "test_acceptance",
    "验收样本",
    "交付覆盖",
    "交付验收样本",
    "计入交付覆盖",
}

ACCEPTANCE_PURPOSES = {"acceptance_coverage", "delivery_coverage"}

# The server owns the minimum diagnostic policy per category.  Callers may
# request a stricter policy, but never downgrade a binding-required category
# to a structural-only inspection.
CATEGORY_DIAGNOSTIC_POLICY = {
    "building": "structural",
    "sword_shield_infantry": "structural",
    "soldier": "structural",
    "humanoid_mixamo_52": "structural",
    "sword": "structural",
    "shield": "structural",
    "scabbard": "structural",
    "elephant": "binding_required",
    "horse": "binding_required",
    "chariot": "binding_required",
    "farmer": "binding_required",
}

BLOCKER_PRIORITY = (
    "sample_version_mismatch",
    "sample_sha_mismatch",
    "sample_missing",
    "sample_duplicate_content",
    "sample_category_conflict",
    "sample_source_missing",
    "sample_authorization_missing",
    "sample_category_unconfirmed",
    "sample_purpose_not_coverage",
    "sample_diagnostic_missing",
    "sample_diagnostic_failed",
)

BLOCKER_MESSAGES = {
    "sample_version_mismatch": "当前请求的资产版本与登记绑定的 asset_version 不一致；旧版本确认/诊断/授权不得复用于新版本，请为当前版本重新登记。",
    "sample_sha_mismatch": "实际文件 SHA-256/字节数与底账记录不一致，已 fail-closed，禁止复用旧诊断或覆盖资格。",
    "sample_missing": "缺少独立、来源授权完整且可计入覆盖的样本。",
    "sample_duplicate_content": "相同内容 SHA-256 出现在多个路径、副本、硬链接、软链接或类别中，默认全部不可计数。",
    "sample_category_conflict": "相同内容被声明为多个类别，无法确认唯一验收类别；需负责人确认唯一类别或替换独立样本。",
    "sample_category_unconfirmed": "样本类别尚未由负责人确认，不能计入交付覆盖。",
    "sample_source_missing": "样本缺少可核验来源记录；目录名、文件名或 Meshy 命名不能代替来源证明。",
    "sample_authorization_missing": "样本缺少可交付授权/许可记录；unknown、pending、internal_only 均不可计入交付覆盖。",
    "sample_purpose_not_coverage": "该登记用途为 diagnostic_only，仅用于诊断证据，不计入验收/交付覆盖。",
    "sample_diagnostic_missing": "样本缺少所需诊断结果，不能计入交付覆盖。",
    "sample_diagnostic_failed": "样本诊断失败，不能计入交付覆盖。",
}

BLOCKER_LABELS = {
    "sample_version_mismatch": "版本不匹配",
    "sample_sha_mismatch": "文件内容与底账失配",
    "sample_missing": "缺样",
    "sample_duplicate_content": "内容重复",
    "sample_category_conflict": "类别冲突",
    "sample_category_unconfirmed": "类别未确认",
    "sample_source_missing": "来源缺失",
    "sample_authorization_missing": "授权缺失",
    "sample_purpose_not_coverage": "用途非覆盖",
    "sample_diagnostic_missing": "诊断缺失",
    "sample_diagnostic_failed": "诊断失败",
}

BLOCKER_RECOVERY_LABELS = {
    "sample_version_mismatch": "为当前资产版本重新登记并确认来源授权",
    "sample_sha_mismatch": "恢复被替换/篡改的样本并刷新治理底账",
    "sample_missing": "补充独立样本并登记来源/授权",
    "sample_duplicate_content": "确认唯一类别并移除重复副本",
    "sample_category_conflict": "确认唯一类别或替换独立样本",
    "sample_category_unconfirmed": "确认样本类别并刷新治理底账",
    "sample_source_missing": "补充可核验来源记录并刷新",
    "sample_authorization_missing": "补充授权/许可记录并刷新",
    "sample_purpose_not_coverage": "将用途改为 acceptance_coverage 或 delivery_coverage 后重新登记",
    "sample_diagnostic_missing": "补跑诊断或补齐诊断证据",
    "sample_diagnostic_failed": "修正样本并重新运行诊断",
}

RECOVERY_ROUTE = "/model/inspect"
RECOVERY_ACTION = "open_governance"


class GovernanceError(ValueError):
    def __init__(self, message: str, *, code: str = "governance_error"):
        super().__init__(message)
        self.code = code


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _file_sha(path: Path) -> str:
    return sha256_file(path)


def _ordered_blockers(blockers: list[str]) -> list[str]:
    unique = {str(item) for item in blockers if item}
    return sorted(unique, key=lambda item: (BLOCKER_PRIORITY.index(item) if item in BLOCKER_PRIORITY else 999, item))


def _blocker_details(blockers: list[str]) -> list[dict[str, str]]:
    return [
        {
            "code": code,
            "label": BLOCKER_LABELS.get(code, code),
            "message": BLOCKER_MESSAGES.get(code, code),
        }
        for code in _ordered_blockers(blockers)
    ]


def _recovery_for(blockers: list[str]) -> dict[str, str] | None:
    ordered = _ordered_blockers(blockers)
    if not ordered:
        return None
    code = ordered[0]
    return {
        "label": BLOCKER_RECOVERY_LABELS.get(code, "刷新治理底账并修正样本登记"),
        "route": RECOVERY_ROUTE,
        "action": RECOVERY_ACTION,
        "code": code,
    }


def _is_source_verified(source: Any) -> bool:
    return (
        isinstance(source, dict)
        and str(source.get("status") or "").strip().lower() == "verified"
        and bool(str(source.get("reference") or "").strip())
    )


def _is_authorization_cleared(authorization: Any) -> bool:
    return (
        isinstance(authorization, dict)
        and str(authorization.get("status") or "").strip().lower() in {"cleared", "approved"}
        and bool(str(authorization.get("reference") or "").strip())
    )


def _required_diagnostic_policy(category: str, requested: str | None = None) -> str:
    required = CATEGORY_DIAGNOSTIC_POLICY.get(str(category or "").strip().lower(), "structural")
    if str(requested or "").strip() == "binding_required" or required == "binding_required":
        return "binding_required"
    return "structural"


def _parse_diagnosis_timestamp(raw: Any) -> datetime | None:
    text = str(raw or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _workspace_resolved_path(settings: Settings, raw_path: Any) -> Path | None:
    text = str(raw_path or "").strip()
    if not text:
        return None
    root = settings.workspace_root.resolve()
    candidate = Path(text)
    resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
    if resolved != root and root not in resolved.parents:
        return None
    return resolved


def _blender_version_supported(raw: Any) -> tuple[bool, str]:
    from . import environment

    version_info = environment._parse_blender_version(str(raw or ""))
    supported, reason = environment.blender_version_supported(version_info)
    return supported, reason


def _binding_diagnostic_valid(
    settings: Settings | None,
    *,
    binding_record: dict[str, Any] | None,
    asset_id: str | None,
    asset_version: str | None,
    actual_sha: str | None,
    actual_bytes: int | None,
) -> tuple[bool, str]:
    """Verify a server-issued binding diagnosis and its immutable evidence.

    Client-supplied diagnostic JSON is never accepted as proof: the record must
    exist in the server database, match the asset/version/content exactly, be
    linked to a passed binding_diagnosis job, and point to an intact report file
    inside the workspace.
    """
    if settings is None or not isinstance(binding_record, dict) or not binding_record:
        return False, "缺少服务端签发的 Blender 5.3.1 绑定诊断记录"
    if str(binding_record.get("status") or "") != "passed":
        return False, "服务端绑定诊断状态不是 passed"
    if not asset_id or str(binding_record.get("asset_id") or "") != str(asset_id):
        return False, "服务端绑定诊断 asset_id 与当前资产不一致"
    if not asset_version or str(binding_record.get("asset_version") or "") != str(asset_version):
        return False, "服务端绑定诊断 asset_version 与当前版本不一致"
    if not actual_sha or str(binding_record.get("content_sha256") or "") != str(actual_sha):
        return False, "服务端绑定诊断内容 SHA-256 与当前 GLB 不一致"
    if actual_bytes is None or int(binding_record.get("bytes") or -1) != int(actual_bytes):
        return False, "服务端绑定诊断字节数与当前 GLB 不一致"
    rule_version = str(binding_record.get("rule_version") or "")
    if rule_version != BINDING_DIAGNOSIS_RULE_VERSION:
        return False, "服务端绑定诊断规则版本不在允许基线"
    created_raw = str(binding_record.get("created_at") or "")
    created = _parse_diagnosis_timestamp(created_raw)
    if created is None:
        return False, "服务端绑定诊断缺少有效诊断时间"
    if created.timestamp() > datetime.now(timezone.utc).timestamp() + 300:
        return False, "服务端绑定诊断时间晚于当前时间"
    blender_raw = str(binding_record.get("blender_version") or "")
    blender_ok, blender_reason = _blender_version_supported(blender_raw)
    if not blender_ok:
        return False, f"绑定诊断 Blender 版本不在正式基线: {blender_raw or '(空)'}；{blender_reason}"

    job_id = str(binding_record.get("job_id") or "")
    job = db.get_job(settings, job_id) if job_id else None
    if not isinstance(job, dict):
        return False, "服务端绑定诊断关联 job 不存在"
    if str(job.get("type") or "") != BINDING_DIAGNOSIS_JOB_TYPE:
        return False, "服务端绑定诊断关联 job 类型不符"
    if str(job.get("state") or "") != "passed":
        return False, f"服务端绑定诊断关联 job 状态为 {job.get('state') or 'unknown'}，不是 passed"
    if str(job.get("asset_id") or "") != str(asset_id):
        return False, "服务端绑定诊断关联 job 的 asset_id 不符"
    job_params = job.get("params") if isinstance(job.get("params"), dict) else {}
    if str(job_params.get("asset_version") or job_params.get("source_version") or "") != str(asset_version):
        return False, "服务端绑定诊断关联 job 的 asset_version 不符"
    if str(job_params.get("expected_sha256") or "") != str(actual_sha):
        return False, "服务端绑定诊断关联 job 的源 GLB SHA 不符"
    if int(job_params.get("expected_bytes") or -1) != int(actual_bytes):
        return False, "服务端绑定诊断关联 job 的源 GLB 字节数不符"
    job_result = job.get("result") if isinstance(job.get("result"), dict) else {}
    if str(job_result.get("diagnosis_id") or "") != str(binding_record.get("id") or ""):
        return False, "服务端绑定诊断关联 job 结果未登记该诊断记录"
    if str(job_result.get("report_sha256") or "") != str(binding_record.get("report_sha256") or ""):
        return False, "服务端绑定诊断关联 job 的报告哈希不符"

    report_path = _workspace_resolved_path(settings, binding_record.get("report_path"))
    if report_path is None:
        return False, "绑定诊断报告路径不在允许 workspace 内"
    if not report_path.is_file():
        return False, "绑定诊断报告文件不存在"
    if _file_sha(report_path) != str(binding_record.get("report_sha256") or ""):
        return False, "绑定诊断报告 SHA-256 与签发记录不一致"
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False, "绑定诊断报告不可解析"
    if not isinstance(report, dict) or not report.get("ok"):
        return False, "绑定诊断报告未通过"
    if str(report.get("tool") or "") != BINDING_DIAGNOSIS_REPORT_TOOL:
        return False, "绑定诊断报告工具标识不符"
    if str(report.get("rule_version") or "") != BINDING_DIAGNOSIS_RULE_VERSION:
        return False, "绑定诊断报告规则版本不符"
    if str(report.get("blender_version") or "") != blender_raw:
        return False, "绑定诊断报告 Blender 版本与签发记录不一致"
    if str(report.get("asset_id") or "") != str(asset_id) or str(report.get("asset_version") or "") != str(asset_version):
        return False, "绑定诊断报告资产/版本标识不符"
    if str(report.get("job_id") or "") != job_id:
        return False, "绑定诊断报告 job_id 不符"
    if str(report.get("content_sha256") or "") != str(actual_sha):
        return False, "绑定诊断报告源内容 SHA-256 不符"
    if int(report.get("bytes") or -1) != int(actual_bytes):
        return False, "绑定诊断报告源字节数不符"
    if str(report.get("input_sha256_before") or "") != str(report.get("input_sha256_after") or ""):
        return False, "绑定诊断期间验证对象发生变化"
    binding = report.get("binding") if isinstance(report.get("binding"), dict) else {}
    if str(binding.get("status") or "") != "passed":
        return False, "绑定诊断报告 binding.status 不是 passed"
    if int(report.get("unweighted_vertices") or 0) != 0:
        return False, "绑定诊断报告存在未绑定顶点"
    if int(report.get("skinned_mesh_count") or 0) < 1 or int(report.get("joint_count") or 0) < 1:
        return False, "绑定诊断报告缺少有效蒙皮网格或骨骼"
    deformation = report.get("deformation_check") if isinstance(report.get("deformation_check"), dict) else {}
    if float(deformation.get("max_displacement") or 0.0) <= 0.001 or int(deformation.get("moved_vertices") or 0) < 1:
        return False, "绑定诊断报告未证明真实网格形变"
    mode = str(report.get("binding_mode") or "")
    verified_glb_sha = str(report.get("verified_glb_sha256") or "")
    verified_path = _workspace_resolved_path(settings, report.get("verified_glb_path"))
    if verified_path is None or not verified_path.is_file():
        return False, "绑定诊断验证对象路径不在 workspace 或不存在"
    if _file_sha(verified_path) != verified_glb_sha:
        return False, "绑定诊断验证对象 SHA 与报告不一致"
    if mode == "verify_existing_skin":
        if verified_glb_sha != str(actual_sha) or str(report.get("input_sha256_before") or "") != str(actual_sha):
            return False, "既有蒙皮验证对象 SHA 与源 GLB 不一致"
    elif mode == "fresh_bind":
        if verified_glb_sha != str(report.get("bound_output_sha256") or "") or str(report.get("input_sha256_before") or "") != verified_glb_sha:
            return False, "临时绑定产物哈希证据不一致"
        bind_meta = report.get("bind_template_report") if isinstance(report.get("bind_template_report"), dict) else {}
        bind_path = _workspace_resolved_path(settings, bind_meta.get("path"))
        if bind_path is None or not bind_path.is_file():
            return False, "临时绑定报告不在 workspace 或不存在"
        if _file_sha(bind_path) != str(bind_meta.get("sha256") or ""):
            return False, "临时绑定报告 SHA 不一致"
        try:
            bind_report = json.loads(bind_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False, "临时绑定报告不可解析"
        if not isinstance(bind_report, dict) or not bind_report.get("ok"):
            return False, "临时绑定报告未通过"
        if str(bind_report.get("input_sha256_before") or "") != str(actual_sha) or str(bind_report.get("input_sha256_after") or "") != str(actual_sha):
            return False, "临时绑定输入 GLB SHA 不一致或发生变化"
        if str(bind_report.get("output_glb_sha256") or "") != verified_glb_sha:
            return False, "临时绑定输出 GLB SHA 不一致"
        if not str(bind_report.get("rest_record_sha256") or ""):
            return False, "临时绑定报告缺少 rest record SHA"
    else:
        return False, "绑定诊断模式不受支持"
    return True, ""


def binding_diagnosis_status(
    settings: Settings,
    *,
    asset_id: str,
    asset_version: str,
    glb_path: Path | None,
) -> dict[str, Any]:
    actual_sha = _file_sha(glb_path) if glb_path is not None and glb_path.is_file() else None
    actual_bytes = int(glb_path.stat().st_size) if glb_path is not None and glb_path.is_file() else None
    record = None
    if asset_id and asset_version:
        try:
            record = db.get_latest_binding_diagnosis(
                settings, asset_id=asset_id, asset_version=asset_version,
            )
        except Exception:  # noqa: BLE001
            record = None
    if record is None:
        return {
            "status": "missing",
            "valid": False,
            "reason": "尚未运行服务端 Blender 5.3.1 绑定诊断",
            "record": None,
            "asset_id": asset_id,
            "asset_version": asset_version,
            "content_sha256": actual_sha,
            "bytes": actual_bytes,
        }
    ok, reason = _binding_diagnostic_valid(
        settings,
        binding_record=record,
        asset_id=asset_id,
        asset_version=asset_version,
        actual_sha=actual_sha,
        actual_bytes=actual_bytes,
    )
    return {
        "status": "passed" if ok else "invalid",
        "valid": ok,
        "reason": reason,
        "record": record,
        "asset_id": asset_id,
        "asset_version": asset_version,
        "content_sha256": actual_sha,
        "bytes": actual_bytes,
    }


def describe_binding_diagnosis(
    settings: Settings,
    record: dict[str, Any],
    *,
    asset_id: str,
    asset_version: str,
    glb_path: Path | None,
) -> dict[str, Any]:
    actual_sha = _file_sha(glb_path) if glb_path is not None and glb_path.is_file() else None
    actual_bytes = int(glb_path.stat().st_size) if glb_path is not None and glb_path.is_file() else None
    ok, reason = _binding_diagnostic_valid(
        settings,
        binding_record=record,
        asset_id=asset_id,
        asset_version=asset_version,
        actual_sha=actual_sha,
        actual_bytes=actual_bytes,
    )
    return {
        **record,
        "valid_for_current_version": ok,
        "invalid_reason": "" if ok else reason,
    }


def _coverage_tags(asset: dict[str, Any] | None) -> list[str]:
    if not isinstance(asset, dict):
        return []
    result: list[str] = []
    for tag in asset.get("tags") or []:
        if isinstance(tag, str) and tag.strip().lower() in COVERAGE_TAG_MARKERS:
            result.append(tag)
    return result


def load_ledger(path: Path | str | None = None) -> dict[str, Any]:
    ledger_path = Path(path or DEFAULT_LEDGER_PATH).expanduser()
    try:
        raw = json.loads(ledger_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise GovernanceError("测试资产底账文件不存在", code="governance_ledger_missing") from exc
    except Exception as exc:  # noqa: BLE001
        raise GovernanceError(f"测试资产底账无法读取: {exc}", code="governance_ledger_invalid") from exc
    if not isinstance(raw, dict):
        raise GovernanceError("测试资产底账必须是 JSON 对象", code="governance_ledger_invalid")
    if raw.get("schema_version") != LEDGER_SCHEMA_VERSION:
        raise GovernanceError("测试资产底账 schema_version 不受支持", code="governance_ledger_invalid")
    if not isinstance(raw.get("records"), list):
        raise GovernanceError("测试资产底账缺少 records 数组", code="governance_ledger_invalid")
    if "coverage_requirements" in raw and not isinstance(raw.get("coverage_requirements"), list):
        raise GovernanceError("测试资产底账 coverage_requirements 必须是数组", code="governance_ledger_invalid")
    return raw


def _resolve_repo_path(repo_root: Path, raw_path: str) -> Path:
    path = Path(str(raw_path))
    if path.is_absolute():
        return path
    # Preserve a symlink path instead of canonicalizing it to its target: the
    # duplicate/link diagnostics need to see that the declared path is a link.
    return repo_root / path


def _file_probe(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {
            "exists": False, "sha256": None, "bytes": None, "is_symlink": False,
            "inode": None, "link_kind": "missing",
        }
    try:
        is_file = path.is_file()
    except OSError:
        is_file = False
    if not is_file:
        return {
            "exists": False, "sha256": None, "bytes": None,
            "is_symlink": path.is_symlink(), "inode": None, "link_kind": "missing",
        }
    try:
        stat = path.stat()
        is_symlink = path.is_symlink()
        inode = (int(stat.st_dev), int(stat.st_ino))
        sha = _file_sha(path)
        size = int(stat.st_size)
    except OSError:
        return {
            "exists": False, "sha256": None, "bytes": None,
            "is_symlink": path.is_symlink(), "inode": None, "link_kind": "missing",
        }
    return {
        "exists": True,
        "sha256": sha,
        "bytes": size,
        "is_symlink": is_symlink,
        "inode": inode,
        "link_kind": "symlink" if is_symlink else "file",
    }


def _diagnostic_cache_valid(diagnostic: Any, actual_sha: str, actual_bytes: int) -> bool:
    return (
        isinstance(diagnostic, dict)
        and diagnostic.get("rule_version") == DIAGNOSTIC_RULE_VERSION
        and diagnostic.get("content_sha256") == actual_sha
        and diagnostic.get("bytes") == actual_bytes
        and diagnostic.get("status") in {"completed", "failed"}
    )


def _compute_diagnostic(path: Path, actual_sha: str, actual_bytes: int) -> dict[str, Any]:
    try:
        report = inspect_glb(path)
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "failed",
            "rule_version": DIAGNOSTIC_RULE_VERSION,
            "content_sha256": actual_sha,
            "bytes": actual_bytes,
            "inspection_ok": False,
            "errors": [f"inspection_exception:{type(exc).__name__}: {exc}"],
            "warnings": [],
            "binding": {
                "status": "not_run",
                "reason": "GLB 结构检查器异常，未执行绑定诊断",
            },
        }
    if not isinstance(report, dict):
        report = {}
    summary = report.get("summary") if isinstance(report.get("summary"), dict) else {}
    topology = report.get("topology") if isinstance(report.get("topology"), dict) else {}
    rig = report.get("rig") if isinstance(report.get("rig"), dict) else {}
    animations = report.get("animations") if isinstance(report.get("animations"), dict) else {}
    inspection_ok = bool(report.get("ok")) and bool(summary) and bool(topology)
    if inspection_ok:
        binding = {
            "status": "not_applicable",
            "reason": "源 GLB 无骨架/蒙皮；结构检查已完成，未执行实机绑定诊断",
        }
        if rig.get("has_skin"):
            binding = {
                "status": "structural_only",
                "reason": (
                    f"源 GLB 已含 {int(rig.get('joint_count') or 0)} 骨/"
                    f"{int(animations.get('count') or 0)} 动作；已完成结构诊断，本批未执行 Blender 权重实机诊断"
                ),
            }
    else:
        binding = {
            "status": "not_run",
            "reason": "GLB 结构检查失败，未执行绑定诊断",
        }
    return {
        "status": "completed" if inspection_ok else "failed",
        "rule_version": DIAGNOSTIC_RULE_VERSION,
        "content_sha256": actual_sha,
        "bytes": actual_bytes,
        "inspection_ok": bool(report.get("ok")),
        "summary": {
            key: summary.get(key)
            for key in (
                "vertex_count", "triangle_count", "mesh_count", "primitive_count",
                "material_count", "texture_count", "image_count", "animation_count", "skin_count",
            )
            if key in summary
        },
        "topology": {
            key: topology.get(key)
            for key in (
                "triangles", "boundary_edges", "degenerate_triangles", "non_manifold_edges",
                "loose_vertices", "invalid_indices",
            )
            if key in topology
        },
        "rig": {
            "has_skin": bool(rig.get("has_skin")),
            "joint_count": int(rig.get("joint_count") or 0),
            "binding_mode": rig.get("binding_mode"),
            "rest_metadata_status": (
                (rig.get("rest_metadata") or {}).get("status")
                if isinstance(rig.get("rest_metadata"), dict) else None
            ),
            "invalid_joint_references": int(rig.get("invalid_joint_references") or 0),
            "terminal_multi_skin_assembly": bool(rig.get("terminal_multi_skin_assembly")),
        },
        "animations": {
            "count": int(animations.get("count") or 0),
            "names": list(animations.get("names") or []),
            "items": [
                {
                    "name": item.get("name"),
                    "channels": item.get("channels"),
                    "duration_seconds": item.get("duration_seconds"),
                }
                for item in (animations.get("items") or [])
                if isinstance(item, dict)
            ],
        },
        "binding": binding,
        "errors": list(report.get("errors") or []),
        "warnings": list(report.get("warnings") or []),
    }


def _evaluate_record(
    base: dict[str, Any],
    *,
    path: Path | None,
    recorded_sha: str | None,
    recorded_bytes: int | None,
    origin: str,
    refresh_diagnostics: bool,
    display_path: str,
    settings: Settings | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    probe = _file_probe(path)
    blockers: list[str] = []
    actual_sha = probe.get("sha256")
    actual_bytes = probe.get("bytes")
    requested_policy = str(base.get("diagnostic_policy") or "structural")
    effective_policy = _required_diagnostic_policy(str(base.get("category") or ""), requested_policy)
    diagnostics_reused = False
    binding_verification: dict[str, Any] | None = None
    diagnostic: dict[str, Any]
    if not probe["exists"]:
        blockers.append("sample_missing")
        diagnostic = {
            "status": "missing",
            "rule_version": DIAGNOSTIC_RULE_VERSION,
            "reason": "样本文件不存在，不能沿用任何旧诊断",
        }
    elif recorded_sha is not None and (
        actual_sha != recorded_sha or (recorded_bytes is not None and actual_bytes != recorded_bytes)
    ):
        blockers.append("sample_sha_mismatch")
        diagnostic = {
            "status": "invalidated_sha_mismatch",
            "rule_version": DIAGNOSTIC_RULE_VERSION,
            "reason": "实际 SHA-256/字节数与底账记录不一致；禁止复用旧诊断或旧覆盖资格",
            "content_sha256": actual_sha,
            "bytes": actual_bytes,
        }
    else:
        cached = base.get("diagnostic")
        if not refresh_diagnostics and _diagnostic_cache_valid(cached, str(actual_sha), int(actual_bytes)):
            diagnostic = copy.deepcopy(cached)
            diagnostics_reused = True
        else:
            diagnostic = _compute_diagnostic(path, str(actual_sha), int(actual_bytes))
        diagnostic_status = str(diagnostic.get("status") or "")
        if diagnostic_status == "failed":
            blockers.append("sample_diagnostic_failed")
        elif diagnostic_status != "completed":
            blockers.append("sample_diagnostic_missing")
        elif effective_policy not in {"structural", "binding_required"}:
            blockers.append("sample_diagnostic_missing")
        if effective_policy == "binding_required":
            asset_id = str(base.get("asset_id") or "")
            asset_version = str(base.get("asset_version") or "")
            binding_record = None
            if settings is not None and asset_id and asset_version:
                try:
                    binding_record = db.get_latest_binding_diagnosis(
                        settings, asset_id=asset_id, asset_version=asset_version,
                    )
                except Exception:  # noqa: BLE001
                    binding_record = None
            binding_ok, binding_reason = _binding_diagnostic_valid(
                settings,
                binding_record=binding_record,
                asset_id=asset_id or None,
                asset_version=asset_version or None,
                actual_sha=actual_sha,
                actual_bytes=actual_bytes,
            )
            if binding_ok and isinstance(binding_record, dict):
                diagnostic["binding"] = {
                    "status": "passed",
                    "server_verified": True,
                    "provenance": "server_binding_diagnosis",
                    "diagnosis_id": binding_record.get("id"),
                    "job_id": binding_record.get("job_id"),
                    "report_path": binding_record.get("report_path"),
                    "report_sha256": binding_record.get("report_sha256"),
                    "content_sha256": binding_record.get("content_sha256"),
                    "bytes": binding_record.get("bytes"),
                    "rule_version": binding_record.get("rule_version"),
                    "blender_version": binding_record.get("blender_version"),
                    "created_at": binding_record.get("created_at"),
                    "reason": "服务端 Blender 5.3.1 绑定诊断通过",
                }
            else:
                existing_binding = diagnostic.get("binding") if isinstance(diagnostic.get("binding"), dict) else {}
                diagnostic["binding"] = {
                    **existing_binding,
                    "status": existing_binding.get("status") or "missing",
                    "server_verified": False,
                    "provenance": "server_binding_diagnosis_required",
                    "reason": binding_reason,
                }
                if diagnostic_status == "completed":
                    blockers.append("sample_diagnostic_missing")
            binding_verification = {
                "valid": bool(binding_ok),
                "reason": binding_reason,
                "record": binding_record,
            }

    category_status = str(base.get("category_status") or "unconfirmed")
    if category_status != "confirmed":
        blockers.append("sample_category_unconfirmed")
    if not _is_source_verified(base.get("source")):
        blockers.append("sample_source_missing")
    if not _is_authorization_cleared(base.get("authorization")):
        blockers.append("sample_authorization_missing")

    record = {
        **base,
        "origin": origin,
        "path": display_path,
        "sha256": actual_sha,
        "bytes": actual_bytes,
        "recorded_sha256": recorded_sha,
        "recorded_bytes": recorded_bytes,
        "sha_matches_recorded": bool(
            recorded_sha is not None and actual_sha == recorded_sha
            and (recorded_bytes is None or actual_bytes == recorded_bytes)
        ) if recorded_sha is not None else None,
        "category": str(base.get("category") or "unconfirmed"),
        "category_status": category_status,
        "effective_category": str(base["category"]) if category_status == "confirmed" else None,
        "role": str(base.get("role") or "unconfirmed"),
        "purpose": str(base.get("purpose") or "unconfirmed"),
        "requested_diagnostic_policy": requested_policy,
        "diagnostic_policy": effective_policy,
        "diagnostic": diagnostic,
        "diagnostics_reused": diagnostics_reused,
        "binding_verification": binding_verification,
        "blockers": blockers,
        "coverage_eligible": False,
        "link_kind": probe.get("link_kind") or "missing",
    }
    return record, probe


def _finalize_records(records: list[dict[str, Any]], probes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    inode_counts: dict[tuple[int, int], int] = {}
    for probe in probes:
        inode = probe.get("inode")
        if inode is not None and not probe.get("is_symlink"):
            inode_counts[inode] = inode_counts.get(inode, 0) + 1
    for record, probe in zip(records, probes):
        if probe.get("exists") and not probe.get("is_symlink") and probe.get("inode") is not None:
            if inode_counts.get(probe["inode"], 0) > 1:
                record["link_kind"] = "hardlink"

    by_sha: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        if record.get("sha256"):
            by_sha.setdefault(str(record["sha256"]), []).append(record)
    for group in by_sha.values():
        if len(group) < 2:
            continue
        categories = sorted({
            str(item.get("category"))
            for item in group
            if item.get("category") not in {None, "", "unregistered", "unconfirmed"}
        })
        for item in group:
            item["blockers"].append("sample_duplicate_content")
            if len(categories) > 1:
                item["blockers"].append("sample_category_conflict")
                item["effective_category"] = None
            item["duplicate_group_count"] = len(group)
    for record in records:
        pseudo_purpose = str(record.get("purpose") or "")
        purpose_blockers = (
            ["sample_purpose_not_coverage"]
            if record.get("origin") != "unregistered" and pseudo_purpose not in ACCEPTANCE_PURPOSES
            else []
        )
        structural_blockers = _ordered_blockers(record["blockers"])
        record["structural_blockers"] = structural_blockers
        record["purpose_blockers"] = purpose_blockers
        record["diagnostic_eligible"] = not structural_blockers and bool(record.get("sha256"))
        record["acceptance_eligible"] = record["diagnostic_eligible"] and pseudo_purpose in ACCEPTANCE_PURPOSES
        record["blockers"] = _ordered_blockers(structural_blockers + purpose_blockers)
        record["blocker_details"] = _blocker_details(record["blockers"])
        record["coverage_eligible"] = record["acceptance_eligible"]
        record["recovery"] = _recovery_for(record["blockers"])
        diagnostic = record.get("diagnostic") if isinstance(record.get("diagnostic"), dict) else {}
        record["diagnostic_status"] = diagnostic.get("status")
        record["binding_diagnostic"] = diagnostic.get("binding")
        verification = record.get("binding_verification") if isinstance(record.get("binding_verification"), dict) else {}
        record["server_binding_diagnosis"] = verification.get("record")
        record["binding_diagnosis_valid"] = bool(verification.get("valid")) if verification else None
        record["binding_diagnosis_reason"] = str(verification.get("reason") or "") if verification else ""
        record["technical_metrics"] = {
            "summary": diagnostic.get("summary"),
            "topology": diagnostic.get("topology"),
            "rig": diagnostic.get("rig"),
            "animations": diagnostic.get("animations"),
        }
    return records


def _duplicate_groups(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_sha: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        if record.get("sha256"):
            by_sha.setdefault(str(record["sha256"]), []).append(record)
    groups = []
    for sha, group in by_sha.items():
        if len(group) < 2:
            continue
        categories = sorted({
            str(item.get("category"))
            for item in group
            if item.get("category") not in {None, "", "unregistered", "unconfirmed"}
        })
        groups.append({
            "sha256": sha,
            "path_count": len(group),
            "sample_ids": [str(item.get("sample_id")) for item in group],
            "paths": [str(item.get("path")) for item in group],
            "declared_categories": categories,
            "category_conflict": len(categories) > 1,
        })
    return sorted(groups, key=lambda item: item["sha256"])


def _row_reasons(blockers: list[str]) -> list[str]:
    return [BLOCKER_MESSAGES.get(code, code) for code in _ordered_blockers(blockers)]


def _evaluate_requirements(records: list[dict[str, Any]], requirements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for requirement in requirements:
        req_id = str(requirement.get("requirement_id") or "")
        category = str(requirement.get("category") or "")
        roles = [str(item) for item in (requirement.get("roles") or [])]
        kind = str(requirement.get("kind") or "acceptance")
        matched = [
            item for item in records
            if item.get("origin") != "unregistered"
            and str(item.get("category")) == category
            and str(item.get("role")) in roles
        ]
        eligible = [item for item in matched if item.get("acceptance_eligible")]
        diagnostic_completed = [
            item for item in matched
            if (item.get("diagnostic") or {}).get("status") == "completed"
        ]
        blockers: list[str] = []
        if kind == "diagnostic":
            status = "diagnostic_missing"
            if diagnostic_completed:
                status = "diagnostic_only"
            else:
                blockers.append("sample_missing" if not matched else "sample_diagnostic_missing")
            for item in matched:
                blockers.extend(item.get("structural_blockers") or [])
            blockers = _ordered_blockers(blockers)
            eligible_ids = [str(item.get("sample_id")) for item in matched if item.get("diagnostic_eligible")]
        else:
            status = "covered" if eligible else "blocked"
            if eligible:
                # A covered requirement is satisfied by at least one eligible
                # acceptance/delivery record.  Unrelated malformed records in
                # the same category must not contaminate this row.
                blockers = []
            else:
                blockers.append("sample_missing")
                for item in matched:
                    blockers.extend(item.get("structural_blockers") or [])
                    blockers.extend(item.get("purpose_blockers") or [])
                blockers = _ordered_blockers(blockers)
            eligible_ids = [str(item.get("sample_id")) for item in eligible]
        rows.append({
            "requirement_id": req_id,
            "kind": kind,
            "label": str(requirement.get("label") or req_id),
            "category": category,
            "roles": roles,
            "required": bool(requirement.get("required", kind == "acceptance")),
            "diagnostic_policy": _required_diagnostic_policy(
                category,
                str(requirement.get("diagnostic_policy") or ""),
            ),
            "status": status,
            "matched_sample_ids": [str(item.get("sample_id")) for item in matched],
            "eligible_sample_ids": eligible_ids,
            "diagnostic_completed_count": len(diagnostic_completed),
            "blockers": blockers,
            "blocker_details": _blocker_details(blockers),
            "reasons": _row_reasons(blockers),
            "recovery": _recovery_for(blockers),
            "requirement_recovery": requirement.get("recovery"),
        })
    return rows

def _summary(records: list[dict[str, Any]], rows: list[dict[str, Any]], duplicate_groups: list[dict[str, Any]], catalog_paths: int) -> dict[str, Any]:
    acceptance = [row for row in rows if row.get("kind") == "acceptance"]
    diagnostics = [row for row in rows if row.get("kind") == "diagnostic"]
    acceptance_covered = sum(1 for row in acceptance if row.get("status") == "covered")
    diagnostic_completed = sum(1 for row in diagnostics if row.get("status") == "diagnostic_only")
    acceptance_records = [
        item for item in records
        if item.get("purpose") in ACCEPTANCE_PURPOSES
        and item.get("origin") in {"catalog", "registration", "coverage_request"}
    ]
    acceptance_record_issues = any(item.get("structural_blockers") for item in acceptance_records)
    blocker_counts: dict[str, int] = {}
    for item in records:
        for code in item.get("blockers") or []:
            blocker_counts[code] = blocker_counts.get(code, 0) + 1
    for row in rows:
        for code in row.get("blockers") or []:
            blocker_counts[code] = blocker_counts.get(code, 0) + 1
    acceptance_eligible_records = sum(1 for item in records if item.get("acceptance_eligible"))
    diagnostic_eligible_records = sum(1 for item in records if item.get("diagnostic_eligible"))
    acceptance_clean = bool(acceptance) and all(
        row.get("status") == "covered" and not row.get("blockers") for row in acceptance
    )
    diagnostics_clean = all(
        row.get("status") == "diagnostic_only" and not row.get("blockers") for row in diagnostics
    )
    delivery_ready = (
        acceptance_clean
        and diagnostics_clean
        and not acceptance_record_issues
        and not duplicate_groups
    )
    return {
        "catalog_paths": catalog_paths,
        "total_records": len(records),
        "unique_sha256": len({item["sha256"] for item in records if item.get("sha256")}),
        "duplicate_groups": len(duplicate_groups),
        "duplicate_paths": sum(int(group.get("path_count") or 0) for group in duplicate_groups),
        "eligible_records": acceptance_eligible_records,
        "acceptance_eligible_records": acceptance_eligible_records,
        "diagnostic_eligible_records": diagnostic_eligible_records,
        "blocked_records": sum(1 for item in records if not item.get("diagnostic_eligible")),
        "coverage_requirements_total": len(acceptance),
        "coverage_requirements_covered": acceptance_covered,
        "coverage_requirements_blocked": len(acceptance) - acceptance_covered,
        "diagnostic_requirements_total": len(diagnostics),
        "diagnostic_requirements_completed": diagnostic_completed,
        "delivery_ready": delivery_ready,
        "blocker_counts": dict(sorted(blocker_counts.items())),
    }

def _catalog_records(ledger: dict[str, Any]) -> list[dict[str, Any]]:
    return [dict(item) for item in ledger.get("records", []) if isinstance(item, dict)]


def _evaluate_catalog(
    ledger: dict[str, Any],
    *,
    settings: Settings,
    repo_root: Path,
    refresh_diagnostics: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[Path | None], list[str]]:
    records: list[dict[str, Any]] = []
    probes: list[dict[str, Any]] = []
    catalog_paths: list[Path | None] = []
    known_relpaths: set[str] = set()
    for raw in _catalog_records(ledger):
        record_path = str(raw.get("path") or "")
        resolved = _resolve_repo_path(repo_root, record_path)
        catalog_paths.append(resolved)
        known_relpaths.add(record_path)
        record, probe = _evaluate_record(
            raw,
            path=resolved,
            recorded_sha=(str(raw.get("sha256")) if raw.get("sha256") is not None else None),
            recorded_bytes=(int(raw["bytes"]) if raw.get("bytes") is not None else None),
            origin="catalog",
            refresh_diagnostics=refresh_diagnostics,
            display_path=record_path,
            settings=settings,
        )
        records.append(record)
        probes.append(probe)
    asset_root_raw = str(ledger.get("asset_root") or DEFAULT_ASSET_ROOT)
    asset_root = Path(asset_root_raw)
    if not asset_root.is_absolute():
        asset_root = (repo_root / asset_root).resolve()
    if asset_root.is_dir():
        for found in sorted(asset_root.rglob("*.glb")):
            try:
                display = found.relative_to(repo_root).as_posix()
            except ValueError:
                display = str(found)
            if display in known_relpaths:
                continue
            base = {
                "sample_id": f"unregistered:{display}",
                "sha256": None,
                "bytes": None,
                "category": "unregistered",
                "category_status": "unconfirmed",
                "role": "unregistered",
                "purpose": "unregistered",
                "source": {"status": "missing", "reference": "", "note": "未在底账登记的 GLB"},
                "authorization": {"status": "missing", "reference": "", "note": "未登记授权"},
                "diagnostic_policy": "structural",
            }
            record, probe = _evaluate_record(
                base,
                path=found,
                recorded_sha=None,
                recorded_bytes=None,
                origin="unregistered",
                refresh_diagnostics=refresh_diagnostics,
                display_path=display,
                settings=settings,
            )
            records.append(record)
            probes.append(probe)
    return records, probes, catalog_paths, sorted(known_relpaths)


def _registration_records(
    settings: Settings,
    ledger: dict[str, Any],
    *,
    refresh_diagnostics: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[Path | None]]:
    if not settings.db_path.is_file():
        return [], [], []
    records: list[dict[str, Any]] = []
    probes: list[dict[str, Any]] = []
    paths: list[Path | None] = []
    for registration in db.list_asset_governance_registrations(settings):
        asset_id = str(registration.get("asset_id") or "")
        asset = db.get_asset(settings, asset_id) if asset_id else None
        version_name = str(registration.get("asset_version") or "")
        version = db.get_version(settings, asset_id, version_name) if asset_id and version_name else None
        glb_path = Path(str(version.get("glb_path"))) if version and version.get("glb_path") else None
        if glb_path is not None:
            try:
                display = glb_path.resolve().relative_to(settings.repo_root.resolve()).as_posix()
            except ValueError:
                try:
                    display = "workspace:" + glb_path.resolve().relative_to(settings.workspace_root.resolve()).as_posix()
                except ValueError:
                    display = str(glb_path)
        else:
            display = f"workspace:missing/{asset_id}.glb"
        base = {
            "sample_id": str(registration.get("sample_id") or f"registered:{asset_id}"),
            "sha256": str(registration.get("expected_sha256") or ""),
            "bytes": int(registration.get("expected_bytes") or 0),
            "category": str(registration.get("category") or "unconfirmed"),
            "category_status": "confirmed",
            "role": str(registration.get("role") or "unconfirmed"),
            "purpose": str(registration.get("purpose") or "acceptance_coverage"),
            "source": registration.get("source") or {},
            "authorization": registration.get("authorization") or {},
            "diagnostic_policy": str(registration.get("diagnostic_policy") or "structural"),
            "diagnostic": None,
            "asset_id": asset_id,
            "asset_version": version_name,
            "origin": "registration",
        }
        record, probe = _evaluate_record(
            base,
            path=glb_path,
            recorded_sha=str(registration.get("expected_sha256") or "") or None,
            recorded_bytes=int(registration.get("expected_bytes")) if registration.get("expected_bytes") is not None else None,
            origin="registration",
            refresh_diagnostics=refresh_diagnostics,
            display_path=display,
            settings=settings,
        )
        records.append(record)
        probes.append(probe)
        paths.append(glb_path)
    return records, probes, paths


def evaluate_ledger(
    settings: Settings,
    *,
    ledger_path: Path | str | None = None,
    include_registrations: bool = True,
    refresh_diagnostics: bool = False,
) -> dict[str, Any]:
    ledger_path_obj = Path(ledger_path or DEFAULT_LEDGER_PATH).expanduser()
    try:
        ledger = load_ledger(ledger_path_obj)
    except GovernanceError as exc:
        return {
            "ok": False,
            "delivery_ready": False,
            "schema_version": LEDGER_SCHEMA_VERSION,
            "evaluated_at": _now(),
            "ledger_path": str(ledger_path_obj),
            "ledger_error": {"code": exc.code, "message": str(exc)},
            "records": [],
            "coverage_matrix": [],
            "duplicate_groups": [],
            "blockers": [{"code": exc.code, "label": "底账不可用", "message": str(exc)}],
            "coverage_requirements": [],
            "diagnostic_policy_by_category": dict(CATEGORY_DIAGNOSTIC_POLICY),
            "binding_diagnosis_rule_version": BINDING_DIAGNOSIS_RULE_VERSION,
            "binding_diagnosis_job_type": BINDING_DIAGNOSIS_JOB_TYPE,
            "summary": {
                "catalog_paths": 0, "total_records": 0, "unique_sha256": 0,
                "duplicate_groups": 0, "duplicate_paths": 0, "eligible_records": 0,
                "blocked_records": 0, "coverage_requirements_total": 0,
                "coverage_requirements_covered": 0, "coverage_requirements_blocked": 0,
                "diagnostic_requirements_total": 0, "diagnostic_requirements_completed": 0,
                "delivery_ready": False, "blocker_counts": {exc.code: 1},
            },
        }
    declared_catalog_count = len([
        item for item in (ledger.get("records") or []) if isinstance(item, dict)
    ])
    catalog_records, catalog_probes, _, _ = _evaluate_catalog(
        ledger, settings=settings, repo_root=settings.repo_root.resolve(),
        refresh_diagnostics=refresh_diagnostics,
    )
    registration_records: list[dict[str, Any]] = []
    registration_probes: list[dict[str, Any]] = []
    if include_registrations:
        try:
            registration_records, registration_probes, _ = _registration_records(
                settings, ledger, refresh_diagnostics=refresh_diagnostics,
            )
        except Exception:  # noqa: BLE001
            # A malformed old database must not make the static ledger falsely pass.
            registration_records = [{
                "sample_id": "registration_store_error", "origin": "registration",
                "path": "workspace:governance_registration_store", "sha256": None, "bytes": None,
                "recorded_sha256": None, "recorded_bytes": None, "sha_matches_recorded": False,
                "category": "unconfirmed", "category_status": "unconfirmed", "effective_category": None,
                "role": "unconfirmed", "purpose": "coverage", "source": {}, "authorization": {},
                "diagnostic": {"status": "failed", "rule_version": DIAGNOSTIC_RULE_VERSION,
                               "reason": "治理登记存储读取失败"},
                "diagnostics_reused": False, "blockers": ["sample_diagnostic_failed"],
                "coverage_eligible": False, "link_kind": "missing",
                "blocker_details": _blocker_details(["sample_diagnostic_failed"]),
                "recovery": _recovery_for(["sample_diagnostic_failed"]),
            }]
            registration_probes = [{}]
    records = catalog_records + registration_records
    probes = catalog_probes + registration_probes
    records = _finalize_records(records, probes)
    duplicate_groups = _duplicate_groups(records)
    requirements = [dict(item) for item in (ledger.get("coverage_requirements") or []) if isinstance(item, dict)]
    rows = _evaluate_requirements(records, requirements)
    summary = _summary(records, rows, duplicate_groups, declared_catalog_count)
    blockers: list[str] = []
    for row in rows:
        if row.get("required") and row.get("status") != "covered":
            blockers.extend(row.get("blockers") or [])
    blockers = _ordered_blockers(blockers)
    return {
        "ok": bool(summary["delivery_ready"]),
        "delivery_ready": bool(summary["delivery_ready"]),
        "schema_version": LEDGER_SCHEMA_VERSION,
        "ledger_version": ledger.get("ledger_version"),
        "ledger_path": str(ledger_path_obj),
        "asset_root": str(ledger.get("asset_root") or DEFAULT_ASSET_ROOT),
        "ledger_sha256": _file_sha(ledger_path_obj) if ledger_path_obj.is_file() else None,
        "evaluated_at": _now(),
        "records": records,
        "coverage_matrix": rows,
        "duplicate_groups": duplicate_groups,
        "blockers": blockers,
        "blocker_details": _blocker_details(blockers),
        "coverage_requirements": requirements,
        "diagnostic_policy_by_category": dict(CATEGORY_DIAGNOSTIC_POLICY),
        "binding_diagnosis_rule_version": BINDING_DIAGNOSIS_RULE_VERSION,
        "binding_diagnosis_job_type": BINDING_DIAGNOSIS_JOB_TYPE,
        "summary": summary,
    }


def asset_requires_gate(
    settings: Settings,
    asset: dict[str, Any] | None,
    *,
    coverage_requested: bool = False,
) -> bool:
    if coverage_requested:
        return True
    if not isinstance(asset, dict):
        return False
    if _coverage_tags(asset):
        return True
    asset_id = str(asset.get("id") or "")
    if asset_id:
        try:
            registration = db.get_asset_governance_registration(settings, asset_id)
        except Exception:  # noqa: BLE001
            # A read-only/old database must never turn an ordinary asset into
            # a governance failure; explicit tags/coverage_mode still gate it.
            registration = None
        if registration and str(registration.get("purpose") or "") in ACCEPTANCE_PURPOSES:
            return True
    return False


def _ordinary_status(asset: dict[str, Any]) -> dict[str, Any]:
    return {
        "asset_id": str(asset.get("id") or ""),
        "tracked": False,
        "gate_applies": False,
        "ok": True,
        "status": "ordinary",
        "code": "ordinary_asset",
        "message": "普通编辑资产：未登记为验收/交付覆盖样本，不触发测试底账门禁。",
        "coverage_eligible": None,
        "acceptance_eligible": None,
        "diagnostic_eligible": None,
        "blockers": [],
        "blocker_details": [],
        "recovery": None,
        "registration": None,
        "sample": None,
        "coverage_tags": _coverage_tags(asset),
        "ledger_summary": None,
    }

def _asset_version_glb(
    settings: Settings,
    asset: dict[str, Any],
    version_name: str | None = None,
) -> tuple[str, Path | None]:
    resolved_version = str(version_name or asset.get("latest_version") or "")
    version = db.get_version(settings, str(asset.get("id") or ""), resolved_version) if resolved_version else None
    if version is None:
        source = db.source_version(settings, str(asset.get("id") or ""))
        if source:
            version = source
            resolved_version = str(source.get("version") or resolved_version)
    if not version:
        return resolved_version, None
    raw = str(version.get("glb_path") or "")
    return resolved_version, Path(raw) if raw else None


def _adhoc_record(
    settings: Settings,
    asset: dict[str, Any],
    glb_path: Path | None,
    ledger: dict[str, Any],
    *,
    asset_version: str | None = None,
) -> dict[str, Any]:
    base = {
        "sample_id": f"coverage_request:{asset.get('id')}",
        "sha256": None,
        "bytes": None,
        "category": str(asset.get("kind") or "unconfirmed"),
        "category_status": "unconfirmed",
        "role": str(asset.get("unit_type") or asset.get("kind") or "unconfirmed"),
        "purpose": "acceptance_coverage",
        "source": {"status": "missing", "reference": "", "note": "未登记可核验来源"},
        "authorization": {"status": "missing", "reference": "", "note": "未登记授权"},
        "diagnostic_policy": "structural",
        "asset_id": str(asset.get("id") or ""),
        "asset_version": str(asset_version or ""),
    }
    record, _probe = _evaluate_record(
        base,
        path=glb_path,
        recorded_sha=None,
        recorded_bytes=None,
        origin="coverage_request",
        refresh_diagnostics=True,
        display_path=(
            str(glb_path)
            if glb_path is not None else f"workspace:missing/{asset.get('id')}.glb"
        ),
        settings=settings,
    )
    # Compare against the real catalog records by content hash: declaring an
    # ordinary duplicate as a coverage sample must not bypass duplicate checks.
    actual = record.get("sha256")
    matches = [item for item in (ledger.get("records") or []) if isinstance(item, dict) and actual and item.get("sha256") == actual]
    if matches:
        record["blockers"].append("sample_duplicate_content")
        categories = {str(item.get("category")) for item in matches if item.get("category")}
        if str(asset.get("kind") or "") not in categories or len(categories) > 1:
            record["blockers"].append("sample_category_conflict")
            record["effective_category"] = None
    record["blockers"] = _ordered_blockers(record["blockers"])
    record["blocker_details"] = _blocker_details(record["blockers"])
    record["coverage_eligible"] = not record["blockers"] and bool(record.get("sha256"))
    record["recovery"] = _recovery_for(record["blockers"])
    return record



def _display_path_for_glb(settings: Settings, glb_path: Path | None) -> str:
    if glb_path is None:
        return "workspace:<missing>"
    try:
        return glb_path.resolve().relative_to(settings.repo_root.resolve()).as_posix()
    except ValueError:
        try:
            return "workspace:" + glb_path.resolve().relative_to(settings.workspace_root.resolve()).as_posix()
        except ValueError:
            return str(glb_path)


def _registration_mismatch_record(
    settings: Settings,
    asset: dict[str, Any],
    registration: dict[str, Any],
    requested_version: str,
    glb_path: Path | None,
    *,
    code: str,
) -> dict[str, Any]:
    probe = _file_probe(glb_path)
    actual_sha = probe.get("sha256")
    actual_bytes = probe.get("bytes")
    recorded_sha = str(registration.get("expected_sha256") or "") or None
    recorded_bytes = (
        int(registration.get("expected_bytes"))
        if registration.get("expected_bytes") is not None else None
    )
    blockers: list[str] = [code]
    if code in {"sample_version_mismatch", "sample_sha_mismatch"}:
        blockers.append("sample_category_unconfirmed")
    if not _is_source_verified(registration.get("source")):
        blockers.append("sample_source_missing")
    if not _is_authorization_cleared(registration.get("authorization")):
        blockers.append("sample_authorization_missing")
    diagnostic_status = (
        "invalidated_version_mismatch" if code == "sample_version_mismatch"
        else "invalidated_sha_mismatch" if code == "sample_sha_mismatch"
        else "missing"
    )
    diagnostic = {
        "status": diagnostic_status,
        "rule_version": DIAGNOSTIC_RULE_VERSION,
        "reason": (
            "登记绑定的资产版本与当前请求版本不一致；旧版本诊断/覆盖资格不得复用"
            if code == "sample_version_mismatch"
            else "当前版本文件内容 SHA-256/字节数与登记不一致；旧版本诊断/覆盖资格不得复用"
        ),
        "content_sha256": actual_sha,
        "bytes": actual_bytes,
    }
    blockers = _ordered_blockers(blockers)
    return {
        "sample_id": str(registration.get("sample_id") or f"registered:{asset.get('id')}"),
        "path": _display_path_for_glb(settings, glb_path),
        "sha256": actual_sha,
        "bytes": actual_bytes,
        "recorded_sha256": recorded_sha,
        "recorded_bytes": recorded_bytes,
        "sha_matches_recorded": bool(
            recorded_sha is not None and actual_sha == recorded_sha
            and (recorded_bytes is None or actual_bytes == recorded_bytes)
        ) if recorded_sha is not None else None,
        "category": str(registration.get("category") or "unconfirmed"),
        "category_status": "unconfirmed",
        "effective_category": None,
        "role": str(registration.get("role") or "unconfirmed"),
        "purpose": str(registration.get("purpose") or "unconfirmed"),
        "source": registration.get("source") or {},
        "authorization": registration.get("authorization") or {},
        "diagnostic_policy": str(registration.get("diagnostic_policy") or "structural"),
        "requested_diagnostic_policy": str(registration.get("diagnostic_policy") or "structural"),
        "diagnostic": diagnostic,
        "diagnostics_reused": False,
        "blockers": blockers,
        "blocker_details": _blocker_details(blockers),
        "recovery": _recovery_for(blockers),
        "coverage_eligible": False,
        "acceptance_eligible": False,
        "diagnostic_eligible": False,
        "diagnostic_status": diagnostic_status,
        "binding_diagnostic": diagnostic.get("binding"),
        "technical_metrics": {},
        "asset_id": str(asset.get("id") or ""),
        "asset_version": requested_version,
        "registered_version": str(registration.get("asset_version") or ""),
        "origin": "registration",
        "link_kind": probe.get("link_kind") or "missing",
    }


def _registration_binding_code(
    registration: dict[str, Any],
    requested_version: str,
    glb_path: Path | None,
) -> str:
    registered_version = str(registration.get("asset_version") or "")
    expected_sha = str(registration.get("expected_sha256") or "")
    expected_bytes = (
        int(registration.get("expected_bytes"))
        if registration.get("expected_bytes") is not None else None
    )
    if not requested_version or requested_version != registered_version:
        return "sample_version_mismatch"
    probe = _file_probe(glb_path)
    if not probe.get("exists"):
        return "sample_missing"
    if probe.get("sha256") != expected_sha or (
        expected_bytes is not None and probe.get("bytes") != expected_bytes
    ):
        return "sample_sha_mismatch"
    return ""


def _diagnostic_only_status(
    asset: dict[str, Any],
    registration: dict[str, Any],
    ledger: dict[str, Any],
    *,
    requested_version: str | None = None,
    expected_sha: str | None = None,
) -> dict[str, Any]:
    sample = next(
        (
            item for item in ledger.get("records", [])
            if item.get("origin") == "registration"
            and item.get("asset_id") == asset.get("id")
            and (requested_version is None or str(item.get("asset_version") or "") == requested_version)
            and (expected_sha is None or str(item.get("sha256") or "") == expected_sha)
        ),
        None,
    )
    blockers = list((sample or {}).get("structural_blockers") or [])
    return {
        "asset_id": str(asset.get("id") or ""),
        "tracked": True,
        "gate_applies": False,
        "ok": True,
        "status": "diagnostic_only",
        "code": "diagnostic_only",
        "message": "仅诊断登记：不计入验收/交付覆盖，不阻断普通编辑。",
        "coverage_eligible": False,
        "acceptance_eligible": False,
        "diagnostic_eligible": bool((sample or {}).get("diagnostic_eligible")),
        "blockers": blockers,
        "blocker_details": _blocker_details(blockers),
        "recovery": None,
        "registration": registration,
        "sample": sample,
        "coverage_tags": _coverage_tags(asset),
        "ledger_summary": ledger.get("summary"),
    }

def _gate_from_record(asset: dict[str, Any], record: dict[str, Any], ledger: dict[str, Any]) -> dict[str, Any]:
    blockers = list(record.get("blockers") or [])
    acceptance_ready = bool(record.get("acceptance_eligible", record.get("coverage_eligible")))
    if acceptance_ready:
        return {
            "asset_id": str(asset.get("id") or ""),
            "tracked": True,
            "gate_applies": True,
            "ok": True,
            "status": "ready",
            "code": "coverage_ready",
            "message": "已登记为验收/交付覆盖样本：内容唯一、类别已确认、来源授权与所需诊断通过。",
            "coverage_eligible": True,
            "acceptance_eligible": True,
            "diagnostic_eligible": bool(record.get("diagnostic_eligible", True)),
            "blockers": [],
            "blocker_details": [],
            "recovery": None,
            "sample": record,
            "coverage_tags": _coverage_tags(asset),
            "ledger_summary": ledger.get("summary"),
        }
    ordered = _ordered_blockers(blockers)
    code = ordered[0] if ordered else "sample_diagnostic_missing"
    message = BLOCKER_MESSAGES.get(code, "验收样本未通过治理门禁")
    return {
        "asset_id": str(asset.get("id") or ""),
        "tracked": True,
        "gate_applies": True,
        "ok": False,
        "status": "blocked",
        "code": code,
        "message": message,
        "coverage_eligible": False,
        "acceptance_eligible": False,
        "diagnostic_eligible": bool(record.get("diagnostic_eligible")),
        "blockers": ordered,
        "blocker_details": _blocker_details(ordered),
        "recovery": _recovery_for(ordered),
        "sample": record,
        "coverage_tags": _coverage_tags(asset),
        "ledger_summary": ledger.get("summary"),
    }

def gate_asset(
    settings: Settings,
    asset: dict[str, Any] | None,
    version: dict[str, Any] | None = None,
    *,
    coverage_requested: bool = False,
    ledger: dict[str, Any] | None = None,
    version_name: str | None = None,
) -> dict[str, Any]:
    if not isinstance(asset, dict):
        return {
            "asset_id": "", "tracked": False, "gate_applies": False, "ok": True, "status": "ordinary",
            "code": "ordinary_asset", "message": "资产不存在。", "coverage_eligible": None,
            "acceptance_eligible": None, "diagnostic_eligible": None, "blockers": [],
            "blocker_details": [], "recovery": None, "sample": None,
            "registration": None, "coverage_tags": [], "ledger_summary": None,
        }
    coverage_tags = _coverage_tags(asset)
    try:
        registration = db.get_asset_governance_registration(settings, str(asset.get("id") or ""))
    except Exception:  # noqa: BLE001
        registration = None
    requested_version, glb_path = _asset_version_glb(
        settings,
        asset,
        version_name or (version.get("version") if isinstance(version, dict) else None),
    )
    if isinstance(version, dict) and version.get("glb_path") and str(version.get("version") or "") == requested_version:
        glb_path = Path(str(version["glb_path"]))
    if not asset_requires_gate(settings, asset, coverage_requested=coverage_requested):
        if registration and str(registration.get("purpose") or "") == "diagnostic_only":
            ledger_report = ledger or evaluate_ledger(settings)
            expected_sha = str(registration.get("expected_sha256") or "")
            binding_code = _registration_binding_code(registration, requested_version, glb_path)
            if binding_code:
                record = _registration_mismatch_record(
                    settings, asset, registration, requested_version, glb_path, code=binding_code,
                )
                return {
                    "asset_id": str(asset.get("id") or ""),
                    "tracked": True,
                    "gate_applies": False,
                    "ok": True,
                    "status": "diagnostic_only",
                    "code": binding_code,
                    "message": BLOCKER_MESSAGES.get(binding_code, "仅诊断登记绑定已失效"),
                    "coverage_eligible": False,
                    "acceptance_eligible": False,
                    "diagnostic_eligible": False,
                    "blockers": list(record.get("blockers") or []),
                    "blocker_details": record.get("blocker_details") or [],
                    "recovery": record.get("recovery"),
                    "registration": registration,
                    "sample": record,
                    "coverage_tags": coverage_tags,
                    "ledger_summary": ledger_report.get("summary"),
                    "version": requested_version,
                }
            sample = next(
                (
                    item for item in ledger_report.get("records", [])
                    if item.get("origin") == "registration"
                    and item.get("asset_id") == asset.get("id")
                    and str(item.get("asset_version") or "") == requested_version
                    and str(item.get("sha256") or "") == expected_sha
                ),
                None,
            )
            if sample is None:
                ledger_report = evaluate_ledger(settings)
            result = _diagnostic_only_status(
                asset, registration, ledger_report,
                requested_version=requested_version, expected_sha=expected_sha,
            )
            result["version"] = requested_version
            result["coverage_tags"] = coverage_tags
            return result
        return _ordinary_status(asset)

    ledger_report = ledger or evaluate_ledger(settings)
    if registration:
        expected_sha = str(registration.get("expected_sha256") or "")
        code = _registration_binding_code(registration, requested_version, glb_path)
        if code:
            record = _registration_mismatch_record(
                settings, asset, registration, requested_version, glb_path, code=code,
            )
            result = _gate_from_record(asset, record, ledger_report)
            result["registration"] = registration
            result["version"] = requested_version
            result["coverage_tags"] = coverage_tags
            return result

        registered_record = next(
            (
                item for item in ledger_report.get("records", [])
                if item.get("origin") == "registration" and item.get("asset_id") == asset.get("id")
            ),
            None,
        )
        if (
            registered_record is None
            or str(registered_record.get("asset_version") or "") != requested_version
            or str(registered_record.get("sha256") or "") != expected_sha
        ):
            ledger_report = evaluate_ledger(settings)
            registered_record = next(
                (
                    item for item in ledger_report.get("records", [])
                    if item.get("origin") == "registration" and item.get("asset_id") == asset.get("id")
                ),
                None,
            )
        if registered_record is None:
            record = _registration_mismatch_record(
                settings, asset, registration, requested_version, glb_path, code="sample_sha_mismatch",
            )
        else:
            record = registered_record
    else:
        actual_sha = None
        if glb_path is not None and glb_path.is_file():
            try:
                actual_sha = _file_sha(glb_path)
            except OSError:
                actual_sha = None
        record = None
        if actual_sha:
            matching = [
                item for item in ledger_report.get("records", [])
                if item.get("origin") == "catalog" and item.get("sha256") == actual_sha
            ]
            if matching:
                record = matching[0]
        if record is None:
            record = _adhoc_record(settings, asset, glb_path, {
                "records": [
                    item for item in ledger_report.get("records", [])
                    if item.get("origin") in {"catalog", "registration"}
                ],
            }, asset_version=requested_version)
    result = _gate_from_record(asset, record, ledger_report)
    result["registration"] = registration
    result["asset_id"] = str(asset.get("id") or "")
    result["version"] = requested_version
    result["coverage_tags"] = coverage_tags
    return result

def asset_status(
    settings: Settings,
    asset_id: str,
    *,
    version_name: str | None = None,
    coverage_requested: bool = False,
    ledger: dict[str, Any] | None = None,
) -> dict[str, Any]:
    asset = db.get_asset(settings, asset_id)
    if not asset:
        raise KeyError("资产不存在")
    result = gate_asset(
        settings, asset, None, coverage_requested=coverage_requested, ledger=ledger, version_name=version_name,
    )
    result["asset_id"] = asset_id
    if result.get("status") == "ordinary":
        result["version"] = str(version_name or asset.get("latest_version") or "")
    resolved_version = str(result.get("version") or version_name or asset.get("latest_version") or "")
    version = db.get_version(settings, asset_id, resolved_version) if resolved_version else None
    glb_path = Path(str(version["glb_path"])) if version and version.get("glb_path") else None
    result["binding_diagnosis"] = binding_diagnosis_status(
        settings,
        asset_id=asset_id,
        asset_version=resolved_version,
        glb_path=glb_path,
    )
    return result


def _normalize_evidence(raw: Any, *, field: str) -> dict[str, Any]:
    if raw is None:
        return {"status": "missing", "reference": "", "note": ""}
    if not isinstance(raw, dict):
        raise GovernanceError(f"{field} 必须是对象", code="invalid_governance_registration")
    status = str(raw.get("status") or "missing").strip().lower()
    reference = str(raw.get("reference") or "").strip()
    note = str(raw.get("note") or "").strip()
    if len(status) > 64 or len(reference) > 1024 or len(note) > 2048:
        raise GovernanceError(f"{field} 字段过长", code="invalid_governance_registration")
    return {"status": status, "reference": reference, "note": note}


def register_asset(settings: Settings, asset_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    asset = db.get_asset(settings, asset_id)
    if not asset:
        raise KeyError("资产不存在")
    category = str(payload.get("category") or "").strip()
    role = str(payload.get("role") or "").strip()
    if not category or not role or len(category) > 80 or len(role) > 80:
        raise GovernanceError("验收登记必须提供 category 和 role", code="invalid_governance_registration")
    purpose = str(payload.get("purpose") or "acceptance_coverage").strip()
    if purpose not in {"acceptance_coverage", "delivery_coverage", "diagnostic_only"}:
        raise GovernanceError("验收用途必须是 acceptance_coverage、delivery_coverage 或 diagnostic_only", code="invalid_governance_registration")
    requested_diagnostic_policy = str(payload.get("diagnostic_policy") or "structural").strip()
    if requested_diagnostic_policy not in {"structural", "binding_required"}:
        raise GovernanceError("诊断策略必须是 structural 或 binding_required", code="invalid_governance_registration")
    diagnostic_policy = _required_diagnostic_policy(category, requested_diagnostic_policy)
    # Client-supplied diagnostic JSON is never trusted or persisted.  Binding
    # evidence is issued separately by the server-side diagnosis job.
    version_name, glb_path = _asset_version_glb(settings, asset)
    if glb_path is None or not glb_path.is_file():
        raise GovernanceError("资产没有可登记的 GLB 文件", code="invalid_governance_registration")
    actual_sha = _file_sha(glb_path)
    actual_bytes = int(glb_path.stat().st_size)
    sample_id = str(payload.get("sample_id") or f"registered:{asset_id}").strip()
    if len(sample_id) > 160:
        raise GovernanceError("sample_id 过长", code="invalid_governance_registration")
    source = _normalize_evidence(payload.get("source"), field="source")
    authorization = _normalize_evidence(payload.get("authorization"), field="authorization")
    registration = db.upsert_asset_governance_registration(
        settings,
        asset_id=asset_id,
        sample_id=sample_id,
        category=category,
        role=role,
        purpose=purpose,
        source=source,
        authorization=authorization,
        diagnostic_policy=diagnostic_policy,
        diagnostic=None,
        asset_version=version_name,
        expected_sha256=actual_sha,
        expected_bytes=actual_bytes,
    )
    return {
        **registration,
        "asset_version": version_name,
        "expected_sha256": actual_sha,
        "expected_bytes": actual_bytes,
        "requested_diagnostic_policy": requested_diagnostic_policy,
    }


def unregister_asset(settings: Settings, asset_id: str) -> bool:
    if not db.get_asset(settings, asset_id):
        raise KeyError("资产不存在")
    return db.delete_asset_governance_registration(settings, asset_id)


def remove_coverage_tags(settings: Settings, asset_id: str) -> list[str]:
    asset = db.get_asset(settings, asset_id)
    if not asset:
        raise KeyError("资产不存在")
    tags = [str(item) for item in (asset.get("tags") or []) if isinstance(item, str)]
    kept = [item for item in tags if item.strip().lower() not in COVERAGE_TAG_MARKERS]
    if kept != tags:
        db.update_asset(settings, asset_id, tags_json=json.dumps(kept, ensure_ascii=False))
    return kept


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def refresh_ledger_file(ledger_path: Path | str | None = None, *, repo_root: Path | None = None) -> dict[str, Any]:
    ledger_path_obj = Path(ledger_path or DEFAULT_LEDGER_PATH).expanduser().resolve()
    repo = (repo_root or Path(__file__).resolve().parents[4]).expanduser().resolve()
    report_workspace = repo / "build" / "was-governance-refresh"
    settings = Settings(
        repo_root=repo,
        workspace_root=report_workspace,
        db_path=(report_workspace / "was.sqlite3"),
        blender_path="", godot_path="", api_token="",
    )
    raw = load_ledger(ledger_path_obj)
    for record in raw.get("records", []):
        if not isinstance(record, dict):
            continue
        rel = str(record.get("path") or "")
        if not rel:
            continue
        path = _resolve_repo_path(repo, rel)
        probe = _file_probe(path)
        if not probe.get("exists"):
            continue
        new_sha = str(probe.get("sha256") or "")
        new_bytes = int(probe.get("bytes") or 0)
        old_sha = str(record.get("sha256") or "")
        old_bytes = record.get("bytes")
        if old_sha == new_sha and old_bytes == new_bytes:
            continue
        history = record.get("audit_history") if isinstance(record.get("audit_history"), list) else []
        history.append({
            "event": "content_changed_requires_reauthorization",
            "previous_sha256": old_sha,
            "previous_bytes": old_bytes,
            "new_sha256": new_sha,
            "new_bytes": new_bytes,
            "previous_category_status": record.get("category_status"),
            "previous_source": copy.deepcopy(record.get("source")),
            "previous_authorization": copy.deepcopy(record.get("authorization")),
        })
        record["audit_history"] = history
        record["sha256"] = new_sha
        record["bytes"] = new_bytes
        record["category_status"] = "unconfirmed"
        record["source"] = {
            "status": "missing",
            "reference": "",
            "note": "内容 SHA/字节变化后旧来源确认失效；需负责人重新确认",
        }
        record["authorization"] = {
            "status": "missing",
            "reference": "",
            "note": "内容 SHA/字节变化后旧授权已失效；需负责人重新确认",
        }
        # The old diagnostic belongs to the old content and must never be
        # copied to the new SHA; the interim evaluation below computes a new
        # content-addressed diagnostic.
        record.pop("diagnostic", None)

    _write_json(ledger_path_obj, raw)
    scanned = evaluate_ledger(
        settings, ledger_path=ledger_path_obj, include_registrations=False, refresh_diagnostics=True,
    )
    by_id = {
        str(item.get("sample_id")): item
        for item in scanned.get("records", [])
        if item.get("origin") == "catalog"
    }
    for record in raw.get("records", []):
        if not isinstance(record, dict):
            continue
        evaluated = by_id.get(str(record.get("sample_id")))
        if evaluated is None:
            continue
        if evaluated.get("sha256") is not None:
            record["sha256"] = evaluated["sha256"]
            record["bytes"] = evaluated["bytes"]
        if isinstance(evaluated.get("diagnostic"), dict) and evaluated["diagnostic"].get("status") in {"completed", "failed"}:
            record["diagnostic"] = evaluated["diagnostic"]
    _write_json(ledger_path_obj, raw)
    # Return the post-write evaluation, including the final ledger digest.
    return evaluate_ledger(
        settings, ledger_path=ledger_path_obj, include_registrations=False, refresh_diagnostics=False,
    )

def _write_evidence(evidence_dir: Path, report: dict[str, Any]) -> None:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    _write_json(evidence_dir / "asset_ledger.json", report)
    _write_json(evidence_dir / "coverage_matrix.json", {
        "ok": report.get("ok"),
        "delivery_ready": report.get("delivery_ready"),
        "summary": report.get("summary"),
        "coverage_matrix": report.get("coverage_matrix"),
        "blockers": report.get("blockers"),
    })
    _write_json(evidence_dir / "raw_hashes.json", {
        "ledger_sha256": report.get("ledger_sha256"),
        "records": [
            {
                "sample_id": item.get("sample_id"),
                "path": item.get("path"),
                "sha256": item.get("sha256"),
                "bytes": item.get("bytes"),
                "recorded_sha256": item.get("recorded_sha256"),
                "coverage_eligible": item.get("coverage_eligible"),
                "blockers": item.get("blockers"),
            }
            for item in report.get("records", [])
        ],
    })
    _write_json(evidence_dir / "summary.json", report.get("summary") or {})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER_PATH)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--evidence-dir", type=Path, default=None)
    parser.add_argument("--refresh-diagnostics", action="store_true")
    parser.add_argument("--write-ledger", action="store_true")
    parser.add_argument("--require-ready", action="store_true")
    args = parser.parse_args(argv)
    repo_root = (args.repo_root or Path(__file__).resolve().parents[4]).expanduser().resolve()
    if args.write_ledger:
        report = refresh_ledger_file(args.ledger, repo_root=repo_root)
    else:
        settings = Settings(
            repo_root=repo_root,
            workspace_root=repo_root / "build" / "was-governance-report",
            db_path=repo_root / "build" / "was-governance-report" / "was.sqlite3",
            blender_path="", godot_path="", api_token="",
        )
        report = evaluate_ledger(
            settings,
            ledger_path=args.ledger,
            include_registrations=False,
            refresh_diagnostics=bool(args.refresh_diagnostics),
        )
    if args.report:
        _write_json(args.report, report)
    if args.evidence_dir:
        _write_evidence(args.evidence_dir, report)
    if not args.report and not args.evidence_dir:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.require_ready and not report.get("delivery_ready"):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
