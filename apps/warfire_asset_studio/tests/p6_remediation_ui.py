#!/usr/bin/env python3
"""Real-browser regression for the P6 remediation UI capabilities."""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageDraw

from ui_smoke import CDP, CHROME, NODE_BIN, REPO, choose_asset, fetch_json, kill_group, wait_for

APP_DIR = REPO / "apps" / "warfire_asset_studio"
SCREEN_DIR = Path(os.environ.get("WAS_P6_UI_OUTPUT_DIR", str(REPO / "build" / "warfire_asset_studio_ui" / "p6_remediation")))
FIXTURES = REPO / "WarfireAssetStudio" / "examples"
TOKEN = "was-p6-ui-token"
API_PORT = int(os.environ.get("WAS_P6_UI_API_PORT", "8775"))
WEB_PORT = int(os.environ.get("WAS_P6_UI_WEB_PORT", "1434"))
CDP_PORT = int(os.environ.get("WAS_P6_UI_CDP_PORT", "9338"))


def api_request(path: str, *, method: str = "GET", payload: Any = None) -> Any:
    url = f"http://127.0.0.1:{API_PORT}{path}"
    headers = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=25) as response:
        body = response.read().decode("utf-8")
        return json.loads(body) if body else None


def get_asset(asset_id: str) -> dict[str, Any]:
    return api_request(f"/api/assets/{asset_id}")


def wait_until(predicate: Callable[[], Any], timeout: float, label: str, interval: float = 0.2) -> Any:
    return wait_for(predicate, timeout, label, interval=interval)


def wait_dom(driver: CDP, expression: str, timeout: float, label: str) -> Any:
    return wait_until(lambda: driver.js(expression, await_promise=False), timeout, label, interval=0.1)


def set_file_input(driver: CDP, selector: str, paths: list[Path]) -> None:
    document = driver.send("DOM.getDocument", {"depth": 0})
    node = driver.send("DOM.querySelector", {"nodeId": document["root"]["nodeId"], "selector": selector})
    node_id = int(node.get("nodeId") or 0)
    if not node_id:
        raise RuntimeError(f"file input not found: {selector}")
    driver.send("DOM.setFileInputFiles", {"nodeId": node_id, "files": [str(path.resolve()) for path in paths]})


def make_probe_images(root: Path) -> tuple[Path, Path, Path]:
    front = root / "footman_front.png"
    side = root / "footman_side.png"
    sheet = root / "footman_sheet.png"
    Image.new("RGBA", (128, 128), (191, 92, 48, 255)).save(front)
    Image.new("RGBA", (128, 128), (48, 116, 191, 255)).save(side)
    atlas = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    draw = ImageDraw.Draw(atlas)
    for row, color in enumerate(((220, 75, 75, 255), (75, 190, 110, 255))):
        draw.rectangle((0, row * 128, 255, row * 128 + 127), fill=color)
    draw.line((128, 0, 128, 255), fill=(255, 255, 255, 255), width=2)
    atlas.save(sheet)
    return front, side, sheet


def wait_api_job(job_id: str, timeout: float = 120.0) -> dict[str, Any]:
    def check():
        job = api_request(f"/api/jobs/{job_id}")
        return job if job.get("state") in {"passed", "failed", "cancelled", "interrupted"} else None
    return wait_until(check, timeout, f"api job {job_id}")


def find_group(name: str) -> dict[str, Any] | None:
    groups = api_request("/api/generation/groups")
    return next((group for group in groups if group.get("name") == name), None)


def generation_state(driver: CDP) -> dict[str, Any]:
    return driver.js("""(() => {
      const page = document.querySelector('.generation-page');
      const status = page?.querySelector('.gen-operation-status');
      return {
        present: !!page,
        providersReady: page?.dataset.providersReady === 'true',
        groupsReady: page?.dataset.groupsReady === 'true',
        generationReady: page?.dataset.generationReady === 'true',
        uploadBusy: page?.dataset.uploadBusy === 'true',
        transferBusy: page?.dataset.transferBusy === 'true',
        groupsLoading: page?.dataset.groupsLoading === 'true',
        operationState: page?.dataset.operationState || '',
        ariaBusy: page?.getAttribute('aria-busy') || '',
        statusText: (status?.innerText || '').trim(),
        progressVisible: !!page?.querySelector('.gen-progress-line'),
      };
    })()""", await_promise=False) or {}


def generation_is_idle_state(state: dict[str, Any]) -> bool:
    return bool(
        state.get("present")
        and state.get("providersReady")
        and state.get("groupsReady")
        and state.get("generationReady")
        and not state.get("uploadBusy")
        and not state.get("transferBusy")
        and not state.get("groupsLoading")
        and state.get("operationState") == "ready"
        and state.get("ariaBusy") == "false"
        and not state.get("progressVisible")
        and "已同步" in str(state.get("statusText") or "")
    )


