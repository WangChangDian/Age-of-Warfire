<script setup lang="ts">
import { computed, defineComponent, h, nextTick, onBeforeUnmount, onMounted, ref, watch, type Component, type PropType } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import { createModalFocusController, getFocusableElements, isInteractiveTarget, isTypingTarget } from './a11y'
import { terms } from './terms'
import Icon from './components/Icon.vue'
import TermHelp from './components/TermHelp.vue'
import { connectionState, isTauriRuntime } from './api'
import { guardsForTab, tabHasUnsavedChanges, type TabGuardSpec } from './tabGuards'
import type { ToastMessage } from './types'
import {
  closeAssetTab,
  disconnectEventStream,
  initializeStore,
  openAssetTab,
  pushToast,
  rememberAssetRoute,
  removeToast,
  selectAsset,
  setStatusLeft,
  setToastStackPaused,
  store,
} from './store'

const route = useRoute()
const router = useRouter()
const closePromptOpen = ref(false)
const unsavedPrompt = ref<{ tab: TabItem; guards: TabGuardSpec[] } | null>(null)
const unsavedBusy = ref(false)
const unsavedError = ref('')
const drawerOpen = ref(false)
const drawerMode = ref(false)
const drawerToggle = ref<HTMLButtonElement | null>(null)
const drawerNav = ref<HTMLElement | null>(null)
const openContextPaths = ref<string[]>([])
const workspaceScroll = ref<HTMLElement | null>(null)
const scrollMemory = new Map<string, number>()
const closeBusy = ref(false)
const closeError = ref('')
const helpOpen = ref(false)
const helpButton = ref<HTMLButtonElement | null>(null)
const toastStack = ref<HTMLElement | null>(null)
const toastPointerInside = ref(false)
const toastFocusInside = ref(false)
let unlistenCloseRequested: (() => void) | null = null
const modalA11y = createModalFocusController()
let drawerMediaQuery: MediaQueryList | null = null
let drawerReturnFocus: HTMLElement | null = null
let lastFocusedOutsideToast: HTMLElement | null = null

const DRAWER_MEDIA_QUERY = '(max-width: 720px)'
const FIXED_CACHED_PATHS = ['/library', '/generation'] as const

const navItems = [
  { key: 'library', to: '/library', label: '资产库', icon: 'library', match: (p: string) => p === '/library' || p === '/' },
  { key: 'generation', to: '/generation', label: 'AI建模', icon: 'ai', match: (p: string) => p.startsWith('/generation') },
  { key: 'model', to: '/model/inspect', label: '模型制作', icon: 'model', match: (p: string) => p.startsWith('/model') || p.startsWith('/compare') },
  { key: 'animation', to: '/animation', label: '动画制作', icon: 'animation', match: (p: string) => p.startsWith('/animation') },
  { key: 'render', to: '/render/export', label: '渲染导出', icon: 'render', match: (p: string) => p.startsWith('/render') },
  { key: 'tasks', to: '/tasks', label: '任务中心', icon: 'tasks', match: (p: string) => p.startsWith('/tasks') || p.startsWith('/batch') },
]

const assetRoutes = ['/model/inspect', '/model/rigging', '/model/equipment', '/model/mounts', '/animation', '/render/team-color', '/render/export']

interface TabItem {
  key: string
  label: string
  to: string
  closable: boolean
  assetId?: string
  contextPath?: string
  active: boolean
}

const contextTabMap: Record<string, { label: string; to: string }> = {
  '/batch': { label: '批量制作', to: '/batch' },
  '/tasks': { label: '任务中心', to: '/tasks' },
  '/settings': { label: '系统设置', to: '/settings' },
  '/compare': { label: '模型对比', to: '/compare' },
}

function viewKeyFor(path: string, assetId: string | null | undefined): string {
  return assetRoutes.includes(path) ? `${path}:${assetId || 'none'}` : path
}

const viewKey = computed(() => viewKeyFor(route.path, store.selectedAssetId))

function allowedViewKeys(): Set<string> {
  const keys = new Set<string>(FIXED_CACHED_PATHS)
  for (const assetId of store.openAssetIds) {
    if (!assetId) continue
    for (const path of assetRoutes) keys.add(`${path}:${assetId}`)
  }
  for (const path of openContextPaths.value) {
    if (path in contextTabMap) keys.add(path)
  }
  return keys
}

interface CachedViewWrapper {
  name: string
  component: Component
}

const cachedViewWrappers = new Map<string, CachedViewWrapper>()
const liveCachedViewKeys = new Set<string>()
const unmountedViewCounts: Record<string, number> = {}
let cacheWrapperSerial = 0

