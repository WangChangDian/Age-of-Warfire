from __future__ import annotations

import ast
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from warfire_asset_studio import mounts, pipeline
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.subprocess_env import clean_subprocess_env


REPO = Path(__file__).resolve().parents[4]
APP_DIR = REPO / "apps" / "warfire_asset_studio"
PACKAGE_DIR = APP_DIR / "backend" / "warfire_asset_studio"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
NO_BYTECODE_EXPR = "import sys; sys.dont_write_bytecode=True"
ADAPTERS = (
    "bind_template.py",
    "bone_edit.py",
    "apply_actions.py",
    "extract_rest_record.py",
    "render_sprites.py",
    "compose_mount.py",
    "apply_equipment.py",
    "edit_weights.py",
    "mesh_repair.py",
    "build_mount_fixture.py",
)


def _fake_blender(root: Path) -> Path:
    executable = root / "FakeBlender"
    executable.write_text("#!/bin/sh\nexit 99\n", encoding="utf-8")
    executable.chmod(executable.stat().st_mode | stat.S_IXUSR)
    return executable


class BlenderNoBytecodeContractTests(unittest.TestCase):
    def test_shared_blender_command_places_no_bytecode_expr_before_python(self) -> None:
        from warfire_asset_studio.subprocess_env import blender_script_command

        script = Path("/tmp/was_probe.py")
        command = blender_script_command(
            "/Applications/Blender.app/Contents/MacOS/Blender",
            script,
            "--",
            "--config",
            "/tmp/was_config.json",
        )
        expr_index = command.index("--python-expr")
        python_index = command.index("--python")
        self.assertLess(expr_index, python_index, command)
        self.assertEqual(command[expr_index + 1], NO_BYTECODE_EXPR)
        self.assertEqual(command[python_index + 1], str(script))
        self.assertEqual(
            command,
            [
                "/Applications/Blender.app/Contents/MacOS/Blender",
                "--background",
                "--factory-startup",
                "--python-expr",
                NO_BYTECODE_EXPR,
                "--python",
                str(script),
                "--",
                "--config",
                "/tmp/was_config.json",
            ],
        )

    def test_all_production_blender_call_sites_use_shared_safe_command(self) -> None:
        pipeline_source = (PACKAGE_DIR / "pipeline.py").read_text(encoding="utf-8")
        mounts_source = (PACKAGE_DIR / "mounts.py").read_text(encoding="utf-8")
        self.assertNotIn("--python", pipeline_source)
        self.assertNotIn("--python", mounts_source)
        self.assertGreaterEqual(pipeline_source.count("blender_script_command("), 3)
        self.assertGreaterEqual(mounts_source.count("blender_script_command("), 1)

    def test_pipeline_adapter_invocation_sets_no_bytecode_before_python(self) -> None:
        with tempfile.TemporaryDirectory(prefix="was_r11_pipeline_cmd_") as temp:
            root = Path(temp)
            settings = load_settings(
                repo_root=REPO,
                workspace_root=root / "workspace",
                api_token="r11-test",
                blender_path=str(_fake_blender(root)),
                godot_path=str(root / "Godot"),
            )
            job_dir = root / "job"
            job_dir.mkdir()
            captured: dict[str, list[str]] = {}

            def fake_run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                captured["command"] = list(command)
                return subprocess.CompletedProcess(command, 1, "stdout", "stderr")

            with patch.object(pipeline.subprocess, "run", side_effect=fake_run):
                with self.assertRaises(RuntimeError):
                    pipeline._run_blender_adapter(
                        settings,
                        script_name="bind_template.py",
                        config_path=root / "config.json",
                        report_path=root / "report.json",
                        job_dir=job_dir,
                        log_prefix="test",
                        timeout=1,
                    )
            command = captured["command"]
            self.assertLess(command.index("--python-expr"), command.index("--python"), command)
            self.assertEqual(command[command.index("--python-expr") + 1], NO_BYTECODE_EXPR)

    def test_mounts_blender_invocation_sets_no_bytecode_before_python(self) -> None:
        with tempfile.TemporaryDirectory(prefix="was_r11_mounts_cmd_") as temp:
            root = Path(temp)
            settings = load_settings(
                repo_root=REPO,
                workspace_root=root / "workspace",
                api_token="r11-test",
                blender_path=str(_fake_blender(root)),
                godot_path=str(root / "Godot"),
            )
            job_dir = root / "job"
            job_dir.mkdir()
            report_path = root / "report.json"
            report_path.write_text('{"ok": true}\n', encoding="utf-8")
            captured: dict[str, list[str]] = {}

            def fake_run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                captured["command"] = list(command)
                return subprocess.CompletedProcess(command, 0, "stdout", "stderr")

            with patch.object(mounts.subprocess, "run", side_effect=fake_run):
                mounts._run_blender(
                    settings,
                    "compose_mount.py",
                    root / "config.json",
                    report_path,
                    job_dir,
                    "test",
                    timeout=1,
                )
            command = captured["command"]
            self.assertLess(command.index("--python-expr"), command.index("--python"), command)
            self.assertEqual(command[command.index("--python-expr") + 1], NO_BYTECODE_EXPR)

    def test_blender_adapters_set_dont_write_bytecode_before_local_imports(self) -> None:
        script_dir = PACKAGE_DIR / "blender_scripts"
        for name in ADAPTERS:
            with self.subTest(adapter=name):
                path = script_dir / name
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
                guard_lines: list[int] = []
                for node in ast.walk(tree):
                    if not isinstance(node, ast.Assign):
                        continue
                    if not (
                        isinstance(node.value, ast.Constant)
                        and node.value.value is True
                    ):
                        continue
                    for target in node.targets:
                        if (
                            isinstance(target, ast.Attribute)
                            and isinstance(target.value, ast.Name)
                            and target.value.id == "sys"
                            and target.attr == "dont_write_bytecode"
                        ):
                            guard_lines.append(node.lineno)
                self.assertTrue(guard_lines, f"{name} 未设置 sys.dont_write_bytecode = True")
                guard_line = min(guard_lines)
                function_lines = [
                    node.lineno
                    for node in tree.body
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                self.assertTrue(function_lines, f"{name} 缺少函数定义")
                self.assertLess(
                    guard_line,
                    min(function_lines),
                    f"{name} 必须在文件顶部、函数和本地导入之前禁用字节码",
                )
                boundary_lines: list[int] = []
                for node in ast.walk(tree):
                    if isinstance(node, ast.ImportFrom):
                        module = node.module or ""
                        if module == "rig_fit" or module.startswith("warfire_asset_studio"):
                            boundary_lines.append(node.lineno)
                    if (
                        isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "exec_module"
                    ):
                        boundary_lines.append(node.lineno)
                if boundary_lines:
                    self.assertLess(
                        guard_line,
                        min(boundary_lines),
                        f"{name} 必须在本地导入/spec.loader.exec_module 之前禁用字节码",
                    )

    @unittest.skipUnless(Path(BLENDER).is_file(), "缺少 Blender 5.3.1")
    def test_real_blender_python_expr_suppresses_local_import_bytecode(self) -> None:
        with tempfile.TemporaryDirectory(prefix="was_r11_blender_nobc_") as temp:
            root = Path(temp)
            (root / "local_dependency.py").write_text("VALUE = 41\n", encoding="utf-8")
            probe = root / "probe.py"
            probe.write_text(
                "import sys\n"
                "from pathlib import Path\n"
                "sys.path.insert(0, str(Path(__file__).resolve().parent))\n"
                "assert sys.dont_write_bytecode is True, repr(sys.dont_write_bytecode)\n"
                "import local_dependency\n"
                "print('WAS_BLENDER_NO_BYTECODE_OK', local_dependency.VALUE + 1)\n",
                encoding="utf-8",
            )
            env = clean_subprocess_env(temp_dir=root / "tmp")
            env["PYTHONDONTWRITEBYTECODE"] = "0"
            env.pop("PYTHONPYCACHEPREFIX", None)
            proc = subprocess.run(
                [
                    BLENDER,
                    "--background",
                    "--factory-startup",
                    "--python-exit-code",
                    "1",
                    "--python-expr",
                    NO_BYTECODE_EXPR,
                    "--python",
                    str(probe),
                ],
                cwd=str(root),
                env=env,
                text=True,
                capture_output=True,
                timeout=120,
            )
            self.assertEqual(proc.returncode, 0, (proc.stdout + proc.stderr)[-1600:])
            self.assertIn("WAS_BLENDER_NO_BYTECODE_OK", proc.stdout)
            self.assertEqual(list(root.rglob("__pycache__")), [])
            self.assertEqual(list(root.rglob("*.pyc")), [])
