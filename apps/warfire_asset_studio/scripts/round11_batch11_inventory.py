#!/usr/bin/env python3
"""Read-only inventory and difference table for the batch-11 delivery audit.

The historical handoff package and the historical audit package are never
modified.  This tool only records their actual bytes/hashes beside the
historical manifest declarations and emits an explicit decision per drift.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
DEFAULT_HANDOFF = REPO / "WarfireAssetStudio"
DEFAULT_AUDIT = Path("/Users/wangchangdian/Downloads/WAS-final-audit")
DEFAULT_EVIDENCE = REPO / "docs" / "warfire_asset_studio" / "evidence" / "round11_batch11"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_manifest(base: Path, manifest: Path) -> dict[str, dict[str, Any]]:
    entries: dict[str, dict[str, Any]] = {}
    for raw in manifest.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        declared, relative = raw.split(None, 1)
        relative = relative.strip()
        path = base / relative
        actual = sha256_file(path) if path.is_file() else None
        entries[relative] = {
            "declared": declared.lower(),
            "actual": actual,
            "bytes": path.stat().st_size if path.is_file() else None,
            "status": "match" if actual == declared.lower() else ("missing" if actual is None else "mismatch"),
        }
    return entries


def manifest_rows(base: Path, manifest: Path, scope: str) -> list[dict[str, Any]]:
    return [
        {
            "manifest": str(manifest),
            "scope": scope,
            "relative_path": relative,
            **entry,
        }
        for relative, entry in read_manifest(base, manifest).items()
    ]


def handoff_files(handoff: Path) -> list[Path]:
    return sorted(path for path in handoff.rglob("*") if path.is_file() and not path.is_symlink())


def audit_files(audit_root: Path) -> list[Path]:
    return sorted(path for path in audit_root.rglob("*") if path.is_file() and not path.is_symlink())


def write_csv(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def collect(repo: Path, handoff: Path, audit_root: Path, evidence: Path) -> dict[str, Any]:
    evidence.mkdir(parents=True, exist_ok=True)
    main = read_manifest(handoff, handoff / "SHA256SUMS")
    ui = read_manifest(handoff / "ui", handoff / "ui" / "SHA256SUMS")
    baseline = read_manifest(handoff / "baseline", handoff / "baseline" / "SHA256SUMS")
    files = handoff_files(handoff)
    file_rel = {path.relative_to(handoff).as_posix(): path for path in files}
    mismatched_paths = {rel for rel, item in main.items() if item["status"] != "match"} | {
        f"ui/{rel}" for rel, item in ui.items() if item["status"] != "match"
    }

    snapshot_rows: list[dict[str, Any]] = []
    for relative, path in file_rel.items():
        in_main = relative in main
        ui_rel = relative[3:] if relative.startswith("ui/") else None
        baseline_rel = relative[len("baseline/"):] if relative.startswith("baseline/") else None
        in_ui = ui_rel is not None and ui_rel in ui
        in_baseline = baseline_rel is not None and baseline_rel in baseline
        statuses = [
            main[relative]["status"] if in_main else "unlisted",
            ui[ui_rel]["status"] if in_ui else "unlisted",
            baseline[baseline_rel]["status"] if in_baseline else "unlisted",
        ]
        if relative in mismatched_paths:
            decision = "保留旧包；旧 SHA256SUMS 不改；实际内容纳入新版本快照"
        elif in_main or in_ui or in_baseline:
            decision = "保留旧包；与历史声明一致"
        else:
            decision = "保留旧包；未列入历史清单，纳入新快照清单"
        snapshot_rows.append({
            "relative_path": relative,
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
            "in_main_manifest": in_main,
            "in_ui_manifest": in_ui,
            "in_baseline_manifest": in_baseline,
            "main_declared_sha256": main.get(relative, {}).get("declared", ""),
            "ui_declared_sha256": ui.get(ui_rel or "", {}).get("declared", ""),
            "baseline_declared_sha256": baseline.get(baseline_rel or "", {}).get("declared", ""),
            "main_status": statuses[0],
            "ui_status": statuses[1],
            "baseline_status": statuses[2],
            "decision": decision,
        })

    # The only historical drifts are explicitly characterized here.  The old
    # manifest and files remain untouched; the new snapshot records actual bytes.
    details = {
        "START_CODEX.md": (
            "path_and_package_reference_drift",
            "实际文本把“旁边 WAS_Codex_v1 交接包”写为绝对路径 /Users/wangchangdian/Desktop/gitee/Age-of-Warfire/WarfireAssetStudio；文件内容与历史声明不同。",
        ),
        "ui/README.md": (
            "project_name_drift",
            "实际文本使用《烽火纪元》，历史清单声明对应《终末纪元》版本；仅项目名称/元数据变化。",
        ),
        "ui/index.html": (
            "project_name_drift",
            "实际 HTML 使用《烽火纪元》，历史清单声明对应《终末纪元》版本；仅项目名称/元数据变化。",
        ),
        "ui/checks/acceptance.csv": (
            "line_ending_materialization_drift",
            "历史清单按 CRLF 检查；当前仓库 .gitattributes text=auto/eol=lf 检出 LF。将 LF 规范为 CRLF 后的 SHA-256 与声明一致，内容无变化。",
        ),
    }
    diff_rows: list[dict[str, Any]] = []
    for manifest_path, scope, base, entries in (
        (handoff / "SHA256SUMS", "main", handoff, main),
        (handoff / "ui" / "SHA256SUMS", "ui", handoff / "ui", ui),
        (handoff / "baseline" / "SHA256SUMS", "baseline", handoff / "baseline", baseline),
    ):
        for relative, item in entries.items():
            if item["status"] == "match":
                continue
            absolute_relative = relative if scope == "main" else f"{scope}/{relative}"
            category, detail = details.get(absolute_relative, ("unclassified_manifest_drift", "未分类差异"))
            diff_rows.append({
                "manifest_path": str(manifest_path.relative_to(repo)),
                "manifest_scope": scope,
                "relative_path": relative,
                "absolute_handoff_path": absolute_relative,
                "historical_declared_sha256": item["declared"],
                "actual_sha256": item["actual"] or "",
                "actual_bytes": item["bytes"] if item["bytes"] is not None else "",
                "difference_category": category,
                "difference_detail": detail,
                "decision": "保留旧包（旧 SHA256SUMS/历史审计不改）",
                "new_version_action": "另建 round11-batch11-2027-01-02 快照清单，记录实际 SHA/bytes；不覆盖历史包",
                "evidence": f"{manifest_path.relative_to(repo)}; {handoff.relative_to(repo) / absolute_relative}; git:54fcc45",
            })

    audit_rows: list[dict[str, Any]] = []
    for path in audit_files(audit_root):
        relative = path.relative_to(audit_root).as_posix()
        audit_rows.append({
            "relative_path": relative,
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
            "role": "historical_audit_read_only",
            "decision": "保留旧包；不修改、不重构审计历史",
            "root": str(audit_root),
        })

    snapshot_columns = [
        "relative_path", "bytes", "sha256", "in_main_manifest", "in_ui_manifest", "in_baseline_manifest",
        "main_declared_sha256", "ui_declared_sha256", "baseline_declared_sha256",
        "main_status", "ui_status", "baseline_status", "decision",
    ]
    diff_columns = [
        "manifest_path", "manifest_scope", "relative_path", "absolute_handoff_path",
        "historical_declared_sha256", "actual_sha256", "actual_bytes", "difference_category",
        "difference_detail", "decision", "new_version_action", "evidence",
    ]
    audit_columns = ["relative_path", "bytes", "sha256", "role", "decision", "root"]
    write_csv(evidence / "handoff_snapshot.csv", snapshot_columns, snapshot_rows)
    write_csv(evidence / "handoff_diff.csv", diff_columns, diff_rows)
    write_csv(evidence / "audit_snapshot.csv", audit_columns, audit_rows)

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "historical_package_root": str(handoff),
        "historical_audit_root": str(audit_root),
        "manifest_counts": {"main": len(main), "ui": len(ui), "baseline": len(baseline)},
        "manifest_mismatch_counts": {
            "main": sum(item["status"] != "match" for item in main.values()),
            "ui": sum(item["status"] != "match" for item in ui.values()),
            "baseline": sum(item["status"] != "match" for item in baseline.values()),
        },
        "handoff_file_count": len(snapshot_rows),
        "audit_file_count": len(audit_rows),
        "diff_row_count": len(diff_rows),
        "decisions": {
            "historical_package": "保留旧包（所有差异均不覆盖旧文件/旧清单；另建新版本快照清单）",
            "historical_audit": "保留只读审计包，不改写历史证据",
        },
    }
    (evidence / "inventory_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=REPO)
    parser.add_argument("--handoff", type=Path, default=DEFAULT_HANDOFF)
    parser.add_argument("--audit-root", type=Path, default=DEFAULT_AUDIT)
    parser.add_argument("--evidence-dir", type=Path, default=DEFAULT_EVIDENCE)
    args = parser.parse_args()
    summary = collect(args.repo.resolve(), args.handoff.resolve(), args.audit_root.resolve(), args.evidence_dir.resolve())
    print("ROUND11_BATCH11_INVENTORY_OK " + json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
