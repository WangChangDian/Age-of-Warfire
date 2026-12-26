#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
APP_DIR = REPO / 'apps' / 'warfire_asset_studio'
sys.path.insert(0, str(APP_DIR / 'tests'))
from ui_smoke import CDP, CHROME, NODE_BIN, choose_asset, fetch_json, kill_group, wait_for  # noqa: E402

TOKEN = 'was-a11y-probe-token'
API_PORT = 8797
WEB_PORT = 1447
CDP_PORT = 9347
API = f'http://127.0.0.1:{API_PORT}'
WEB = f'http://127.0.0.1:{WEB_PORT}'
OUT_DIR = REPO / 'build' / 'warfire_asset_studio_ui' / 'a11y'
OUT_DIR.mkdir(parents=True, exist_ok=True)


def api_request(path: str, *, method: str = 'GET', payload: Any = None, raw: bytes | None = None) -> Any:
    url = f'{API}{path}'
    headers = {'Authorization': f'Bearer {TOKEN}', 'Accept': 'application/json'}
    data = raw
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode('utf-8')
        return json.loads(body) if body else None


def import_fixture(filename: str, name: str, kind: str) -> dict[str, Any]:
    path = REPO / 'WarfireAssetStudio' / 'examples' / filename
    query = urllib.parse.urlencode({'filename': filename, 'name': name, 'kind': kind})
    return api_request(f'/api/assets/import?{query}', method='POST', raw=path.read_bytes())


def parse_color(value: str) -> tuple[float, float, float, float]:
    match = re.search(r'rgba?\(([^)]+)\)', value or '')
    if not match:
        raise AssertionError(f'not an rgb color: {value!r}')
    parts = [part.strip() for part in match.group(1).split(',')]
    if len(parts) == 3:
        return float(parts[0]), float(parts[1]), float(parts[2]), 1.0
    return float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3])


def blend(fg: tuple[float, float, float, float], bg: tuple[float, float, float]) -> tuple[float, float, float]:
    a = fg[3]
    return (fg[0] * a + bg[0] * (1 - a), fg[1] * a + bg[1] * (1 - a), fg[2] * a + bg[2] * (1 - a))


def luminance(rgb: tuple[float, float, float]) -> float:
    vals = []
    for value in rgb:
        v = value / 255.0
        vals.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]


def contrast(fg: tuple[float, float, float], bg: tuple[float, float, float]) -> float:
    a, b = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def assert_contrast(label: str, fg_css: str, bg_css: str, minimum: float = 4.5) -> float:
    fg = parse_color(fg_css)
    bg = parse_color(bg_css)
    bg_rgb = (bg[0], bg[1], bg[2])
    fg_rgb = blend(fg, bg_rgb)
    ratio = contrast(fg_rgb, bg_rgb)
    print(f'CONTRAST {label}: {ratio:.2f}:1 ({fg_css} on {bg_css})')
    if ratio < minimum:
        raise AssertionError(f'{label} contrast {ratio:.2f} < {minimum}')
    return ratio


def press_key(driver: CDP, key: str, code: str, vk: int = 0, *, modifiers: int = 0, text: str = '') -> None:
    base = {
        'key': key,
        'code': code,
        'windowsVirtualKeyCode': vk,
        'nativeVirtualKeyCode': vk,
        'modifiers': modifiers,
    }
    down = {'type': 'keyDown' if text else 'rawKeyDown', **base}
    if text:
        down['text'] = text
    driver.send('Input.dispatchKeyEvent', down)
    driver.send('Input.dispatchKeyEvent', {'type': 'keyUp', **base})


def press_tab(driver: CDP, *, shift: bool = False) -> None:
    press_key(driver, 'Tab', 'Tab', 9, modifiers=8 if shift else 0)


def wait_js(driver: CDP, expression: str, timeout: float, label: str) -> Any:
    return wait_for(lambda: driver.js(expression, await_promise=False), timeout, label, interval=0.08)