function getViewWrapper(key: string): CachedViewWrapper {
  let entry = cachedViewWrappers.get(key)
  if (!entry) {
    const name = `WasCachedView${++cacheWrapperSerial}`
    const component = defineComponent({
      name,
      inheritAttrs: false,
      props: {
        viewComponent: {
          type: Object as PropType<Component | null>,
          default: null,
        },
      },
      setup(props) {
        onMounted(() => { liveCachedViewKeys.add(key) })
        onBeforeUnmount(() => {
          liveCachedViewKeys.delete(key)
          unmountedViewCounts[key] = (unmountedViewCounts[key] ?? 0) + 1
        })
        return () => props.viewComponent ? h(props.viewComponent) : null
      },
    })
    entry = { name, component }
    cachedViewWrappers.set(key, entry)
  }
  return entry
}

function viewWrapperFor(key: string): Component {
  return getViewWrapper(key).component
}

// KeepAlive's public include filter is keyed by component name. A stable wrapper
// component per view key lets us prune exactly the closed asset/context tabs while
// retaining every still-open tab's cached instance and local draft.
const keepAliveInclude = computed<string[]>(() => Array.from(allowedViewKeys(), (key) => getViewWrapper(key).name))

if (typeof window !== 'undefined') {
  Object.defineProperty(window, '__WAS_KEEP_ALIVE__', {
    configurable: true,
    get: () => ({
      allowedKeys: [...allowedViewKeys()],
      includedNames: [...keepAliveInclude.value],
      liveKeys: [...liveCachedViewKeys],
      unmountedCounts: { ...unmountedViewCounts },
    }),
  })
}

const tabs = computed<TabItem[]>(() => {
  const result: TabItem[] = [
    { key: 'library', label: '资产库', to: '/library', closable: false, active: route.path === '/library' || route.path === '/' },
  ]
  for (const id of store.openAssetIds) {
    const asset = store.assets.find((a) => a.id === id)
    if (!asset) continue
    result.push({
      key: `asset:${id}`,
      label: asset.name,
      to: store.assetRouteMemory[id] || '/model/inspect',
      closable: true,
      assetId: id,
      active: assetRoutes.includes(route.path) && store.selectedAssetId === id,
    })
  }
  for (const path of openContextPaths.value) {
    const context = contextTabMap[path]
    if (!context) continue
    result.push({
      key: `context:${path}`,
      label: context.label,
      to: context.to,
      closable: true,
      contextPath: path,
      active: route.path === path,
    })
  }
  return result
})

// Never let LRU eviction discard an open asset's per-view local draft just
// because the user keeps more than a handful of assets open. Each open asset
// may have one cached instance per asset route.
const keepAliveLimit = computed(() => Math.max(24, store.openAssetIds.length * (assetRoutes.length + 1) + openContextPaths.value.length + 8))

const drawerHidden = computed(() => drawerMode.value && !drawerOpen.value)
const drawerBlocksBackground = computed(() => drawerMode.value && drawerOpen.value)

function canFocusElement(element: HTMLElement | null): element is HTMLElement {
  return Boolean(element && element.isConnected && element !== document.body && !element.closest('[inert]') && element.getClientRects().length > 0)
}

function focusFirstDrawerItem(): void {
  const nav = drawerNav.value
  if (!nav) return
  const focusables = getFocusableElements(nav)
  const target = focusables.find((item) => item.matches('.rail-item')) ?? focusables[0] ?? nav
  if (target === nav && !nav.hasAttribute('tabindex')) nav.setAttribute('tabindex', '-1')
  target.focus({ preventScroll: true })
}

async function closeDrawer(restoreFocus = true): Promise<void> {
  if (!drawerOpen.value) return
  drawerOpen.value = false
  await nextTick()
  if (!restoreFocus) {
    drawerReturnFocus = null
    return
  }
  const previous = drawerReturnFocus
  drawerReturnFocus = null
  if (canFocusElement(previous)) {
    previous.focus({ preventScroll: true })
    return
  }
  if (canFocusElement(drawerToggle.value)) drawerToggle.value.focus({ preventScroll: true })
}

async function toggleDrawer(): Promise<void> {
  if (!drawerMode.value) return
  if (drawerOpen.value) {
    await closeDrawer(true)
    return
  }
  const active = document.activeElement instanceof HTMLElement ? document.activeElement : null
  drawerReturnFocus = canFocusElement(active) ? active : drawerToggle.value
  drawerOpen.value = true
  await nextTick()
  focusFirstDrawerItem()
}

function onDrawerLinkClick(): void {
  if (drawerMode.value && drawerOpen.value) void closeDrawer(true)
}

