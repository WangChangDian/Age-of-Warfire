#!/usr/bin/env python3
"""Real Chrome validation of server-driven single/batch/recovery preconditions."""
from __future__ import annotations

import json
import os
import shutil
import signal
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
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from ui_smoke import CDP, fetch_json, kill_group, wait_for  # noqa: E402
from warfire_asset_studio import batch, db, pipeline  # noqa: E402
from warfire_asset_studio.config import load_settings  # noqa: E402
from warfire_asset_studio.glb_inspect import inspect_glb  # noqa: E402

CHROME = os.environ.get("WAS_CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
NODE_BIN = os.environ.get("WAS_NODE_BIN", str(Path.home() / ".nvm/versions/node/v24.15.0/bin"))
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
TOKEN = "was-round11-batch2-ui-token"
API_PORT = 8795
WEB_PORT = 1445
CDP_PORT = 9345
FIXTURES = REPO / "WarfireAssetStudio" / "examples"
SCREEN_DIR = Path("/tmp")


def clone_confirmed(settings, name: str) -> str:
    asset = db.create_asset(settings, name=name, kind="unit", civilization="ui", unit_type=name)
    asset_id = asset["id"]
    source_dir = settings.workspace_root / "assets" / asset_id / "source"
    source_dir.mkdir(parents=True, exist_ok=True)
    target = source_dir / "source.glb"
    shutil.copy2(FIXTURES / "mannequin_rig.glb", target)
    template = pipeline.template_by_id("standard_humanoid_18")
    record, armature_name = pipeline.infer_rest_record_from_glb(target, template=template)
    pipeline.attach_rest_record_to_glb(target, target, record, armature_name)
    report = inspect_glb(target)
    report_path = source_dir / "inspection.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    manifest_path = source_dir / "manifest.json"
    glb = {"path": target.name, "sha256": report["sha256"], "bytes": target.stat().st_size}
    manifest = {
        "schema_version": 1, "asset_id": asset_id, "operation": "rig", "version": "v0001",
        "inspection": report, "glb": glb, "files": [glb], "rig": {"bones": report["rig"]["joint_count"]},
        "rest_record": record, "rest_record_sha256": pipeline.record_sha256(record),
        "rest_schema_version": pipeline.REST_SCHEMA_VERSION,
        "rest_contract_version": pipeline.REST_CONTRACT_VERSION,
        "rest_estimated": bool(record.get("estimated")),
        "rest_confirmation_required": bool(record.get("estimated")),
        "rest_confirmation_status": "confirmed",
        "rest_provenance": record.get("provenance"),
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    db.add_version(
        settings, asset_id=asset_id, version="v0001", operation="rig", state="published",
        source_sha256=report["sha256"], glb_path=str(target), manifest_path=str(manifest_path),
        report_path=str(report_path),
    )
    return asset_id


def create_legacy(settings, name: str) -> str:
    asset = db.create_asset(settings, name=name, kind="unit", civilization="ui", unit_type=name)
    asset_id = asset["id"]
    source_dir = settings.workspace_root / "assets" / asset_id / "source"
    source_dir.mkdir(parents=True, exist_ok=True)
    target = source_dir / "source.glb"
    shutil.copy2(FIXTURES / "mannequin_rig.glb", target)
    report = inspect_glb(target)
    report_path = source_dir / "inspection.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    db.add_version(
        settings, asset_id=asset_id, version="v0001", operation="import", state="imported",
        source_sha256=report["sha256"], glb_path=str(target), report_path=str(report_path),
    )
    db.set_assembly_draft(settings, asset_id, [{
        "slot": "hand.R", "equipment_id": "equipment.bronze_sword",
        "correction": {"offset": [0, 0, 0], "rotation_deg": [0, 0, 0], "scale": [1, 1, 1]},
        "locked": True,
    }])
    return asset_id


def open_route(driver: CDP, route: str, *, asset_id: str = "", batch_id: str = "") -> None:
    script = f"""(() => {{
      localStorage.setItem('was-selected-asset', {json.dumps(asset_id)});
      localStorage.setItem('was-open-assets', JSON.stringify({json.dumps([asset_id] if asset_id else [])}));
      localStorage.setItem('was-active-batch', {json.dumps(batch_id)});
      location.hash = {json.dumps(route)};
      location.reload();
    }})()"""
    driver.js(script, await_promise=False)


def element_state(driver: CDP, selector: str) -> dict:
    return driver.js(f"""(() => {{
      const nodes = [...document.querySelectorAll({json.dumps(selector)})];
      return nodes.map(n => ({{ text: (n.textContent || '').replace(/\\s+/g, ' ').trim(), disabled: !!n.disabled }}));
    }})()""", await_promise=False) or []


def main() -> int:
    temp = tempfile.TemporaryDirectory(prefix="was_r11_batch2_ui_")
    root = Path(temp.name)
    workspace = root / "workspace"
    settings = load_settings(
        repo_root=REPO, workspace_root=workspace, api_token=TOKEN,
        blender_path=BLENDER, godot_path=GODOT,
    )
    db.init_db(settings)

    corrupt_id = clone_confirmed(settings, "UI 清单损坏资产")
    corrupt_version = db.get_version(settings, corrupt_id, "v0001")
    Path(str(corrupt_version["manifest_path"])).write_text("{broken manifest", encoding="utf-8")
    legacy_id = create_legacy(settings, "UI 缺失 rest 资产")
    batch_snap = batch.create_snapshot(
        settings,
        name="UI 批次前置验证",
        asset_ids=[legacy_id],
        selected_asset_ids=[legacy_id],
        options={
            "steps": {"rig": False, "equip": True, "action": False},
            "required_equipment_slots": ["hand.R"],
            "equipment_defaults": {"hand.R": "equipment.bronze_sword"},
            "skip_blocked": True,
        },
    )
    failed_job = db.create_job(
        settings, asset_id=corrupt_id, type="actions",
        params={"source_version": "v0001", "actions": ["idle"]},
    )
    db.update_job(settings, failed_job["id"], state="failed", error_code="ProbeFailure", error_message="UI 前置恢复验证失败任务")

    backend = vite = chrome = None
    driver = None
    try:
        env_backend = os.environ.copy()
        env_backend.update({
            "WAS_PORT": str(API_PORT), "WAS_API_TOKEN": TOKEN, "WAS_WORKSPACE": str(workspace),
            "WAS_ALLOWED_ORIGINS": f"http://127.0.0.1:{WEB_PORT},http://localhost:{WEB_PORT}",
        })
        backend = subprocess.Popen(
            [str(APP_DIR / "scripts" / "run_backend.sh")], cwd=str(APP_DIR), env=env_backend,
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
        )
        wait_for(lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/health").get("ok") is True, 25, "backend health")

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
            "--window-size=1440,849", f"http://127.0.0.1:{WEB_PORT}/#/library",
        ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        page = wait_for(lambda: next((t for t in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if t.get("type") == "page"), None), 20, "chrome page")
        driver = CDP(page["webSocketDebuggerUrl"])
        driver.wait_selector(".app-shell", 20)
        driver.wait_selector(".library-page", 20)

        # 1) Rigging: corrupt manifest disables the primary bind button and
        # exposes exactly the server recovery action.
        open_route(driver, "#/model/rigging", asset_id=corrupt_id)
        driver.wait_selector(".rig-page", 20)
        driver.wait_selector(".inspector-footer .btn-primary", 15)
        wait_for(lambda: "返回资产库重新选择" in str(driver.js("document.querySelector('.inspector-footer')?.innerText || ''", await_promise=False)), 15, "rigging precondition recovery")
        rig_buttons = element_state(driver, ".inspector-footer .btn-primary")
        rig_footer = str(driver.js("document.querySelector('.inspector-footer')?.innerText || ''", await_promise=False))
        assert rig_buttons and rig_buttons[0]["disabled"] is True, rig_buttons
        assert "返回资产库重新选择" in rig_footer, rig_footer
        driver.screenshot(SCREEN_DIR / "was_round11_batch2_ui_rigging_blocked.png")

        # 2) Equipment: missing rest blocks apply and routes to the sole
        # recovery entry.
        open_route(driver, "#/model/equipment", asset_id=legacy_id)
        driver.wait_selector(".phase-model-page", 20)
        driver.wait_selector(".assembly-item", 15)
        wait_for(lambda: "was_bone_rest" in str(driver.js("document.querySelector('.phase-footer')?.innerText || ''", await_promise=False)), 15, "equipment precondition text")
        equip_apply = element_state(driver, ".phase-footer .btn-primary")
        equip_footer = str(driver.js("document.querySelector('.phase-footer')?.innerText || ''", await_promise=False))
        assert equip_apply and equip_apply[0]["disabled"] is True, equip_apply
        assert "去骨骼蒙皮页处理" in equip_footer, equip_footer
        driver.screenshot(SCREEN_DIR / "was_round11_batch2_ui_equipment_blocked.png")
        clicked = driver.js("""(() => {
          const b = [...document.querySelectorAll('.phase-footer button')].find(x => (x.textContent || '').includes('去骨骼蒙皮页处理'));
          if (!b || b.disabled) return false; b.click(); return true;
        })()""", await_promise=False)
        assert clicked is True
        driver.wait_hash("#/model/rigging", 15)

        # 3) Animation: binding issue disables adding and shows the same
        # recovery decision.
        open_route(driver, "#/animation", asset_id=legacy_id)
        driver.wait_selector(".animation-page", 20)
        driver.wait_selector(".panel-footer.action-footer", 15)
        wait_for(lambda: "was_bone_rest" in str(driver.js("document.querySelector('.panel-footer.action-footer')?.innerText || ''", await_promise=False)), 15, "animation precondition text")
        animation_footer = str(driver.js("document.querySelector('.panel-footer.action-footer')?.innerText || ''", await_promise=False))
        assert "去骨骼蒙皮页处理" in animation_footer, animation_footer
        anim_buttons = element_state(driver, ".panel-footer.action-footer .btn-primary")
        assert anim_buttons and anim_buttons[0]["disabled"] is True, anim_buttons
        driver.screenshot(SCREEN_DIR / "was_round11_batch2_ui_animation_blocked.png")

        # 4) Batch: blocked row keeps its direct reason/recovery and the
        # execute button disabled.
        open_route(driver, "#/batch", batch_id=batch_snap["id"])
        driver.wait_selector(".batch-page", 20)
        driver.wait_selector(".batch-table tbody tr", 15)
        wait_for(lambda: "was_bone_rest" in str(driver.js("document.querySelector('.batch-table')?.innerText || ''", await_promise=False)), 15, "batch precondition text")
        batch_text = str(driver.js("document.querySelector('.batch-page')?.innerText || ''", await_promise=False))
        assert "待处理" in batch_text and "去骨骼蒙皮页处理" in batch_text, batch_text
        batch_execute = element_state(driver, ".batch-step-footer .btn-primary")
        assert batch_execute and batch_execute[0]["disabled"] is True, batch_execute
        driver.screenshot(SCREEN_DIR / "was_round11_batch2_ui_batch_blocked.png")

        # 5) Tasks: failed job retry uses the same server retry precondition;
        # the retry main button is disabled and the recovery entry is visible.
        open_route(driver, "#/tasks")
        driver.wait_selector(".tasks-page", 20)
        driver.wait_selector(".task-detail", 15)
        wait_for(lambda: "恢复前置未满足" in str(driver.js("document.querySelector('.task-detail')?.innerText || ''", await_promise=False)), 15, "task retry precondition text")
        task_text = str(driver.js("document.querySelector('.task-detail')?.innerText || ''", await_promise=False))
        assert "返回资产库重新选择" in task_text, task_text
        retry_buttons = driver.js("""(() => [...document.querySelectorAll('.task-actions button')].map(b => ({ text: (b.textContent || '').trim(), disabled: !!b.disabled })))()""", await_promise=False)
        assert any(item["text"] in {"重试", "从检查点重试并复核"} and item["disabled"] for item in retry_buttons), retry_buttons
        main_retry = driver.js("""(() => {
          const b = document.querySelector('.task-actions > button.btn-lg');
          if (!b) return { exists: false };
          const r = b.getBoundingClientRect();
          return { exists: true, disabled: !!b.disabled, top: r.top, bottom: r.bottom, viewport: innerHeight };
        })()""", await_promise=False)
        assert main_retry and main_retry.get("exists") and main_retry.get("disabled"), main_retry
        assert main_retry["top"] >= 0 and main_retry["bottom"] <= main_retry["viewport"], main_retry
        driver.screenshot(SCREEN_DIR / "was_round11_batch2_ui_task_retry_blocked.png")

        # 6) Busy gate: the same asset version already has a queued writer;
        # tasks exposes the shared wait/refresh recovery entry and no retry.
        busy_asset_id = clone_confirmed(settings, "UI 同版本 busy 资产")
        db.set_setting(settings, "queue_paused", True)
        db.create_job(
            settings,
            asset_id=busy_asset_id,
            type="actions",
            params={"asset_version": "v0001", "source_version": "v0001", "actions": ["idle"]},
        )
        time.sleep(1.05)
        busy_failed = db.create_job(
            settings,
            asset_id=busy_asset_id,
            type="actions",
            params={"asset_version": "v0001", "source_version": "v0001", "actions": ["idle"]},
        )
        db.update_job(settings, busy_failed["id"], state="failed", error_code="probe_failure", error_message="UI busy gate probe failure")
        open_route(driver, "#/tasks")
        driver.wait_selector(".tasks-page", 20)
        driver.wait_selector(".task-detail", 15)
        wait_for(lambda: "等待当前任务完成或刷新后重试" in str(driver.js("document.querySelector('.task-detail')?.innerText || ''", await_promise=False)), 15, "task busy recovery text")
        busy_text = str(driver.js("document.querySelector('.task-detail')?.innerText || ''", await_promise=False))
        assert "恢复前置未满足" in busy_text and "等待当前任务完成或刷新后重试" in busy_text, busy_text
        busy_retry = driver.js("""(() => {
          const b = document.querySelector('.task-actions > button.btn-lg');
          return b ? { disabled: !!b.disabled, text: (b.textContent || '').trim() } : null;
        })()""", await_promise=False)
        assert busy_retry and busy_retry["disabled"], busy_retry
        clicked_busy = driver.js("""(() => {
          const b = [...document.querySelectorAll('.task-actions button')].find(x => (x.textContent || '').includes('等待当前任务完成或刷新后重试'));
          if (!b || b.disabled) return false; b.click(); return true;
        })()""", await_promise=False)
        assert clicked_busy is True
        wait_for(lambda: "已刷新任务状态" in str(driver.js("document.querySelector('.toast-stack')?.innerText || ''", await_promise=False)), 15, "task busy refresh toast")
        driver.screenshot(SCREEN_DIR / "was_round11_batch2_ui_busy_refresh.png")
        assert not driver.errors, driver.errors
        print("ROUND11_BATCH2_PRECONDITION_UI_OK")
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
