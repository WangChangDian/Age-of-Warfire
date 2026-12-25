<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import Icon from './components/Icon.vue'
import { connectionState, isTauriRuntime } from './api'
import {
  closeAssetTab,
  disconnectEventStream,
  initializeStore,
  openAssetTab,
  pushToast,
  selectAsset,
  setStatusLeft,
  store,
} from './store'

const route = useRoute()
const router = useRouter()
const closePromptOpen = ref(false)
const closeBusy = ref(false)
const closeError = ref('')
let unlistenCloseRequested: (() => void) | null = null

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
  active: boolean
}

const contextTabMap: Record<string, { label: string; to: string }> = {
  '/batch': { label: '批量制作', to: '/batch' },
  '/tasks': { label: '任务中心', to: '/tasks' },
  '/settings': { label: '系统设置', to: '/settings' },
  '/compare': { label: '模型对比', to: '/compare' },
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
      to: `/model/inspect`,
      closable: true,
      assetId: id,
      active: assetRoutes.includes(route.path) && store.selectedAssetId === id,
    })
  }
  const context = contextTabMap[route.path]
  if (context) {
    result.push({
      key: `context:${route.path}`,
      label: context.label,
      to: context.to,
      closable: true,
      active: true,
    })
  }
  return result
})

const connectionOnline = computed(() => connectionState.phase === 'online')
const connectionText = computed(() => {
  if (connectionState.phase === 'connecting' || connectionState.phase === 'idle') return '检测本地服务…'
  if (connectionOnline.value) return store.wsConnected ? '本地就绪 · 事件已连接' : '本地就绪'
  return '本地服务未连接'
})

async function activateTab(tab: TabItem): Promise<void> {
  if (tab.assetId) {
    await selectAsset(tab.assetId)
    await router.push(tab.to)
    return
  }
  await router.push(tab.to)
}

async function closeTab(tab: TabItem): Promise<void> {
  if (!tab.closable) return
  if (tab.assetId) {
    const wasActive = tab.active
    closeAssetTab(tab.assetId)
    if (wasActive) await router.push('/library')
    return
  }
  if (tab.active) await router.push('/library')
}