function trapDrawerTab(event: KeyboardEvent): boolean {
  if (event.key !== 'Tab' || !drawerOpen.value || !drawerMode.value) return false
  const nav = drawerNav.value
  if (!nav) return false
  const focusables = getFocusableElements(nav)
  event.preventDefault()
  if (!focusables.length) {
    if (!nav.hasAttribute('tabindex')) nav.setAttribute('tabindex', '-1')
    nav.focus({ preventScroll: true })
    return true
  }
  const active = document.activeElement instanceof HTMLElement ? document.activeElement : null
  const index = active ? focusables.indexOf(active) : -1
  const nextIndex = event.shiftKey
    ? (index <= 0 ? focusables.length - 1 : index - 1)
    : (index < 0 || index >= focusables.length - 1 ? 0 : index + 1)
  focusables[nextIndex].focus({ preventScroll: true })
  return true
}

function applyDrawerMediaChange(matches: boolean): void {
  const active = document.activeElement
  drawerMode.value = matches
  if (!matches) {
    if (drawerOpen.value) {
      drawerOpen.value = false
      drawerReturnFocus = null
    }
    return
  }
  if (!drawerOpen.value && active instanceof HTMLElement && drawerNav.value?.contains(active)) {
    drawerToggle.value?.focus({ preventScroll: true })
  }
}

function onDrawerMediaChange(event: MediaQueryListEvent): void {
  applyDrawerMediaChange(event.matches)
}

function onDocumentFocusIn(event: FocusEvent): void {
  const target = event.target
  if (!(target instanceof HTMLElement) || target === document.body || target.closest('.toast')) return
  lastFocusedOutsideToast = target
}

function restoreFocusAfterToastRemoval(): void {
  const active = document.activeElement
  if (active instanceof HTMLElement && active !== document.body && !active.closest('.toast')) return
  const openDialog = Array.from(document.querySelectorAll<HTMLElement>('[role="dialog"][aria-modal="true"]'))
    .find((dialog) => dialog.getClientRects().length > 0)
  if (openDialog) {
    const preferred = openDialog.querySelector<HTMLElement>('[data-modal-autofocus]')
    const target = (canFocusElement(preferred) ? preferred : null) ?? getFocusableElements(openDialog)[0] ?? null
    if (canFocusElement(target)) {
      target.focus({ preventScroll: true })
      return
    }
  }
  if (canFocusElement(lastFocusedOutsideToast)) {
    lastFocusedOutsideToast.focus({ preventScroll: true })
    return
  }
  for (const selector of ['.app-tab.active .tab-activate', '.help-button', '.workspace-scroll']) {
    const candidate = document.querySelector<HTMLElement>(selector)
    if (canFocusElement(candidate)) {
      candidate.focus({ preventScroll: true })
      return
    }
  }
}

const connectionOnline = computed(() => connectionState.phase === 'online')
const connectionText = computed(() => {
  if (connectionState.phase === 'connecting' || connectionState.phase === 'idle') return '检测本地服务…'
  if (connectionOnline.value) return store.wsConnected ? '本地就绪 · 事件已连接' : '本地就绪'
  return '本地服务未连接'
})

function activateTab(tab: TabItem): void {
  if (tab.assetId) {
    // selectAsset writes selectedAssetId synchronously before awaiting detail
    // load. Start it and push the route immediately so a slow load can never
    // delay router.push and overwrite a newer user navigation.
    void selectAsset(tab.assetId).catch(() => undefined)
    void router.push(tab.to)
    return
  }
  void router.push(tab.to)
}

async function performCloseTab(tab: TabItem): Promise<void> {
  if (!tab.closable) return
  if (tab.assetId) {
    const wasActive = tab.active
    closeAssetTab(tab.assetId)
    if (wasActive) await router.push('/library')
    return
  }
  if (tab.contextPath) {
    const wasActive = tab.active
    openContextPaths.value = openContextPaths.value.filter((path) => path !== tab.contextPath)
    localStorage.setItem('was-open-context-tabs', JSON.stringify(openContextPaths.value))
    if (wasActive) await router.push('/library')
    return
  }
  if (tab.active) await router.push('/library')
}

async function closeTab(tab: TabItem): Promise<void> {
  if (!tab.closable) return
  const dirtyGuards = guardsForTab({ assetId: tab.assetId, path: tab.contextPath }).filter((guard) => guard.dirty.value)
  if (dirtyGuards.length) {
    const active = document.activeElement instanceof HTMLElement && document.activeElement !== document.body
      ? document.activeElement
      : document.querySelector<HTMLElement>('.app-tab.active .tab-activate')
    modalA11y.setNextReturnFocus(active)
    unsavedError.value = ''
    unsavedPrompt.value = { tab, guards: dirtyGuards }
    await nextTick()
    modalA11y.refresh()
    return
  }
  await performCloseTab(tab)
}

function cancelUnsavedClose(): void {
  if (unsavedBusy.value) return
  unsavedPrompt.value = null
  unsavedError.value = ''
}

async function discardAndCloseTab(): Promise<void> {
  const pending = unsavedPrompt.value
  if (!pending || unsavedBusy.value) return
  for (const guard of pending.guards) guard.discard?.()
  unsavedPrompt.value = null
  unsavedError.value = ''
  await performCloseTab(pending.tab)
}