def generation_is_idle(driver: CDP) -> bool:
    return generation_is_idle_state(generation_state(driver))


def wait_generation_idle(driver: CDP, label: str, timeout: float = 20.0) -> dict[str, Any]:
    def check():
        state = generation_state(driver)
        return state if generation_is_idle_state(state) else None
    return wait_until(check, timeout, label)


def wait_group_settled(driver: CDP, name: str, count: int, timeout: float, label: str) -> dict[str, Any]:
    def check():
        group = find_group(name)
        if not group or len(group.get("references") or []) != count:
            return None
        return group if generation_is_idle(driver) else None
    return wait_until(check, timeout, label)


def wait_groups_settled(driver: CDP, expected: dict[str, int], timeout: float, label: str) -> dict[str, dict[str, Any]]:
    def check():
        found: dict[str, dict[str, Any]] = {}
        for name, count in expected.items():
            group = find_group(name)
            if not group or len(group.get("references") or []) != count:
                return None
            found[name] = group
        return found if generation_is_idle(driver) else None
    return wait_until(check, timeout, label)


def main() -> int:
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    temp_dir = Path(tempfile.mkdtemp(prefix="was_p6_ui_"))
    workspace = temp_dir / "workspace"
    chrome_profile = temp_dir / "chrome-profile"
    front, side, sheet = make_probe_images(temp_dir)
    backend: subprocess.Popen | None = None
    vite: subprocess.Popen | None = None
    chrome_proc: subprocess.Popen | None = None
    driver: CDP | None = None
    try:
        env_backend = os.environ.copy()
        env_backend.update({
            "WAS_PORT": str(API_PORT),
            "WAS_API_TOKEN": TOKEN,
            "WAS_WORKSPACE": str(workspace),
            "WAS_ALLOWED_ORIGINS": f"http://127.0.0.1:{WEB_PORT},http://localhost:{WEB_PORT},tauri://localhost,http://tauri.localhost,https://tauri.localhost",
        })
        backend = subprocess.Popen(
            [str(APP_DIR / "scripts" / "run_backend.sh")], cwd=str(APP_DIR), env=env_backend,
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
        )
        wait_until(lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/health").get("ok") is True, 30, "backend health")

        env_vite = os.environ.copy()
        env_vite["PATH"] = f"{NODE_BIN}:{env_vite.get('PATH', '')}"
        env_vite.update({"VITE_WAS_API_URL": f"http://127.0.0.1:{API_PORT}", "VITE_WAS_TOKEN": TOKEN})
        vite = subprocess.Popen(
            ["npm", "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"], cwd=str(APP_DIR / "frontend"),
            env=env_vite, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
        )
        wait_until(lambda: urllib.request.urlopen(f"http://127.0.0.1:{WEB_PORT}/", timeout=2).status == 200, 30, "vite dev")
        chrome_proc = subprocess.Popen([
            CHROME, "--headless=new", "--no-first-run", "--no-default-browser-check", "--hide-scrollbars",
            f"--remote-debugging-port={CDP_PORT}", f"--user-data-dir={chrome_profile}", "--window-size=1440,900",
            f"http://127.0.0.1:{WEB_PORT}/#/library",
        ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        page = wait_until(
            lambda: next((tab for tab in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if tab.get("type") == "page"), None),
            25, "chrome page",
        )
        driver = CDP(page["webSocketDebuggerUrl"])
        driver.wait_selector(".library-page", 25)
        wait_dom(
            driver,
            "document.querySelector('.library-page')?.dataset.storeReady === 'true' && !document.querySelector('.offline-banner.is-loading')",
            30,
            "store booted and ready",
        )
        driver.wait_selector("button", 10)

        # WAS-003: multi-file and directory inputs are real and batch imports feed batch selection.
        input_attrs = driver.js("""(() => {
          const folder = document.querySelector('input[aria-label="选择包含 GLB 的文件夹"]');
          const multi = document.querySelector('input[aria-label="一次多选多个 GLB 文件"]');
          return {
            folder: !!folder && folder.hasAttribute('webkitdirectory') && folder.multiple,
            multi: !!multi && multi.multiple,
            buttons: [...document.querySelectorAll('.library-actions button')].map(b => b.textContent.trim()),
          };
        })()""", await_promise=False)
        if not input_attrs.get("folder") or not input_attrs.get("multi"):
            raise RuntimeError(f"library folder/multi inputs missing: {input_attrs}")
        if not all(any(text in label for label in input_attrs["buttons"]) for text in ("导入文件夹", "多选 GLB")):
            raise RuntimeError(f"library batch buttons missing: {input_attrs}")
        set_file_input(driver, 'input[aria-label="一次多选多个 GLB 文件"]', [
            FIXTURES / "mannequin_static.glb",
            FIXTURES / "mannequin_rig.glb",
        ])
        wait_dom(driver, "document.querySelector('.batch-import-modal') && document.querySelectorAll('.batch-import-row.success').length === 2", 45, "multi GLB import success")
        assets = api_request("/api/assets")
        if len(assets) != 2:
            raise RuntimeError(f"expected two imported assets: {len(assets)}")
        assets_by_name = {item["name"]: item for item in assets}
        static_id = assets_by_name["mannequin_static"]["id"]
        rig_id = assets_by_name["mannequin_rig"]["id"]
        driver.js("document.querySelector('.batch-import-modal .modal-actions button').click()", await_promise=False)
        wait_dom(driver, "document.querySelector('.library-footer').innerText.includes('批量制作 2 项')", 10, "batch selection count")
        wait_dom(
            driver,
            "document.querySelectorAll('.asset-card').length === 2 && document.querySelector('.library-page')?.dataset.assetCount === '2' && !document.querySelector('.offline-banner.is-loading')",
            20,
            "imported asset cards visible after store ready",
        )
        driver.screenshot(SCREEN_DIR / "01_library_batch_import.png")

        # WAS-039: real decimation preview stays candidate until explicit apply.
        choose_asset(driver, "mannequin_static")
        driver.js("location.hash = '#/model/inspect'", await_promise=False)
        driver.wait_selector(".inspect-settings", 20)
        clicked = driver.js("""(() => {
          const labels = [...document.querySelectorAll('.inspect-settings label.check-line')];
          const row = labels.find(label => (label.textContent || '').includes('安全减面预览'));
          const box = row?.querySelector('input[type=checkbox]');
          if (!box || box.disabled) return false;
          box.click(); return box.checked;
        })()""", await_promise=False)
        if not clicked:
            raise RuntimeError("decimation checkbox missing or disabled")
        if not driver.click_text(".inspect-settings button", "预览修复"):
            raise RuntimeError("repair preview button missing")
        candidate_repair = wait_until(
            lambda: next((v for v in get_asset(static_id)["versions"] if v["operation"] == "mesh_repair" and v["state"] == "candidate"), None),
            120, "repair candidate version",
        )
        if get_asset(static_id)["latest_version"] != "v0001":
            raise RuntimeError("repair preview incorrectly changed latest")
        wait_dom(driver, """(() => {
          const b = [...document.querySelectorAll('.inspect-settings button')].find(x => x.textContent.includes('应用修复并复检'));
          return !!b && !b.disabled && document.querySelector('.inspect-center').innerText.includes('修复候选预览');
        })()""", 20, "repair apply button enabled")
        driver.screenshot(SCREEN_DIR / "02_repair_preview.png")
        if not driver.click_text(".inspect-settings button", "应用修复并复检"):
            raise RuntimeError("repair apply button missing")
        wait_until(lambda: get_asset(static_id)["latest_version"] == "v0002", 120, "repair version published")
        repaired_versions = [v for v in get_asset(static_id)["versions"] if v["operation"] == "mesh_repair"]
        if len(repaired_versions) != 1 or repaired_versions[0]["state"] != "published":
            raise RuntimeError(f"repair publish/cache mismatch: {repaired_versions}")

        # WAS-009: real pointer brush stroke, undo/redo, preview candidate and explicit publish.
        driver.js("location.hash = '#/library'", await_promise=False)
        driver.wait_selector(".asset-card", 20, 2)
        choose_asset(driver, "mannequin_rig")
        driver.js("location.hash = '#/model/rigging'", await_promise=False)
        driver.wait_selector(".rig-viewer-wrap .glb-viewer canvas", 25)
        wait_dom(driver, "!document.querySelector('.rig-viewer-wrap .glb-overlay')", 25, "rig viewer loaded")
        driver.js("""(() => {
          const row = [...document.querySelectorAll('.rig-inspector .form-row')].find(r => r.textContent.includes('当前骨骼'));
          const select = row?.querySelector('select'); if (!select) return false;
          select.value = 'forearm.R'; select.dispatchEvent(new Event('change', { bubbles: true })); return true;
        })()""", await_promise=False)
        toggled = driver.js("""(() => {
          const t = document.querySelector('.rig-inspector button[role="switch"][aria-label^="开启后在模型表面"]');
          if (!t || t.disabled) return false; t.click(); return true;
        })()""", await_promise=False)
        if not toggled:
            raise RuntimeError("weight brush toggle missing/disabled")
        wait_dom(driver, "document.querySelector('.rig-viewer-wrap .glb-viewer')?.dataset.weightBrush === 'true'", 8, "weight brush active")
        painted = False
        for fx, fy in ((0.34, 0.56), (0.30, 0.52), (0.40, 0.60), (0.46, 0.50), (0.50, 0.55), (0.36, 0.42), (0.42, 0.68), (0.28, 0.62), (0.48, 0.40), (0.52, 0.64)):
            count_text = str(driver.js(f"""(async () => {{
              const c = document.querySelector('.rig-viewer-wrap .glb-viewer canvas');
              if (!c) return '';
              const r = c.getBoundingClientRect(); const x = r.left + r.width * {fx}; const y = r.top + r.height * {fy};
              for (const type of ['pointerdown', 'pointermove', 'pointerup']) {{
                c.dispatchEvent(new PointerEvent(type, {{ bubbles: true, cancelable: true, clientX: x, clientY: y, button: 0, buttons: type === 'pointerup' ? 0 : 1, pointerId: 7, pointerType: 'mouse' }}));
              }}
              await new Promise(resolve => requestAnimationFrame(() => resolve(null)));
              return document.querySelector('.weight-history-row')?.innerText || '';
            }})()""", await_promise=True) or '')
            if "1 笔待应用" in count_text:
                painted = True
                break
        if not painted:
            raise RuntimeError("weight brush pointer stroke did not hit the real model")
        if not driver.click_text(".weight-history-row button", "撤销", exact=True):
            raise RuntimeError("weight undo button missing")
        wait_dom(driver, "document.querySelector('.weight-history-row').innerText.includes('0 笔待应用')", 8, "weight undo")
        if not driver.click_text(".weight-history-row button", "重做", exact=True):
            raise RuntimeError("weight redo button missing")
        wait_dom(driver, "document.querySelector('.weight-history-row').innerText.includes('1 笔待应用')", 8, "weight redo")
        if not driver.click_text(".weight-edit-box button", "预览权重"):
            raise RuntimeError("weight preview button missing")
        candidate_weight = wait_until(
            lambda: next((v for v in get_asset(rig_id)["versions"] if v["operation"] == "weight_edit" and v["state"] == "candidate"), None),
            120, "weight candidate version",
        )
        if get_asset(rig_id)["latest_version"] != "v0001":
            raise RuntimeError("weight preview incorrectly changed latest")
        wait_dom(driver, """(() => {
          const b = [...document.querySelectorAll('.weight-edit-box button')].find(x => x.textContent.includes('应用并发布'));
          return !!b && !b.disabled && document.querySelector('.weight-edit-box').innerText.includes('候选');
        })()""", 20, "weight apply enabled")
        driver.screenshot(SCREEN_DIR / "03_weight_brush_preview.png")
        if not driver.click_text(".weight-edit-box button", "应用并发布"):
            raise RuntimeError("weight apply button missing")
        weight_published = wait_until(lambda: get_asset(rig_id)["latest_version"] == "v0002", 120, "weight version published")
        detail = get_asset(rig_id)
        latest = next(v for v in detail["versions"] if v["version"] == detail["latest_version"])
        if latest["operation"] != "weight_edit" or candidate_weight["version"] != latest["version"]:
            raise RuntimeError("weight publish did not reuse candidate")
        wait_dom(driver, "(() => { const b = document.querySelector('.test-action-row button'); return !!b && !b.disabled; })()", 20, "elbow test button ready")
        play_button = driver.js("""(() => {
          const b = document.querySelector('.test-action-row button'); if (!b || b.disabled) return null;
          b.click(); return b.title;
        })()""", await_promise=False)
        if play_button is None:
            raise RuntimeError("elbow test play button missing after weight publish")
        wait_dom(driver, "document.querySelector('.test-action-row button')?.title === '暂停测试动作'", 8, "elbow test playing")

        # WAS-012: prepare an applied equipment version through real API jobs, then preview/publish draw_weapon in UI.
        items = [
            {"slot": "hand.R", "equipment_id": "equipment.bronze_sword", "correction": {}},
            {"slot": "sheath.R", "equipment_id": "equipment.roman_sword", "correction": {}},
        ]
        api_request(f"/api/assets/{rig_id}/assembly", method="PUT", payload={"items": items})
        equip_job = api_request(f"/api/assets/{rig_id}/assembly/apply", method="POST", payload={"items": items})
        equip_done = wait_api_job(equip_job["id"])
        if equip_done.get("state") != "passed":
            raise RuntimeError(f"equipment prep failed: {equip_done}")
        equipped_version = equip_done["result"]["version"]
        driver.js("location.hash = '#/model/equipment'", await_promise=False)
        driver.wait_selector(".phase-model-page", 25)
        driver.wait_selector(".transition-box", 25)
        wait_dom(driver, "[...document.querySelectorAll('.transition-actions button')].some(b => b.textContent.includes('预览收剑烘焙') && !b.disabled)", 15, "transition preview enabled")
        if not driver.click_text(".transition-actions button", "预览收剑烘焙"):
            raise RuntimeError("transition preview button missing")
        candidate_action = wait_until(
            lambda: next((v for v in get_asset(rig_id)["versions"] if v["operation"] == "actions" and v["state"] == "candidate"), None),
            120, "draw weapon candidate version",
        )
        if get_asset(rig_id)["latest_version"] != equipped_version:
            raise RuntimeError("draw weapon preview incorrectly published")
        bakes = ((candidate_action.get("manifest") or {}).get("socket_bake") or [])
        if not bakes or bakes[0].get("helper_bone") not in (candidate_action.get("inspection") or {}).get("rig", {}).get("joint_names", []):
            raise RuntimeError(f"socket bake helper missing: {bakes}")
        wait_dom(driver, "document.querySelector('.phase-viewer')?.innerText.includes('收剑候选')", 15, "transition candidate overlay")
        driver.screenshot(SCREEN_DIR / "04_sheath_bake_preview.png")
        if not driver.click_text(".transition-actions button", "发布此动作"):
            raise RuntimeError("transition publish button missing")
        wait_until(lambda: get_asset(rig_id)["latest_version"] == candidate_action["version"], 120, "draw weapon published")
        latest_action = next(v for v in get_asset(rig_id)["versions"] if v["version"] == candidate_action["version"])
        if latest_action["state"] != "published":
            raise RuntimeError("draw weapon version not published")

        # WAS-006: auto grouping by filename, real split/merge, REAL canvas sheet slicing with confirm gate.
        driver.js("location.hash = '#/generation'", await_promise=False)
        driver.wait_selector(".generation-page", 25)
        wait_generation_idle(driver, "generation providers and groups initialized", 25)
        wait_dom(driver, "document.querySelectorAll('.gen-group-row').length === 0", 15, "generation initial empty")
        if not driver.click_text(".gen-group-side button, .gen-groups button", "新建资产组"):
            raise RuntimeError("create generation group button missing")
        wait_dom(driver, "document.querySelectorAll('.gen-group-row').length === 1", 12, "initial generation group")
        wait_generation_idle(driver, "generation group creation completed", 15)
        directory_attr = driver.js("document.querySelector('input[webkitdirectory]')?.hasAttribute('webkitdirectory') && document.querySelector('input[webkitdirectory]').multiple", await_promise=False)
        if not directory_attr:
            raise RuntimeError("generation folder input not configured")
        set_file_input(driver, ".generation-page > input[type=file][multiple]:not([webkitdirectory])", [front, side])
        footman = wait_group_settled(
            driver,
            "footman",
            2,
            45,
            "auto grouped footman with two references and upload idle",
        )
        labels = {ref.get("view_label") for ref in footman["references"]}
        if not {"正面", "侧面"}.issubset(labels):
            raise RuntimeError(f"view labels not normalized: {labels}")
        wait_dom(
            driver,
            "(() => { const page = document.querySelector('.generation-page'); const row = [...document.querySelectorAll('.gen-group-row')].find(r => r.innerText.includes('footman')); return page?.dataset.uploadBusy === 'false' && page?.dataset.operationState === 'ready' && !!row && row.innerText.includes('2 图'); })()",
            15,
            "footman group rendered complete with two references",
        )
        driver.js("""(() => {
          const row = [...document.querySelectorAll('.gen-group-row')].find(r => r.innerText.includes('footman'));
          row?.click();
        })()""", await_promise=False)
        driver.wait_selector(".reference-select-check", 15)
        # P4: default simulated confirmation modal, gate reason and no batch until explicit confirm.
        driver.js("""(() => {
          for (const row of document.querySelectorAll('.gen-group-row')) {
            if ((row.textContent || '').includes('footman')) continue;
            const checkbox = row.querySelector('input[type=checkbox]');
            if (checkbox && checkbox.checked) checkbox.click();
          }
        })()""", await_promise=False)
        wait_until(
            lambda: [group['id'] for group in api_request('/api/generation/groups') if group.get('selected')] == [footman['id']],
            15,
            "only footman group selected for simulated preview",
        )
        prompt_text = "lightweight simulated generation UI regression"
        prompt_updated = driver.js(f"""(() => {{
          const t = document.querySelector('.gen-params textarea');
          if (!t || t.disabled) return false;
          t.value = {json.dumps(prompt_text)};
          t.dispatchEvent(new Event('input', {{ bubbles: true }}));
          t.dispatchEvent(new Event('change', {{ bubbles: true }}));
          t.dispatchEvent(new Event('blur', {{ bubbles: true }}));
          return true;
        }})()""", await_promise=False)
        if not prompt_updated:
            raise RuntimeError("generation prompt field missing")
        wait_until(lambda: (find_group("footman") or {}).get("prompt") == prompt_text, 20, "generation prompt persisted")
        wait_generation_idle(driver, "generation ready after prompt update", 12)
        wait_dom(driver, "[...document.querySelectorAll('.gen-params button')].some(b => b.textContent.includes('生成 1 个模型') && !b.disabled)", 10, "simulated generate button enabled")
        if not driver.click_text(".gen-params button", "生成 1 个模型"):
            raise RuntimeError("simulated generate button missing")
        driver.wait_selector(".gen-confirm-modal", 15)
        confirm_text = str(driver.js("document.querySelector('.gen-confirm-modal')?.innerText || ''", await_promise=False))
        if "本地模拟" not in confirm_text or "不发网" not in confirm_text:
            raise RuntimeError(f"generation modal is not default simulated: {confirm_text}")
        select_value = str(driver.js("document.querySelector('.gen-confirm-modal select[aria-label=\"生成执行模式\"]')?.value || ''", await_promise=False))
        if select_value and select_value != "simulated":
            raise RuntimeError(f"generation modal default mode drifted: {select_value}")
        providers_state = api_request("/api/generation/providers")
        live_available = any(bool(item.get("live_available")) for item in providers_state.get("providers") or [])
        if not live_available and not any(token in confirm_text for token in ("live_gate_closed", "环境闸门未开启", "闸门未开启")):
            raise RuntimeError(f"closed live gate reason missing from modal: {confirm_text}")
        if api_request("/api/generation/batches"):
            raise RuntimeError("opening generation confirmation unexpectedly created a batch")
        if not driver.click_text(".gen-confirm-modal button", "取消"):
            raise RuntimeError("generation modal cancel button missing")
        wait_dom(driver, "!document.querySelector('.gen-confirm-modal')", 8, "generation modal cancelled")
        wait_generation_idle(driver, "generation idle after modal cancel", 8)
        clicked_ref = driver.js("""(() => {
          const box = document.querySelector('.reference-select-check');
          if (!box || box.disabled) return false;
          box.click();
          return true;
        })()""", await_promise=False)
        if not clicked_ref:
            raise RuntimeError("footman reference checkbox unavailable or disabled")
        wait_dom(
            driver,
            "[...document.querySelectorAll('.gen-transfer-row button')].some(b => b.textContent.includes('拆出到新组') && !b.disabled)",
            8,
            "split references button enabled",
        )
        if not driver.click_text(".gen-transfer-row button", "拆出到新组"):
            raise RuntimeError("split references button missing")
        # Split is a real two-step copy-then-delete transfer. Wait for the final
        # API state and the observable UI idle/completion state, not merely the
        # empty group that is created before the image copy completes.
        split_groups = wait_groups_settled(
            driver,
            {"footman 拆分": 1, "footman": 1},
            45,
            "split reference transfer completed and generation idle",
        )
        split_group = split_groups["footman 拆分"]
        if len(split_group.get("references") or []) != 1 or len((find_group("footman") or {}).get("references") or []) != 1:
            raise RuntimeError("split reference transfer counts wrong")
        wait_dom(
            driver,
            "document.querySelector('.gen-group-row.active')?.innerText.includes('footman 拆分') && document.querySelectorAll('.reference-select-check').length === 1 && !document.querySelector('.reference-select-check')?.disabled && !document.querySelector('.gen-progress-line')",
            20,
            "split group active and reference selectable",
        )
        driver.js("document.querySelector('.reference-select-check').click()", await_promise=False)
        driver.js(f"""(() => {{
          const select = document.querySelector('select[aria-label="合并目标资产组"]');
          if (!select) return false; select.value = {json.dumps(footman['id'])};
          select.dispatchEvent(new Event('change', {{ bubbles: true }})); return true;
        }})()""", await_promise=False)
        wait_dom(driver, "[...document.querySelectorAll('.gen-transfer-row button')].some(b => b.textContent.includes('合并到目标组') && !b.disabled)", 8, "merge button enabled")
        if not driver.click_text(".gen-transfer-row button", "合并到目标组"):
            raise RuntimeError("merge references button missing")
        wait_groups_settled(
            driver,
            {"footman": 2, "footman 拆分": 0},
            45,
            "merge moved reference back and generation idle",
        )
        wait_dom(
            driver,
            "(() => { const active = [...document.querySelectorAll('.gen-group-row')].find(r => r.classList.contains('active')); const title = active?.querySelector('.gen-group-copy b')?.textContent?.trim(); const btn = [...document.querySelectorAll('.gen-groups button')].find(b => (b.textContent || '').includes('新建资产组')); const page = document.querySelector('.generation-page'); return title === 'footman' && !!btn && !btn.disabled && page?.dataset.transferBusy === 'false' && page?.dataset.operationState === 'ready' && !document.querySelector('.gen-progress-line'); })()",
            20,
            "target group active and new group button enabled after merge",
        )
        if len((find_group("footman 拆分") or {}).get("references") or []) != 0:
            raise RuntimeError("merge left source references behind")

        if not driver.click_text(".gen-groups button", "新建资产组"):
            raise RuntimeError("second create group button missing")
        wait_dom(driver, "document.querySelectorAll('.gen-group-row').length >= 4", 15, "slicer group created")
        wait_generation_idle(driver, "slicer group creation completed", 15)
        if not driver.click_text(".gen-batch-tools button", "拼版切分"):
            raise RuntimeError("sheet slicer button missing")
        driver.wait_selector(".sheet-slicer-modal", 15)
        active_sheet_group_name = str(driver.js("document.querySelector('.gen-name-input')?.value || ''", await_promise=False))
        active_sheet_group = find_group(active_sheet_group_name) if active_sheet_group_name else None
        if not active_sheet_group:
            raise RuntimeError(f"active slicer group not found: {active_sheet_group_name}")
        set_file_input(driver, ".sheet-slicer-modal input[type=file]", [sheet])
        wait_dom(driver, "document.querySelector('.sheet-slicer-modal').innerText.includes('footman_sheet.png')", 12, "sheet loaded")
        driver.js("""(() => {
          for (const [id, value] of [['sheet-rows', '2'], ['sheet-cols', '2']]) {
            const el = document.getElementById(id); if (!el) continue;
            el.value = value; el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true }));
          }
        })()""", await_promise=False)
        wait_dom(driver, "document.querySelectorAll('.sheet-slice-card img').length === 4", 20, "four canvas slices previewed")
        slicer_group = find_group(active_sheet_group_name)
        if not slicer_group:
            raise RuntimeError("slicer group disappeared")
        if len(slicer_group.get("references") or []) != 0:
            raise RuntimeError("sheet slices uploaded before confirmation")
        driver.screenshot(SCREEN_DIR / "05_sheet_slicer_preview.png")
        driver.js("""(() => {
          window.__wasDeferredRefBase = window.fetch;
          window.__wasDeferredRefStarted = 0;
          window.__wasDeferredRefFinished = 0;
          window.__wasDeferredRefResolvers = [];
          window.fetch = (...args) => {
            const input = args[0];
            const url = typeof input === 'string' ? input : (input && input.url) || '';
            const method = String((args[1] && args[1].method) || 'GET').toUpperCase();
            if (method === 'GET' && url.includes('/api/generation/references/') && url.endsWith('/image')) {
              window.__wasDeferredRefStarted += 1;
              return new Promise(resolve => {
                window.__wasDeferredRefResolvers.push(() => {
                  window.__wasDeferredRefFinished += 1;
                  resolve(new Response(new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10]), {
                    status: 200, headers: { 'Content-Type': 'image/png' },
                  }));
                });
              });
            }
            return window.__wasDeferredRefBase(...args);
          };
        })()""", await_promise=False)
        if not driver.click_text(".sheet-slicer-modal button", "确认切分并加入当前组"):
            raise RuntimeError("confirm sheet slice button missing")
        wait_group_settled(
            driver,
            active_sheet_group_name,
            4,
            60,
            "four slices uploaded and generation idle",
        )
        wait_dom(driver, "!document.querySelector('.sheet-slicer-modal')", 15, "sheet slicer closed after upload")
        wait_dom(driver, "window.__wasDeferredRefStarted > 0", 12, "reference thumbnail fetches pending before deactivation")

        # WAS-036: four real WebGL panes plus measured (not fabricated) performance status.
        driver.js("location.hash = '#/compare'", await_promise=False)
        driver.wait_selector(".compare-page", 25)
        wait_dom(driver, "document.querySelectorAll('.compare-pane .glb-viewer canvas').length >= 2 && document.querySelectorAll('.glb-overlay').length === 0", 20, "compare panes settled before deferred ref release")
        deferred_ref_before = driver.js("window.__WAS_LIFECYCLE__ || {}", await_promise=False) or {}
        driver.js("window.__wasDeferredRefResolvers.splice(0).forEach(fn => fn())", await_promise=False)
        wait_dom(driver, "window.__wasDeferredRefFinished === window.__wasDeferredRefStarted", 10, "deferred reference responses released")
        driver.js("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))", await_promise=True)
        deferred_ref_after = driver.js("window.__WAS_LIFECYCLE__ || {}", await_promise=False) or {}
        if int(deferred_ref_after.get("blobUrlsCreated", 0)) != int(deferred_ref_before.get("blobUrlsCreated", 0)):
            raise RuntimeError(f"deactivated GenerationView leaked object URLs for pending references: before={deferred_ref_before} after={deferred_ref_after}")
        driver.js("window.fetch = window.__wasDeferredRefBase", await_promise=False)
        if not driver.click_text(".compare-head button, button", "4 窗", exact=True):
            raise RuntimeError("four-window toggle missing")
        wait_dom(driver, "document.querySelector('.compare-page')?.dataset.windowCount === '4' && document.querySelectorAll('.compare-pane .glb-viewer').length === 4", 20, "four compare panes")
        wait_dom(driver, "!!document.querySelector('.perf-chip') && document.querySelector('.perf-chip').innerText.trim().length > 0", 10, "performance chip visible")
        wait_dom(driver, """(() => {
          const chip = document.querySelector('.perf-chip');
          const degraded = document.querySelector('.perf-degraded[data-perf-degraded="true"]');
          return !!degraded || (!!chip && (chip.title.includes('四窗性能正常') || chip.title.includes('未测') || chip.title.includes('已自动降级')));
        })()""", 12, "performance sampling settled")
        perf_state = driver.js("""(() => {
          const page = document.querySelector('.compare-page');
          const chip = document.querySelector('.perf-chip');
          const degraded = document.querySelector('.perf-degraded[data-perf-degraded="true"]');
          const gl = document.createElement('canvas').getContext('webgl2') || document.createElement('canvas').getContext('webgl');
          const dbg = gl && gl.getExtension('WEBGL_debug_renderer_info');
          return {
            windows: page?.dataset.windowCount || '',
            panes: document.querySelectorAll('.compare-pane .glb-viewer').length,
            chip: chip?.innerText || '',
            detail: chip?.title || '',
            degraded: !!degraded,
            degraded_copy: degraded?.innerText || '',
            viewport: [window.innerWidth, window.innerHeight, window.devicePixelRatio],
            renderer: dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : '未提供',
          };
        })()""", await_promise=False)
        if not perf_state.get("detail"):
            raise RuntimeError(f"four pane performance detail missing: {perf_state}")
        if not perf_state.get("degraded") and perf_state.get("panes") != 4:
            raise RuntimeError(f"four pane state invalid: {perf_state}")
        driver.screenshot(SCREEN_DIR / "06_compare_four_windows.png")

        # SUP2-05: four-pane performance sampling must pause while any active pane is offscreen.
        driver.js("""(() => {
          const pane = document.querySelector('.compare-pane[data-slot="D"]');
          if (!pane) return false;
          pane.style.display = 'none';
          window.dispatchEvent(new Event('resize'));
          return true;
        })()""", await_promise=False)
        wait_dom(
            driver,
            "document.querySelector('.perf-panel')?.dataset.perfStatus === 'paused-offscreen' && document.querySelector('.perf-chip')?.innerText.includes('暂停')",
            10,
            "offscreen active pane pauses performance sampling",
        )
        driver.js("""(() => {
          const pane = document.querySelector('.compare-pane[data-slot="D"]');
          if (!pane) return false;
          pane.style.display = '';
          window.dispatchEvent(new Event('resize'));
          return true;
        })()""", await_promise=False)
        wait_dom(
            driver,
            "(() => { const s = document.querySelector('.perf-panel')?.dataset.perfStatus || ''; return ['warmup','sampling','ok'].includes(s); })()",
            12,
            "visible four panes resume performance sampling",
        )

        def sysctl_value(name: str) -> str:
            try:
                return subprocess.check_output(["sysctl", "-n", name], text=True, timeout=3).strip()
            except Exception:
                return ""

        compare_report = {
            "schema_version": 1,
            "machine": {
                "platform": platform.platform(),
                "architecture": platform.machine(),
                "cpu": sysctl_value("machdep.cpu.brand_string"),
                "unified_memory_bytes": int(sysctl_value("hw.memsize") or 0),
            },
            "compare": perf_state,
            "browser_errors": list(driver.errors),
            "note": "浏览器不暴露独立 GPU 显存；Apple Silicon 统一内存以系统容量和进程 RSS/JS 堆另行记录。",
        }
        compare_probe_path = REPO / "build" / "warfire_asset_studio_ui" / "p6_compare_probe.json"
        compare_probe_path.parent.mkdir(parents=True, exist_ok=True)
        compare_probe_path.write_text(json.dumps(compare_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        if driver.errors:
            raise RuntimeError("browser errors: " + " | ".join(driver.errors[:8]))
        print("P6_REMEDIATION_UI_OK", json.dumps({
            "screens": [str(path) for path in sorted(SCREEN_DIR.glob("*.png"))],
            "repair_candidate": candidate_repair["version"],
            "weight_candidate": candidate_weight["version"],
            "draw_weapon_candidate": candidate_action["version"],
            "socket_bake": bakes[0],
            "generation_groups": [(g["name"], len(g.get("references") or [])) for g in api_request("/api/generation/groups")],
            "compare": perf_state,
            "browser_errors": driver.errors,
        }, ensure_ascii=False))
        return 0
    finally:
        if driver:
            driver.close()
        kill_group(chrome_proc)
        kill_group(vite)
        kill_group(backend)
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
