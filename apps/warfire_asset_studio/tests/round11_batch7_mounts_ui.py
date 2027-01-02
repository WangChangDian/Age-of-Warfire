#!/usr/bin/env python3
"""Real Chrome validation for R11 batch 7 mount/vehicle composition evidence."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from round11_batch7_mount_probe import make_turn_fixture
from ui_smoke import CDP, CHROME, NODE_BIN, REPO, fetch_json, kill_group, wait_for

APP_DIR = REPO / "apps" / "warfire_asset_studio"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round11-batch7-mounts-ui-token"
API_PORT = int(os.environ.get("WAS_R11_B7_UI_API_PORT", "8811"))
WEB_PORT = int(os.environ.get("WAS_R11_B7_UI_WEB_PORT", "1461"))
CDP_PORT = int(os.environ.get("WAS_R11_B7_UI_CDP_PORT", "9361"))
SCREEN_DIR = Path(os.environ.get("WAS_R11_B7_SCREEN_DIR", "/tmp"))
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def api_call(method: str, path: str, payload: dict[str, Any] | None = None) -> tuple[int, Any, dict[str, str]]:
    headers = dict(AUTH)
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(f"http://127.0.0.1:{API_PORT}{path}", data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, json.loads(response.read().decode("utf-8")), dict(response.headers)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            body = json.loads(raw)
        except Exception:  # noqa: BLE001
            body = raw
        return exc.code, body, dict(exc.headers)


def api_get(path: str) -> Any:
    status, body, _headers = api_call("GET", path)
    assert status == 200, (status, body)
    return body


def import_glb(path: Path, name: str, kind: str) -> str:
    query = urllib.parse.urlencode({"filename": path.name, "name": name, "kind": kind})
    request = urllib.request.Request(
        f"http://127.0.0.1:{API_PORT}/api/assets/import?{query}",
        data=path.read_bytes(), method="POST", headers={**AUTH, "Content-Type": "application/octet-stream"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return str(json.loads(response.read().decode("utf-8"))["asset"]["id"])


def js(driver: CDP, expression: str) -> Any:
    return driver.js(expression, await_promise=False)


def select_mount_row(driver: CDP, text: str) -> str:
    payload = json.dumps(text, ensure_ascii=False)
    clicked = js(driver, f"""(() => {{
      const row = [...document.querySelectorAll('.mount-row')].find(r => (r.textContent || '').includes({payload}));
      if (!row) return false; row.click(); return true;
    }})()""")
    if not clicked:
        raise RuntimeError(f"mount row not found: {text}")
    wait_for(lambda: text in str(js(driver, "document.querySelector('.mount-row.active')?.innerText || ''")), 8, f"mount row selected: {text}")
    time.sleep(0.25)
    return str(js(driver, "document.querySelector('.mount-row.active')?.innerText || ''"))


def scroll_evidence(driver: CDP) -> None:
    js(driver, "document.querySelector('[data-mount-evidence]')?.scrollIntoView({block: 'center'})")
    time.sleep(0.25)


def main() -> int:
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    original_fixture_sha = sha256(APP_DIR / "resources" / "mount_fixtures" / "chariot.glb")
    with tempfile.TemporaryDirectory(prefix="was_r11_b7_mounts_ui_") as temp_dir_name:
        root = Path(temp_dir_name)
        workspace = root / "workspace"
        backend = vite = chrome = None
        driver: CDP | None = None
        backend_log = vite_log = None
        try:
            backend_log = (root / "backend.log").open("w", encoding="utf-8")
            env_backend = os.environ.copy()
            env_backend.update({
                "WAS_PORT": str(API_PORT), "WAS_API_TOKEN": TOKEN, "WAS_WORKSPACE": str(workspace),
                "WAS_BLENDER_PATH": BLENDER, "WAS_GODOT_PATH": GODOT,
                "WAS_ALLOWED_ORIGINS": f"http://127.0.0.1:{WEB_PORT},http://localhost:{WEB_PORT}",
            })
            backend = subprocess.Popen(
                [str(APP_DIR / "scripts" / "run_backend.sh")], cwd=str(APP_DIR), env=env_backend,
                text=True, stdout=backend_log, stderr=subprocess.STDOUT, start_new_session=True,
            )
            wait_for(lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/health", TOKEN).get("ok") is True, 35, "backend health")

            boot_status, catalog, _ = api_call("POST", "/api/mounts/bootstrap-fixtures")
            assert boot_status == 200, catalog
            base_chariot = next(item for item in catalog["mounts"] if item["mount_type"] == "chariot")
            rider = catalog["riders"][0]

            # A temporary derived fixture adds real root translation + 45-degree
            # yaw to the project fixture; the checked-in fixture is untouched.
            turn_fixture = make_turn_fixture(root)
            turn_mount_id = import_glb(turn_fixture, "R11 B7 转向根运动战车", "chariot")
            profile_status, profile_body, _ = api_call("POST", "/api/mounts/profiles", {
                "asset_id": turn_mount_id, "mount_type": "chariot", "rig_template_id": "vehicle_chassis_4",
                "root_bone": "root", "seats": base_chariot["seats"], "wheels": base_chariot["wheels"],
            })
            assert profile_status == 200, (profile_status, profile_body)

            vite_log = (root / "vite.log").open("w", encoding="utf-8")
            env_vite = os.environ.copy()
            env_vite["PATH"] = f"{NODE_BIN}:{env_vite.get('PATH', '')}"
            env_vite.update({"VITE_WAS_API_URL": f"http://127.0.0.1:{API_PORT}", "VITE_WAS_TOKEN": TOKEN})
            vite = subprocess.Popen(
                ["npm", "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"],
                cwd=str(APP_DIR / "frontend"), env=env_vite, text=True,
                stdout=vite_log, stderr=subprocess.STDOUT, start_new_session=True,
            )
            wait_for(lambda: urllib.request.urlopen(f"http://127.0.0.1:{WEB_PORT}/", timeout=2).status == 200, 30, "vite")

            chrome = subprocess.Popen([
                CHROME, "--headless=new", "--no-first-run", "--no-default-browser-check",
                f"--remote-debugging-port={CDP_PORT}", f"--user-data-dir={root / 'chrome'}",
                "--window-size=1440,849", f"http://127.0.0.1:{WEB_PORT}/#/model/mounts",
            ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            page = wait_for(
                lambda: next((tab for tab in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if tab.get("type") == "page"), None),
                20, "chrome page",
            )
            driver = CDP(page["webSocketDebuggerUrl"])
            driver.set_viewport(1440, 849)
            wait_for(lambda: js(driver, "innerWidth === 1440 && innerHeight === 849"), 10, "1440x849 viewport")
            driver.wait_selector(".app-shell", 25)
            driver.wait_selector(".mounts-page", 25)
            driver.wait_selector(".mount-row", 25, 4)
            # Let the initial parallel catalog/combinations refresh settle before
            # making a draft selection; otherwise the empty-combination loadDraft
            # response can arrive after the first click and reset the draft.
            time.sleep(1.5)

            mount_rows = js(driver, "[...document.querySelectorAll('.mount-row')].map(r => (r.innerText || '').replace(/\\s+/g, ' ').trim())") or []
            joined_rows = "\n".join(str(item) for item in mount_rows)
            for expected in ("战马（开发夹具）", "1 座", "战象（开发夹具）", "2 座", "战车（开发夹具）", "2 轮", "R11 B7 转向根运动战车"):
                assert expected in joined_rows, (expected, mount_rows)

            selected_row = select_mount_row(driver, "R11 B7 转向根运动战车")
            assert "2 座" in selected_row and "2 轮" in selected_row, selected_row
            right_text = str(js(driver, "document.querySelector('.mounts-right')?.innerText || ''"))
            for expected in ("可用座位", "最多 2 名乘员", "根运动", "已抑制（强制）", "整体转向同步", "已强制同步", "车轮骨骼：wheel_L、wheel_R"):
                assert expected in right_text, (expected, right_text[-1600:])
            assert "2 个" in right_text, right_text[-1200:]

            js(driver, """(() => {
              const input = document.querySelector('.mounts-right input[type=text]');
              if (!input) return false;
              input.value = 'R11 B7 Chrome 转向与轮轴验证';
              input.dispatchEvent(new Event('input', {bubbles: true}));
              input.dispatchEvent(new Event('change', {bubbles: true}));
              return true;
            })()""")
            for seat_index in range(2):
                wait_for(
                    lambda: js(driver, "[...document.querySelectorAll('button')].some(b => (b.textContent || '').includes('放置骑手') && !b.disabled)"),
                    8, f"place rider button enabled for seat {seat_index + 1}",
                )
                if not driver.click_text("button", "放置骑手"):
                    raise RuntimeError("place rider button missing")
                wait_for(
                    lambda: js(driver, f"document.querySelectorAll('.seat-card .badge-accent').length >= {seat_index + 1}"),
                    8, f"seat {seat_index + 1} occupied",
                )
                time.sleep(0.2)
            wait_for(lambda: js(driver, "document.querySelectorAll('.seat-card .badge-accent').length === 2"), 12, "two seats occupied")
            seat_state = js(driver, "({badges: document.querySelectorAll('.seat-card .badge-accent').length, right: document.querySelector('.mounts-right')?.innerText || '', active: document.querySelector('.mount-row.active')?.innerText || ''})")
            if "已满员，禁止第三乘员" not in str(seat_state.get("right", "")):
                raise RuntimeError(f"capacity gate text missing: {seat_state}")
            assert js(driver, "[...document.querySelectorAll('.mounts-right button')].filter(b => (b.textContent || '').includes('放置骑手')).every(b => b.disabled)"), "place-rider buttons must be disabled at capacity"
            pose_values = js(driver, """[...document.querySelectorAll('.seat-card select')]
              .filter(s => [...s.options].some(o => o.value === 'standing_chariot'))
              .map(s => s.value)""") or []
            assert pose_values == ["standing_chariot", "standing_chariot"], pose_values
            assert "第三名乘员和重复占座会被后端拒绝" in str(js(driver, "document.querySelector('.mounts-right')?.innerText || ''"))
            driver.screenshot(SCREEN_DIR / "was_round11_batch7_mounts_seats_1440x849.png")

            # Capacity is enforced server-side before job creation too.
            jobs_before = len(api_get("/api/jobs"))
            third_status, third_body, _ = api_call("POST", "/api/mounts/combinations", {
                "name": "R11 B7 UI 第三乘员", "mount_asset_id": turn_mount_id,
                "riders": [
                    {"seat_id": "seat_0", "asset_id": rider["asset_id"], "action": "elbow_test"},
                    {"seat_id": "seat_1", "asset_id": rider["asset_id"], "action": "elbow_test"},
                    {"seat_id": "seat_0", "asset_id": rider["asset_id"], "action": "elbow_test"},
                ],
            })
            assert third_status == 409 and third_body["detail"]["code"] == "max_two_riders", (third_status, third_body)
            jobs_after_third = len(api_get("/api/jobs"))
            assert jobs_after_third == jobs_before

            if not driver.click_text("button", "保存组合"):
                debug_buttons = js(driver, "[...document.querySelectorAll('button')].map(b => ({text: (b.innerText||'').trim(), disabled: b.disabled, cls: b.className})).filter(x => x.text.includes('保存') || x.text.includes('合成'))")
                debug_dom = js(driver, "({active: document.querySelector('.mount-row.active')?.innerText || '', right: document.querySelector('.mounts-right')?.innerText || '', footer: document.querySelector('.mounts-footer')?.innerText || '', badges: document.querySelectorAll('.seat-card .badge-accent').length})")
                raise RuntimeError(f"save mount combination button missing: {debug_buttons} {debug_dom}")
            wait_for(lambda: js(driver, "document.querySelectorAll('.combo-row').length >= 1"), 15, "mount combination saved")
            if not driver.click_text("button", "合成并验证"):
                raise RuntimeError("compose mount combination button missing")
            try:
                wait_for(
                    lambda: js(driver, "Boolean(document.querySelector('[data-mount-evidence=\"true\"]')) && Boolean(document.querySelector('.preview-overlay')) && Boolean(document.querySelector('[data-terminal-boundary=\"true\"]'))"),
                    150, "mount composition evidence visible",
                )
            except Exception as exc:  # noqa: BLE001
                debug = js(driver, "({hash: location.hash, right: document.querySelector('.mounts-right')?.innerText, body: document.body.innerText.slice(-2500)})")
                raise RuntimeError(f"mount compose UI wait failed: {exc}; debug={debug}") from exc
            time.sleep(0.5)
            evidence_text = str(js(driver, "document.querySelector('[data-mount-evidence]')?.innerText || ''"))
            terminal_text = str(js(driver, "document.querySelector('[data-terminal-boundary]')?.innerText || ''"))
            for expected in ("验收证据", "standing_chariot", "转向跟随误差", "根运动", "乘员重复根位移 否", "残留根通道 0", "wheel_L", "wheel_R", "滚动比", "同步误差", "360.0°"):
                assert expected in evidence_text, (expected, evidence_text)
            assert "终态多骨架产物" in terminal_text and "不能作为骨骼编辑" in terminal_text, terminal_text
            assert "组合预览来自已通过的发布产物" in str(js(driver, "document.body.innerText"))

            combos = api_get("/api/mounts/combinations")
            combo = next(c for c in combos if c["name"] == "R11 B7 Chrome 转向与轮轴验证")
            report = api_get(f"/api/mounts/combinations/{combo['id']}/report")
            seat0 = report["seat_verification"]["seats"]["seat_0"]
            assert report["root_motion_channels"] == 0 and report["duplicate_root_motion"] is False
            assert seat0["max_travel_m"] > 0.1 and seat0["max_travel_rotation_deg"] > 20.0
            assert seat0["hips_rotation_follow_error_deg"] <= 1.0
            for wheel in ("wheel_L", "wheel_R"):
                assert report["wheel_verification"]["wheels"][wheel]["total_turn_deg"] > 300.0
            assert f"{seat0['max_travel_m']:.3f}" in evidence_text
            assert f"{seat0['max_travel_rotation_deg']:.2f}" in evidence_text

            js(driver, "document.querySelector('.mount-panel-body')?.scrollTo(0, 0)")
            time.sleep(0.25)
            driver.screenshot(SCREEN_DIR / "was_round11_batch7_mounts_overview_1440x849.png")
            scroll_evidence(driver)
            driver.screenshot(SCREEN_DIR / "was_round11_batch7_mounts_evidence_1440x849.png")

            # Refresh persists the combo, preview and evidence panel.
            js(driver, "location.reload()")
            driver.wait_selector(".mounts-page", 25)
            driver.wait_selector(".combo-row", 20)
            wait_for(lambda: js(driver, "Boolean(document.querySelector('[data-mount-evidence=\"true\"]'))"), 20, "evidence panel restored after reload")
            assert "R11 B7 Chrome 转向与轮轴验证" in str(js(driver, "document.querySelector('.combo-row')?.innerText || ''"))

            # 480 px responsive layout: no horizontal overflow and evidence remains readable.
            driver.set_viewport(480, 849)
            wait_for(lambda: js(driver, "innerWidth === 480 && innerHeight === 849"), 10, "480 viewport")
            time.sleep(0.4)
            assert js(driver, "document.documentElement.scrollWidth <= innerWidth + 2"), "480 horizontal overflow"
            scroll_evidence(driver)
            rect = js(driver, """(() => { const el = document.querySelector('[data-mount-evidence]'); if (!el) return null; const r = el.getBoundingClientRect(); return {w: r.width, h: r.height, text: el.innerText}; })()""")
            assert rect and rect["w"] > 300 and rect["h"] > 40, rect
            for expected in ("wheel_L", "根运动", "standing_chariot"):
                assert expected in str(rect["text"]), (expected, rect)
            driver.screenshot(SCREEN_DIR / "was_round11_batch7_mounts_evidence_480x849.png")

            # Light theme at 1440x849 through the real settings toggle.
            driver.set_viewport(1440, 849)
            wait_for(lambda: js(driver, "innerWidth === 1440 && innerHeight === 849"), 10, "restore 1440 viewport")
            js(driver, "location.hash = '#/settings'")
            driver.wait_selector(".settings-page", 20)
            if not driver.click_text("button", "通用设置"):
                raise RuntimeError("general settings tab missing")
            driver.wait_selector(".setting-card .toggle", 10)
            if js(driver, "document.documentElement.dataset.theme !== 'light'"):
                js(driver, "document.querySelector('.setting-card .toggle')?.click()")
            wait_for(lambda: js(driver, "document.documentElement.dataset.theme === 'light'"), 8, "light theme enabled")
            js(driver, "location.hash = '#/model/mounts'")
            driver.wait_selector(".mounts-page", 20)
            wait_for(lambda: js(driver, "Boolean(document.querySelector('[data-mount-evidence=\"true\"]'))"), 20, "light theme evidence restored")
            scroll_evidence(driver)
            driver.screenshot(SCREEN_DIR / "was_round11_batch7_mounts_evidence_light_1440x849.png")
            js(driver, "document.querySelector('.setting-card .toggle')?.click()")
            js(driver, "document.documentElement.dataset.theme = 'dark'")

            assert not driver.errors, driver.errors
            assert sha256(APP_DIR / "resources" / "mount_fixtures" / "chariot.glb") == original_fixture_sha
            print("ROUND11_BATCH7_MOUNTS_UI_OK " + json.dumps({
                "combo_id": combo["id"],
                "mount_rows": mount_rows,
                "capacity": {"horse": "1 座", "elephant": "2 座", "chariot": "2 座 + 2 轮"},
                "third_rider": {"status": third_status, "code": third_body["detail"]["code"], "jobs_delta": jobs_after_third - jobs_before},
                "seat_pose_values": pose_values,
                "evidence_text": evidence_text,
                "terminal_boundary_text": terminal_text,
                "report": {
                    "seat_action": report["seat_verification"]["action"],
                    "seat0_max_travel_m": seat0["max_travel_m"],
                    "seat0_max_travel_rotation_deg": seat0["max_travel_rotation_deg"],
                    "seat0_rotation_follow_error_deg": seat0["hips_rotation_follow_error_deg"],
                    "root_motion_channels": report["root_motion_channels"],
                    "duplicate_root_motion": report["duplicate_root_motion"],
                    "wheel_totals": {wheel: report["wheel_verification"]["wheels"][wheel]["total_turn_deg"] for wheel in ("wheel_L", "wheel_R")},
                },
                "screenshots": sorted(str(path) for path in SCREEN_DIR.glob("was_round11_batch7_mounts_*.png")),
                "browser_errors": driver.errors,
                "fixture_sha_unchanged": sha256(APP_DIR / "resources" / "mount_fixtures" / "chariot.glb") == original_fixture_sha,
            }, ensure_ascii=False))
            return 0
        finally:
            if driver:
                driver.close()
            kill_group(chrome)
            kill_group(vite)
            kill_group(backend)
            if backend_log:
                backend_log.close()
            if vite_log:
                vite_log.close()


if __name__ == "__main__":
    raise SystemExit(main())