async function saveAndCloseTab(): Promise<void> {
  const pending = unsavedPrompt.value
  if (!pending || unsavedBusy.value) return
  const missingSave = pending.guards.filter((guard) => !guard.save)
  if (missingSave.length) {
    unsavedError.value = `以下修改暂无页面内保存入口：${missingSave.map((guard) => guard.label).join('、')}`
    return
  }
  unsavedBusy.value = true
  unsavedError.value = ''
  try {
    for (const guard of pending.guards) {
      const saved = await guard.save!()
      if (!saved) {
        unsavedError.value = `${guard.label} 保存失败，标签保持打开`
        return
      }
    }
    unsavedPrompt.value = null
    await performCloseTab(pending.tab)
  } catch (error) {
    unsavedError.value = error instanceof Error ? error.message : String(error)
  } finally {
    unsavedBusy.value = false
  }
}

function rememberContextTab(path: string): void {
  if (!contextTabMap[path] || openContextPaths.value.includes(path)) return
  openContextPaths.value = [...openContextPaths.value, path].slice(-6)
  localStorage.setItem('was-open-context-tabs', JSON.stringify(openContextPaths.value))
}

async function keepRunningInBackground(): Promise<void> {
  closeBusy.value = true
  closeError.value = ''
  try {
    const { invoke } = await import('@tauri-apps/api/core')
    await invoke('studio_shutdown', { mode: 'background' })
    closePromptOpen.value = false
  } catch (error) {
    closeError.value = error instanceof Error ? error.message : String(error)
  } finally {
    closeBusy.value = false
  }
}

async function terminateAndExit(): Promise<void> {
  closeBusy.value = true
  closeError.value = ''
  try {
    const { invoke } = await import('@tauri-apps/api/core')
    await invoke('studio_shutdown', { mode: 'close' })
  } catch (error) {
    closeError.value = error instanceof Error ? error.message : String(error)
    closeBusy.value = false
  }
}

async function openHelp(): Promise<void> {
  const active = document.activeElement instanceof HTMLElement && document.activeElement !== document.body
    ? document.activeElement
    : helpButton.value
  modalA11y.setNextReturnFocus(drawerOpen.value && drawerMode.value ? drawerToggle.value : active)
  if (drawerOpen.value) {
    drawerOpen.value = false
    drawerReturnFocus = null
  }
  helpOpen.value = true
  await nextTick()
  modalA11y.refresh()
}

async function closeHelp(): Promise<void> {
  helpOpen.value = false
  await nextTick()
  modalA11y.refresh()
}

function dismissToast(id: number): void {
  removeToast(id)
}

function pauseToastsFromStack(): void {
  setToastStackPaused(toastPointerInside.value || toastFocusInside.value)
}

function onToastPointerEnter(): void {
  toastPointerInside.value = true
  pauseToastsFromStack()
}

function onToastPointerLeave(): void {
  toastPointerInside.value = false
  pauseToastsFromStack()
}

function onToastFocusIn(): void {
  toastFocusInside.value = true
  pauseToastsFromStack()
}

function onToastFocusOut(event: FocusEvent): void {
  const next = event.relatedTarget
  toastFocusInside.value = next instanceof Node && Boolean(toastStack.value?.contains(next))
  pauseToastsFromStack()
}

function keepDialogFocusOnToastPointer(event: MouseEvent): void {
  if (modalA11y.hasOpenDialog()) event.preventDefault()
}

function toastToneLabel(tone: ToastMessage['tone']): string {
  if (tone === 'success') return '成功'
  if (tone === 'error') return '错误'
  if (tone === 'warning') return '警告'
  return '提示'
}

function toastIcon(tone: ToastMessage['tone']): string {
  if (tone === 'success') return 'check'
  if (tone === 'error') return 'x'
  if (tone === 'warning') return 'warning'
  return 'info'
}

async function runToastAction(toast: ToastMessage): Promise<void> {
  const action = toast.action
  if (!action) return
  dismissToast(toast.id)
  await nextTick()
  restoreFocusAfterToastRemoval()
  if (action.to) {
    await router.push(action.to)
    return
  }
  if (action.app_action === 'open-help') await openHelp()
}

watch(() => store.toasts.map((toast) => toast.id), (ids, previousIds) => {
  const removed = (previousIds ?? []).filter((id) => !ids.includes(id))
  if (!removed.length) return
  const active = document.activeElement
  const hadFocusInToast = active instanceof HTMLElement && Boolean(active.closest('.toast'))
  void nextTick().then(() => {
    if (hadFocusInToast || document.activeElement === document.body) restoreFocusAfterToastRemoval()
  })
})

