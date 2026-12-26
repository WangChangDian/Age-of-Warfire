#!/usr/bin/env python3
"""Real-browser regression for GenerationView init gating, upload completion, and transfer locking."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from PIL import Image

from ui_smoke import CDP, CHROME, NODE_BIN, REPO, fetch_json, kill_group, wait_for

APP_DIR = REPO / "apps" / "warfire_asset_studio"
SCREEN_DIR = Path(os.environ.get("WAS_GEN_UI_OUTPUT_DIR", str(REPO / "build" / "warfire_asset_studio_ui" / "generation_regression")))
TOKEN = "was-generation-ui-token"
API_PORT = int(os.environ.get("WAS_GEN_UI_API_PORT", "8776"))
WEB_PORT = int(os.environ.get("WAS_GEN_UI_WEB_PORT", "1435"))
CDP_PORT = int(os.environ.get("WAS_GEN_UI_CDP_PORT", "9339"))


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


def make_probe_images(root: Path) -> tuple[Path, Path]:
    front = root / "footman_front.png"
    side = root / "footman_side.png"
    Image.new("RGBA", (96, 96), (210, 96, 48, 255)).save(front)
    Image.new("RGBA", (96, 96), (48, 116, 210, 255)).save(side)
    return front, side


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


def install_fetch_probe(driver: CDP) -> None:
    installed = driver.js("""(() => {
      if (window.__wasGenerationProbe) return true;
      const baseFetch = window.fetch.bind(window);
      const probe = {
        baseFetch,
        holdInitialProviders: true,
        holdInitialGroups: true,
        providersStarted: 0,
        groupsStarted: 0,
        providerHolders: [],
        groupHolders: [],
        refUploads: 0,
        holdSecondRefUpload: false,
        heldRefUpload: null,
        holdNextGroupPost: false,
        heldGroupPost: null,
        holdNextRefUpload: false,
        heldTransferRefUpload: null,
        groupPosts: [],
        deleteReferenceRequests: 0,
        groupPatchRequests: 0,
      };
      window.__wasGenerationProbe = probe;
      window.fetch = (...args) => {
        const input = args[0];
        const url = typeof input === 'string' ? input : (input && input.url) || '';
        const init = args[1] || {};
        const method = String(init.method || (input && input.method) || 'GET').toUpperCase();
        const isProviders = method === 'GET' && /\\/api\\/generation\\/providers(?:\\?|$)/.test(url);
        const isGroups = method === 'GET' && /\\/api\\/generation\\/groups(?:\\?|$)/.test(url);
        const isGroupPost = method === 'POST' && /\\/api\\/generation\\/groups(?:\\?|$)/.test(url);
        const isGroupPatch = method === 'PUT' && /\\/api\\/generation\\/groups\\/[^/?]+(?:\\?|$)/.test(url);
        const isReferenceDelete = method === 'DELETE' && /\\/api\\/generation\\/references\\/[^/?]+(?:\\?|$)/.test(url);
        const isRefUpload = method === 'POST' && /\\/api\\/generation\\/groups\\/[^/]+\\/references(?:\\?|$)/.test(url);
        if (isProviders && probe.holdInitialProviders) {
          probe.providersStarted += 1;
          const pending = baseFetch(...args);
          return new Promise((resolve, reject) => {
            probe.providerHolders.push({ resolve: () => pending.then(resolve, reject), reject });
          });
        }
        if (isGroups && probe.holdInitialGroups) {
          probe.groupsStarted += 1;
          const pending = baseFetch(...args);
          return new Promise((resolve, reject) => {
            probe.groupHolders.push({ resolve: () => pending.then(resolve, reject), reject });
          });
        }
        if (isGroupPatch) probe.groupPatchRequests += 1;
        if (isReferenceDelete) probe.deleteReferenceRequests += 1;
        if (isGroupPost) {
          let body = null;
          if (typeof init.body === 'string') {
            try { body = JSON.parse(init.body); } catch { body = init.body; }
          }
          probe.groupPosts.push(body);
          if (probe.holdNextGroupPost) {
            probe.holdNextGroupPost = false;
            const pending = baseFetch(...args);
            return new Promise((resolve, reject) => {
              probe.heldGroupPost = { resolve: () => pending.then(resolve, reject), reject };
            });
          }
        }
        if (isRefUpload) {
          probe.refUploads += 1;
          const holdSecond = probe.holdSecondRefUpload && probe.refUploads === 2;
          const holdNext = probe.holdNextRefUpload;
          if (holdSecond) probe.holdSecondRefUpload = false;
          if (holdNext) probe.holdNextRefUpload = false;
          if (holdSecond || holdNext) {
            const pending = baseFetch(...args);
            return new Promise((resolve, reject) => {
              const holder = { resolve: () => pending.then(resolve, reject), reject };
              if (holdSecond) probe.heldRefUpload = holder;
              else probe.heldTransferRefUpload = holder;
            });
          }
        }
        return baseFetch(...args);
      };
      return true;
    })()""", await_promise=False)
    if not installed:
        raise RuntimeError("failed to install Generation fetch probe")


def probe_flag(driver: CDP, expression: str) -> Any:
    return driver.js(f"(() => {{ const p = window.__wasGenerationProbe; return p ? ({expression}) : null; }})()", await_promise=False)


def capture_locked_controls(driver: CDP) -> dict[str, Any]:
    return driver.js("""(() => {
      const page = document.querySelector('.generation-page');
      const groupSelects = [...document.querySelectorAll('.gen-group-select')];
      const groupChecks = [...document.querySelectorAll('.gen-group-row > input[type="checkbox"]')];
      const refChecks = [...document.querySelectorAll('.reference-select-check')];
      const refActions = [...document.querySelectorAll('.reference-actions button')];
      const transferButtons = [...document.querySelectorAll('.gen-transfer-row button')];
      const newButtons = [...document.querySelectorAll('.gen-groups button')].filter(b => (b.textContent || '').includes('新建资产组'));
      const uploadButtons = [...document.querySelectorAll('.generation-page button')].filter(b => {
        const text = b.textContent || '';
        return text.includes('添加图片/多选') || text.includes('导入文件夹');
      });
      return {
        transferBusy: page?.dataset.transferBusy === 'true',
        uploadBusy: page?.dataset.uploadBusy === 'true',
        ariaBusy: page?.getAttribute('aria-busy') || '',
        operationState: page?.dataset.operationState || '',
        statusText: (page?.querySelector('.gen-operation-status')?.innerText || '').trim(),
        activeTitle: (document.querySelector('.gen-group-row.active .gen-group-copy b')?.textContent || '').trim(),
        groupButtonsDisabled: groupSelects.length > 0 && groupSelects.every(b => b.disabled),
        groupChecksDisabled: groupChecks.length > 0 && groupChecks.every(b => b.disabled),
        refChecksDisabled: refChecks.length > 0 && refChecks.every(b => b.disabled),
        refActionsDisabled: refActions.length > 0 && refActions.every(b => b.disabled),
        transferButtonsDisabled: transferButtons.length >= 2 && transferButtons.every(b => b.disabled),
        newGroupDisabled: newButtons.length > 0 && newButtons.every(b => b.disabled),
        uploadButtonsDisabled: uploadButtons.length > 0 && uploadButtons.every(b => b.disabled),
        nameInputDisabled: !!document.querySelector('.gen-name-input')?.disabled,
        splitInputDisabled: !!document.querySelector('.gen-split-input')?.disabled,
        mergeSelectDisabled: !!document.querySelector('.gen-merge-select')?.disabled,
      };
    })()""", await_promise=False) or {}


def assert_transfer_locks(driver: CDP, phase: str, expected_active: str) -> None:
    required = (
        "transferBusy",
        "groupButtonsDisabled",
        "groupChecksDisabled",
        "refChecksDisabled",
        "refActionsDisabled",
        "transferButtonsDisabled",
        "newGroupDisabled",
        "uploadButtonsDisabled",
        "nameInputDisabled",
        "splitInputDisabled",
        "mergeSelectDisabled",
    )

    def locked_snapshot():
        state = capture_locked_controls(driver)
        if state.get("ariaBusy") != "true" or state.get("operationState") != "transferring":
            return None
        return state if all(state.get(key) for key in required) else None

    snapshot = wait_until(locked_snapshot, 10, f"{phase} transfer controls locked", interval=0.05)
    if snapshot.get("activeTitle") != expected_active:
        raise RuntimeError(f"{phase} active group changed before assertion: {snapshot}")
    missing = [key for key in required if not snapshot.get(key)]
    if missing:
        raise RuntimeError(f"{phase} unsafe controls remained enabled: {missing}; snapshot={snapshot}")
    if snapshot.get("ariaBusy") != "true" or snapshot.get("operationState") != "transferring":
        raise RuntimeError(f"{phase} did not expose transfer busy state: {snapshot}")
    if "拆" not in str(snapshot.get("statusText")) and "合并" not in str(snapshot.get("statusText")) and "迁移" not in str(snapshot.get("statusText")):
        raise RuntimeError(f"{phase} status text did not describe transfer: {snapshot}")
    driver.js("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))", await_promise=True)
    baseline = {
        "groupPosts": probe_flag(driver, "p.groupPosts.length"),
        "deletes": probe_flag(driver, "p.deleteReferenceRequests"),
        "patches": probe_flag(driver, "p.groupPatchRequests"),
    }
    mutation = driver.js("""(async () => {
      const active = document.querySelector('.gen-group-row.active');
      const beforeTitle = (active?.querySelector('.gen-group-copy b')?.textContent || '').trim();
      const other = [...document.querySelectorAll('.gen-group-row')].find(row => row !== active);
      const otherCheck = other?.querySelector('input[type="checkbox"]');
      const checkedBefore = !!otherCheck?.checked;
      other?.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
      const preventDefault = event => event.preventDefault();
      document.addEventListener('click', preventDefault, { capture: true, once: true });
      otherCheck?.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
      document.removeEventListener('click', preventDefault, true);
      document.querySelector('.reference-actions button.danger')?.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
      [...document.querySelectorAll('.gen-groups button')]
        .find(button => (button.textContent || '').includes('新建资产组'))
        ?.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      return {
        beforeTitle,
        afterTitle: (document.querySelector('.gen-group-row.active .gen-group-copy b')?.textContent || '').trim(),
        otherCheckedBefore: checkedBefore,
        otherCheckedAfter: !!otherCheck?.checked,
      };
    })()""", await_promise=True)
    after = {
        "groupPosts": probe_flag(driver, "p.groupPosts.length"),
        "deletes": probe_flag(driver, "p.deleteReferenceRequests"),
        "patches": probe_flag(driver, "p.groupPatchRequests"),
    }
    if mutation.get("afterTitle") != mutation.get("beforeTitle"):
        raise RuntimeError(f"{phase} programmatic row click bypassed transfer lock: {mutation}")
    if mutation.get("otherCheckedAfter") != mutation.get("otherCheckedBefore"):
        raise RuntimeError(f"{phase} programmatic group checkbox bypassed transfer lock: {mutation}")
    if after != baseline:
        raise RuntimeError(f"{phase} programmatic unsafe action issued a request: before={baseline} after={after}")


def main() -> int:
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    temp_dir = Path(tempfile.mkdtemp(prefix="was_generation_ui_"))
    workspace = temp_dir / "workspace"
    chrome_profile = temp_dir / "chrome-profile"
    front, side = make_probe_images(temp_dir)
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

        # R3-12: providers and groups initialize in parallel. Hold both responses,
        # release groups first, and prove no group can be created before providers are ready.
        install_fetch_probe(driver)
        driver.js("location.hash = '#/generation'", await_promise=False)
        driver.wait_selector(".generation-page", 25)
        wait_until(
            lambda: probe_flag(driver, "p.providersStarted === 1 && p.groupsStarted === 1"),
            15,
            "providers and groups initialization requests started",
        )
        initializing = generation_state(driver)
        if initializing.get("generationReady") or initializing.get("operationState") != "initializing" or initializing.get("ariaBusy") != "true":
            raise RuntimeError(f"generation init state not gated: {initializing}")
        disabled_create = driver.js("!!document.querySelector('.gen-groups .btn-primary')?.disabled", await_promise=False)
        if not disabled_create:
            raise RuntimeError("new group button was enabled while providers/groups were loading")
        driver.js("document.querySelector('.gen-groups .btn-primary')?.click()", await_promise=False)
        driver.js("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))", await_promise=True)
        if probe_flag(driver, "p.groupPosts.length") != 0 or api_request("/api/generation/groups"):
            raise RuntimeError("group creation occurred before provider/group initialization")
        driver.screenshot(SCREEN_DIR / "01_generation_initializing.png")

        driver.js("(() => { const p = window.__wasGenerationProbe; p.holdInitialGroups = false; p.groupHolders.shift()?.resolve(); })()", await_promise=False)
        wait_dom(
            driver,
            "document.querySelector('.generation-page')?.dataset.groupsReady === 'true' && document.querySelector('.generation-page')?.dataset.providersReady === 'false' && document.querySelector('.generation-page')?.dataset.generationReady === 'false'",
            15,
            "groups ready while providers remain pending",
        )
        if not driver.js("!!document.querySelector('.gen-groups .btn-primary')?.disabled", await_promise=False):
            raise RuntimeError("new group button enabled with providers still pending")
        driver.js("document.querySelector('.gen-groups .btn-primary')?.click()", await_promise=False)
        driver.js("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))", await_promise=True)
        if probe_flag(driver, "p.groupPosts.length") != 0:
            raise RuntimeError("providers-pending fallback attempted to create a group")

        driver.js("(() => { const p = window.__wasGenerationProbe; p.holdInitialProviders = false; p.providerHolders.shift()?.resolve(); })()", await_promise=False)
        ready_state = wait_generation_idle(driver, "providers and groups ready", 15)
        providers = api_request("/api/generation/providers").get("providers") or []
        provider_ids = {provider.get("id") for provider in providers}
        if not provider_ids:
            raise RuntimeError("provider contract returned no providers")
        if driver.js("!!document.querySelector('.gen-groups .btn-primary')?.disabled", await_promise=False):
            raise RuntimeError("new group button stayed disabled after providers/groups became ready")
        if not driver.js("""(() => {
          const button = document.querySelector('.gen-groups .btn-primary');
          if (!button || button.disabled) return false;
          button.click(); return true;
        })()""", await_promise=False):
            raise RuntimeError("new group button missing after initialization")
        wait_dom(driver, "document.querySelectorAll('.gen-group-row').length === 1", 15, "first generation group row")
        wait_generation_idle(driver, "first generation group creation complete", 15)
        first_post = probe_flag(driver, "p.groupPosts[0]") or {}
        if first_post.get("model_id") not in provider_ids:
            raise RuntimeError(f"created group used non-loaded provider model id: {first_post}; providers={sorted(provider_ids)}")
        if first_post.get("model_id") == "trellis" and "ark_hyper3d" in provider_ids:
            raise RuntimeError(f"creation unexpectedly chose fallback trellis despite loaded ark provider: {first_post}")

        # R3-06: hold the second reference upload response. The UI must stay busy,
        # keep controls locked, and not expose a partial 'footman' group with 1 ref.
        driver.js("(() => { const p = window.__wasGenerationProbe; p.refUploads = 0; p.holdSecondRefUpload = true; p.heldRefUpload = null; })()", await_promise=False)
        set_file_input(driver, ".generation-page > input[type=file][multiple]:not([webkitdirectory])", [front, side])
        wait_until(lambda: probe_flag(driver, "!!p.heldRefUpload"), 20, "second reference upload held")
        busy_state = wait_until(
            lambda: (
                state if (state := generation_state(driver)).get("uploadBusy")
                and state.get("operationState") == "uploading"
                and state.get("ariaBusy") == "true"
                else None
            ),
            10,
            "upload busy state visible",
        )
        upload_busy_snapshot = driver.js("""(() => {
          const rows = [...document.querySelectorAll('.gen-group-row')].map(row => (row.innerText || '').trim());
          const newButton = [...document.querySelectorAll('.gen-groups button')].find(b => (b.textContent || '').includes('新建资产组'));
          return {
            rows,
            hasFootman: rows.some(text => text.includes('footman')),
            newButtonDisabled: !!newButton?.disabled,
            refActionsDisabled: [...document.querySelectorAll('.reference-actions button')].every(b => b.disabled),
            statusText: (document.querySelector('.gen-operation-status')?.innerText || '').trim(),
          };
        })()""", await_promise=False) or {}
        if upload_busy_snapshot.get("hasFootman"):
            raise RuntimeError(f"partial auto-group appeared while second upload was still pending: {upload_busy_snapshot}")
        if not upload_busy_snapshot.get("newButtonDisabled"):
            raise RuntimeError(f"new group remained enabled during upload: {upload_busy_snapshot}")
        if "上传" not in str(upload_busy_snapshot.get("statusText")) and "导入" not in str(upload_busy_snapshot.get("statusText")):
            raise RuntimeError(f"upload busy status text missing: {busy_state}; snapshot={upload_busy_snapshot}")
        driver.screenshot(SCREEN_DIR / "02_upload_busy_no_partial_group.png")

        driver.js("(() => { const p = window.__wasGenerationProbe; const holder = p.heldRefUpload; p.heldRefUpload = null; holder?.resolve(); })()", await_promise=False)
        footman = wait_group_settled(driver, "footman", 2, 30, "footman group complete with two references and UI idle")
        wait_dom(
            driver,
            "(() => { const row = [...document.querySelectorAll('.gen-group-row')].find(r => (r.innerText || '').includes('footman')); const page = document.querySelector('.generation-page'); return !!row && row.innerText.includes('2 图') && page?.dataset.uploadBusy === 'false' && page?.dataset.operationState === 'ready'; })()",
            15,
            "complete footman group rendered with two references",
        )
        driver.screenshot(SCREEN_DIR / "03_upload_complete_group.png")

        # R3-12: split transferBusy must lock group selection, reference checks,
        # move/delete, new-group, provider/prompt, and transfer controls.
        driver.js("""(() => {
          const box = document.querySelector('.reference-select-check');
          if (!box || box.disabled) return false;
          box.click();
          return true;
        })()""", await_promise=False)
        wait_dom(
            driver,
            "[...document.querySelectorAll('.gen-transfer-row button')].some(b => (b.textContent || '').includes('拆出到新组') && !b.disabled)",
            10,
            "split action enabled",
        )
        driver.js("""(() => {
          const input = document.querySelector('.gen-split-input');
          if (!input) return false;
          input.value = 'footman 拆分';
          input.dispatchEvent(new Event('input', { bubbles: true }));
          input.dispatchEvent(new Event('change', { bubbles: true }));
          return true;
        })()""", await_promise=False)
        wait_dom(
            driver,
            "[...document.querySelectorAll('.gen-transfer-row button')].some(b => (b.textContent || '').includes('拆出到新组') && !b.disabled)",
            8,
            "split button ready with target name",
        )
        driver.js("window.__wasGenerationProbe.holdNextGroupPost = true; window.__wasGenerationProbe.heldGroupPost = null", await_promise=False)
        if not driver.js("""(() => {
          const button = [...document.querySelectorAll('.gen-transfer-row button')].find(b => (b.textContent || '').includes('拆出到新组'));
          if (!button || button.disabled) return false;
          button.click(); return true;
        })()""", await_promise=False):
            raise RuntimeError("split button unavailable")
        wait_until(
            lambda: probe_flag(driver, "!!p.heldGroupPost") and (capture_locked_controls(driver).get("transferBusy") or False),
            20,
            "split transfer held with busy UI",
        )
        assert_transfer_locks(driver, "split", "footman")
        driver.screenshot(SCREEN_DIR / "04_split_transfer_locked.png")
        driver.js("(() => { const p = window.__wasGenerationProbe; const holder = p.heldGroupPost; p.heldGroupPost = null; holder?.resolve(); })()", await_promise=False)
        split_done = wait_group_settled(driver, "footman 拆分", 1, 30, "split target populated")
        wait_until(
            lambda: len((find_group("footman") or {}).get("references") or []) == 1
            and generation_is_idle(driver),
            30,
            "split source reduced and generation idle",
        )
        if split_done.get("name") != "footman 拆分":
            raise RuntimeError("split target group identity changed")
        wait_dom(
            driver,
            "!!document.querySelector('.gen-name-input') && !document.querySelector('.gen-name-input').disabled",
            10,
            "split complete controls unlocked",
        )

        # Merge transferBusy: hold the copied reference upload so delete has not
        # happened yet, assert all locks, then release and verify final 2/0 state.
        driver.js("""(() => {
          const box = document.querySelector('.reference-select-check');
          if (!box || box.disabled) return false;
          box.click();
          return true;
        })()""", await_promise=False)
        driver.js(f"""(() => {{
          const select = document.querySelector('select[aria-label="合并目标资产组"]');
          if (!select) return false;
          select.value = {json.dumps(footman['id'])};
          select.dispatchEvent(new Event('change', {{ bubbles: true }}));
          return true;
        }})()""", await_promise=False)
        wait_dom(
            driver,
            "[...document.querySelectorAll('.gen-transfer-row button')].some(b => (b.textContent || '').includes('合并到目标组') && !b.disabled)",
            10,
            "merge action enabled",
        )
        driver.js("(() => { const p = window.__wasGenerationProbe; p.holdNextRefUpload = true; p.heldTransferRefUpload = null; })()", await_promise=False)
        if not driver.js("""(() => {
          const button = [...document.querySelectorAll('.gen-transfer-row button')].find(b => (b.textContent || '').includes('合并到目标组'));
          if (!button || button.disabled) return false;
          button.click(); return true;
        })()""", await_promise=False):
            raise RuntimeError("merge button unavailable")
        wait_until(
            lambda: probe_flag(driver, "!!p.heldTransferRefUpload") and (capture_locked_controls(driver).get("transferBusy") or False),
            20,
            "merge transfer held with busy UI",
        )
        assert_transfer_locks(driver, "merge", "footman 拆分")
        driver.screenshot(SCREEN_DIR / "05_merge_transfer_locked.png")
        driver.js("(() => { const p = window.__wasGenerationProbe; const holder = p.heldTransferRefUpload; p.heldTransferRefUpload = null; holder?.resolve(); })()", await_promise=False)
        wait_group_settled(driver, "footman", 2, 30, "merge target restored to two references")
        wait_until(
            lambda: len((find_group("footman 拆分") or {}).get("references") or []) == 0
            and generation_is_idle(driver),
            30,
            "merge source empty and generation idle",
        )
        final_state = generation_state(driver)
        if driver.errors:
            raise RuntimeError("browser errors: " + " | ".join(driver.errors[:8]))
        screenshots = [str(path) for path in sorted(SCREEN_DIR.glob("*.png"))]
        print("GENERATION_UI_REGRESSION_OK", json.dumps({
            "screens": screenshots,
            "created_model_id": first_post.get("model_id"),
            "initializing_state": initializing,
            "upload_busy_state": busy_state,
            "upload_busy_snapshot": upload_busy_snapshot,
            "final_state": final_state,
            "groups": [(g["name"], len(g.get("references") or [])) for g in api_request("/api/generation/groups")],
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
