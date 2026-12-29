from __future__ import annotations

import subprocess
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parents[4]
APP_DIR = REPO / "apps" / "warfire_asset_studio"
BUILD_SCRIPT = APP_DIR / "scripts" / "build_app.sh"
README = APP_DIR / "README.md"
PACKAGING = REPO / "docs" / "warfire_asset_studio" / "PACKAGING.md"
DEFAULT_APP_RELATIVE = "apps/warfire_asset_studio/dist/Warfire Asset Studio.app"
DATA_DIRECTORY = "~/Library/Application Support/Warfire Asset Studio/workspace"


class PortableAppDeliveryContractTests(unittest.TestCase):
    def _assert_contains(self, text: str, phrases: list[str], subject: str) -> None:
        folded = text.casefold()
        missing = [phrase for phrase in phrases if phrase.casefold() not in folded]
        self.assertEqual(missing, [], f"{subject} is missing delivery contract text: {missing}")

    def test_release_build_publishes_only_verified_app_to_fixed_dist_path(self) -> None:
        script = BUILD_SCRIPT.read_text(encoding="utf-8")
        for needle in (
            'DIST_DIR="${APP_DIR}/dist"',
            'DELIVERABLE_APP="${DIST_DIR}/Warfire Asset Studio.app"',
            'PUBLISH_STAGE_APP="${PUBLISH_STAGE_DIR}/Warfire Asset Studio.app"',
            '/usr/bin/ditto "${APP_PATH}" "${PUBLISH_STAGE_APP}"',
            '"${PYTHON_BIN}" "${SCRIPT_DIR}/package_verify.py" "${PUBLISH_STAGE_APP}"',
            '/usr/bin/codesign --verify --deep --strict --verbose=2 "${PUBLISH_STAGE_APP}"',
            'os.replace(staged, final)',
            'printf \'WAS_APP_READY %s\\n\' "${DELIVERABLE_APP}"',
        ):
            self.assertIn(needle, script)

        ordered_steps = (
            '"${PYTHON_BIN}" "${SCRIPT_DIR}/package_verify.py" "${APP_PATH}" --smoke',
            '/usr/bin/ditto "${APP_PATH}" "${PUBLISH_STAGE_APP}"',
            '"${PYTHON_BIN}" "${SCRIPT_DIR}/package_verify.py" "${PUBLISH_STAGE_APP}"',
            '/usr/bin/codesign --verify --deep --strict --verbose=2 "${PUBLISH_STAGE_APP}"',
            'os.replace(staged, final)',
        )
        positions = [script.index(step) for step in ordered_steps]
        self.assertEqual(positions, sorted(positions), "release publication must follow source verification, staged verification, then atomic publication")

    def test_default_dist_delivery_is_ignored_by_git(self) -> None:
        if (REPO / ".git").exists():
            proc = subprocess.run(
                ["git", "-C", str(REPO), "check-ignore", "-q", "--no-index", DEFAULT_APP_RELATIVE],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, "release dist delivery must be ignored by git")
            return
        # Isolated source snapshots intentionally have no .git; verify the
        # canonical ignore rule without making the whole gate fail-on-env.
        ignore_lines = (REPO / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("apps/warfire_asset_studio/dist/", ignore_lines)

    def test_readme_describes_direct_app_as_default(self) -> None:
        readme = README.read_text(encoding="utf-8")
        self._assert_contains(
            readme,
            [
                DEFAULT_APP_RELATIVE,
                "直接双击",
                "不需要 zip/dmg",
                "解压",
                "安装器",
                "终端命令",
                "install_app.sh",
                "可选",
                ".previous",
                DATA_DIRECTORY,
                "App 本体只读",
                "网络下载",
                "quarantine",
                "Gatekeeper",
                "ad-hoc",
                "Developer ID",
                "公证",
                "暂缓",
                "Downloads",
                "/api/health",
            ],
            "README.md",
        )
        for stale in (
            "R9-01～R9-05 整改中",
            "R9-01～R9-05 未关闭",
            "Ran 195 tests",
            "98 modules",
            "bytes=90438150",
            "33/33",
        ):
            self.assertNotIn(stale, readme, f"README.md 状态漂移: {stale}")
        self._assert_contains(
            readme,
            [
                "R9-03/R9-04/R9-05",
                "R10-02/R10-03/R10-11/R10-13",
                "整改中/待监督独立复验",
                "231 tests",
                "103 modules",
                "90634397",
                "35/35",
            ],
            "README.md",
        )

    def test_packaging_documents_delivery_data_and_signing_boundaries(self) -> None:
        packaging = PACKAGING.read_text(encoding="utf-8")
        self._assert_contains(
            packaging,
            [
                DEFAULT_APP_RELATIVE,
                "直接双击",
                "不需要 zip/dmg",
                "解压",
                "安装器",
                "终端命令",
                "install_app.sh",
                "可选",
                ".previous",
                DATA_DIRECTORY,
                "只读",
                "网络下载",
                "quarantine",
                "Gatekeeper",
                "ad-hoc",
                "Developer ID",
                "公证",
                "暂缓",
                "临时用户目录",
                "Downloads",
                "/api/health",
            ],
            "PACKAGING.md",
        )


if __name__ == "__main__":
    unittest.main()
