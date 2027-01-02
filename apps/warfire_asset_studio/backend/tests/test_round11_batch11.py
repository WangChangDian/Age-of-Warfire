from __future__ import annotations

import csv
import hashlib
import json
import unittest
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
APP_DIR = REPO / "apps" / "warfire_asset_studio"
EVIDENCE = REPO / "docs" / "warfire_asset_studio" / "evidence" / "round11_batch11"
DELIVERY = EVIDENCE / "delivery" / "round11-batch11-2027-01-02"
HANDOFF = REPO / "WarfireAssetStudio"
AUDIT = Path("/Users/wangchangdian/Downloads/WAS-final-audit")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class Round11Batch11DeliveryTests(unittest.TestCase):
    def read_csv(self, path: Path) -> list[dict[str, str]]:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))

    def test_handoff_and_audit_inventory_preserve_old_packages_and_classify_4_plus_3(self) -> None:
        summary = json.loads((EVIDENCE / "inventory_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["manifest_counts"], {"main": 91, "ui": 27, "baseline": 45})
        self.assertEqual(summary["manifest_mismatch_counts"], {"main": 4, "ui": 3, "baseline": 0})
        self.assertEqual(summary["diff_row_count"], 7)
        self.assertEqual(summary["handoff_file_count"], 101)
        self.assertEqual(summary["audit_file_count"], 12)

        differences = self.read_csv(EVIDENCE / "handoff_diff.csv")
        self.assertEqual(len(differences), 7)
        main_mismatches = {row["relative_path"] for row in differences if row["manifest_scope"] == "main"}
        ui_mismatches = {row["relative_path"] for row in differences if row["manifest_scope"] == "ui"}
        self.assertEqual(main_mismatches, {"START_CODEX.md", "ui/README.md", "ui/index.html", "ui/checks/acceptance.csv"})
        self.assertEqual(ui_mismatches, {"README.md", "index.html", "checks/acceptance.csv"})
        self.assertTrue(all(row["decision"].startswith("保留旧包") for row in differences))
        self.assertTrue(all("不覆盖历史包" in row["new_version_action"] for row in differences))

        # The CSV manifest was generated from the CRLF representation; the
        # tracked checkout is LF by .gitattributes. Normalizing only line endings
        # must reproduce the historical declaration without modifying the file.
        declared = next(row["historical_declared_sha256"] for row in differences if row["manifest_scope"] == "ui" and row["relative_path"] == "checks/acceptance.csv")
        actual_csv = (HANDOFF / "ui" / "checks" / "acceptance.csv").read_bytes()
        self.assertNotIn(b"\r\n", actual_csv)
        self.assertEqual(hashlib.sha256(actual_csv.replace(b"\n", b"\r\n")).hexdigest(), declared)

        snapshot = self.read_csv(EVIDENCE / "handoff_snapshot.csv")
        self.assertEqual(len(snapshot), 101)
        for row in snapshot:
            path = HANDOFF / row["relative_path"]
            self.assertEqual(sha256_file(path), row["sha256"], row["relative_path"])
            self.assertEqual(path.stat().st_size, int(row["bytes"]), row["relative_path"])
            self.assertTrue(row["decision"].startswith("保留旧包"))

        self.assertTrue(AUDIT.is_dir(), "historical audit package must remain available read-only")
        audit_rows = self.read_csv(EVIDENCE / "audit_snapshot.csv")
        actual_audit_files = sorted(path.relative_to(AUDIT).as_posix() for path in AUDIT.rglob("*") if path.is_file())
        self.assertEqual([row["relative_path"] for row in audit_rows], actual_audit_files)
        for row in audit_rows:
            path = AUDIT / row["relative_path"]
            self.assertEqual(sha256_file(path), row["sha256"])
            self.assertEqual(path.stat().st_size, int(row["bytes"]))
            self.assertIn("保留旧包", row["decision"])

    def test_versioned_delivery_manifest_and_sha256sums_match_frozen_artifacts(self) -> None:
        manifest = json.loads((DELIVERY / "delivery_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["schema_version"], 1)
        self.assertEqual(manifest["version"], "round11-batch11-2027-01-02")
        self.assertEqual(manifest["status"], "整改中 / 待监督独立复验")
        self.assertEqual(manifest["release"]["bytes"], 91456554)
        self.assertEqual(manifest["release"]["files"], 2414)
        self.assertEqual(manifest["release"]["mach_o"], 98)
        self.assertEqual(manifest["release"]["sbom_packages"], 514)
        self.assertFalse(manifest["release"]["developer_id_signed"])
        self.assertFalse(manifest["release"]["notarized"])
        self.assertFalse(manifest["source"]["committed_or_pushed"])
        self.assertEqual(manifest["source"]["head"], "1d0cc46c36886d3a2a9d51ae9765d3b4595ce976")
        self.assertEqual(manifest["handoff_decision"]["decision"], "保留旧包")
        self.assertEqual(manifest["handoff_decision"]["manifest_difference_counts"], {"main": 4, "ui": 3, "baseline": 0})

        checksum_path = DELIVERY / "SHA256SUMS"
        entries: list[tuple[str, str]] = []
        for line in checksum_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            digest, relative = line.split(None, 1)
            entries.append((digest.lower(), relative.strip()))
        self.assertGreater(len(entries), 2500)
        self.assertTrue(any(path == "apps/warfire_asset_studio/dist/Warfire Asset Studio.app/Contents/MacOS/warfire-asset-studio" for _, path in entries))
        self.assertTrue(any(path == "apps/warfire_asset_studio/frontend/dist/index.html" for _, path in entries))
        self.assertTrue(any(path == "apps/warfire_asset_studio/backend/warfire_asset_studio/generation.py" for _, path in entries))
        for digest, relative in entries:
            path = REPO / relative
            self.assertTrue(path.is_file(), f"missing delivery entry: {relative}")
            self.assertEqual(sha256_file(path), digest, relative)
        release_root = REPO / "apps" / "warfire_asset_studio" / "dist" / "Warfire Asset Studio.app"
        release_files = sum(1 for path in release_root.rglob("*") if path.is_file() and not path.is_symlink())
        self.assertEqual(release_files, 2414)
        self.assertEqual(sum(1 for path in release_root.rglob("*") if path.name.endswith((".pyc", ".pyo")) or "__pycache__" in path.parts), 0)

    def test_batch11_docs_report_closed_batches_pending_boundaries_and_ui54_counts(self) -> None:
        readme = (APP_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn("R11-B11-01、R11-B11-02、R11-B11-03 整改中 / 待监督独立复验", readme)
        self.assertIn("批次 10", readme)
        self.assertIn("已由监督独立复验通过并全部关闭", readme)
        packaging = (REPO / "docs" / "warfire_asset_studio" / "PACKAGING.md").read_text(encoding="utf-8")
        self.assertIn("批次 11", packaging)
        self.assertIn("91456554", packaging)
        self.assertIn("R10-19", packaging)
        self.assertIn("ad-hoc", packaging)
        self.assertIn("未公证", packaging)
        status = (REPO / "docs" / "STATUS.md").read_text(encoding="utf-8")
        self.assertTrue(status.startswith("# 烽火纪元当前状态"))
        self.assertIn("R11-B11-01/B11-02/B11-03 整改中 / 待监督独立复验", status)
        ui54 = self.read_csv(REPO / "docs" / "warfire_asset_studio" / "evidence" / "round11_batch10" / "ui54_results.csv")
        counts = Counter(row["实际结果"] for row in ui54)
        self.assertEqual(len(ui54), 54)
        self.assertEqual(counts, {"通过": 15, "部分": 9, "未执行": 30})
        self.assertIn("delivery_ready=false", readme)
        self.assertIn("52 骨", readme)
        self.assertIn("basic_placeholder", readme)


if __name__ == "__main__":
    unittest.main()
