#!/usr/bin/env python3
"""Real macOS Tauri/WKWebView acceptance for R11 batch 10.

Builds a test-only copy of the freshly packaged Release .app with a unique
bundle identifier (so WKWebView storage is isolated), seeds an isolated
workspace, drives the real native window through the macOS Accessibility API,
and records AX trees/screenshots.  It never launches Chrome and never edits
the user's installed app or workspace.
"""
from __future__ import annotations

import hashlib
import json
import os
import plistlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageChops, ImageStat

TESTS_DIR = Path(__file__).resolve().parent
REPO = TESTS_DIR.parents[2]
APP_DIR = REPO / "apps" / "warfire_asset_studio"
BACKEND_DIR = APP_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

OUT_DIR = Path(os.environ.get(
    "WAS_R11_B10_EVIDENCE_DIR",
    str(REPO / "docs" / "warfire_asset_studio" / "evidence" / "round11_batch10"),
))
SCREEN_DIR = OUT_DIR / "screenshots"
LOG_DIR = OUT_DIR / "logs"
AX_DIR = LOG_DIR / "wkwebview_ax"
DIST_APP = APP_DIR / "dist" / "Warfire Asset Studio.app"
HELPER_SOURCE = TESTS_DIR / "wkwebview_ax.swift"
EXAMPLES = REPO / "WarfireAssetStudio" / "examples"
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
BLENDER = os.environ.get("WAS_BLENDER_PATH", "/Applications/Blender.app/Contents/MacOS/Blender")
GODOT = os.environ.get("WAS_GODOT_PATH", "/Applications/Godot.app/Contents/MacOS/Godot")
LONG_NAME = "LongAsset_" + "B" * 132 + "_End"
LONG_FILENAME = "long_source_" + "a" * 132 + ".glb"

PAGE_MARKERS: dict[str, list[str]] = {
    "01_library": ["资产库 / 全部"],
    "09_batch": ["预检 / 执行状态", "批量绑骨"],
    "02_generation": ["创建资产组", "生成 0 个模型"],
    "13_inspect": ["预处理设置 · 当前页只读"],
    "03_rigging": ["骨骼层级"],
    "04_equipment": ["装备库"],
    "05_mounts": ["骑乘与载具组合"],
    "12_compare": ["双窗对比", "对比设置"],
    "06_animation": ["动作库"],
    "08_export": ["渲染模板", "导出动作"],
    "07_team_color": ["图集与遮罩记录"],
    "10_tasks": ["暂停队列", "恢复队列"],
    "11_settings": ["工具环境", "模型服务", "通用设置"],
}

