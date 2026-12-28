#!/usr/bin/env python3
"""Focused browser regression for R9-03 status diagnostics and R9-04 layout.

Uses a temporary workspace, the real local backend, and Vite dev server. The
first phase exercises real home_missing diagnostics; later phases replace only
/api/environment with controlled fixtures to cover every reason_code and the
responsive layout permutations.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

from ui_smoke import CDP, CHROME, NODE_BIN, REPO, fetch_json, kill_group, wait_for

APP_DIR = REPO / "apps" / "warfire_asset_studio"
SCREEN_DIR = REPO / "build" / "warfire_asset_studio_ui" / "round9_settings"
TOKEN = "was-round9-settings-ui-token"
API_PORT = int(os.environ.get("WAS_ROUND9_API_PORT", "8791"))
WEB_PORT = int(os.environ.get("WAS_ROUND9_WEB_PORT", "1451"))
CDP_PORT = int(os.environ.get("WAS_ROUND9_CDP_PORT", "9356"))

REASON_LABELS = [
    ("home_missing", "未安装/未配置"),
    ("manifest_missing", "缺少工具清单"),
    ("manifest_invalid", "清单无效"),
    ("entrypoint_missing", "入口异常"),
    ("entrypoint_not_executable", "入口异常"),
    ("not_executable", "入口异常"),
    ("weights_missing", "缺少模型权重文件"),
    ("license_missing", "缺少许可信息"),
    ("policy_blocked", "本机禁用"),
]

VIEWPORTS = [
    (1440, 849),
    (1024, 768),
    (820, 768),
    (480, 800),
]


def wait_js(driver: CDP, expression: str, timeout: float, label: str) -> Any:
    return wait_for(lambda: driver.js(expression, await_promise=False), timeout, label, interval=0.08)


def api_get(path: str) -> Any:
    request = urllib.request.Request(
        f"http://127.0.0.1:{API_PORT}{path}",
        headers={"Authorization": f"Bearer {TOKEN}", "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def settle(driver: CDP) -> None:
    driver.js("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))", await_promise=True)


def activate_section(driver: CDP, label: str) -> None:
    if not driver.click_text(".settings-nav-item", label, exact=True):
        raise RuntimeError(f"settings section button missing: {label}")
    wait_js(
        driver,
        f"(document.querySelector('.settings-main-head h1')?.textContent || '').trim() === {json.dumps(label)}",
        8,
        f"settings section {label}",
    )
    settle(driver)


def status_snapshot(driver: CDP) -> dict[str, Any]:
    return driver.js(
        """(() => {
          const rows = [...document.querySelectorAll('.optional-table .tool-row:not(.tool-head)')].map(row => ({
            name: (row.querySelector('.tool-name-cell b')?.textContent || '').trim(),
            status: (row.querySelector('.status-pill')?.textContent || '').replace(/\\s+/g, ' ').trim(),
            title: row.querySelector('.status-pill')?.getAttribute('title') || '',
            button: {
              text: (row.querySelector('button')?.textContent || '').replace(/\\s+/g, ' ').trim(),
              disabled: Boolean(row.querySelector('button')?.disabled),
              title: row.querySelector('button')?.getAttribute('title') || '',
            },
          }));
          const services = [...document.querySelectorAll('.service-list .service-row')].map(row => ({
            name: (row.querySelector('b')?.textContent || '').replace(/\\s+/g, ' ').trim(),
            badge: (row.querySelector('.badge')?.textContent || '').replace(/\\s+/g, ' ').trim(),
            badgeTitle: row.querySelector('.badge')?.getAttribute('title') || '',
            detail: (row.querySelector('small')?.textContent || '').replace(/\\s+/g, ' ').trim(),
          }));
          return {
            optionalCount: rows.length,
            countText: (document.querySelector('.optional-count')?.textContent || '').trim(),
            helpTitle: document.querySelector('.optional-title .help-dot')?.getAttribute('title') || '',
            rows,
            services,
          };
        })()""",
        await_promise=False,
    )


def apply_environment_fixture(driver: CDP, payload: dict[str, Any]) -> None:
    wait_js(
        driver,
        "(() => { const b = [...document.querySelectorAll('.settings-main-head button')].find(x => x.textContent.includes('重新检测')); return !!b && !b.disabled; })()",
        8,
        "recheck button ready",
    )
    before = int(driver.js("window.__wasRound9EnvFetches || 0", await_promise=False) or 0)
    driver.js(
        f"window.__wasRound9Fixture = {json.dumps(payload, ensure_ascii=False)}",
        await_promise=False,
    )
    if not driver.click_text(".settings-main-head button", "重新检测"):
        raise RuntimeError("settings recheck button missing")
    wait_js(
        driver,
        f"window.__wasRound9EnvFetches > {before} && window.__wasRound9RealEnvPending === 0 && (() => {{ const b = [...document.querySelectorAll('.settings-main-head button')].find(x => x.textContent.includes('重新检测')); return !!b && !b.disabled; }})()",
        10,
        "fixture environment loaded",
    )
    settle(driver)


def make_tool(tool_id: str, name: str, role: str, reason_code: str, reason: str) -> dict[str, Any]:
    return {
        "id": tool_id,
        "name": name,
        "role": role,
        "path": f"/tmp/{tool_id}",
        "home": f"/tmp/{tool_id}",
        "manifest_path": f"/tmp/{tool_id}/was-tool.json",
        "version": "",
        "status": "blocked",
        "ready": False,
        "reason_code": reason_code,
        "reason": reason,
        "fallback": "标准模板 + Blender 自动权重",
    }


def service_row(snapshot: dict[str, Any], name: str) -> dict[str, Any]:
    row = next((item for item in snapshot.get("services") or [] if name in str(item.get("name", ""))), None)
    if not row:
        raise RuntimeError(f"service row missing for {name}: {snapshot.get('services')}")
    return row


def layout_snapshot(driver: CDP) -> dict[str, Any]:
    driver.js(
        """(() => {
          const body = document.querySelector('.settings-body');
          const workspace = document.querySelector('.workspace-scroll');
          if (body) body.scrollTop = 0;
          if (workspace) workspace.scrollTop = 0;
        })()""",
        await_promise=False,
    )
    settle(driver)
    return driver.js(
        """(() => {
          const body = document.querySelector('.settings-body');
          const workspace = document.querySelector('.workspace-scroll');
          const table = document.querySelector('.optional-table');
          const footer = document.querySelector('.settings-footer');
          const rows = [...document.querySelectorAll('.optional-table .tool-row:not(.tool-head)')];
          const tableRect = table?.getBoundingClientRect();
          const rowRects = rows.map(row => {
            const rect = row.getBoundingClientRect();
            const nameCell = row.querySelector('.tool-name-cell');
            const nameRect = nameCell?.getBoundingClientRect();
            const status = row.querySelector('.status-pill');
            const statusRect = status?.getBoundingClientRect();
            const button = row.querySelector('button');
            const buttonRect = button?.getBoundingClientRect();
            return {
              name: (row.querySelector('.tool-name-cell b')?.textContent || '').trim(),
              top: rect.top, bottom: rect.bottom, left: rect.left, right: rect.right, height: rect.height,
              nameCell: nameRect ? { top: nameRect.top, bottom: nameRect.bottom, left: nameRect.left, right: nameRect.right, width: nameRect.width, height: nameRect.height } : null,
              status: statusRect ? { top: statusRect.top, bottom: statusRect.bottom, left: statusRect.left, right: statusRect.right, width: statusRect.width, height: statusRect.height } : null,
              button: buttonRect ? {
                top: buttonRect.top, bottom: buttonRect.bottom, left: buttonRect.left, right: buttonRect.right,
                width: buttonRect.width, height: buttonRect.height, disabled: Boolean(button.disabled),
              } : null,
            };
          });
          const bodyStyle = body ? getComputedStyle(body) : null;
          const workspaceStyle = workspace ? getComputedStyle(workspace) : null;
          const candidates = [
            { name: 'body', el: body, style: bodyStyle },
            { name: 'workspace', el: workspace, style: workspaceStyle },
          ];
          const measurable = candidates
            .filter(item => item.el && item.style)
            .map(item => ({
              ...item,
              overflowY: item.style.overflowY,
              scrollHeight: item.el.scrollHeight,
              clientHeight: item.el.clientHeight,
              scrollTop: item.el.scrollTop,
              tabIndex: item.el.tabIndex,
              scrollbarGutter: item.style.scrollbarGutter || '',
              scrollable: item.el.scrollHeight > item.el.clientHeight + 1,
            }));
          const scroller = measurable.find(item => item.scrollable && ['auto', 'scroll'].includes(item.overflowY))
            || measurable.find(item => item.scrollable)
            || measurable[0];
          const footerRect = footer?.getBoundingClientRect();
          return {
            width: window.innerWidth,
            height: window.innerHeight,
            documentScrollWidth: document.documentElement.scrollWidth,
            bodyOverflowY: bodyStyle?.overflowY || '',
            bodyScrollbarGutter: bodyStyle?.scrollbarGutter || '',
            bodyTabIndex: body?.tabIndex ?? -99,
            workspaceTabIndex: workspace?.tabIndex ?? -99,
            bodyChildren: body ? [...body.children].map(child => ({
              className: String(child.className || ''),
              flexShrink: getComputedStyle(child).flexShrink,
              flexBasis: getComputedStyle(child).flexBasis,
            })) : [],
            optionalCount: rows.length,
            countText: (document.querySelector('.optional-count')?.textContent || '').trim(),
            table: table ? {
              top: tableRect.top, bottom: tableRect.bottom, left: tableRect.left, right: tableRect.right,
              clientHeight: table.clientHeight, scrollHeight: table.scrollHeight,
              flexShrink: getComputedStyle(table).flexShrink,
              overflow: getComputedStyle(table).overflow,
            } : null,
            rows: rowRects,
            footer: footerRect ? { top: footerRect.top, bottom: footerRect.bottom, height: footerRect.height } : null,
            scrollerName: scroller?.name || '',
            scrollerOverflowY: scroller?.overflowY || '',
            scrollerScrollHeight: scroller?.scrollHeight || 0,
            scrollerClientHeight: scroller?.clientHeight || 0,
            scrollerTabIndex: scroller?.tabIndex ?? -99,
            scrollerScrollbarGutter: scroller?.scrollbarGutter || '',
          };
        })()""",
        await_promise=False,
    )


def scroll_snapshot(driver: CDP) -> dict[str, Any]:
    driver.js(
        """(() => {
          const body = document.querySelector('.settings-body');
          const workspace = document.querySelector('.workspace-scroll');
          for (const el of [body, workspace]) {
            if (!el) continue;
            const style = getComputedStyle(el);
            if (el.scrollHeight > el.clientHeight + 1 && ['auto', 'scroll'].includes(style.overflowY)) {
              el.scrollTop = el.scrollHeight;
            }
          }
        })()""",
        await_promise=False,
    )
    settle(driver)
    return driver.js(
        """(() => {
          const rows = [...document.querySelectorAll('.optional-table .tool-row:not(.tool-head)')];
          const last = rows[rows.length - 1];
          const lastButton = last?.querySelector('button');
          const footer = document.querySelector('.settings-footer');
          const lr = last?.getBoundingClientRect();
          const br = lastButton?.getBoundingClientRect();
          const fr = footer?.getBoundingClientRect();
          return {
            lastRow: lr ? { top: lr.top, bottom: lr.bottom, left: lr.left, right: lr.right } : null,
            lastButton: br ? { top: br.top, bottom: br.bottom, left: br.left, right: br.right, width: br.width, height: br.height } : null,
            footer: fr ? { top: fr.top, bottom: fr.bottom } : null,
            viewportHeight: window.innerHeight,
            viewportWidth: window.innerWidth,
          };
        })()""",
        await_promise=False,
    )


def dispatch_page_down(driver: CDP) -> None:
    base = {"key": "PageDown", "code": "PageDown", "windowsVirtualKeyCode": 34, "nativeVirtualKeyCode": 34}
    driver.send("Input.dispatchKeyEvent", {"type": "rawKeyDown", **base})
    driver.send("Input.dispatchKeyEvent", {"type": "keyUp", **base})


def verify_keyboard_and_wheel_scroll(driver: CDP, scroller_name: str) -> dict[str, Any]:
    selector = ".settings-body" if scroller_name == "body" else ".workspace-scroll"
    driver.js(
        f"""(() => {{
          const el = document.querySelector({json.dumps(selector)});
          if (!el) return false;
          el.scrollTop = 0;
          el.focus();
          return true;
        }})()""",
        await_promise=False,
    )
    dispatch_page_down(driver)
    wait_for(
        lambda: float(driver.js(f"document.querySelector({json.dumps(selector)})?.scrollTop || 0", await_promise=False) or 0) > 0,
        3,
        "PageDown scrolls settings content",
        interval=0.08,
    )
    keyboard_top = float(driver.js(f"document.querySelector({json.dumps(selector)})?.scrollTop || 0", await_promise=False) or 0)

    driver.js(f"document.querySelector({json.dumps(selector)}).scrollTop = 0", await_promise=False)
    settle(driver)
    rect = driver.js(
        f"""(() => {{
          const rect = document.querySelector({json.dumps(selector)}).getBoundingClientRect();
          return {{ x: rect.left + rect.width / 2, y: rect.top + Math.min(rect.height / 2, 220) }};
        }})()""",
        await_promise=False,
    )
    driver.send("Input.dispatchMouseEvent", {
        "type": "mouseWheel",
        "x": rect["x"],
        "y": rect["y"],
        "deltaX": 0,
        "deltaY": 320,
    })
    wait_for(
        lambda: float(driver.js(f"document.querySelector({json.dumps(selector)})?.scrollTop || 0", await_promise=False) or 0) > 0,
        3,
        "mouse wheel scrolls settings content",
        interval=0.08,
    )
    wheel_top = float(driver.js(f"document.querySelector({json.dumps(selector)})?.scrollTop || 0", await_promise=False) or 0)
    return {"scroller": scroller_name, "keyboardScrollTop": keyboard_top, "wheelScrollTop": wheel_top}


def rgb_sum(value: str) -> int | None:
    import re

    match = re.search(r"rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([0-9.]+))?", value or "")
    if not match:
        return None
    alpha = float(match.group(4)) if match.group(4) is not None else 1.0
    if alpha < 0.9:
        return None
    return sum(int(match.group(index)) for index in (1, 2, 3))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep-workspace", action="store_true")
    args = parser.parse_args()
    keep_workspace = bool(args.keep_workspace)

    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    temp_dir = Path(tempfile.mkdtemp(prefix="was_round9_settings_"))
    workspace = temp_dir / "workspace"
    missing_unirig = temp_dir / "missing-unirig"
    missing_kimodo = temp_dir / "missing-kimodo"
    missing_trellis = temp_dir / "missing-trellis2"
    chrome_profile = temp_dir / "chrome-profile"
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
            "WAS_UNIRIG_HOME": str(missing_unirig),
            "WAS_KIMODO_HOME": str(missing_kimodo),
            "WAS_TRELLIS2_HOME": str(missing_trellis),
            "WAS_UNIRIG_MANIFEST": "",
            "WAS_KIMODO_MANIFEST": "",
        })
        backend = subprocess.Popen(
            [str(APP_DIR / "scripts" / "run_backend.sh")], cwd=str(APP_DIR), env=env_backend,
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
        )
        wait_for(lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/health", TOKEN).get("ok") is True, 25, "backend health")

        real_env = api_get("/api/environment")
        optional_tools = real_env.get("optional_tools") or []
        optional_by_id = {item.get("id"): item for item in optional_tools}
        if len(optional_tools) != 3 or not {"trellis2", "unirig", "kimodo"}.issubset(optional_by_id):
            raise RuntimeError(f"backend did not return 3 optional tools: {optional_tools}")
        for tool_id in ("unirig", "kimodo"):
            tool = optional_by_id[tool_id]
            if tool.get("reason_code") != "home_missing" or tool.get("ready"):
                raise RuntimeError(f"backend fixture expected home_missing for {tool_id}: {tool}")

        env_vite = os.environ.copy()
        env_vite["PATH"] = f"{NODE_BIN}:{env_vite.get('PATH', '')}"
        env_vite.update({"VITE_WAS_API_URL": f"http://127.0.0.1:{API_PORT}", "VITE_WAS_TOKEN": TOKEN})
        vite = subprocess.Popen(
            ["npm", "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"], cwd=str(APP_DIR / "frontend"),
            env=env_vite, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
        )
        wait_for(lambda: urllib.request.urlopen(f"http://127.0.0.1:{WEB_PORT}/", timeout=2).status == 200, 25, "vite dev")

        chrome_proc = subprocess.Popen([
            CHROME, "--headless=new", "--no-first-run", "--no-default-browser-check",
            f"--remote-debugging-port={CDP_PORT}", f"--user-data-dir={chrome_profile}", "--window-size=1440,849",
            "about:blank",
        ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        page = wait_for(
            lambda: next((tab for tab in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if tab.get("type") == "page"), None),
            20,
            "chrome page",
        )
        driver = CDP(page["webSocketDebuggerUrl"])
        # Install the /api/environment fixture hook before the app boots so no
        # late real probe can overwrite a controlled fixture during assertions.
        driver.send("Page.addScriptToEvaluateOnNewDocument", {"source": r"""
          (() => {
            const originalFetch = window.fetch.bind(window);
            window.__wasRound9Fixture = null;
            window.__wasRound9EnvFetches = 0;
            window.__wasRound9RealEnvPending = 0;
            window.fetch = async (...args) => {
              const input = args[0];
              const url = typeof input === 'string' ? input : (input && input.url) || '';
              if (url.includes('/api/environment')) {
                if (window.__wasRound9Fixture) {
                  window.__wasRound9EnvFetches += 1;
                  return new Response(JSON.stringify(window.__wasRound9Fixture), {
                    status: 200,
                    headers: { 'Content-Type': 'application/json' },
                  });
                }
                window.__wasRound9RealEnvPending += 1;
                try {
                  return await originalFetch(...args);
                } finally {
                  window.__wasRound9RealEnvPending -= 1;
                }
              }
              return originalFetch(...args);
            };
          })();
        """})
        driver.set_viewport(1440, 849)
        driver.send("Page.navigate", {"url": f"http://127.0.0.1:{WEB_PORT}/?round9_boot=1#/settings"})
        wait_js(
            driver,
            "location.search === '?round9_boot=1' && !!document.querySelector('.settings-page') && document.body.innerText.includes('事件已连接') && window.__wasRound9RealEnvPending === 0",
            25,
            "booted settings document",
        )
        wait_js(driver, "document.querySelectorAll('.optional-table .tool-row:not(.tool-head)').length === 3", 12, "real optional tool rows")
        settle(driver)

        # R9-03 real backend phase: home_missing must not be presented as missing weights.
        real_tools = status_snapshot(driver)
        if real_tools.get("countText") != "共 3 项":
            raise RuntimeError(f"optional tool count is missing or wrong: {real_tools.get('countText')!r}")
        rows_by_name = {str(row.get("name")): row for row in real_tools.get("rows") or []}
        if not {"TRELLIS.2", "UniRig", "Kimodo"}.issubset(rows_by_name):
            raise RuntimeError(f"optional tool rows missing: {list(rows_by_name)}")
        for tool_name in ("UniRig", "Kimodo"):
            row = rows_by_name[tool_name]
            status = str(row.get("status", ""))
            if "未安装/未配置" not in status or "工具目录不存在" not in status:
                raise RuntimeError(f"{tool_name} hid real home_missing diagnosis in tool table: {row}")
            if "缺少权重" in status:
                raise RuntimeError(f"{tool_name} still claims missing weights for home_missing: {row}")
        help_title = str(real_tools.get("helpTitle", ""))
        if "checkpoint" not in help_title.lower() or "动作库" not in help_title or "蒙皮" not in help_title:
            raise RuntimeError(f"optional tool weight tooltip is missing UniRig/checkpoint clarification: {help_title!r}")

        activate_section(driver, "模型服务")
        real_services = status_snapshot(driver)
        for service_name in ("UniRig", "Kimodo"):
            row = service_row(real_services, service_name)
            if row.get("badge") != "未安装/未配置" or "工具目录不存在" not in str(row.get("detail", "")):
                raise RuntimeError(f"{service_name} service row does not share home_missing mapping/reason: {row}")
            if "缺少权重" in str(row.get("badge", "")) or "缺少权重" in str(row.get("detail", "")):
                raise RuntimeError(f"{service_name} service row still claims missing weights: {row}")

        wait_js(driver, "window.__wasRound9RealEnvPending === 0", 5, "initial real environment probes settled")
        activate_section(driver, "工具环境")

        mapping_tools: list[dict[str, Any]] = []
        for reason_code, _ in REASON_LABELS:
            tool_id = {"unirig": "unirig", "manifest_invalid": "kimodo", "policy_blocked": "trellis2"}.get(reason_code, f"case-{reason_code}")
            mapping_tools.append(make_tool(
                tool_id,
                f"R9 {reason_code}",
                "回归夹具",
                reason_code,
                f"fixture reason for {reason_code}",
            ))
        tools_fixture = copy.deepcopy(real_env)
        tools_fixture["optional_tools"] = mapping_tools
        apply_environment_fixture(driver, tools_fixture)
        wait_js(driver, f"document.querySelectorAll('.optional-table .tool-row:not(.tool-head)').length === {len(REASON_LABELS)}", 8, "all reason rows rendered")
        mapped = status_snapshot(driver)
        if mapped.get("countText") != f"共 {len(REASON_LABELS)} 项":
            raise RuntimeError(f"dynamic optional count is wrong: {mapped.get('countText')!r}")
        rows_by_name = {str(row.get("name")): row for row in mapped.get("rows") or []}
        for reason_code, expected_label in REASON_LABELS:
            row = rows_by_name.get(f"R9 {reason_code}")
            if not row:
                raise RuntimeError(f"tool row missing for {reason_code}")
            status = str(row.get("status", ""))
            if not status.startswith(expected_label) or f"fixture reason for {reason_code}" not in status:
                raise RuntimeError(f"tool mapping mismatch for {reason_code}: expected {expected_label}, got {row}")
            if reason_code != "weights_missing" and "缺少权重" in status:
                raise RuntimeError(f"only weights_missing may mention missing weights: {reason_code} -> {row}")
            if reason_code == "weights_missing":
                title = str(row.get("title", ""))
                if "checkpoint" not in title.lower() or "动作库" not in title or "蒙皮" not in title:
                    raise RuntimeError(f"weights_missing tooltip lacks clarification: {row}")

        # R9-03 services page must consume the exact same reason_code mapping for every code.
        activate_section(driver, "模型服务")
        for reason_code, expected_label in REASON_LABELS:
            reason_text = f"service fixture reason for {reason_code}"
            service_fixture = copy.deepcopy(real_env)
            service_fixture["optional_tools"] = [
                make_tool("unirig", "UniRig", "自动骨骼绑定", reason_code, reason_text),
                make_tool("kimodo", "Kimodo", "动作生成", reason_code, reason_text),
                make_tool("trellis2", "TRELLIS.2", "本机图生模型", "policy_blocked", "本机禁用"),
            ]
            apply_environment_fixture(driver, service_fixture)
            try:
                wait_js(
                    driver,
                    f"""(() => {{
                      const wanted = {json.dumps(expected_label, ensure_ascii=False)};
                      const detail = {json.dumps(reason_text, ensure_ascii=False)};
                      return ['UniRig', 'Kimodo'].every(name => {{
                        const row = [...document.querySelectorAll('.service-list .service-row')]
                          .find(item => (item.querySelector('b')?.textContent || '').includes(name));
                        return Boolean(row)
                          && (row.querySelector('.badge')?.textContent || '').trim() === wanted
                          && (row.querySelector('small')?.textContent || '').includes(detail);
                      }});
                    }})()""",
                    4,
                    f"service fixture {reason_code} rendered",
                )
            except TimeoutError as exc:
                debug_state = driver.js(
                    """(() => ({
                      fixture: window.__wasRound9Fixture,
                      envFetches: window.__wasRound9EnvFetches,
                    }))()""",
                    await_promise=False,
                )
                raise RuntimeError(
                    f"service fixture {reason_code} did not render; state={debug_state}, snapshot={status_snapshot(driver)}"
                ) from exc
            snapshot = status_snapshot(driver)
            for service_name in ("UniRig", "Kimodo"):
                row = service_row(snapshot, service_name)
                if row.get("badge") != expected_label or reason_text not in str(row.get("detail", "")):
                    raise RuntimeError(f"service mapping mismatch for {reason_code}/{service_name}: {row}")
                if reason_code != "weights_missing" and "缺少权重" in str(row.get("badge", "")):
                    raise RuntimeError(f"service row mislabels {reason_code} as missing weights: {row}")
                if reason_code == "weights_missing":
                    title = str(row.get("badgeTitle", ""))
                    if "checkpoint" not in title.lower() or "蒙皮" not in title:
                        raise RuntimeError(f"service weights tooltip lacks clarification: {row}")

        # R9-04 layout phase uses the real 3-item environment snapshot.
        activate_section(driver, "工具环境")
        apply_environment_fixture(driver, real_env)
        wait_js(driver, "document.querySelectorAll('.optional-table .tool-row:not(.tool-head)').length === 3", 8, "layout rows restored")
        layout_results: list[dict[str, Any]] = []
        viewport_screens: list[str] = []
        for width, height in VIEWPORTS:
            driver.set_viewport(width, height)
            settle(driver)
            snapshot = layout_snapshot(driver)
            label = f"{width}x{height}"
            if snapshot.get("optionalCount") != 3 or snapshot.get("countText") != "共 3 项":
                raise RuntimeError(f"{label} optional count mismatch: {snapshot}")
            table = snapshot.get("table") or {}
            if int(table.get("clientHeight", 0)) + 1 < int(table.get("scrollHeight", 0)):
                raise RuntimeError(f"{label} optional table is clipped internally: {table}")
            rows = snapshot.get("rows") or []
            if len(rows) != 3 or any(float(row.get("height", 0)) < 44 for row in rows):
                raise RuntimeError(f"{label} optional rows disappeared or collapsed: {rows}")
            for row in rows:
                if float(row.get("top", -1)) < float(table.get("top", 0)) - 1 or float(row.get("bottom", 9999)) > float(table.get("bottom", 0)) + 1:
                    raise RuntimeError(f"{label} optional row extends outside table: row={row}, table={table}")
                name_cell = row.get("nameCell") or {}
                status_rect = row.get("status") or {}
                if float(name_cell.get("width", 0)) < 120:
                    raise RuntimeError(f"{label} optional tool name column is squeezed: row={row}")
                overlap_x = min(float(name_cell.get("right", 0)), float(status_rect.get("right", 0))) - max(float(name_cell.get("left", 0)), float(status_rect.get("left", 0)))
                overlap_y = min(float(name_cell.get("bottom", 0)), float(status_rect.get("bottom", 0))) - max(float(name_cell.get("top", 0)), float(status_rect.get("top", 0)))
                if overlap_x > 1 and overlap_y > 1:
                    raise RuntimeError(f"{label} optional tool name overlaps status text: row={row}")
                if float(status_rect.get("left", -1)) < float(row.get("left", 0)) - 1 or float(status_rect.get("right", 9999)) > float(row.get("right", 0)) + 1:
                    raise RuntimeError(f"{label} optional status overflows its row: row={row}")
                button = row.get("button") or {}
                if float(button.get("width", 0)) < 40 or float(button.get("height", 0)) < 28:
                    raise RuntimeError(f"{label} optional action button is unusable: {row}")
                if float(row.get("right", 9999)) > width + 1 or float(button.get("right", 9999)) > width + 1:
                    raise RuntimeError(f"{label} optional row/action overflows viewport horizontally: {row}")
            for child in snapshot.get("bodyChildren") or []:
                if str(child.get("flexShrink")) != "0":
                    raise RuntimeError(f"{label} settings child can still shrink: {child}")
            if int(snapshot.get("documentScrollWidth", 9999)) > width + 1:
                raise RuntimeError(f"{label} document overflows horizontally: {snapshot.get('documentScrollWidth')} > {width}")
            scroller_name = str(snapshot.get("scrollerName", ""))
            if scroller_name not in {"body", "workspace"}:
                raise RuntimeError(f"{label} no vertical scroll container found: {snapshot}")
            if snapshot.get("scrollerOverflowY") not in {"auto", "scroll"}:
                raise RuntimeError(f"{label} scroll container is not operable: {snapshot}")
            if int(snapshot.get("scrollerScrollHeight", 0)) <= int(snapshot.get("scrollerClientHeight", 0)):
                raise RuntimeError(f"{label} expected overflow content, but scroller does not scroll: {snapshot}")
            if int(snapshot.get("scrollerTabIndex", -1)) < 0:
                raise RuntimeError(f"{label} scroll container is not keyboard focusable: {snapshot}")
            if scroller_name == "body" and str(snapshot.get("bodyScrollbarGutter", "")) != "stable":
                raise RuntimeError(f"{label} settings scrollbar does not reserve a stable gutter: {snapshot}")

            scrolled = scroll_snapshot(driver)
            last_row = scrolled.get("lastRow") or {}
            last_button = scrolled.get("lastButton") or {}
            footer = scrolled.get("footer") or {}
            if float(last_row.get("bottom", 9999)) > float(footer.get("top", 0)) + 1:
                raise RuntimeError(f"{label} footer overlaps the last optional row: row={last_row}, footer={footer}")
            if float(last_button.get("top", -1)) < 0 or float(last_button.get("bottom", 9999)) > height + 1:
                raise RuntimeError(f"{label} last optional action is unreachable after scrolling: {last_button}")
            screen_path = SCREEN_DIR / f"r9_settings_tools_{width}x{height}.png"
            driver.screenshot(screen_path)
            viewport_screens.append(str(screen_path))
            layout_results.append({
                "viewport": label,
                "scroller": scroller_name,
                "scrollHeight": snapshot.get("scrollerScrollHeight"),
                "clientHeight": snapshot.get("scrollerClientHeight"),
                "optionalCount": snapshot.get("optionalCount"),
            })

        driver.set_viewport(1440, 849)
        settle(driver)
        transport = verify_keyboard_and_wheel_scroll(driver, "body")
        driver.screenshot(SCREEN_DIR / "r9_settings_tools_1440x849_dark.png")

        driver.js("document.documentElement.dataset.theme = 'light'", await_promise=False)
        settle(driver)
        light = driver.js(
            """(() => {
              const table = document.querySelector('.optional-table');
              const footer = document.querySelector('.settings-footer');
              return {
                theme: document.documentElement.dataset.theme || '',
                tableBg: table ? getComputedStyle(table).backgroundColor : '',
                footerBg: footer ? getComputedStyle(footer).backgroundColor : '',
                scrollbarThumb: getComputedStyle(document.documentElement).getPropertyValue('--scrollbar-thumb').trim(),
              };
            })()""",
            await_promise=False,
        )
        if light.get("theme") != "light" or (rgb_sum(str(light.get("tableBg", ""))) or 0) < 650:
            raise RuntimeError(f"light theme optional table remains dark/transparent: {light}")
        if (rgb_sum(str(light.get("footerBg", ""))) or 0) < 650 or not light.get("scrollbarThumb"):
            raise RuntimeError(f"light theme footer/scrollbar is not compatible: {light}")
        driver.screenshot(SCREEN_DIR / "r9_settings_tools_1440x849_light.png")
        driver.js("document.documentElement.dataset.theme = 'dark'", await_promise=False)

        if driver.errors:
            raise RuntimeError("browser errors: " + " | ".join(driver.errors[:8]))

        print("ROUND9_SETTINGS_UI_OK", json.dumps({
            "real_optional_tools": optional_tools,
            "mapped_reason_codes": [code for code, _ in REASON_LABELS],
            "layout": layout_results,
            "transport": transport,
            "light": light,
            "screens": [
                *viewport_screens,
                str(SCREEN_DIR / "r9_settings_tools_1440x849_dark.png"),
                str(SCREEN_DIR / "r9_settings_tools_1440x849_light.png"),
            ],
            "browser_errors": driver.errors,
        }, ensure_ascii=False))
        return 0
    finally:
        if driver:
            driver.close()
        kill_group(chrome_proc)
        kill_group(vite)
        kill_group(backend)
        if not keep_workspace:
            shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