watch(() => store.toasts.length, (count) => {
  if (count > 0) return
  toastPointerInside.value = false
  toastFocusInside.value = false
  setToastStackPaused(false)
})

function focusCurrentViewport(): boolean {
  const root = workspaceScroll.value
  if (!root) return false
  const search = root.querySelector<HTMLInputElement>('input[type="search"]:not([disabled])')
  if (search && search.getClientRects().length > 0) {
    search.focus()
    return true
  }
  root.focus()
  return true
}

function toggleAnimationPlayback(): boolean {
  if (!route.path.startsWith('/animation')) return false
  const button = workspaceScroll.value?.querySelector<HTMLButtonElement>('.timeline-play:not([disabled])')
  if (!button) return false
  button.click()
  return true
}

function onGlobalKeydown(event: KeyboardEvent): void {
  const target = event.target instanceof HTMLElement ? event.target : null
  const typing = isTypingTarget(event.target)
  const interactive = isInteractiveTarget(event.target)
    && !(target && target.classList.contains('workspace-scroll'))
  const modalOpen = modalA11y.hasOpenDialog()

  if (modalA11y.trapTab(event)) return
  if (drawerOpen.value && drawerMode.value && event.key === 'Tab') {
    if (trapDrawerTab(event)) return
  }

  if (event.key === 'Escape') {
    if (unsavedPrompt.value) {
      event.preventDefault()
      cancelUnsavedClose()
      return
    }
    if (closePromptOpen.value) {
      if (!closeBusy.value) {
        event.preventDefault()
        closePromptOpen.value = false
      }
      return
    }
    if (helpOpen.value) {
      event.preventDefault()
      void closeHelp()
      return
    }
    if (drawerOpen.value) {
      event.preventDefault()
      void closeDrawer(true)
      return
    }
    if (modalOpen && modalA11y.dismissTopDialog()) {
      event.preventDefault()
      return
    }
    if (store.toasts.length) {
      event.preventDefault()
      dismissToast(store.toasts[store.toasts.length - 1].id)
      return
    }
    return
  }

  if (drawerOpen.value && drawerMode.value) return

  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 's') {
    event.preventDefault()
    if (!modalOpen) {
      pushToast('全局保存未绑定；请用页面内保存', 'info', 3200, {
        label: '查看快捷键',
        app_action: 'open-help',
      })
    }
    return
  }

  if (modalOpen) return
  if (event.metaKey || event.ctrlKey || event.altKey) return

  if (event.key === '?' || (event.key === '/' && event.shiftKey)) {
    if (typing) return
    event.preventDefault()
    void openHelp()
    return
  }

  if (!typing && !event.shiftKey && event.key.toLowerCase() === 'f') {
    if (focusCurrentViewport()) event.preventDefault()
    return
  }

  if ((event.code === 'Space' || event.key === ' ') && !typing && !interactive && !event.repeat) {
    if (toggleAnimationPlayback()) event.preventDefault()
  }
}

onMounted(async () => {
  modalA11y.start()
  window.addEventListener('keydown', onGlobalKeydown)
  window.addEventListener('focusin', onDocumentFocusIn)
  if (typeof window.matchMedia === 'function') {
    drawerMediaQuery = window.matchMedia(DRAWER_MEDIA_QUERY)
    applyDrawerMediaChange(drawerMediaQuery.matches)
    drawerMediaQuery.addEventListener?.('change', onDrawerMediaChange)
  }
  try {
    const savedContextTabs = localStorage.getItem('was-open-context-tabs')
    if (savedContextTabs) {
      const parsed = JSON.parse(savedContextTabs)
      if (Array.isArray(parsed)) openContextPaths.value = parsed.filter((path): path is string => typeof path === 'string' && path in contextTabMap).slice(-6)
    }
  } catch {
    openContextPaths.value = []
  }
  if (route.path in contextTabMap) rememberContextTab(route.path)
  if (isTauriRuntime()) {
    document.documentElement.classList.add('is-tauri')
    try {
      const { listen } = await import('@tauri-apps/api/event')
      unlistenCloseRequested = await listen('studio-close-requested', () => {
        if (drawerOpen.value) void closeDrawer(false)
        closeError.value = ''
        closePromptOpen.value = true
      })
    } catch {
      // Tauri event permission/runtime is optional in browser preview.
    }
  }
  initializeStore()
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onGlobalKeydown)
  window.removeEventListener('focusin', onDocumentFocusIn)
  drawerMediaQuery?.removeEventListener?.('change', onDrawerMediaChange)
  drawerMediaQuery = null
  modalA11y.stop()
  setToastStackPaused(false)
  unlistenCloseRequested?.()
  disconnectEventStream()
  delete (window as Window & { __WAS_KEEP_ALIVE__?: unknown }).__WAS_KEEP_ALIVE__
})