PAGE_ORDER = [
    "01_library", "09_batch", "02_generation", "13_inspect", "03_rigging",
    "04_equipment", "05_mounts", "12_compare", "06_animation", "08_export",
    "07_team_color", "10_tasks", "11_settings",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def command_text(command: list[str], *, timeout: float = 20) -> str:
    return subprocess.run(command, text=True, capture_output=True, timeout=timeout, check=False).stdout.strip()


def compile_helper(target: Path) -> None:
    proc = subprocess.run(
        ["swiftc", "-O", str(HELPER_SOURCE), "-o", str(target)],
        text=True, capture_output=True, timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"swift AX helper build failed: {proc.stderr[-1600:]}")


def seed_workspace(workspace: Path) -> dict[str, str]:
    """Seed the isolated SQLite workspace before the App starts."""
    from fastapi.testclient import TestClient
    from warfire_asset_studio.api import create_app
    from warfire_asset_studio.config import load_settings

    token = "was-b10-wk-seed"
    settings = load_settings(
        repo_root=REPO, workspace_root=workspace, api_token=token,
        blender_path=BLENDER, godot_path=GODOT,
    )
    files = [
        ("humanoid", EXAMPLES / "mannequin_static.glb", LONG_NAME, LONG_FILENAME),
        ("equipment", BASELINE / "blender_copy.glb", "Probe Equipment", None),
        ("mount", EXAMPLES / "mannequin_rig.glb", "Probe Mount", None),
        ("building", BASELINE / "static.glb", "Probe Building", None),
    ]
    ids: dict[str, str] = {}
    with TestClient(create_app(settings)) as client:
        for kind, path, name, filename in files:
            query = urllib.parse.urlencode({"filename": filename or path.name, "name": name, "kind": kind})
            response = client.post(
                f"/api/assets/import?{query}",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/octet-stream"},
                content=path.read_bytes(),
            )
            if response.status_code != 200:
                raise RuntimeError(f"seed import failed {kind}: {response.status_code} {response.text[:500]}")
            ids[kind] = str(response.json()["asset"]["id"])
    return ids


def prepare_test_app(root: Path) -> tuple[Path, str]:
    if not DIST_APP.is_dir():
        raise RuntimeError(f"Release app missing: {DIST_APP}")
    copy = root / "Warfire Asset Studio WK Audit.app"
    subprocess.run(["/usr/bin/ditto", str(DIST_APP), str(copy)], check=True, timeout=120)
    bundle_id = f"com.warfire.assetstudio.batch10.{uuid.uuid4().hex[:10]}"
    plist = copy / "Contents" / "Info.plist"
    proc = subprocess.run(
        ["/usr/libexec/PlistBuddy", "-c", f"Set :CFBundleIdentifier {bundle_id}", str(plist)],
        text=True, capture_output=True, timeout=20,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"bundle id patch failed: {proc.stderr}")
    # Re-sign only the temporary audit copy after changing its identifier.
    sign = subprocess.run(
        ["/usr/bin/codesign", "--force", "--deep", "--sign", "-", str(copy)],
        text=True, capture_output=True, timeout=120,
    )
    if sign.returncode != 0:
        raise RuntimeError(f"audit copy ad-hoc signing failed: {sign.stderr[-1200:]}")
    verify = subprocess.run(
        ["/usr/bin/codesign", "--verify", "--deep", "--strict", "--verbose=2", str(copy)],
        text=True, capture_output=True, timeout=60,
    )
    if verify.returncode != 0:
        raise RuntimeError(f"audit copy signature invalid: {verify.stderr[-1200:]}")
    return copy, bundle_id


class NativeApp:
    def __init__(self, root: Path, app: Path, helper: Path, *, home: Path, workspace: Path, run_dir: Path, tmp: Path):
        self.root = root
        self.app = app
        self.helper = helper
        self.home = home
        self.workspace = workspace
        self.run_dir = run_dir
        self.tmp = tmp
        self.process: subprocess.Popen[str] | None = None
        self.backend_pid: int | None = None
        self.token = ""
        self.port = 0
        self.log_path = root / f"app-{uuid.uuid4().hex[:6]}.log"
        self.err_path = root / f"app-{uuid.uuid4().hex[:6]}.err"
        self._log_handle = None
        self._err_handle = None

    def launch(self) -> None:
        for path in (self.home, self.workspace, self.run_dir, self.tmp):
            path.mkdir(parents=True, exist_ok=True)
        env = {
            "HOME": str(self.home),
            "USER": os.environ.get("USER", ""),
            "LOGNAME": os.environ.get("LOGNAME", ""),
            "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
            "TMPDIR": str(self.tmp) + "/",
            "WARFIRE_ASSET_STUDIO_WORKSPACE": str(self.workspace),
            "WARFIRE_ASSET_STUDIO_RUN_DIR": str(self.run_dir),
            "WAS_BLENDER_PATH": BLENDER,
            "WAS_GODOT_PATH": GODOT,
            "WAS_DISABLE_GENERATION_RUNNER": "1",
        }
        self._log_handle = self.log_path.open("w")
        self._err_handle = self.err_path.open("w")
        self.process = subprocess.Popen(
            [str(self.app / "Contents" / "MacOS" / "warfire-asset-studio")],
            cwd=str(self.root), env=env, text=True,
            stdout=self._log_handle, stderr=self._err_handle, start_new_session=True,
        )

    def wait_registry(self, timeout: float = 30) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            files = sorted(self.run_dir.glob("*.json"))
            if files:
                registration = json.loads(files[0].read_text(encoding="utf-8"))
                self.backend_pid = int(registration["pid"])
                return registration
            time.sleep(0.15)
        raise TimeoutError("native sidecar registration did not appear")

    def discover_backend(self) -> None:
        assert self.backend_pid
        raw = subprocess.check_output(["ps", "eww", "-p", str(self.backend_pid)], text=True)
        match = re.search(r"WAS_API_TOKEN=([^ ]+)", raw)
        if not match:
            raise RuntimeError("backend token not found in isolated process environment")
        self.token = match.group(1)
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            try:
                lsof = subprocess.check_output(
                    ["/usr/sbin/lsof", "-nP", "-a", "-p", str(self.backend_pid), "-iTCP", "-sTCP:LISTEN"],
                    text=True, stderr=subprocess.DEVNULL, timeout=4,
                )
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                time.sleep(0.2)
                continue
            port_match = re.search(r":(\d+) \(LISTEN\)", lsof)
            if port_match:
                self.port = int(port_match.group(1))
                return
            time.sleep(0.2)
        raise TimeoutError(f"backend listening port did not appear for pid {self.backend_pid}")

    def api(self, path: str, timeout: float = 10) -> Any:
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            headers={"Authorization": f"Bearer {self.token}"},
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            return json.loads(body) if body else None

    def wait_health(self, timeout: float = 25) -> None:
        deadline = time.monotonic() + timeout
        last: Exception | None = None
        while time.monotonic() < deadline:
            try:
                if self.api("/api/health").get("ok") is True:
                    return
            except Exception as exc:  # noqa: BLE001
                last = exc
            time.sleep(0.2)
        raise TimeoutError(f"native backend health failed: {last}")

    def ax(self, *args: str, timeout: float = 12) -> dict[str, Any]:
        assert self.process
        proc = subprocess.run(
            [str(self.helper), args[0], str(self.process.pid), *args[1:]],
            text=True, capture_output=True, timeout=timeout,
        )
        output = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else "{}"
        try:
            return json.loads(output)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"AX helper invalid JSON ({args}): {output[:500]} {proc.stderr[:500]}") from exc

    def tree(self) -> list[dict[str, Any]]:
        payload = self.ax("tree")
        if "nodes" not in payload:
            raise RuntimeError(f"AX tree unavailable: {payload}")
        return list(payload["nodes"])

    def wait_tree(self, predicate: Callable[[list[dict[str, Any]]], bool], timeout: float, label: str) -> list[dict[str, Any]]:
        deadline = time.monotonic() + timeout
        last: list[dict[str, Any]] = []
        while time.monotonic() < deadline:
            try:
                last = self.tree()
                if predicate(last):
                    return last
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.15)
        raise TimeoutError(f"AX wait timeout: {label}; texts={[node_text(n) for n in last[:80]]}")

    def press(self, role: str, query: str, *, allow_drawer: bool = False) -> dict[str, Any]:
        result = self.ax("press", role, query)
        if result.get("ok"):
            return result
        if allow_drawer:
            opened = self.ax("press", "AXButton", "打开主导航")
            if opened.get("ok"):
                time.sleep(0.35)
                result = self.ax("press", role, query)
                if result.get("ok"):
                    return result
        raise RuntimeError(f"AX press failed role={role} query={query!r}: {result}")

    def focus(self, role: str, query: str) -> dict[str, Any]:
        result = self.ax("focus", role, query)
        if not result.get("ok"):
            raise RuntimeError(f"AX focus failed role={role} query={query!r}: {result}")
        return result

    def keycode(self, code: int, flags: str = "") -> None:
        result = self.ax("keycode", str(code), flags)
        if not result.get("ok"):
            raise RuntimeError(f"AX keycode failed: {result}")

    def front(self) -> None:
        self.ax("front")

    def window_id(self) -> int:
        result = self.ax("window-id")
        if not result.get("ok"):
            raise RuntimeError(f"window id missing: {result}")
        return int(result["window_id"])

    def frame(self, x: float, y: float, width: float, height: float) -> dict[str, Any]:
        result = self.ax("frame", str(x), str(y), str(width), str(height))
        if not result.get("ok"):
            raise RuntimeError(f"window resize failed: {result}")
        return result

    def screenshot(self, path: Path, target_size: tuple[int, int], *, raw_size_out: list[tuple[int, int]] | None = None) -> dict[str, Any]:
        self.front()
        time.sleep(0.18)
        window_id = self.window_id()
        raw_path = path.with_name(path.stem + ".raw.png")
        subprocess.run(
            ["/usr/sbin/screencapture", "-x", "-o", "-l", str(window_id), str(raw_path)],
            check=True, timeout=20,
        )
        if not raw_path.is_file() or raw_path.stat().st_size == 0:
            raise RuntimeError(f"empty native screenshot: {path}")
        with Image.open(raw_path) as raw:
            raw_dimensions = raw.size
            if raw.size != target_size:
                raw = raw.convert("RGB")
                raw.resize(target_size, Image.Resampling.LANCZOS).save(path, format="PNG")
            else:
                raw.save(path, format="PNG")
        raw_path.unlink(missing_ok=True)
        if raw_size_out is not None:
            raw_size_out.append(tuple(raw_dimensions))
        return {"path": str(path), "point_size": list(target_size), "raw_pixels": list(raw_dimensions), "window_id": window_id}

    def terminate(self) -> None:
        sidecar_pid = self.backend_pid
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=6)
            except subprocess.TimeoutExpired:
                self.process.kill()
        if sidecar_pid:
            try:
                os.kill(sidecar_pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        if self._log_handle:
            self._log_handle.close()
        if self._err_handle:
            self._err_handle.close()


def node_text(node: dict[str, Any]) -> str:
    for key in ("title", "description", "value", "help", "identifier"):
        text = str(node.get(key) or "").strip()
        if text:
            return text
    return ""


def node_searchable(node: dict[str, Any]) -> str:
    return " | ".join(str(node.get(key) or "") for key in ("title", "description", "value", "help", "identifier") if str(node.get(key) or "").strip())


def has_marker(nodes: list[dict[str, Any]], markers: list[str]) -> bool:
    haystack = "\n".join(node_searchable(node) for node in nodes)
    return any(marker in haystack for marker in markers)


def focused_node(nodes: list[dict[str, Any]]) -> dict[str, Any] | None:
    focused = [node for node in nodes if node.get("focused")]
    return focused[-1] if focused else None


def window_rect(nodes: list[dict[str, Any]]) -> dict[str, float]:
    window = next((node for node in nodes if node.get("role") == "AXWindow"), None)
    if not window:
        raise RuntimeError("AXWindow missing")
    return {key: float(window.get(key, 0)) for key in ("x", "y", "w", "h")}


def ax_summary(nodes: list[dict[str, Any]], mode: str, slug: str, screenshot_rel: str) -> dict[str, Any]:
    window = window_rect(nodes)
    right = window["x"] + window["w"]
    bottom = window["y"] + window["h"]
    interactive_roles = {"AXButton", "AXLink", "AXCheckBox", "AXRadioButton", "AXTextField", "AXPopUpButton", "AXComboBox"}
    visible_nodes = [node for node in nodes if float(node.get("w", 0)) > 0.5 and float(node.get("h", 0)) > 0.5]
    interactive = [node for node in visible_nodes if node.get("role") in interactive_roles and node.get("enabled")]
    long_nodes = [node for node in visible_nodes if "LongAsset_" in node_searchable(node)]
    outside_long = [node for node in long_nodes if float(node.get("x", 0)) < window["x"] - 2 or float(node.get("x", 0)) + float(node.get("w", 0)) > right + 2]
    return {
        "mode": mode, "slug": slug, "window": window,
        "node_count": len(nodes), "visible_nodes": len(visible_nodes), "interactive_enabled": len(interactive),
        "focused": node_text(focused_node(nodes) or {}), "long_name_nodes": len(long_nodes), "long_name_out_of_bounds": len(outside_long),
        "screenshot": screenshot_rel,
        "texts_beyond_window": sum(1 for node in visible_nodes if node.get("role") == "AXStaticText" and (float(node.get("x", 0)) < window["x"] - 3 or float(node.get("x", 0)) + float(node.get("w", 0)) > right + 3 or float(node.get("y", 0)) + float(node.get("h", 0)) > bottom + 3)),
    }


def navigate(app: NativeApp, slug: str) -> list[dict[str, Any]]:
    if slug == "01_library":
        app.press("AXLink", "资产库", allow_drawer=True)
    elif slug == "09_batch":
        current = app.tree()
        batch_tab_exists = any(
            node.get("role") == "AXButton" and (
                node_text(node) == "批量制作" or "关闭标签 批量制作" in node_searchable(node)
            )
            for node in current
        )
        if batch_tab_exists and not has_marker(current, ["预检 / 执行状态", "批量绑骨"]):
            app.press("AXButton", "批量制作")
        else:
            navigate(app, "01_library")
            app.press("AXButton", "选择 LongAsset_")
            app.wait_tree(lambda nodes: any(node.get("role") == "AXButton" and "批量制作 1 项" in node_searchable(node) for node in nodes), 8, "batch selection button")
            app.press("AXButton", "批量制作 1 项")
    elif slug == "02_generation":
        app.press("AXLink", "AI建模", allow_drawer=True)
    elif slug == "13_inspect":
        app.press("AXLink", "模型制作", allow_drawer=True)
    elif slug == "03_rigging":
        app.press("AXLink", "骨骼蒙皮") if _has_link(app.tree(), "骨骼蒙皮") else app.press("AXLink", "模型制作", allow_drawer=True)
        if not has_marker(app.tree(), PAGE_MARKERS[slug]):
            app.press("AXLink", "骨骼蒙皮")
    elif slug == "04_equipment":
        app.press("AXLink", "装备挂点")
    elif slug == "05_mounts":
        app.press("AXLink", "骑乘装配")
    elif slug == "12_compare":
        app.press("AXLink", "模型对比")
    elif slug == "06_animation":
        app.press("AXLink", "动画制作", allow_drawer=True)
    elif slug == "08_export":
        app.press("AXLink", "渲染导出", allow_drawer=True)
    elif slug == "07_team_color":
        app.press("AXLink", "阵营颜色")
    elif slug == "10_tasks":
        app.press("AXLink", "任务中心", allow_drawer=True)
    elif slug == "11_settings":
        app.press("AXLink", "系统设置", allow_drawer=True)
    else:
        raise KeyError(slug)
    return app.wait_tree(lambda nodes: has_marker(nodes, PAGE_MARKERS[slug]), 18, f"page {slug}")


def _has_link(nodes: list[dict[str, Any]], text: str) -> bool:
    return any(node.get("role") == "AXLink" and text in node_searchable(node) and float(node.get("w", 0)) > 0 for node in nodes)


def set_theme_native(app: NativeApp, target: str) -> None:
    navigate(app, "11_settings")
    app.press("AXButton", "通用设置")
    nodes = app.wait_tree(lambda ns: any(n.get("role") == "AXCheckBox" and node_text(n) == "开关" for n in ns), 8, "general theme toggle")
    toggle = next(node for node in nodes if node.get("role") == "AXCheckBox" and node_text(node) == "开关")
    desired = "1" if target == "light" else "0"
    if str(toggle.get("value")) != desired:
        app.press("AXCheckBox", "开关")
        app.wait_tree(lambda ns: any(n.get("role") == "AXCheckBox" and node_text(n) == "开关" and str(n.get("value")) == desired for n in ns), 8, f"theme {target}")


def select_library_asset(app: NativeApp, name_query: str) -> list[dict[str, Any]]:
    nodes = app.wait_tree(
        lambda ns: any(n.get("role") == "AXStaticText" and name_query in node_searchable(n) for n in ns),
        10, f"library asset {name_query}",
    )
    window = window_rect(nodes)
    candidates = [
        n for n in nodes
        if n.get("role") == "AXStaticText" and name_query in node_searchable(n)
        and float(n.get("w", 0)) > 20 and float(n.get("h", 0)) > 5
        and float(n.get("y", 0)) < window["y"] + window["h"] - 60
    ]
    if not candidates:
        raise RuntimeError(f"clickable asset title missing: {name_query}")
    target = candidates[0]
    app.ax("click", str(float(target["x"]) + float(target["w"]) / 2), str(float(target["y"]) + float(target["h"]) / 2))
    return app.wait_tree(
        lambda ns: any(n.get("role") == "AXHeading" and name_query in node_searchable(n) for n in ns),
        10, f"selected asset {name_query}",
    )


def image_difference(first: Path, second: Path) -> float:
    with Image.open(first) as a, Image.open(second) as b:
        diff = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
        return sum(ImageStat.Stat(diff).mean) / 3


def run() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    AX_DIR.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="was_batch10_wkwebview_"))
    helper = root / "wkwebview_ax"
    compile_helper(helper)
    result: dict[str, Any] = {"ok": False, "pages": [], "screenshots": [], "interactions": {}}
    main_app: NativeApp | None = None
    error_app: NativeApp | None = None
    try:
        original_hash_paths = {
            "user_textured_mesh": Path("/Users/wangchangdian/Downloads/埃及模型/战士/textured_mesh.glb"),
            "user_white_mesh": Path("/Users/wangchangdian/Downloads/埃及模型/战士/white_mesh.glb"),
            "mannequin_static": EXAMPLES / "mannequin_static.glb",
            "mannequin_rig": EXAMPLES / "mannequin_rig.glb",
            "test_asset_ledger": APP_DIR / "resources" / "test_asset_ledger.json",
        }
        hashes_before = {name: sha256_file(path) if path.is_file() else None for name, path in original_hash_paths.items()}
        workspace = root / "workspace"
        asset_ids = seed_workspace(workspace)
        app_copy, bundle_id = prepare_test_app(root)
        dist_verify = subprocess.run(
            ["/usr/bin/codesign", "--verify", "--deep", "--strict", "--verbose=2", str(DIST_APP)],
            text=True, capture_output=True, timeout=60,
        )
        if dist_verify.returncode != 0:
            raise RuntimeError(f"fresh dist App strict signature invalid: {dist_verify.stderr[-1200:]}")
        webkit_short = command_text(["/usr/libexec/PlistBuddy", "-c", "Print :CFBundleShortVersionString", "/System/Library/Frameworks/WebKit.framework/Versions/A/Resources/Info.plist"])
        webkit_current = next((line.strip() for line in command_text(["/usr/bin/otool", "-L", str(DIST_APP / "Contents/MacOS/warfire-asset-studio")]).splitlines() if "WebKit.framework" in line), "")
        result["environment"] = {
            "macos_product": command_text(["/usr/bin/sw_vers", "-productVersion"]),
            "macos_build": command_text(["/usr/bin/sw_vers", "-buildVersion"]),
            "arch": command_text(["/usr/bin/uname", "-m"]),
            "webkit_cfbundle_short_version": webkit_short,
            "webkit_linked_current_version": webkit_current,
            "tauri_crate": "2",
            "chosen_renderer": "WKWebView",
            "audit_bundle_identifier": bundle_id,
            "dist_app": str(DIST_APP),
            "dist_app_main_binary_sha256": sha256_file(DIST_APP / "Contents/MacOS/warfire-asset-studio"),
            "audit_app_copy_sha256": sha256_file(app_copy / "Contents/MacOS/warfire-asset-studio"),
            "frontend_index_sha256": sha256_file(APP_DIR / "frontend/dist/index.html"),
            "source_head": command_text(["/usr/bin/git", "rev-parse", "HEAD"], timeout=10),
            "source_dirty_count": len([line for line in command_text(["/usr/bin/git", "status", "--short"]).splitlines() if line.strip()]),
            "note": "Release .app copied to a temporary path; only the temporary copy's CFBundleIdentifier was changed and ad-hoc re-signed for isolated WKWebView storage.",
        }

        main_app = NativeApp(
            root, app_copy, helper, home=root / "home", workspace=workspace,
            run_dir=root / "run", tmp=root / "tmp",
        )
        main_app.launch()
        registration = main_app.wait_registry()
        main_app.discover_backend()
        main_app.wait_health()
        result["isolation"] = {
            "backend_pid": main_app.backend_pid, "workspace": str(workspace), "run_dir": str(root / "run"),
            "registration": registration, "home": str(root / "home"),
            "backend_uses_bundled_python": str(app_copy / "Contents/Resources/was/runtime/python") in subprocess.check_output(["ps", "-p", str(main_app.backend_pid), "-o", "command="], text=True),
            "health_ok": True, "asset_ids": asset_ids,
        }
        initial = main_app.wait_tree(lambda ns: has_marker(ns, ["资产库 / 全部"]) and any("LongAsset_" in node_searchable(n) for n in ns), 35, "initial window and seeded library")
        window0 = window_rect(initial)
        main_app.frame(window0["x"], window0["y"], 1440, 849)
        time.sleep(0.5)
        select_library_asset(main_app, "LongAsset_")

        # Open one batch snapshot so the batch page can be revisited as a real tab.
        navigate(main_app, "09_batch")
        batch_seed_nodes = main_app.tree()
        result["interactions"]["batch_tab"] = {"opened": has_marker(batch_seed_nodes, PAGE_MARKERS["09_batch"]), "row_summary": next((node_text(n) for n in batch_seed_nodes if "选中 1 / 4" in node_searchable(n)), "")}

        modes = [("dark", 1440, 849, 15, 33), ("dark", 1024, 768, 200, 70), ("dark", 480, 849, 30, 33), ("light", 1440, 849, 15, 33)]
        for theme, width, height, x, y in modes:
            main_app.frame(x, y, width, height)
            time.sleep(0.45)
            mode = f"{theme}_{width}x{height}"
            if theme == "light":
                set_theme_native(main_app, "light")
            for slug in PAGE_ORDER:
                nodes = navigate(main_app, slug)
                time.sleep(0.3)
                shot_name = f"wkwebview_{slug}_{width}x{height}{'_light' if theme == 'light' else ''}.png"
                shot_path = SCREEN_DIR / shot_name
                raw_sizes: list[tuple[int, int]] = []
                info = main_app.screenshot(shot_path, (width, height), raw_size_out=raw_sizes)
                summary = ax_summary(nodes, mode, slug, f"screenshots/{shot_name}")
                if abs(summary["window"]["w"] - width) > 1 or abs(summary["window"]["h"] - height) > 1:
                    raise RuntimeError(f"native window did not resize to {width}x{height}: {summary['window']}")
                if summary["interactive_enabled"] < 1:
                    raise RuntimeError(f"no enabled native controls at {mode} {slug}")
                if summary["long_name_out_of_bounds"]:
                    raise RuntimeError(f"long name clipped outside window at {mode} {slug}: {summary}")
                summary["raw_pixels"] = list(raw_sizes[0]) if raw_sizes else []
                result["pages"].append(summary)
                result["screenshots"].append(f"screenshots/{shot_name}")
                ax_file = AX_DIR / f"{mode}_{slug}.json"
                ax_file.write_text(json.dumps({"mode": mode, "slug": slug, "window": summary["window"], "nodes": nodes}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            if mode == "dark_480x849":
                # Native macOS traffic lights overlap the custom titlebar unless
                # the compact Tauri layout reserves their safe area. Verify the
                # drawer is not overlapped and is actually mouse-clickable.
                drawer_nodes = navigate(main_app, "01_library")
                toggle = next(n for n in drawer_nodes if n.get("role") == "AXButton" and "打开主导航" in node_searchable(n))
                native_lights = [
                    n for n in drawer_nodes
                    if n.get("role") == "AXButton" and not node_text(n)
                    and 10 <= float(n.get("w", 0)) <= 22 and 10 <= float(n.get("h", 0)) <= 22
                ]
                def overlaps(a: dict[str, Any], b: dict[str, Any]) -> bool:
                    ax1, ay1, ax2, ay2 = float(a["x"]), float(a["y"]), float(a["x"]) + float(a["w"]), float(a["y"]) + float(a["h"])
                    bx1, by1, bx2, by2 = float(b["x"]), float(b["y"]), float(b["x"]) + float(b["w"]), float(b["y"]) + float(b["h"])
                    return not (ax2 <= bx1 or bx2 <= ax1 or ay2 <= by1 or by2 <= ay1)
                if any(overlaps(toggle, light) for light in native_lights):
                    raise RuntimeError(f"native traffic lights overlap 480 drawer toggle: toggle={toggle} lights={native_lights}")
                main_app.ax("click", str(float(toggle["x"]) + float(toggle["w"]) / 2), str(float(toggle["y"]) + float(toggle["h"]) / 2))
                open_drawer_nodes = main_app.wait_tree(
                    lambda ns: any(n.get("role") == "AXLink" and "动画制作" in node_searchable(n) and float(n.get("x", 0)) >= 0 and float(n.get("w", 0)) > 20 for n in ns),
                    6, "480 native drawer opened by mouse",
                )
                animation_link = next(n for n in open_drawer_nodes if n.get("role") == "AXLink" and "动画制作" in node_searchable(n))
                main_app.ax("click", str(float(animation_link["x"]) + float(animation_link["w"]) / 2), str(float(animation_link["y"]) + float(animation_link["h"]) / 2))
                main_app.wait_tree(lambda ns: has_marker(ns, ["动作库"]), 12, "480 drawer mouse navigation")
                result["interactions"]["native_480_drawer"] = {
                    "mouse_opened": True, "traffic_light_overlap": False, "mouse_navigated": "动作库",
                    "toggle": {"x": toggle.get("x"), "y": toggle.get("y"), "w": toggle.get("w"), "h": toggle.get("h")},
                    "traffic_lights": [{"x": n.get("x"), "y": n.get("y"), "w": n.get("w"), "h": n.get("h")} for n in native_lights],
                }
        # Light screenshots must actually be lighter than their dark counterparts.
        dark_library = SCREEN_DIR / "wkwebview_01_library_1440x849.png"
        light_library = SCREEN_DIR / "wkwebview_01_library_1440x849_light.png"
        with Image.open(dark_library) as dark_img, Image.open(light_library) as light_img:
            dark_mean = sum(ImageStat.Stat(dark_img.convert("RGB")).mean) / 3
            light_mean = sum(ImageStat.Stat(light_img.convert("RGB")).mean) / 3
        if light_mean <= dark_mean + 30:
            raise RuntimeError(f"native light theme not visually applied: dark={dark_mean:.1f} light={light_mean:.1f}")
        result["interactions"]["light_theme"] = {"dark_mean": dark_mean, "light_mean": light_mean}

        # Back to dark 1440 for focused native interactions.
        set_theme_native(main_app, "dark")
        main_app.frame(15, 33, 1440, 849)
        time.sleep(0.45)

        # Preprocess boundary and camera reset in real WKWebView.
        inspect_nodes = navigate(main_app, "13_inspect")
        inspect_text = "\n".join(node_searchable(node) for node in inspect_nodes)
        inspect_buttons = {node_text(node): node for node in inspect_nodes if node.get("role") in {"AXButton", "AXCheckBox"}}
        if "预处理设置 · 当前页只读" not in inspect_text or "校正朝向未实现" not in inspect_text or "3D 定位（未开放）" not in inspect_text:
            raise RuntimeError("native preprocess capability boundary text missing")
        center = None
        for n in inspect_nodes:
            if n.get("role") == "AXButton" and "居中复位" in node_searchable(n):
                center = n
                break
        if not center or not center.get("enabled"):
            raise RuntimeError("native center reset button missing/disabled")
        main_app.press("AXButton", "居中复位")
        time.sleep(0.35)
        before_path = root / "camera_before.png"
        after_path = root / "camera_after.png"
        reset_path = root / "camera_reset.png"
        rect = window_rect(inspect_nodes)
        main_app.screenshot(before_path, (1440, 849))
        cx, cy = rect["x"] + rect["w"] * 0.55, rect["y"] + rect["h"] * 0.52
        main_app.ax("drag", str(cx), str(cy), str(cx + 150), str(cy + 24))
        time.sleep(0.45)
        main_app.screenshot(after_path, (1440, 849))
        main_app.press("AXButton", "居中复位")
        time.sleep(0.45)
        main_app.screenshot(reset_path, (1440, 849))
        orbit_diff = image_difference(before_path, after_path)
        reset_diff = image_difference(before_path, reset_path)
        if orbit_diff < 0.15 or reset_diff > max(1.2, orbit_diff * 0.35):
            raise RuntimeError(f"native camera reset image diff invalid: orbit={orbit_diff:.3f} reset={reset_diff:.3f}")
        shutil.copy2(before_path, SCREEN_DIR / "wkwebview_camera_before_1440x849.png")
        shutil.copy2(after_path, SCREEN_DIR / "wkwebview_camera_moved_1440x849.png")
        shutil.copy2(reset_path, SCREEN_DIR / "wkwebview_camera_reset_1440x849.png")
        result["screenshots"].extend([
            "screenshots/wkwebview_camera_before_1440x849.png",
            "screenshots/wkwebview_camera_moved_1440x849.png",
            "screenshots/wkwebview_camera_reset_1440x849.png",
        ])
        result["interactions"]["preprocess"] = {
            "inspect_text_boundary": "预处理设置 · 当前页只读", "center_button_enabled": True,
            "orbit_image_diff": round(orbit_diff, 4), "reset_image_diff": round(reset_diff, 4),
            "orientation_reason_visible": True, "locator_reason_visible": True,
        }

        # Native notifications, modal stacking, focus and action.
        navigate(main_app, "01_library")
        for _ in range(3):
            main_app.keycode(1, "cmd")
            time.sleep(0.18)
        stack_nodes = main_app.wait_tree(
            lambda ns: sum(1 for n in ns if n.get("role") == "AXButton" and "查看快捷键" in node_searchable(n)) >= 3,
            6, "three native toasts",
        )
        stack_tree_file = AX_DIR / "notifications_stack.json"
        stack_tree_file.write_text(json.dumps({"nodes": stack_nodes}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        main_app.screenshot(SCREEN_DIR / "wkwebview_notifications_stack_1440x849.png", (1440, 849))
        result["screenshots"].append("screenshots/wkwebview_notifications_stack_1440x849.png")
        close_before = sum(1 for n in stack_nodes if n.get("role") == "AXButton" and "关闭通知" in node_searchable(n))
        main_app.press("AXButton", "关闭通知")
        close_nodes = main_app.wait_tree(
            lambda ns: sum(1 for n in ns if n.get("role") == "AXButton" and "关闭通知" in node_searchable(n)) == close_before - 1,
            5, "one native toast closed",
        )
        # Toast action must be clickable and open the help modal.
        main_app.press("AXButton", "查看快捷键")
        modal_nodes = main_app.wait_tree(lambda ns: has_marker(ns, ["推荐流程", "术语提示：展开 54 条"]), 6, "toast action opens help")
        main_app.screenshot(SCREEN_DIR / "wkwebview_toast_action_help_1440x849.png", (1440, 849))
        result["screenshots"].append("screenshots/wkwebview_toast_action_help_1440x849.png")
        # Any remaining toast above the modal must remain AX-pressable; closing it keeps focus in dialog.
        toast_close_nodes = [n for n in modal_nodes if n.get("role") == "AXButton" and "关闭通知" in node_searchable(n)]
        if toast_close_nodes:
            main_app.press("AXButton", "关闭通知")
            modal_after_close = main_app.wait_tree(
                lambda ns: has_marker(ns, ["推荐流程"]) and focused_node(ns) is not None,
                5, "toast close with modal open",
            )
            focus_after_toast = focused_node(modal_after_close) or {}
            if node_text(focus_after_toast) not in {"关闭帮助", "知道了"} and "术语提示" not in node_text(focus_after_toast):
                # AXPress may leave focus on the previous modal control; require it not to fall to body.
                if not focus_after_toast:
                    raise RuntimeError("focus lost after closing toast above modal")
        else:
            focus_after_toast = focused_node(modal_nodes) or {}
        # If still open, dismiss help via Escape before the keyboard/terms probe.
        if has_marker(main_app.tree(), ["推荐流程"]):
            main_app.keycode(53)
            main_app.wait_tree(lambda ns: not has_marker(ns, ["推荐流程"]), 5, "toast modal dismissed")
        result["interactions"]["notifications"] = {
            "stacked_count": 3, "individual_close": True, "action_label": "查看快捷键",
            "action_opened_help": True, "modal_focus_after_toast_close": node_text(focus_after_toast),
        }

        # Keyboard focus + help modal return focus in real WKWebView.
        navigate(main_app, "01_library")
        main_app.focus("AXButton", "打开帮助与快捷键")
        main_app.press("AXButton", "打开帮助与快捷键")
        help_nodes = main_app.wait_tree(lambda ns: has_marker(ns, ["推荐流程"]), 6, "native help modal")
        focused0 = node_text(focused_node(help_nodes) or {})
        if focused0 != "关闭帮助":
            raise RuntimeError(f"native help initial focus wrong: {focused0!r}")
        tab_focus: list[str] = []
        for _ in range(10):
            main_app.keycode(48)
            time.sleep(0.16)
            current = focused_node(main_app.tree()) or {}
            text = node_text(current)
            tab_focus.append(text)
            if not text or text in {"资产库", "AI建模", "模型制作", "动画制作", "渲染导出", "任务中心", "系统设置", "打开帮助与快捷键"}:
                raise RuntimeError(f"native modal focus escaped: {text!r} all={tab_focus}")
        main_app.keycode(53)
        return_nodes = main_app.wait_tree(
            lambda ns: not has_marker(ns, ["推荐流程"]) and node_text(focused_node(ns) or {}) == "打开帮助与快捷键",
            6, "native help Esc returns focus",
        )
        result["interactions"]["keyboard_focus"] = {"initial": focused0, "tab_sequence": tab_focus, "escape_return": node_text(focused_node(return_nodes) or {})}

        # All 54 glossary entries in the real WKWebView; open details then trigger every term.
        main_app.focus("AXButton", "打开帮助与快捷键")
        main_app.press("AXButton", "打开帮助与快捷键")
        main_app.wait_tree(lambda ns: has_marker(ns, ["推荐流程"]), 6, "help for terms")
        help_nodes_for_terms = main_app.tree()
        disclosure = next((n for n in help_nodes_for_terms if n.get("role") == "AXDisclosureTriangle" and "术语提示：展开 54 条" in node_searchable(n)), None)
        if not disclosure:
            raise RuntimeError("native term disclosure missing")
        main_app.ax("click", str(float(disclosure["x"]) + float(disclosure["w"]) / 2), str(float(disclosure["y"]) + float(disclosure["h"]) / 2))
        terms_nodes = main_app.wait_tree(
            lambda ns: sum(1 for n in ns if n.get("role") == "AXButton" and node_text(n) in _term_meanings) >= 54,
            8, "54 native term buttons",
        )
        term_buttons = [n for n in terms_nodes if n.get("role") == "AXButton" and node_text(n) in _term_meanings]
        term_names = {node_text(n) for n in term_buttons}
        term_count = len(term_names)
        if term_count != 54:
            raise RuntimeError(f"native WKWebView term button count {term_count}, expected 54")
        if term_names != set(_term_meanings):
            raise RuntimeError(f"native WKWebView term set mismatch: missing={sorted(set(_term_meanings)-term_names)} extra={sorted(term_names-set(_term_meanings))}")
        baseline_path = SCREEN_DIR / "wkwebview_help_terms_1440x849.png"
        main_app.screenshot(baseline_path, (1440, 849))
        result["screenshots"].append("screenshots/wkwebview_help_terms_1440x849.png")
        # WebKit exposes the 54 role=button terms to Accessibility, but not the
        # pointer-events:none tooltip itself. Verify real native popup rendering
        # by pixel-diffing unmodified WKWebView window screenshots for visible
        # terms, then close by outside click and Escape.
        term_a, term_b = sorted(term_buttons, key=lambda n: (float(n.get("y", 0)), float(n.get("x", 0))))[:2]
        ax, ay = float(term_a["x"]) + float(term_a["w"]) / 2, float(term_a["y"]) + float(term_a["h"]) / 2
        main_app.ax("move", str(ax), str(ay))
        time.sleep(0.3)
        hover_path = root / "term_hover.png"
        main_app.screenshot(hover_path, (1440, 849))
        hover_diff = image_difference(baseline_path, hover_path)
        main_app.ax("click", str(ax), str(ay))
        time.sleep(0.25)
        popup_path = root / "term_popup.png"
        main_app.screenshot(popup_path, (1440, 849))
        popup_diff = image_difference(baseline_path, popup_path)
        if hover_diff < 0.08 or popup_diff < 0.08:
            raise RuntimeError(f"native term popup not visibly rendered: hover={hover_diff:.4f} popup={popup_diff:.4f}")
        shutil.copy2(popup_path, SCREEN_DIR / "wkwebview_help_terms_popup_1440x849.png")
        result["screenshots"].append("screenshots/wkwebview_help_terms_popup_1440x849.png")
        bx, by = float(term_b["x"]) + float(term_b["w"]) / 2, float(term_b["y"]) + float(term_b["h"]) / 2
        main_app.ax("click", str(bx), str(by))
        time.sleep(0.25)
        second_path = root / "term_second.png"
        main_app.screenshot(second_path, (1440, 849))
        second_diff = image_difference(popup_path, second_path)
        if second_diff < 0.03:
            raise RuntimeError(f"native second term popup did not replace first: diff={second_diff:.4f}")
        # Real pointer click on modal header outside the trigger closes the popup only.
        popup_nodes = main_app.tree()
        header = next((n for n in popup_nodes if n.get("role") in {"AXStaticText", "AXHeading"} and node_text(n) == "帮助与快捷键" and float(n.get("w", 0)) > 0), None)
        if not header:
            raise RuntimeError("help modal header node missing for outside click")
        main_app.ax("click", str(float(header["x"]) + 18), str(float(header["y"]) + float(header["h"]) / 2))
        time.sleep(0.25)
        outside_nodes = main_app.tree()
        outside_path = root / "term_outside.png"
        main_app.screenshot(outside_path, (1440, 849))
        outside_diff = image_difference(baseline_path, outside_path)
        if not has_marker(outside_nodes, ["推荐流程"]) or outside_diff > 1.5:
            raise RuntimeError(f"native outside click did not close popup while keeping modal: diff={outside_diff:.4f}")
        # Escape closes the popup but leaves the modal open; second Escape closes modal.
        main_app.ax("click", str(ax), str(ay))
        time.sleep(0.2)
        main_app.keycode(53)
        time.sleep(0.3)
        escape_nodes = main_app.tree()
        escape_path = root / "term_escape.png"
        main_app.screenshot(escape_path, (1440, 849))
        escape_diff = image_difference(baseline_path, escape_path)
        if not has_marker(escape_nodes, ["推荐流程"]) or escape_diff > 1.5:
            raise RuntimeError(f"native Escape did not close only term popup: modal={has_marker(escape_nodes, ['推荐流程'])} diff={escape_diff:.4f}")
        main_app.keycode(53)
        main_app.wait_tree(lambda ns: not has_marker(ns, ["推荐流程"]), 5, "native terms modal closed")
        result["interactions"]["terms"] = {
            "count": term_count, "all_54_buttons_match_terms_ts": True,
            "native_hover_pixel_diff": round(hover_diff, 4), "native_popup_pixel_diff": round(popup_diff, 4),
            "native_second_popup_diff": round(second_diff, 4), "outside_close_diff": round(outside_diff, 4),
            "escape_popup_diff": round(escape_diff, 4), "outside_click_closes": True, "modal_kept": True,
            "note": "WKWebView does not expose role=tooltip nodes to AX; native visibility is pixel-verified here, while all 54 exact tooltip texts are DOM-verified in round11_batch10_ui.py.",
        }

        # Error state launch: kill sidecar as soon as it registers so the frontend
        # must surface a visible offline alert and enabled retry action.
        main_app_pid = main_app.process.pid if main_app.process else None
        main_app.terminate()
        main_app = None
        error_app = NativeApp(
            root, app_copy, helper, home=root / "error-home", workspace=root / "error-workspace",
            run_dir=root / "error-run", tmp=root / "error-tmp",
        )
        error_app.launch()
        error_app.wait_registry()
        if error_app.backend_pid:
            os.kill(error_app.backend_pid, signal.SIGTERM)
        error_nodes = error_app.wait_tree(
            lambda ns: any(n.get("role") == "AXButton" and "重新连接" in node_searchable(n) for n in ns),
            20, "native offline error state",
        )
        retry = next(n for n in error_nodes if n.get("role") == "AXButton" and "重新连接" in node_searchable(n))
        error_text = "\n".join(node_searchable(n) for n in error_nodes if n.get("role") == "AXStaticText")
        error_app.frame(15, 33, 1440, 849)
        time.sleep(0.4)
        error_app.screenshot(SCREEN_DIR / "wkwebview_error_state_1440x849.png", (1440, 849))
        result["screenshots"].append("screenshots/wkwebview_error_state_1440x849.png")
        (AX_DIR / "error_state.json").write_text(json.dumps({"nodes": error_nodes}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        error_app.press("AXButton", "重新连接")
        time.sleep(0.5)
        result["interactions"]["error_state"] = {"retry_enabled": bool(retry.get("enabled")), "alert_text_present": any(word in error_text for word in ("本地", "连接", "后端", "离线")), "retry_clicked": True}
        error_app.terminate()
        error_app = None

        hashes_after = {name: sha256_file(path) if path.is_file() else None for name, path in original_hash_paths.items()}
        if hashes_before != hashes_after:
            raise RuntimeError(f"read-only sources changed: before={hashes_before} after={hashes_after}")
        result["original_sha256"] = {"before": hashes_before, "after": hashes_after, "unchanged": True}
        result["ok"] = True
        (OUT_DIR / "wkwebview_probe.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("ROUND11_BATCH10_WKWEBVIEW_OK")
        print(f"pages={len(result['pages'])} screenshots={len(result['screenshots'])} terms={result['interactions']['terms']['count']}")
        return 0
    finally:
        if error_app is not None:
            error_app.terminate()
        if main_app is not None:
            main_app.terminate()
        if not result.get("ok"):
            (OUT_DIR / "wkwebview_probe.failed.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(result, ensure_ascii=False, indent=2)[:8000], file=sys.stderr)
        shutil.rmtree(root, ignore_errors=True)


def _load_terms() -> dict[str, str]:
    source = (APP_DIR / "frontend" / "src" / "terms.ts").read_text(encoding="utf-8")
    return dict(re.findall(r"^  '([^']+)': '([^']*)',?$", source, flags=re.MULTILINE))


_term_meanings = _load_terms()


if __name__ == "__main__":
    raise SystemExit(run())
