#!/usr/bin/env python3
"""Real Chrome validation of the test-asset governance gate and recovery UI."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
REPO = APP_DIR.parents[1]
BACKEND = APP_DIR / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
if str(BACKEND / "tests") not in sys.path:
    sys.path.insert(0, str(BACKEND / "tests"))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from ui_smoke import CDP, fetch_json, kill_group, wait_for  # noqa: E402
from test_p2_batch import scale_glb_root_nodes  # noqa: E402
from warfire_asset_studio import asset_governance, db, importer  # noqa: E402
from warfire_asset_studio.config import load_settings  # noqa: E402

CHROME = os.environ.get("WAS_CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
NODE_BIN = os.environ.get("WAS_NODE_BIN", str(Path.home() / ".nvm/versions/node/v24.15.0/bin"))
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round11-batch3-ui-token"
API_PORT = 8796
WEB_PORT = 1446
CDP_PORT = 9346
FIXTURES = REPO / "WarfireAssetStudio" / "examples"
SCREEN_DIR = Path(os.environ.get("WAS_R11_B3_SCREEN_DIR", "/tmp"))


def open_route(driver: CDP, route: str, *, asset_id: str) -> None:
    script = f"""(() => {{
      localStorage.setItem('was-selected-asset', {json.dumps(asset_id)});
      localStorage.setItem('was-open-assets', JSON.stringify({json.dumps([asset_id])}));
      location.hash = {json.dumps(route)};
      location.reload();
    }})()"""
    driver.js(script, await_promise=False)


def element_text(driver: CDP, selector: str) -> str:
    return str(driver.js(f"document.querySelector({json.dumps(selector)})?.innerText || ''", await_promise=False))


def set_field(driver: CDP, name: str, value: object) -> bool:
    script = f"""(() => {{
      const el = document.querySelector('[name={json.dumps(name)}]');
      if (!el) return false;
      if (el.type === 'checkbox') {{
        el.checked = {json.dumps(bool(value))};
      }} else {{
        el.value = {json.dumps(str(value))};
      }}
      el.dispatchEvent(new Event('input', {{ bubbles: true }}));
      el.dispatchEvent(new Event('change', {{ bubbles: true }}));
      return true;
    }})()"""
    return bool(driver.js(script, await_promise=False))


def click_button_with_text(driver: CDP, text: str) -> bool:
    script = f"""(() => {{
      const b = [...document.querySelectorAll('button')].find(x => (x.textContent || '').includes({json.dumps(text)}));
      if (!b || b.disabled) return false;
      b.click();
      return true;
    }})()"""
    return bool(driver.js(script, await_promise=False))


def main() -> int:
    temp = tempfile.TemporaryDirectory(prefix="was_r11_b3_ui_")
    root = Path(temp.name)
    workspace = root / "workspace"
    settings = load_settings(
        repo_root=REPO, workspace_root=workspace, api_token=TOKEN,
        blender_path=BLENDER, godot_path=GODOT,
    )
    db.init_db(settings)

    # 1) Tagged-only blocked sample: no registration, source/auth missing.
    tagged = importer.import_glb_bytes(
        settings,
        (FIXTURES / "mannequin_static.glb").read_bytes(),
        filename="tagged_blocked.glb",
        name="治理恢复缺口-标签阻断",
        kind="building",
        tags=["delivery_coverage"],
    )["asset"]
    tagged_id = str(tagged["id"])

    # 2) Registered-but-unauthorized sample: registration exists, auth missing.
    scaled = root / "registered_scaled.glb"
    scale_glb_root_nodes(FIXTURES / "mannequin_static.glb", scaled, 1.041)
    registered = importer.import_glb_bytes(
        settings, scaled.read_bytes(), filename="registered_missing_auth.glb",
        name="治理恢复缺口-授权阻断", kind="building",
    )["asset"]
    registered_id = str(registered["id"])
    asset_governance.register_asset(settings, registered_id, {
        "sample_id": "probe.ui.missing.auth",
        "category": "building", "role": "static_building", "purpose": "acceptance_coverage",
        "source": {"status": "verified", "reference": "probe://source", "note": "probe"},
        "authorization": {"status": "missing", "reference": "", "note": "probe missing auth"},
        "diagnostic_policy": "structural",
    })

    # 3) Binding-required farmer with a valid skinned fixture: the normal
    # form must not claim coverage until the server really runs Blender.
    rigged = importer.import_glb_bytes(
        settings,
        (FIXTURES / "mannequin_rig.glb").read_bytes(),
        filename="binding_required_farmer.glb",
        name="治理绑定诊断-已蒙皮农夫",
        kind="unit",
        unit_type="farmer",
    )["asset"]
    binding_id = str(rigged["id"])
    asset_governance.register_asset(settings, binding_id, {
        "sample_id": "probe.ui.binding.farmer",
        "category": "farmer", "role": "wide_clothed_farmer", "purpose": "acceptance_coverage",
        "source": {"status": "verified", "reference": "probe://source", "note": "probe"},
        "authorization": {"status": "cleared", "reference": "probe://auth", "note": "probe"},
        "diagnostic_policy": "structural",
    })

    # 4) Binding-required registration whose real diagnosis cannot start
    # because the source is static and non-humanoid: UI must stay blocked.
    failed_static = root / "binding_required_static.glb"
    scale_glb_root_nodes(FIXTURES / "mannequin_static.glb", failed_static, 1.037)
    failed_source = importer.import_glb_bytes(
        settings,
        failed_static.read_bytes(),
        filename="binding_required_static.glb",
        name="治理绑定诊断-不可绑定静态样例",
        kind="building",
    )["asset"]
    failed_binding_id = str(failed_source["id"])
    asset_governance.register_asset(settings, failed_binding_id, {
        "sample_id": "probe.ui.binding.static",
        "category": "farmer", "role": "wide_clothed_farmer", "purpose": "acceptance_coverage",
        "source": {"status": "verified", "reference": "probe://source", "note": "probe"},
        "authorization": {"status": "cleared", "reference": "probe://auth", "note": "probe"},
        "diagnostic_policy": "structural",
    })

    backend = vite = chrome = None
    driver = None
    try:
        env_backend = os.environ.copy()
        env_backend.update({
            "WAS_PORT": str(API_PORT), "WAS_API_TOKEN": TOKEN, "WAS_WORKSPACE": str(workspace),
            "WAS_BLENDER_PATH": BLENDER, "WAS_GODOT_PATH": GODOT,
            "WAS_ALLOWED_ORIGINS": f"http://127.0.0.1:{WEB_PORT},http://localhost:{WEB_PORT}",
        })
        backend = subprocess.Popen(
            [str(APP_DIR / "scripts" / "run_backend.sh")], cwd=str(APP_DIR), env=env_backend,
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
        )
        wait_for(lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/health", TOKEN).get("ok") is True, 25, "backend health")
        env_vite = os.environ.copy()
        env_vite["PATH"] = f"{NODE_BIN}:{env_vite.get('PATH', '')}"
        env_vite.update({"VITE_WAS_API_URL": f"http://127.0.0.1:{API_PORT}", "VITE_WAS_TOKEN": TOKEN})
        vite = subprocess.Popen(
            ["npm", "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"],
            cwd=str(APP_DIR / "frontend"), env=env_vite, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
        )
        wait_for(lambda: urllib.request.urlopen(f"http://127.0.0.1:{WEB_PORT}/", timeout=2).status == 200, 25, "vite dev")
        chrome = subprocess.Popen([
            CHROME, "--headless=new", "--no-first-run", "--no-default-browser-check", "--hide-scrollbars",
            f"--remote-debugging-port={CDP_PORT}", f"--user-data-dir={root / 'chrome-profile'}",
            "--window-size=1440,849", f"http://127.0.0.1:{WEB_PORT}/#/model/inspect",
        ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        page = wait_for(
            lambda: next((t for t in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if t.get("type") == "page"), None),
            20, "chrome page",
        )
        driver = CDP(page["webSocketDebuggerUrl"])
        driver.wait_selector(".app-shell", 20)

        # Tagged-only blocked recovery: primary action must open an editable
        # form, save must become genuinely coverage_ready, then cancel/tag
        # removal must return to ordinary.
        open_route(driver, "#/model/inspect", asset_id=tagged_id)
        driver.wait_selector(".inspect-page", 20)
        driver.wait_selector(".governance-card", 20)
        wait_for(lambda: "治理阻断" in element_text(driver, ".governance-card"), 20, "tagged governance blocked")
        initial = driver.js("""(() => {
          const card = document.querySelector('.governance-card');
          const button = card?.querySelector('.governance-actions button');
          const c = card?.getBoundingClientRect();
          const b = button?.getBoundingClientRect();
          return {
            card: c ? {top:c.top,bottom:c.bottom,visible:c.top >= 0 && c.bottom <= innerHeight} : null,
            button: b ? {top:b.top,bottom:b.bottom,visible:b.top >= 0 && b.bottom <= innerHeight} : null,
            controls: document.querySelectorAll('.governance-card input, .governance-card select').length,
            text: card?.innerText || '',
          };
        })()""", await_promise=False)
        assert initial["card"]["visible"], initial
        assert initial["button"]["visible"], initial
        assert initial["controls"] == 0, initial
        assert "样本缺少可核验来源记录" in initial["text"], initial["text"]
        assert click_button_with_text(driver, "登记为验收样本"), initial["text"]
        wait_for(lambda: driver.js("document.querySelector('.governance-form') !== null", await_promise=False), 10, "governance form opens")
        controls = int(driver.js("document.querySelectorAll('.governance-card input, .governance-card select').length", await_promise=False) or 0)
        assert controls >= 10, controls
        assert set_field(driver, "governance-category", "building")
        assert set_field(driver, "governance-role", "static_building")
        assert set_field(driver, "governance-purpose", "acceptance_coverage")
        assert set_field(driver, "governance-diagnostic-policy", "structural")
        assert set_field(driver, "governance-source-status", "verified")
        assert set_field(driver, "governance-source-reference", "ui://owner/source")
        assert set_field(driver, "governance-authorization-status", "cleared")
        assert set_field(driver, "governance-authorization-reference", "ui://owner/authorization")
        assert set_field(driver, "governance-confirm", True)
        assert click_button_with_text(driver, "保存验收登记"), "save registration button"
        wait_for(
            lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/assets/{tagged_id}/governance", TOKEN).get("code") == "coverage_ready",
            20, "tagged sample coverage ready",
        )
        wait_for(lambda: "验收样本通过" in element_text(driver, ".governance-card"), 20, "tagged coverage ready UI")
        assert click_button_with_text(driver, "取消验收登记"), "cancel registration"
        wait_for(
            lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/assets/{tagged_id}/governance", TOKEN).get("code") == "sample_source_missing",
            20, "tagged still blocked after unregister",
        )
        wait_for(lambda: "治理阻断" in element_text(driver, ".governance-card"), 20, "tagged still blocked UI")
        assert click_button_with_text(driver, "移除交付覆盖标签"), "remove coverage tag"
        wait_for(
            lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/assets/{tagged_id}/governance", TOKEN).get("status") == "ordinary",
            20, "tagged ordinary after tag removal",
        )
        wait_for(lambda: "普通编辑资产" in element_text(driver, ".governance-card"), 20, "tagged ordinary UI")
        driver.screenshot(SCREEN_DIR / "was_round11_batch3_ui_governance_recovered.png")

        # Registered-but-missing-authorization recovery: primary action opens
        # prefilled form, editing auth and saving becomes coverage_ready.
        open_route(driver, "#/model/inspect", asset_id=registered_id)
        driver.wait_selector(".governance-card", 20)
        wait_for(lambda: "治理阻断" in element_text(driver, ".governance-card"), 20, "registered governance blocked")
        registered_text = element_text(driver, ".governance-card")
        assert "授权缺失" in registered_text, registered_text
        rect = driver.js("""(() => {
          const c = document.querySelector('.governance-card')?.getBoundingClientRect();
          const b = document.querySelector('.governance-card .governance-actions button')?.getBoundingClientRect();
          return {cardVisible: !!c && c.top >= 0 && c.bottom <= innerHeight, buttonVisible: !!b && b.top >= 0 && b.bottom <= innerHeight};
        })()""", await_promise=False)
        assert rect["cardVisible"] and rect["buttonVisible"], rect
        assert click_button_with_text(driver, "编辑验收登记"), registered_text
        wait_for(lambda: driver.js("document.querySelector('.governance-form') !== null", await_promise=False), 10, "registered governance form")
        assert set_field(driver, "governance-authorization-status", "cleared")
        assert set_field(driver, "governance-authorization-reference", "ui://owner/authorization-2")
        assert set_field(driver, "governance-confirm", True)
        assert click_button_with_text(driver, "保存验收登记"), "save registered authorization"
        wait_for(
            lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/assets/{registered_id}/governance", TOKEN).get("code") == "coverage_ready",
            20, "registered coverage ready",
        )
        wait_for(lambda: "验收样本通过" in element_text(driver, ".governance-card"), 20, "registered coverage ready UI")
        driver.screenshot(SCREEN_DIR / "was_round11_batch3_ui_governance_registered_ready.png")
        assert click_button_with_text(driver, "取消验收登记"), "cancel registered registration"
        wait_for(
            lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/assets/{registered_id}/governance", TOKEN).get("status") == "ordinary",
            20, "registered ordinary after cancel",
        )
        wait_for(lambda: "普通编辑资产" in element_text(driver, ".governance-card"), 20, "registered ordinary UI")
        # Binding-required farmer: form cannot bypass server diagnosis by
        # choosing structural, must run real Blender, then becomes ready.
        open_route(driver, "#/model/inspect", asset_id=binding_id)
        driver.wait_selector(".governance-card", 20)
        wait_for(lambda: "治理阻断" in element_text(driver, ".governance-card"), 20, "binding farmer blocked")
        assert click_button_with_text(driver, "编辑验收登记"), element_text(driver, ".governance-card")
        wait_for(lambda: driver.js("document.querySelector('.governance-diagnosis') !== null", await_promise=False), 10, "binding diagnosis block")
        diagnosis_text = element_text(driver, ".governance-diagnosis")
        assert "真实绑定诊断（Blender 5.3.1）" in diagnosis_text, diagnosis_text
        assert "运行真实绑定诊断" in diagnosis_text, diagnosis_text
        assert set_field(driver, "governance-diagnostic-policy", "structural")
        assert driver.js("""(() => { const b = [...document.querySelectorAll('.governance-form button')].find(x => (x.textContent||'').includes('保存验收登记')); return !!b && b.disabled; })()""", await_promise=False), "binding-required save must be disabled before server diagnosis"
        assert driver.js("document.querySelector('.governance-diagnosis') !== null", await_promise=False)
        assert click_button_with_text(driver, "运行真实绑定诊断"), "run binding diagnosis button"
        wait_for(lambda: "已通过并签发" in element_text(driver, ".governance-diagnosis"), 90, "binding diagnosis passed in UI")
        wait_for(lambda: driver.js("""(() => { const b = [...document.querySelectorAll('.governance-form button')].find(x => (x.textContent||'').includes('保存验收登记')); return !!b && !b.disabled; })()""", await_promise=False), 10, "binding-required save enabled")
        assert click_button_with_text(driver, "保存验收登记"), "save binding registration"
        wait_for(
            lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/assets/{binding_id}/governance", TOKEN).get("code") == "coverage_ready",
            30, "binding farmer coverage ready",
        )
        wait_for(lambda: "验收样本通过" in element_text(driver, ".governance-card"), 20, "binding farmer ready UI")
        diagnosed = fetch_json(f"http://127.0.0.1:{API_PORT}/api/assets/{binding_id}/governance", TOKEN)
        assert diagnosed["binding_diagnosis"]["status"] == "passed", diagnosed
        assert diagnosed["sample"]["binding_diagnostic"]["server_verified"] is True, diagnosed
        driver.screenshot(SCREEN_DIR / "was_round11_batch3_ui_binding_diagnosed.png")

        # Failed real diagnosis keeps the registration blocked and save disabled.
        open_route(driver, "#/model/inspect", asset_id=failed_binding_id)
        driver.wait_selector(".governance-card", 20)
        wait_for(lambda: "治理阻断" in element_text(driver, ".governance-card"), 20, "failed-diagnosis asset blocked")
        assert click_button_with_text(driver, "编辑验收登记"), element_text(driver, ".governance-card")
        wait_for(lambda: driver.js("document.querySelector('.governance-diagnosis') !== null", await_promise=False), 10, "failed diagnosis block")
        assert click_button_with_text(driver, "运行真实绑定诊断"), "run failing diagnosis"
        wait_for(
            lambda: "不支持" in element_text(driver, ".governance-diagnosis")
            and bool(driver.js("document.querySelector('.governance-diagnosis .warn-text') !== null", await_promise=False)),
            30, "failed diagnosis error visible",
        )
        assert driver.js("""(() => { const b = [...document.querySelectorAll('.governance-form button')].find(x => (x.textContent||'').includes('保存验收登记')); return !!b && b.disabled; })()""", await_promise=False), "failed diagnosis must keep save disabled"
        assert "治理阻断" in element_text(driver, ".governance-card")
        failed_status = fetch_json(f"http://127.0.0.1:{API_PORT}/api/assets/{failed_binding_id}/governance", TOKEN)
        assert failed_status["ok"] is False and failed_status["code"] == "sample_diagnostic_missing", failed_status

        assert not driver.errors, driver.errors
        print("ROUND11_BATCH3_GOVERNANCE_UI_OK")
        return 0
    finally:
        if driver:
            driver.close()
        kill_group(chrome)
        kill_group(vite)
        kill_group(backend)
        temp.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