watch([helpOpen, closePromptOpen, unsavedPrompt], async () => {
  await nextTick()
  modalA11y.refresh()
})

watch(viewKey, async (key, previousKey) => {
  if (previousKey && workspaceScroll.value) scrollMemory.set(previousKey, workspaceScroll.value.scrollTop)
  await nextTick()
  if (workspaceScroll.value) workspaceScroll.value.scrollTop = scrollMemory.get(key) ?? 0
})

watch(() => route.path, (path) => {
  if (drawerOpen.value) void closeDrawer(true)
  if (path in contextTabMap) rememberContextTab(path)
  setStatusLeft(`${route.meta.title ?? 'Warfire Asset Studio'} · 本地工作区`)
  if (assetRoutes.includes(path) && store.selectedAssetId) {
    openAssetTab(store.selectedAssetId)
    rememberAssetRoute(store.selectedAssetId, path)
  }
}, { immediate: true })
</script>

<template>
  <div class="app-shell" :class="{ 'drawer-open': drawerOpen }" :data-drawer-mode="drawerMode ? 'mobile' : 'desktop'">
    <header class="titlebar">
      <div class="mock-lights" aria-hidden="true"><i /><i /><i /></div>
      <button ref="drawerToggle" class="btn btn-ghost btn-icon drawer-toggle" type="button" title="打开主导航" aria-label="打开主导航" aria-controls="primary-navigation" :aria-expanded="drawerOpen" @click="toggleDrawer"><Icon name="menu" :size="18" /></button>
      <div class="brand-mark"><span class="brand-w">W</span><span>Warfire Asset Studio</span></div>
      <div class="project-name">烽火纪元</div>
      <div class="title-actions" :inert="drawerBlocksBackground || undefined" :aria-hidden="drawerBlocksBackground ? 'true' : undefined">
        <button class="btn btn-ghost btn-icon" type="button" disabled title="当前顶栏未绑定撤销；请使用页面内撤销入口" aria-label="撤销（未开放）"><Icon name="undo" :size="17" /></button>
        <button class="btn btn-ghost btn-icon" type="button" disabled title="当前顶栏未绑定重做；请使用页面内重做入口" aria-label="重做（未开放）"><Icon name="redo" :size="17" /></button>
        <button class="btn btn-ghost btn-icon" type="button" disabled title="当前页面没有可统一保存的内容；请使用页面内保存按钮" aria-label="保存（无可保存内容）"><Icon name="save" :size="17" /></button>
        <button ref="helpButton" class="btn btn-ghost btn-icon help-button" title="帮助与快捷键" aria-label="打开帮助与快捷键" @click="openHelp">?</button>
      </div>
    </header>

    <nav class="tabsbar" aria-label="已打开标签" :inert="drawerBlocksBackground || undefined" :aria-hidden="drawerBlocksBackground ? 'true' : undefined">
      <div
        v-for="tab in tabs"
        :key="tab.key"
        class="app-tab"
        :class="{ active: tab.active, 'has-close': tab.closable }"
        :title="tab.label"
        @click="activateTab(tab)"
      >
        <button class="tab-activate" type="button" :aria-current="tab.active ? 'page' : undefined" @click.stop="activateTab(tab)">
          <Icon v-if="tab.key === 'library'" name="library" :size="14" />
          <span class="tab-label">{{ tab.label }}</span>
          <template v-if="tabHasUnsavedChanges({ assetId: tab.assetId, path: tab.contextPath })">
            <span class="tab-dirty" title="有未保存修改" aria-hidden="true" />
            <span class="sr-only">有未保存修改</span>
          </template>
        </button>
        <button v-if="tab.closable" class="tab-close" type="button" :title="`关闭 ${tab.label}`" :aria-label="`关闭标签 ${tab.label}`" @click.stop="closeTab(tab)"><Icon name="close" :size="11" /></button>
      </div>
    </nav>

    <button v-if="drawerOpen && drawerMode" class="drawer-backdrop" type="button" tabindex="-1" aria-label="关闭主导航抽屉" @click="closeDrawer(true)" />

    <nav id="primary-navigation" ref="drawerNav" class="rail" :class="{ open: drawerOpen }" aria-label="主导航" :inert="drawerHidden || undefined" :aria-hidden="drawerHidden ? 'true' : undefined">
      <RouterLink
        v-for="item in navItems"
        :key="item.key"
        :to="item.to"
        class="rail-item"
        :class="{ active: item.match(route.path) }"
        :aria-current="item.match(route.path) ? 'page' : undefined"
        :title="item.label"
        @click="onDrawerLinkClick"
      >
        <Icon :name="item.icon" :size="25" :stroke-width="1.65" />
        <span>{{ item.label }}</span>
      </RouterLink>
      <div class="rail-spacer" />
      <RouterLink to="/settings" class="rail-item settings" :class="{ active: route.path === '/settings' }" :aria-current="route.path === '/settings' ? 'page' : undefined" title="系统设置" @click="onDrawerLinkClick">
        <Icon name="settings" :size="24" :stroke-width="1.65" />
        <span>系统设置</span>
      </RouterLink>
    </nav>

    <main class="workspace" :inert="drawerBlocksBackground || undefined" :aria-hidden="drawerBlocksBackground ? 'true' : undefined">
      <div v-if="connectionState.phase === 'offline' || store.bootError" class="offline-banner" role="alert">
        <Icon name="warning" :size="15" />
        <span class="grow">{{ store.bootError || connectionState.error || 'Warfire Asset Studio 本地服务尚未连接。请确认后端已启动。' }}</span>
        <button class="btn btn-sm" type="button" @click="initializeStore">重新连接</button>
      </div>
      <div v-else-if="!store.booted || connectionState.phase === 'idle' || connectionState.phase === 'connecting'" class="offline-banner is-loading" role="status">
        <span class="spinner" />
        <span class="grow">正在启动本地服务并读取资产工作区…</span>
      </div>
      <div ref="workspaceScroll" class="workspace-scroll" tabindex="0" role="region" aria-label="当前工作区内容">
        <RouterView v-slot="{ Component }">
          <KeepAlive :max="keepAliveLimit" :include="keepAliveInclude">
            <component :is="viewWrapperFor(viewKey)" :key="viewKey" :view-component="Component || null" />
          </KeepAlive>
        </RouterView>
      </div>
    </main>

    <footer class="statusbar" :inert="drawerBlocksBackground || undefined" :aria-hidden="drawerBlocksBackground ? 'true' : undefined">
      <span class="status-left" :title="store.statusLeft || '本地工作区'">{{ store.statusLeft || '本地工作区' }}</span>
      <span class="status-sep" />
      <span class="status-asset" :title="store.selectedAsset ? store.selectedAsset.name : '未选择资产'">{{ store.selectedAsset ? store.selectedAsset.name : '未选择资产' }}</span>
      <span class="status-local">
        <i class="status-dot" :class="connectionOnline ? 'online' : 'offline'" />
        <span>{{ connectionText }}</span>
        <span v-if="connectionState.baseUrl" class="mono tiny">· {{ connectionState.baseUrl }}</span>
      </span>
    </footer>

    <div v-if="helpOpen" class="modal-backdrop" role="presentation" @click.self="closeHelp">
      <section class="modal help-modal" role="dialog" aria-modal="true" aria-labelledby="help-title" aria-describedby="help-summary">
        <div class="modal-head"><span id="help-title">帮助与快捷键</span><button class="btn btn-ghost btn-icon btn-sm" type="button" aria-label="关闭帮助" data-modal-autofocus @click="closeHelp"><Icon name="close" :size="15" /></button></div>
        <div class="modal-body help-body">
          <div class="help-columns">
            <div><div class="section-title">推荐流程</div><ol><li>资产库导入 GLB（原始文件只读，不改源）。</li><li>人物先检查和绑定，再添加动作。用武器才需要装装备。建筑直接走静态导出。</li><li>渲染导出：生成八方向图集与同位遮罩并 Godot 验证。</li><li>批量/骑乘：在批量制作和骑乘装配中组合独立资源。</li><li>AI 建模默认本地模拟；真实计费调用始终需环境闸门与当次确认。</li></ol></div>
            <div><div class="section-title">键盘与焦点</div><div class="shortcut-grid"><div><kbd>⌘ / Ctrl + S</kbd><span>不触发全局保存；请使用页面内保存按钮</span></div><div><kbd>?</kbd><span>在非输入状态打开本帮助</span></div><div><kbd>F</kbd><span>聚焦当前视口；页面有搜索框时优先聚焦搜索</span></div><div><kbd>Space</kbd><span>动画页播放/暂停（焦点不在表单或按钮时）</span></div><div><kbd>Esc</kbd><span>关闭弹窗或提示；弹窗关闭后恢复原焦点</span></div><div><kbd>Enter</kbd><span>激活当前聚焦按钮</span></div><div><kbd>Tab</kbd><span>在控件间移动；弹窗内循环焦点</span></div></div></div>
          </div>
          <details class="term-index">
            <summary>术语提示：展开 {{ Object.keys(terms).length }} 条；悬停、Tab 聚焦或回车查看，Esc 或点击外部关闭</summary>
            <div class="term-index-list"><TermHelp v-for="word in Object.keys(terms)" :key="word" :term="word" /></div>
          </details>
          <div id="help-summary" class="phase-banner info"><Icon name="info" :size="14" /><span>鼠标停在带点线的词上，或用 Tab 移到它，就能看到解释。</span></div>
        </div>
        <div class="modal-actions"><button class="btn btn-primary" type="button" @click="closeHelp">知道了</button></div>
      </section>
    </div>

    <div v-if="closePromptOpen" class="modal-backdrop" role="presentation">
      <section class="modal close-modal" role="dialog" aria-modal="true" aria-labelledby="close-title">
        <div class="modal-head"><span id="close-title">关闭 Warfire Asset Studio？</span><button class="btn btn-ghost btn-icon btn-sm" type="button" aria-label="返回应用" :disabled="closeBusy" @click="closePromptOpen = false"><Icon name="close" :size="15" /></button></div>
        <div class="modal-body">
          <div class="phase-banner info"><Icon name="info" :size="15" /><span>后台服务由 Tauri 以单个本地 sidecar 管理。正在执行的任务会在 SQLite 中留下检查点；重新打开后可从任务中心重试或恢复。</span></div>
          <p class="small secondary">选择“后台继续运行”会隐藏主窗口但保留本地服务；选择“终止任务并退出”会停止本地后端进程组并退出 App。所有已发布版本与源文件不会丢失。</p>
          <div v-if="closeError" class="phase-banner warning"><Icon name="warning" :size="15" /><span>{{ closeError }}</span></div>
        </div>
        <div class="modal-actions">
          <button class="btn" type="button" data-modal-autofocus :disabled="closeBusy" @click="closePromptOpen = false">返回</button>
          <button class="btn" type="button" :disabled="closeBusy" @click="keepRunningInBackground">后台继续运行</button>
          <button class="btn btn-danger" type="button" :disabled="closeBusy" @click="terminateAndExit">{{ closeBusy ? '正在处理…' : '终止任务并退出' }}</button>
        </div>
      </section>
    </div>

    <div v-if="unsavedPrompt" class="modal-backdrop" role="presentation" @click.self="cancelUnsavedClose">
      <section class="modal unsaved-modal" role="dialog" aria-modal="true" aria-labelledby="unsaved-title">
        <div class="modal-head"><span id="unsaved-title">标签有未保存修改</span><button class="btn btn-ghost btn-icon btn-sm" type="button" :disabled="unsavedBusy" aria-label="取消关闭" @click="cancelUnsavedClose"><Icon name="close" :size="15" /></button></div>
        <div class="modal-body">
          <p class="small secondary unsaved-tab-name" :title="unsavedPrompt.tab.label">即将关闭“{{ unsavedPrompt.tab.label }}”。以下内容尚未写入本地工作区：</p>
          <ul class="unsaved-list"><li v-for="guard in unsavedPrompt.guards" :key="guard.key">{{ guard.label }}</li></ul>
          <div class="phase-banner warning compact-banner"><Icon name="warning" :size="14" /><span>选择“保存并关闭”只调用该页面已有的真实保存接口；没有保存入口时会阻止关闭，不会伪造保存成功。</span></div>
          <div v-if="unsavedError" class="phase-banner error compact-banner" role="alert"><Icon name="warning" :size="14" /><span>{{ unsavedError }}</span></div>
        </div>
        <div class="modal-actions">
          <button class="btn" type="button" data-modal-autofocus :disabled="unsavedBusy" @click="cancelUnsavedClose">取消</button>
          <button class="btn btn-danger" type="button" :disabled="unsavedBusy" @click="discardAndCloseTab">放弃更改并关闭</button>
          <button class="btn btn-primary" type="button" :disabled="unsavedBusy || unsavedPrompt.guards.some((guard) => !guard.save)" @click="saveAndCloseTab">{{ unsavedBusy ? '正在保存…' : '保存并关闭' }}</button>
        </div>
      </section>
    </div>

    <Teleport to="body">
      <div ref="toastStack" class="toast-stack" aria-live="polite" aria-relevant="additions text"
        @pointerenter="onToastPointerEnter" @pointerleave="onToastPointerLeave" @focusin="onToastFocusIn" @focusout="onToastFocusOut">
        <div v-for="toast in [...store.toasts].reverse()" :key="toast.id" class="toast" :class="toast.tone"
          :role="toast.tone === 'error' ? 'alert' : 'status'" :aria-atomic="true" :data-tone="toast.tone">
          <Icon class="toast-icon" :name="toastIcon(toast.tone)" :size="15" />
          <span class="toast-tone sr-only">{{ toastToneLabel(toast.tone) }}：</span>
          <span class="toast-text">{{ toast.message }}</span>
          <button v-if="toast.action" class="toast-action" type="button" @mousedown="keepDialogFocusOnToastPointer" @click="runToastAction(toast)">{{ toast.action.label }}</button>
          <button class="toast-close" type="button" :aria-label="`关闭通知：${toast.message}`" @mousedown="keepDialogFocusOnToastPointer" @click="dismissToast(toast.id)"><Icon name="close" :size="13" /></button>
        </div>
      </div>
    </Teleport>
  </div>
</template>