function titleAction(message: string): void {
  window.dispatchEvent(new CustomEvent('was-title-action', { detail: message }))
  pushToast(message, 'info', 2200)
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

onMounted(async () => {
  if (isTauriRuntime()) {
    document.documentElement.classList.add('is-tauri')
    try {
      const { listen } = await import('@tauri-apps/api/event')
      unlistenCloseRequested = await listen('studio-close-requested', () => {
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
  unlistenCloseRequested?.()
  disconnectEventStream()
})

watch(() => route.path, (path) => {
  setStatusLeft(`${route.meta.title ?? 'Warfire Asset Studio'} · 本地工作区`)
  if (['/model/inspect', '/model/rigging', '/model/equipment', '/model/mounts', '/animation', '/render/team-color', '/render/export'].includes(path) && store.selectedAssetId) {
    openAssetTab(store.selectedAssetId)
  }
}, { immediate: true })
</script>

<template>
  <div class="app-shell">
    <header class="titlebar">
      <div class="mock-lights" aria-hidden="true"><i /><i /><i /></div>
      <div class="brand-mark"><span class="brand-w">W</span><span>Warfire Asset Studio</span></div>
      <div class="project-name">终末纪元</div>
      <div class="title-actions">
        <button class="btn btn-ghost btn-icon" title="撤销" aria-label="撤销" @click="titleAction('当前页面没有可撤销操作')"><Icon name="undo" :size="17" /></button>
        <button class="btn btn-ghost btn-icon" title="重做" aria-label="重做" @click="titleAction('当前页面没有可重做操作')"><Icon name="redo" :size="17" /></button>
        <button class="btn btn-ghost btn-icon" title="保存" aria-label="保存" @click="titleAction('当前工作台状态已持久化到 SQLite')"><Icon name="save" :size="17" /></button>
      </div>
    </header>

    <nav class="tabsbar" aria-label="已打开标签">
      <button
        v-for="tab in tabs"
        :key="tab.key"
        class="app-tab"
        :class="{ active: tab.active }"
        type="button"
        :title="tab.label"
        @click="activateTab(tab)"
      >
        <Icon v-if="tab.key === 'library'" name="library" :size="14" />
        <span class="tab-label">{{ tab.label }}</span>
        <span v-if="tab.closable" class="tab-close" role="button" aria-label="关闭标签" @click.stop="closeTab(tab)"><Icon name="close" :size="11" /></span>
      </button>
    </nav>

    <aside class="rail" aria-label="主导航">
      <RouterLink
        v-for="item in navItems"
        :key="item.key"
        :to="item.to"
        class="rail-item"
        :class="{ active: item.match(route.path) }"
        :title="item.label"
      >
        <Icon :name="item.icon" :size="25" :stroke-width="1.65" />
        <span>{{ item.label }}</span>
      </RouterLink>
      <div class="rail-spacer" />
      <RouterLink to="/settings" class="rail-item settings" :class="{ active: route.path === '/settings' }" title="系统设置">
        <Icon name="settings" :size="24" :stroke-width="1.65" />
        <span>系统设置</span>
      </RouterLink>
    </aside>

    <main class="workspace">
      <div v-if="connectionState.phase === 'offline' || store.bootError" class="offline-banner" role="alert">
        <Icon name="warning" :size="15" />
        <span class="grow">{{ store.bootError || connectionState.error || 'Warfire Asset Studio 本地服务尚未连接。请确认后端已启动。' }}</span>
        <button class="btn btn-sm" type="button" @click="initializeStore">重新连接</button>
      </div>
      <div v-else-if="!store.booted || connectionState.phase === 'idle' || connectionState.phase === 'connecting'" class="offline-banner is-loading" role="status">
        <span class="spinner" />
        <span class="grow">正在启动本地服务并读取资产工作区…</span>
      </div>
      <div class="workspace-scroll">
        <RouterView />
      </div>
    </main>

    <footer class="statusbar">
      <span>{{ store.statusLeft || '本地工作区' }}</span>
      <span class="status-sep" />
      <span>{{ store.selectedAsset ? store.selectedAsset.name : '未选择资产' }}</span>
      <span class="status-local">
        <i class="status-dot" :class="connectionOnline ? 'online' : 'offline'" />
        <span>{{ connectionText }}</span>
        <span v-if="connectionState.baseUrl" class="mono tiny">· {{ connectionState.baseUrl }}</span>
      </span>
    </footer>

    <div v-if="closePromptOpen" class="modal-backdrop" role="presentation">
      <section class="modal close-modal" role="dialog" aria-modal="true" aria-labelledby="close-title">
        <div class="modal-head"><span id="close-title">关闭 Warfire Asset Studio？</span><button class="btn btn-ghost btn-icon btn-sm" type="button" :disabled="closeBusy" @click="closePromptOpen = false"><Icon name="close" :size="15" /></button></div>
        <div class="modal-body">
          <div class="phase-banner info"><Icon name="info" :size="15" /><span>后台服务由 Tauri 以单个本地 sidecar 管理。正在执行的任务会在 SQLite 中留下检查点；重新打开后可从任务中心重试或恢复。</span></div>
          <p class="small secondary">选择“后台继续运行”会隐藏主窗口但保留本地服务；选择“终止任务并退出”会停止本地后端进程组并退出 App。所有已发布版本与源文件不会丢失。</p>
          <div v-if="closeError" class="phase-banner warning"><Icon name="warning" :size="15" /><span>{{ closeError }}</span></div>
        </div>
        <div class="modal-actions">
          <button class="btn" type="button" :disabled="closeBusy" @click="closePromptOpen = false">返回</button>
          <button class="btn" type="button" :disabled="closeBusy" @click="keepRunningInBackground">后台继续运行</button>
          <button class="btn btn-danger" type="button" :disabled="closeBusy" @click="terminateAndExit">{{ closeBusy ? '正在处理…' : '终止任务并退出' }}</button>
        </div>
      </section>
    </div>

    <div class="toast-stack" aria-live="polite">
      <div v-for="toast in store.toasts" :key="toast.id" class="toast" :class="toast.tone">{{ toast.message }}</div>
    </div>
  </div>
</template>