def focus_in_modal(driver: CDP, selector: str) -> bool:
    return bool(driver.js(
        f"(() => {{ const m = document.querySelector({json.dumps(selector)}); return !!m && m.contains(document.activeElement); }})()",
        await_promise=False,
    ))


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix='was_a11y_probe_'))
    workspace = tmp / 'workspace'
    profile = tmp / 'chrome-profile'
    backend = vite = chrome = None
    driver: CDP | None = None
    results: dict[str, Any] = {}
    try:
        env = os.environ.copy()
        env.update({
            'WAS_PORT': str(API_PORT),
            'WAS_API_TOKEN': TOKEN,
            'WAS_WORKSPACE': str(workspace),
            'WAS_ALLOWED_ORIGINS': f'{WEB},{WEB.replace("127.0.0.1", "localhost")},tauri://localhost,http://tauri.localhost,https://tauri.localhost',
        })
        backend = subprocess.Popen([str(APP_DIR / 'scripts' / 'run_backend.sh')], cwd=str(APP_DIR), env=env,
                                   text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        wait_for(lambda: fetch_json(f'{API}/api/health', TOKEN).get('ok') is True, 25, 'backend health')

        building = import_fixture('mannequin_static.glb', 'A11y Building', 'building')['asset']
        humanoid = import_fixture('mannequin_rig.glb', 'A11y Humanoid', 'humanoid')['asset']
        api_request('/api/jobs', method='POST', payload={'type': 'inspect', 'asset_id': building['id'], 'params': {}})
        api_request('/api/jobs', method='POST', payload={'type': 'inspect', 'asset_id': humanoid['id'], 'params': {}})
        time.sleep(0.5)

        env_vite = os.environ.copy()
        env_vite['PATH'] = f'{NODE_BIN}:{env_vite.get("PATH", "")}'
        env_vite.update({'VITE_WAS_API_URL': API, 'VITE_WAS_TOKEN': TOKEN})
        vite = subprocess.Popen(['npm', 'run', 'dev', '--', '--port', str(WEB_PORT), '--strictPort'],
                                cwd=str(APP_DIR / 'frontend'), env=env_vite, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        wait_for(lambda: urllib.request.urlopen(f'{WEB}/', timeout=2).status == 200, 25, 'vite dev')

        chrome = subprocess.Popen([
            CHROME, '--headless=new', '--no-first-run', '--no-default-browser-check', '--hide-scrollbars',
            f'--remote-debugging-port={CDP_PORT}', f'--user-data-dir={profile}', '--window-size=1440,900',
            f'{WEB}/#/library',
        ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        page = wait_for(lambda: next((t for t in fetch_json(f'http://127.0.0.1:{CDP_PORT}/json') if t.get('type') == 'page'), None), 20, 'chrome page')
        driver = CDP(page['webSocketDebuggerUrl'])
        driver.wait_selector('.app-shell', 20)
        driver.wait_selector('.library-page', 20)
        wait_for(lambda: driver.js("document.querySelectorAll('.asset-card').length >= 2", await_promise=False), 12, 'two assets rendered')

        # 1. Help dialog: initial focus, inert background, focus trap, Esc + return focus.
        driver.js("document.querySelector('.help-button')?.focus()", await_promise=False)
        driver.press_key('Enter')
        driver.wait_selector('.help-modal', 8)
        wait_js(driver, "document.querySelector('.help-modal')?.contains(document.activeElement)", 4, 'help initial focus inside')
        initial_focus = driver.js("({tag: document.activeElement?.tagName, label: document.activeElement?.getAttribute('aria-label'), autofocus: document.activeElement?.hasAttribute('data-modal-autofocus')})", await_promise=False)
        if not initial_focus or not initial_focus.get('autofocus'):
            raise AssertionError(f'help did not focus autofocus close button: {initial_focus}')
        inert_state = driver.js("({workspace: document.querySelector('.workspace')?.inert, workspaceAria: document.querySelector('.workspace')?.getAttribute('aria-hidden'), titlebar: document.querySelector('.titlebar')?.inert, dialog: document.querySelector('.help-modal')?.inert})", await_promise=False)
        if not inert_state or inert_state.get('workspace') is not True or inert_state.get('titlebar') is not True or inert_state.get('workspaceAria') != 'true' or inert_state.get('dialog') is not False:
            raise AssertionError(f'help background inert/aria-hidden mismatch: {inert_state}')
        seen_focus_labels: list[str] = []
        for _ in range(5):
            press_tab(driver)
            inside = focus_in_modal(driver, '.help-modal')
            if not inside:
                raise AssertionError('help focus trap leaked outside dialog')
            seen_focus_labels.append(str(driver.js("document.activeElement?.textContent?.trim() || document.activeElement?.getAttribute('aria-label') || ''", await_promise=False)))
        press_tab(driver, shift=True)
        if not focus_in_modal(driver, '.help-modal'):
            raise AssertionError('help shift-tab leaked outside dialog')
        help_text = str(driver.js("document.querySelector('.help-modal')?.innerText || ''", await_promise=False))
        for expected in ['F', 'Space', '在非输入状态打开本帮助', '焦点不在表单或按钮时']:
            if expected not in help_text:
                raise AssertionError(f'help copy missing {expected!r}: {help_text}')
        driver.press_key('Escape')
        wait_js(driver, "!document.querySelector('.help-modal') && document.activeElement?.classList.contains('help-button')", 6, 'help escape restores focus')
        wait_js(driver, "document.querySelector('.workspace')?.inert === false && !document.querySelector('.workspace')?.hasAttribute('aria-hidden')", 4, 'help background restored')
        results['help_modal'] = {'initial_focus': initial_focus, 'tab_cycle': seen_focus_labels, 'background_inert': inert_state}

        # 2. View modal (import dialog): generic focus trap, inert siblings, Esc close, focus restore.
        import_button = driver.js("""(() => { const b = [...document.querySelectorAll('.library-page button')].find(x => (x.textContent || '').includes('导入资产')); if (!b) return false; b.focus(); return true; })()""", await_promise=False)
        if not import_button:
            raise AssertionError('library import button missing')
        doc = driver.send('DOM.getDocument', {'depth': 1})
        node = driver.send('DOM.querySelector', {'nodeId': doc['root']['nodeId'], 'selector': '.library-page input[type=file]'})
        driver.send('DOM.setFileInputFiles', {'nodeId': node['nodeId'], 'files': [str(REPO / 'WarfireAssetStudio' / 'examples' / 'mannequin_static.glb')]})
        driver.wait_selector('.import-modal', 8)
        wait_js(driver, "document.querySelector('.import-modal')?.contains(document.activeElement)", 4, 'import modal initial focus')
        import_inert = driver.js("({tree: document.querySelector('.library-tree')?.inert, center: document.querySelector('.library-center')?.inert, preview: document.querySelector('.library-preview')?.inert, treeAria: document.querySelector('.library-tree')?.getAttribute('aria-hidden'), modal: document.querySelector('.import-modal')?.inert})", await_promise=False)
        if not import_inert or not all(import_inert.get(k) is True for k in ('tree', 'center', 'preview')) or import_inert.get('treeAria') != 'true' or import_inert.get('modal') is not False:
            raise AssertionError(f'import modal background inert mismatch: {import_inert}')
        for _ in range(8):
            press_tab(driver)
            if not focus_in_modal(driver, '.import-modal'):
                raise AssertionError('import modal focus trap leaked outside dialog')
        driver.press_key('Escape')
        wait_js(driver, "!document.querySelector('.import-modal')", 6, 'import modal escape closed')
        wait_js(driver, "document.activeElement && (document.activeElement.textContent || '').includes('导入资产')", 4, 'import modal focus restored')
        wait_js(driver, "document.querySelector('.library-tree')?.inert === false && !document.querySelector('.library-tree')?.hasAttribute('aria-hidden')", 4, 'import background restored')
        results['view_modal'] = {'background_inert': import_inert}

        # 2b. Synthetic stacked dialogs verify nested focus return and background restoration.
        driver.js("""(() => {
          const parent = document.createElement('div'); parent.id = 'probe-parent-layer'; parent.className = 'modal-backdrop';
          parent.innerHTML = '<section class="modal" role="dialog" aria-modal="true" aria-label="测试父弹层"><div class="modal-actions"><button id="probe-parent-close" class="btn" type="button">关闭</button></div></section>';
          parent.querySelector('#probe-parent-close').addEventListener('click', () => parent.remove());
          document.body.appendChild(parent);
          return true;
        })()""", await_promise=False)
        wait_js(driver, "document.activeElement?.id === 'probe-parent-close' && document.querySelector('#app')?.inert === true", 4, 'stacked parent focus/inert')
        driver.js("""(() => {
          const child = document.createElement('div'); child.id = 'probe-child-layer'; child.className = 'modal-backdrop';
          child.innerHTML = '<section class="modal" role="dialog" aria-modal="true" aria-label="测试子弹层"><div class="modal-actions"><button id="probe-child-close" class="btn" type="button">关闭</button></div></section>';
          child.querySelector('#probe-child-close').addEventListener('click', () => { child.remove(); });
          document.body.appendChild(child);
          return true;
        })()""", await_promise=False)
        wait_js(driver, "document.activeElement?.id === 'probe-child-close'", 4, 'stacked child focus')
        driver.press_key('Escape')
        wait_js(driver, "!document.querySelector('#probe-child-layer') && document.activeElement?.id === 'probe-parent-close' && document.querySelector('#app')?.inert === true", 4, 'stacked child escape returns to parent')
        driver.press_key('Escape')
        wait_js(driver, "!document.querySelector('#probe-parent-layer') && document.querySelector('#app')?.inert === false && !document.querySelector('#app')?.hasAttribute('aria-hidden')", 4, 'stacked parent escape restores background')
        results['stacked_modals'] = True

        # 3. Shortcuts: F focuses search / fallback, input exclusion; ? input exclusion.
        driver.js("document.activeElement?.blur()", await_promise=False)
        press_key(driver, 'f', 'KeyF', 70)
        wait_js(driver, "document.activeElement?.matches('.library-page input[type=search]')", 3, 'F focuses library search')
        driver.js("document.activeElement.value = ''", await_promise=False)
        press_key(driver, 'f', 'KeyF', 70, text='f')
        press_key(driver, '?', 'Slash', 191, modifiers=8, text='?')
        input_state = driver.js("({activeSearch: document.activeElement?.matches('input[type=search]'), value: document.activeElement?.value || '', help: !!document.querySelector('.help-modal')})", await_promise=False)
        if not input_state or not input_state.get('activeSearch') or 'f' not in input_state.get('value', '') or '?' not in input_state.get('value', '') or input_state.get('help'):
            raise AssertionError(f'input shortcut exclusion failed: {input_state}')
        results['input_shortcuts'] = input_state
        driver.js("""(() => { const i = document.querySelector('.library-page input[type=search]'); if (!i) return false; i.value = ''; i.dispatchEvent(new Event('input', {bubbles: true})); return true; })()""", await_promise=False)
        wait_js(driver, "document.querySelectorAll('.asset-card').length >= 2", 5, 'library search cleared')

        # 4. Toast: top-center, pointer-events, closable by button and Escape.
        driver.js("document.activeElement?.blur()", await_promise=False)
        press_key(driver, 's', 'KeyS', 83, modifiers=2)
        driver.wait_selector('.toast', 5)
        time.sleep(0.25)
        toast_metrics = driver.js("""(() => {
          const stack = document.querySelector('.toast-stack'); const toast = document.querySelector('.toast');
          const r = toast?.getBoundingClientRect(); const sr = stack?.getBoundingClientRect();
          return { text: stack?.innerText || '', stackPE: stack ? getComputedStyle(stack).pointerEvents : '', toastPE: toast ? getComputedStyle(toast).pointerEvents : '',
                   top: r?.top, bottom: r?.bottom, left: r?.left, right: r?.right, vw: innerWidth, vh: innerHeight,
                   closeLabel: toast?.querySelector('.toast-close')?.getAttribute('aria-label'), closeTab: toast?.querySelector('.toast-close')?.tabIndex };
        })()""", await_promise=False)
        if not toast_metrics or toast_metrics.get('stackPE') != 'none' or toast_metrics.get('toastPE') != 'auto' or not toast_metrics.get('closeLabel') or toast_metrics.get('closeTab', -1) < 0:
            raise AssertionError(f'toast accessibility/pointer-events failed: {toast_metrics}')
        if toast_metrics['top'] < 0 or toast_metrics['bottom'] > 44 or abs((toast_metrics['left'] + toast_metrics['right']) / 2 - toast_metrics['vw'] / 2) > 30:
            raise AssertionError(f'toast is not contained in the top title strip: {toast_metrics}')
        driver.screenshot(OUT_DIR / 'toast_top_center.png')
        # Toast close must restore focus to the last control outside the toast, not drop it on body.
        driver.js("document.querySelector('.help-button')?.focus()", await_promise=False)
        driver.js("(() => { const b = document.querySelector('.toast-close'); if (!b) return false; b.focus(); b.click(); return true; })()", await_promise=False)
        wait_js(driver, "!document.querySelector('.toast')", 3, 'toast close button dismissed')
        wait_js(driver, "document.activeElement?.classList.contains('help-button')", 4, 'toast close restores focus')
        press_key(driver, 's', 'KeyS', 83, modifiers=2)
        driver.wait_selector('.toast', 5)
        driver.js("document.querySelector('.toast-close')?.focus()", await_promise=False)
        driver.press_key('Escape')
        wait_js(driver, "!document.querySelector('.toast')", 3, 'Escape dismissed toast')
        wait_js(driver, "document.activeElement?.classList.contains('help-button')", 4, 'Escape toast dismissal restores focus')
        # Narrow 480px layout: toast stays between drawer toggle and help button without covering either.
        driver.set_viewport(480, 800)
        time.sleep(0.2)
        driver.js("document.querySelector('.help-button')?.focus()", await_promise=False)
        press_key(driver, 's', 'KeyS', 83, modifiers=2)
        driver.wait_selector('.toast', 5)
        time.sleep(0.25)
        narrow_toast = driver.js("""(() => {
          const tr = document.querySelector('.toast')?.getBoundingClientRect();
          const dr = document.querySelector('.drawer-toggle')?.getBoundingClientRect();
          const hr = document.querySelector('.help-button')?.getBoundingClientRect();
          const overlaps = (a, b) => a && b && !(a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top);
          return { toast: tr && {left:tr.left,right:tr.right,top:tr.top,bottom:tr.bottom}, drawer: dr && {left:dr.left,right:dr.right,top:dr.top,bottom:dr.bottom}, help: hr && {left:hr.left,right:hr.right,top:hr.top,bottom:hr.bottom}, overlapsDrawer: overlaps(tr, dr), overlapsHelp: overlaps(tr, hr) };
        })()""", await_promise=False)
        if not narrow_toast or narrow_toast.get('overlapsDrawer') or narrow_toast.get('overlapsHelp') or narrow_toast['toast']['bottom'] > 48:
            raise AssertionError(f'480px toast overlaps titlebar controls: {narrow_toast}')
        driver.js("(() => { const b = document.querySelector('.toast-close'); if (!b) return false; b.focus(); b.click(); return true; })()", await_promise=False)
        wait_js(driver, "!document.querySelector('.toast')", 3, 'narrow toast dismissed')
        wait_js(driver, "document.activeElement?.classList.contains('help-button')", 4, 'narrow toast close restores focus')

        # 4b. Mobile drawer: hidden rail is inert/aria-hidden, opening focuses first action,
        # Esc/backdrop close returns focus to the toggle, and primary targets meet 48dp.
        mobile_closed = driver.js("""(() => {
          const rail = document.querySelector('.rail');
          const toggle = document.querySelector('.drawer-toggle');
          const ws = document.querySelector('.workspace');
          return {
            open: rail?.classList.contains('open'),
            inert: rail?.inert,
            ariaHidden: rail?.getAttribute('aria-hidden'),
            visibility: rail ? getComputedStyle(rail).visibility : '',
            expanded: toggle?.getAttribute('aria-expanded'),
            wsInert: ws?.inert,
          };
        })()""", await_promise=False)
        if not mobile_closed or mobile_closed.get('open') or mobile_closed.get('inert') is not True or mobile_closed.get('ariaHidden') != 'true' or mobile_closed.get('visibility') != 'hidden' or mobile_closed.get('expanded') != 'false' or mobile_closed.get('wsInert') is True:
            raise AssertionError(f'480px closed drawer accessibility state invalid: {mobile_closed}')
        driver.js("document.querySelector('.drawer-toggle')?.focus()", await_promise=False)
        press_key(driver, 'Enter', 'Enter', 13, text='\r')
        wait_js(driver, """(() => {
          const rail = document.querySelector('.rail');
          const active = document.activeElement;
          return !!rail?.classList.contains('open') && rail.inert === false && !rail.hasAttribute('aria-hidden')
            && active?.classList.contains('rail-item') && rail.contains(active);
        })()""", 5, 'mobile drawer opens and focuses first actionable')
        drawer_open_state = driver.js("""(() => {
          const rail = document.querySelector('.rail');
          const ws = document.querySelector('.workspace');
          const first = document.activeElement;
          const toggleRect = document.querySelector('.drawer-toggle')?.getBoundingClientRect();
          const itemRect = first?.getBoundingClientRect();
          return {
            focusText: (first?.textContent || '').trim(),
            wsInert: ws?.inert,
            wsAria: ws?.getAttribute('aria-hidden'),
            toggle: toggleRect && {width: toggleRect.width, height: toggleRect.height},
            item: itemRect && {width: itemRect.width, height: itemRect.height},
          };
        })()""", await_promise=False)
        if not drawer_open_state or '资产库' not in drawer_open_state.get('focusText', '') or drawer_open_state.get('wsInert') is not True or drawer_open_state.get('wsAria') != 'true':
            raise AssertionError(f'mobile drawer open focus/background state invalid: {drawer_open_state}')
        if drawer_open_state['toggle']['width'] < 48 or drawer_open_state['toggle']['height'] < 48 or drawer_open_state['item']['height'] < 48:
            raise AssertionError(f'mobile drawer 48dp hit targets too small: {drawer_open_state}')
        press_tab(driver)
        wait_js(driver, "document.activeElement?.closest('.rail') !== null", 3, 'drawer Tab stays within navigation')
        driver.press_key('Escape')
        wait_js(driver, """(() => {
          const rail = document.querySelector('.rail');
          return !rail?.classList.contains('open') && rail?.inert === true && rail?.getAttribute('aria-hidden') === 'true'
            && document.activeElement?.classList.contains('drawer-toggle');
        })()""", 5, 'drawer escape closes and restores toggle focus')
        driver.js("document.querySelector('.drawer-toggle')?.click()", await_promise=False)
        wait_js(driver, "document.querySelector('.rail')?.classList.contains('open') === true", 4, 'drawer reopens for backdrop close')
        driver.js("document.querySelector('.drawer-backdrop')?.click()", await_promise=False)
        wait_js(driver, """(() => {
          const rail = document.querySelector('.rail');
          return !rail?.classList.contains('open') && rail?.inert === true && document.activeElement?.classList.contains('drawer-toggle');
        })()""", 5, 'drawer backdrop closes and restores toggle focus')
        primary_metrics = driver.js("""(() => {
          const candidates = [...document.querySelectorAll('.library-page .btn-primary, .library-page .btn-lg')]
            .filter(b => b.getClientRects().length > 0 && !b.disabled);
          const rect = candidates[0]?.getBoundingClientRect();
          return { count: candidates.length, width: rect?.width || 0, height: rect?.height || 0 };
        })()""", await_promise=False)
        if not primary_metrics or primary_metrics.get('count', 0) < 1 or primary_metrics.get('width', 0) < 48 or primary_metrics.get('height', 0) < 48:
            raise AssertionError(f'480px primary action hit target too small: {primary_metrics}')
        results['mobile_drawer'] = {'closed': mobile_closed, 'open': drawer_open_state, 'primary': primary_metrics}
        driver.set_viewport(1440, 900)
        wait_js(driver, "document.querySelector('.rail')?.inert === false && !document.querySelector('.rail')?.hasAttribute('aria-hidden')", 4, 'desktop rail is not inert')
        results['toast_narrow'] = narrow_toast
        results['toast'] = toast_metrics

        # 5. Select humanoid, test Animation Space shortcut + interactive/input exclusion.
        choose_asset(driver, 'A11y Humanoid')
        driver.js("location.hash = '#/animation'", await_promise=False)
        driver.wait_selector('.animation-page', 15)
        driver.wait_selector('.timeline-play:not([disabled])', 15)
        time.sleep(0.4)
        driver.js("document.activeElement?.blur()", await_promise=False)
        icon_before = str(driver.js("document.querySelector('.timeline-play svg')?.innerHTML || ''", await_promise=False))
        press_key(driver, ' ', 'Space', 32, text=' ')
        wait_js(driver, f"document.querySelector('.timeline-play svg')?.innerHTML !== {json.dumps(icon_before)}", 4, 'Space toggled animation playback')
        icon_after = str(driver.js("document.querySelector('.timeline-play svg')?.innerHTML || ''", await_promise=False))
        search = driver.js("""(() => { const i = document.querySelector('.animation-page input[type=search]'); if (!i) return false; i.focus(); i.value=''; return true; })()""", await_promise=False)
        if not search:
            raise AssertionError('animation search input missing')
        press_key(driver, ' ', 'Space', 32, text=' ')
        input_play_state = driver.js("({value: document.querySelector('.animation-page input[type=search]')?.value || '', icon: document.querySelector('.timeline-play svg')?.innerHTML || ''})", await_promise=False)
        if not input_play_state or input_play_state.get('value') != ' ' or input_play_state.get('icon') != icon_after:
            raise AssertionError(f'Space was not excluded for search input: {input_play_state}')
        results['animation_shortcut'] = {'toggled': icon_before != icon_after, 'input_exclusion': input_play_state}

        # 6. Tasks: row icons from own asset, keyboard row selection, ARIA state.
        driver.js("location.hash = '#/tasks'", await_promise=False)
        driver.wait_selector('.tasks-page', 15)
        wait_js(driver, "document.querySelectorAll('.jobs-table tbody tr').length >= 2", 10, 'tasks rows rendered')
        rows_info = driver.js("""(() => [...document.querySelectorAll('.jobs-table tbody tr')].map(row => ({
          text: (row.textContent || '').replace(/\\s+/g, ' ').trim(), icon: row.querySelector('.job-thumb svg')?.innerHTML || '',
          tabindex: row.tabIndex, current: row.getAttribute('aria-current'), selected: row.classList.contains('selected'),
          progressRole: row.querySelector('.progress')?.getAttribute('role'), progressNow: row.querySelector('.progress')?.getAttribute('aria-valuenow')
        })))()""", await_promise=False) or []
        building_row = next((row for row in rows_info if 'A11y Building' in row['text']), None)
        humanoid_row = next((row for row in rows_info if 'A11y Humanoid' in row['text']), None)
        if not building_row or not humanoid_row:
            raise AssertionError(f'expected both asset rows: {rows_info}')
        if '8.2 15.8' in building_row['icon'] or '8.2 15.8' not in humanoid_row['icon'] or building_row['icon'] == humanoid_row['icon']:
            raise AssertionError(f'row icons not derived from each row asset: building={building_row["icon"]} humanoid={humanoid_row["icon"]}')
        if building_row['tabindex'] != 0 or humanoid_row['tabindex'] != 0 or building_row['progressRole'] != 'progressbar' or building_row['progressNow'] is None:
            raise AssertionError(f'row accessibility attrs missing: {building_row} {humanoid_row}')
        driver.js("document.activeElement?.blur()", await_promise=False)
        press_key(driver, 'f', 'KeyF', 70)
        wait_js(driver, "document.activeElement?.classList.contains('workspace-scroll')", 3, 'F falls back to workspace viewport')
        driver.js("document.activeElement?.blur()", await_promise=False)
        press_key(driver, '?', 'Slash', 191, modifiers=8)
        driver.wait_selector('.help-modal', 5)
        if not focus_in_modal(driver, '.help-modal'):
            raise AssertionError('? did not focus help modal')
        driver.press_key('Escape')
        wait_js(driver, "!document.querySelector('.help-modal')", 4, 'help opened with ? closed')
        # Select building row via Enter.
        driver.js("""(() => { const row = [...document.querySelectorAll('.jobs-table tbody tr')].find(r => (r.textContent || '').includes('A11y Building')); row?.focus(); return !!row; })()""", await_promise=False)
        press_key(driver, 'Enter', 'Enter', 13, text='\r')
        wait_js(driver, "document.querySelector('.task-asset-line')?.innerText.includes('A11y Building') && [...document.querySelectorAll('.jobs-table tbody tr')].find(r => (r.textContent || '').includes('A11y Building'))?.getAttribute('aria-current') === 'true'", 6, 'Enter selected building row')
        # Select humanoid row via Space.
        driver.js("""(() => { const row = [...document.querySelectorAll('.jobs-table tbody tr')].find(r => (r.textContent || '').includes('A11y Humanoid')); row?.focus(); return !!row; })()""", await_promise=False)
        press_key(driver, ' ', 'Space', 32, text=' ')
        wait_js(driver, "document.querySelector('.task-asset-line')?.innerText.includes('A11y Humanoid') && [...document.querySelectorAll('.jobs-table tbody tr')].find(r => (r.textContent || '').includes('A11y Humanoid'))?.getAttribute('aria-current') === 'true'", 6, 'Space selected humanoid row')
        # Filter ARIA and only-errors switch.
        filter_state = driver.js("""(async () => {
          const tick = () => new Promise(resolve => requestAnimationFrame(resolve));
          const pills = [...document.querySelectorAll('.filter-pill')];
          const before = pills.map(p => p.getAttribute('aria-pressed'));
          const pending = pills.find(p => (p.textContent || '').includes('待处理')); pending?.click(); await tick();
          const after = pills.map(p => p.getAttribute('aria-pressed'));
          const sw = document.querySelector('.logs-head .toggle');
          const swBefore = sw?.getAttribute('aria-checked'); sw?.click(); await tick(); const swAfter = sw?.getAttribute('aria-checked');
          return { before, after, swBefore, swAfter, swRole: sw?.getAttribute('role') };
        })()""")
        if not filter_state or filter_state['before'][0] != 'true' or filter_state['after'][2] != 'true' or filter_state['swRole'] != 'switch' or filter_state['swBefore'] != 'false' or filter_state['swAfter'] != 'true':
            raise AssertionError(f'tasks filter/switch aria failed: {filter_state}')
        results['tasks'] = {'rows': rows_info, 'filter_state': filter_state}

        # 7. Light theme computed contrast matrix (app selected tab, Tasks filter, Rigging selected bone, state classes).
        driver.js("document.documentElement.dataset.theme = 'light'", await_promise=False)
        time.sleep(0.2)
        tasks_styles = driver.js("""(() => {
          const pill = document.querySelector('.filter-pill.active'); const span = pill?.querySelector('span');
          const tab = document.querySelector('.app-tab.active'); const tabActivate = tab?.querySelector('.tab-activate');
          return {
            pillBg: pill ? getComputedStyle(pill).backgroundColor : '', pillFg: pill ? getComputedStyle(pill).color : '',
            countFg: span ? getComputedStyle(span).color : '', countBg: pill ? getComputedStyle(pill).backgroundColor : '',
            tabBg: tab ? getComputedStyle(tab).backgroundColor : '', tabFg: tabActivate ? getComputedStyle(tabActivate).color : '',
            mutedFg: getComputedStyle(document.querySelector('.job-step') || document.body).color
          };
        })()""", await_promise=False)
        if not tasks_styles:
            raise AssertionError('failed to compute task styles')
        assert_contrast('light Tasks filter label', tasks_styles['pillFg'], tasks_styles['pillBg'])
        assert_contrast('light Tasks filter count', tasks_styles['countFg'], tasks_styles['countBg'])
        assert_contrast('light App active tab', tasks_styles['tabFg'], tasks_styles['tabBg'])
        results['light_tasks_styles'] = tasks_styles
        driver.screenshot(OUT_DIR / 'tasks_light.png')

        # Rigging selected row secondary text must also be readable after global compatibility override.
        driver.js("location.hash = '#/library'", await_promise=False)
        driver.wait_selector('.library-page', 15)
        driver.wait_selector('.asset-card', 10)
        choose_asset(driver, 'A11y Humanoid')
        driver.js("location.hash = '#/model/rigging'", await_promise=False)
        driver.wait_selector('.rig-page', 15)
        driver.wait_selector('.bone-row', 10)
        driver.js("(() => { const row = [...document.querySelectorAll('.bone-row')].find(r => !r.classList.contains('missing')) || document.querySelector('.bone-row'); row?.click(); return !!row; })()", await_promise=False)
        wait_js(driver, "document.querySelector('.bone-row.selected .bone-id') !== null", 4, 'rig selected bone row')
        rig_styles = driver.js("""(() => { const row = document.querySelector('.bone-row.selected'); const id = row?.querySelector('.bone-id');
          return { rowBg: row ? getComputedStyle(row).backgroundColor : '', rowFg: row ? getComputedStyle(row).color : '', idFg: id ? getComputedStyle(id).color : '' };
        })()""", await_promise=False)
        if not rig_styles:
            raise AssertionError('failed to compute rig styles')
        assert_contrast('light Rigging selected bone label', rig_styles['rowFg'], rig_styles['rowBg'])
        assert_contrast('light Rigging selected bone id', rig_styles['idFg'], rig_styles['rowBg'])
        results['light_rigging_styles'] = rig_styles
        driver.screenshot(OUT_DIR / 'rigging_light.png')

        # Inject state-class probes on a controlled surface and check both themes.
        probe = driver.js("""(() => {
          const old = document.getElementById('a11y-style-probe'); old?.remove();
          const wrap = document.createElement('div'); wrap.id = 'a11y-style-probe';
          wrap.style.cssText = 'position:fixed;left:-10000px;top:0;width:320px;padding:12px;background:rgb(255,255,255);color:rgb(20,32,45);z-index:-1;';
          wrap.innerHTML = '<div class="phase-banner error">错误提示</div><span class="badge pass">通过</span><span class="badge warn">警告</span><span class="badge danger">失败</span><span class="badge info">信息</span><span class="warn-text">待处理</span><button class="btn btn-primary" disabled>不可用操作</button>';
          document.body.appendChild(wrap);
          const sample = (sel) => { const el = wrap.querySelector(sel); const cs = getComputedStyle(el); return { fg: cs.color, bg: cs.backgroundColor }; };
          return { wrapBg: getComputedStyle(wrap).backgroundColor, errorBanner: sample('.phase-banner.error'), pass: sample('.badge.pass'), warn: sample('.badge.warn'), danger: sample('.badge.danger'), info: sample('.badge.info'), warnText: sample('.warn-text'), disabledBtn: sample('button:disabled') };
        })()""", await_promise=False)
        if not probe:
            raise AssertionError('failed to build state style probe')
        def check_state_probe(theme: str, data: dict[str, Any]) -> None:
            wrap_bg = parse_color(data['wrapBg'])
            wrap_rgb = (wrap_bg[0], wrap_bg[1], wrap_bg[2])
            for key in ('errorBanner', 'pass', 'warn', 'danger', 'info', 'warnText', 'disabledBtn'):
                memo = data[key]
                raw_bg = parse_color(memo['bg'])
                effective_bg = blend(raw_bg, wrap_rgb)
                effective_fg = blend(parse_color(memo['fg']), effective_bg)
                ratio = contrast(effective_fg, effective_bg)
                print(f'CONTRAST {theme} state {key}: {ratio:.2f}:1 ({memo["fg"]} on {memo["bg"]} over {data["wrapBg"]})')
                if ratio < 4.5:
                    raise AssertionError(f'{theme} state {key} contrast {ratio:.2f} < 4.5: {memo}')

        check_state_probe('light', probe)

        driver.js("document.documentElement.dataset.theme = 'dark'; document.getElementById('a11y-style-probe')?.remove()", await_promise=False)
        time.sleep(0.15)
        probe_dark = driver.js("""(() => {
          const wrap = document.createElement('div'); wrap.id='a11y-style-probe'; wrap.style.cssText='position:fixed;left:-10000px;top:0;width:320px;padding:12px;background:rgb(26,31,40);color:rgb(242,245,248);z-index:-1;';
          wrap.innerHTML='<div class="phase-banner error">错误提示</div><span class="badge pass">通过</span><span class="badge warn">警告</span><span class="badge danger">失败</span><span class="badge info">信息</span><span class="warn-text">待处理</span><button class="btn btn-primary" disabled>不可用操作</button>';
          document.body.appendChild(wrap);
          const sample = (sel) => { const el=wrap.querySelector(sel); const cs=getComputedStyle(el); return {fg:cs.color,bg:cs.backgroundColor}; };
          return {wrapBg:getComputedStyle(wrap).backgroundColor,errorBanner:sample('.phase-banner.error'),pass:sample('.badge.pass'),warn:sample('.badge.warn'),danger:sample('.badge.danger'),info:sample('.badge.info'),warnText:sample('.warn-text'),disabledBtn:sample('button:disabled')};
        })()""", await_promise=False)
        check_state_probe('dark', probe_dark)
        driver.js("document.getElementById('a11y-style-probe')?.remove()", await_promise=False)
        results['state_contrast_probe'] = {'light': probe, 'dark': probe_dark}

        # 8. Semantic tabs: no interactive element nested inside another, close button separately focusable.
        tab_dom = driver.js("""(() => {
          const tabs = [...document.querySelectorAll('.app-tab')];
          return tabs.map(t => ({
            tag: t.tagName, nestedInteractive: t.querySelector('button button, button [role="button"], a button, [role="button"] button') !== null,
            activateTag: t.querySelector('.tab-activate')?.tagName, closeTag: t.querySelector('.tab-close')?.tagName,
            closeLabel: t.querySelector('.tab-close')?.getAttribute('aria-label') || null, current: t.querySelector('.tab-activate')?.getAttribute('aria-current') || null
          }));
        })()""", await_promise=False) or []
        if not tab_dom or any(t['nestedInteractive'] or t['activateTag'] != 'BUTTON' for t in tab_dom):
            raise AssertionError(f'tab semantics invalid: {tab_dom}')
        results['tabs'] = tab_dom

        if driver.errors:
            raise AssertionError('browser errors: ' + ' | '.join(driver.errors[:8]))
        results['browser_errors'] = driver.errors
        (OUT_DIR / 'report.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
        print('A11Y_UI_OK', json.dumps(results, ensure_ascii=False))
        return 0
    finally:
        if driver:
            driver.close()
        kill_group(chrome)
        kill_group(vite)
        kill_group(backend)
        if not os.environ.get('WAS_KEEP_PROBE'):
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    raise SystemExit(main())
