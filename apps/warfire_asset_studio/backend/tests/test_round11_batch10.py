from __future__ import annotations

import re
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parents[4]
FRONTEND = REPO / "apps" / "warfire_asset_studio" / "frontend" / "src"


class Round11Batch10FrontendContractTests(unittest.TestCase):
    def read(self, relative: str) -> str:
        return (FRONTEND / relative).read_text(encoding="utf-8")

    def test_preprocess_boundary_camera_and_candidate_semantics_are_explicit(self) -> None:
        inspect = self.read("views/InspectView.vue")
        viewer = self.read("components/GlbViewer.vue")
        subnav = self.read("components/ModelSubnav.vue")
        equipment = self.read("views/EquipmentView.vue")
        batch = self.read("views/BatchView.vue")
        library = self.read("views/LibraryView.vue")
        css = self.read("styles/main.css")

        # Sizing/grounding are downstream binding defaults, never an implicit
        # mutation of the inspected GLB or of static export inputs.
        for token in (
            "const bindingPreprocessApplies = computed(() => isHumanoid.value)",
            "data-preprocess-scope=\"inspect-read-only\"",
            "仅保存到后续绑前校准/绑定，本页不缩放模型",
            "当前资产类别不执行人形绑前归一化",
            "校正朝向未实现：当前只检查 Y-up 与尺寸，不会旋转原件",
            "返回资产库重新导入",
        ):
            self.assertIn(token, inspect)
        self.assertIn(":disabled=\"!bindingPreprocessApplies || busy\"", inspect)

        # Camera centering is real and local; orientation/3D locator stay
        # disabled with visible reasons instead of clickable no-ops.
        self.assertIn("function resetView(): boolean", viewer)
        self.assertIn("defineExpose({ resetView })", viewer)
        self.assertIn("ref=\"viewerRef\"", inspect)
        self.assertIn('@click="resetViewer"', inspect)
        self.assertIn("3D 定位（未开放）", inspect)
        self.assertIn("当前检查报告不含逐项 3D 坐标", inspect)

        # Repair preview/apply/cancel/recheck statements match backend truth.
        for token in (
            "result.candidate !== true",
            "source_version: targetVersion",
            "canFillHoles",
            "当前模型边界边为 0，没有可填补的孔洞",
            "确认应用已复检候选",
            "技术复检结果来自预览阶段",
            "退出预览（候选保留）",
            "候选 ${retained || ''} 保留为未发布历史版本",
            "texture_recheck_required",
        ):
            self.assertIn(token, inspect)
        self.assertIn("kind === 'equipment'", inspect)
        self.assertIn("'mount', 'vehicle', 'chariot'", inspect)
        self.assertIn("进入装备挂点", inspect)
        self.assertIn("进入骑乘装配", inspect)

        # The previously route-only Compare page now has a real visible link.
        self.assertIn("{ label: '模型对比', to: '/compare' }", subnav)

        # Native WKWebView / long-name regressions found during Mac verification:
        # reserve traffic-light space, truncate asset badges/cells, and keep the
        # batch grid column shrinkable instead of pushing the workspace sideways.
        self.assertIn("html.is-tauri .titlebar { padding-left: 92px; }", css)
        self.assertIn(".phase-asset-badge", equipment)
        self.assertIn(".batch-center { min-width: 0", batch)
        self.assertIn(".table-name { display: block; max-width: 320px", library)

    def test_notification_timers_actions_focus_and_error_semantics_are_wired(self) -> None:
        app = self.read("App.vue")
        store = self.read("store.ts")
        api = self.read("api.ts")
        types = self.read("types.ts")
        css = self.read("styles/main.css")

        for token in (
            "toastTimers = new Map<number, ToastTimerState>()",
            "toastStackPaused",
            "export function setToastStackPaused",
            "export function removeToast",
            "remaining -= Date.now() - state.startedAt",
            "export function pushToast(",
            "action?: ToastAction",
        ):
            self.assertIn(token, store)
        for token in (
            "@pointerenter=\"onToastPointerEnter\"",
            "@pointerleave=\"onToastPointerLeave\"",
            "@focusin=\"onToastFocusIn\"",
            "@focusout=\"onToastFocusOut\"",
            ":role=\"toast.tone === 'error' ? 'alert' : 'status'\"",
            "toastIcon(toast.tone)",
            "toast.action.label",
            "app_action: 'open-help'",
            "const openDialog = Array.from(document.querySelectorAll<HTMLElement>('[role=\"dialog\"][aria-modal=\"true\"]'))",
            "keepDialogFocusOnToastPointer",
        ):
            self.assertIn(token, app)
        self.assertIn("打开任务中心", store)
        self.assertIn("label: string", types)
        self.assertIn("readonly code: string", api)
        self.assertIn("record.message ?? record.reason ?? record.label", api)
        self.assertIn("z-index: 1200", css)
        self.assertIn("z-index: 100", css)
        self.assertIn(".toast-action", css)

    def test_all_54_terms_are_triggerable_with_single_popup_outside_close_and_escape(self) -> None:
        terms_source = self.read("terms.ts")
        keys = re.findall(r"^  '([^']+)':", terms_source, flags=re.MULTILINE)
        self.assertEqual(len(keys), 54)
        self.assertEqual(len(set(keys)), 54)

        app = self.read("App.vue")
        term_help = self.read("components/TermHelp.vue")
        registry = self.read("termHelpRegistry.ts")
        css = self.read("styles/main.css")
        self.assertIn('<TermHelp v-for="word in Object.keys(terms)"', app)
        self.assertIn("{{ Object.keys(terms).length }} 条", app)
        self.assertNotIn("<dl><template v-for=\"(meaning, word) in terms\"", app)

        for token in (
            "document.addEventListener('pointerdown', outsidePointer, true)",
            "event.key !== 'Escape'",
            "event.stopImmediatePropagation()",
            "@keydown.enter.stop.prevent=\"show('keyboard')\"",
            "@keydown.space.stop.prevent=\"show('keyboard')\"",
            "role=\"button\"",
            "activateTermHelp(closeFromRegistry)",
            "deactivateTermHelp(closeFromRegistry)",
            "if (!positionTip()) hide(false)",
            "anchor.value?.focus({ preventScroll: true })",
        ):
            self.assertIn(token, term_help)
        self.assertIn("if (previous && previous !== hider) previous()", registry)
        for token in (
            ".help-modal { width: min(760px, calc(100vw - 24px)); }",
            ".help-columns",
            ".shortcut-grid > div",
            ".term-index-list",
            ".status-asset",
            ".unsaved-tab-name",
        ):
            self.assertIn(token, css)


if __name__ == "__main__":
    unittest.main()
