import { reactive } from 'vue'
import { apiRequest, buildWebSocketUrl, invalidateBlobUrl, resolveConnection } from './api'
import type {
  AssetRecord,
  EnvironmentResponse,
  JobEvent,
  JobRecord,
  LibraryResponse,
  ToastAction,
  ToastMessage,
} from './types'
import { latestVersion } from './utils'
import { markWebSocketClosed, markWebSocketOpened } from './lifecycle'

export interface ToastInput {
  message: string
  tone?: ToastMessage['tone']
  timeout?: number
  action?: ToastAction
}

export const store = reactive({
  booted: false,
  loading: false,
  bootError: '',
  assets: [] as AssetRecord[],
  selectedAssetId: null as string | null,
  selectedAsset: null as AssetRecord | null,
  jobs: [] as JobRecord[],
  environment: null as EnvironmentResponse | null,
  library: null as LibraryResponse | null,
  settings: {} as Record<string, any>,
  queuePaused: false,
  openAssetIds: [] as string[],
  assetRouteMemory: {} as Record<string, string>,
  batchSelectionIds: [] as string[],
  activeBatchId: '' as string,
  toasts: [] as ToastMessage[],
  statusLeft: '已选 0 项',
  wsConnected: false,
  wsLastEventId: 0,
  latestEvent: null as JobEvent | null,
  theme: 'dark' as 'dark' | 'light',
  renderDefaults: {
    projection: 'orthographic',
    directions: 8,
    fps: 12,
    frameSize: '128x128',
    transparent: true,
    autoCrop: true,
    unifiedAnchor: true,
  } as Record<string, any>,
  preprocessDefaults: {
    autoGround: true,
    normalizeSize: true,
    targetHeight: 1.8,
    correctOrientation: false,
  } as Record<string, any>,
})

let toastSerial = 0
let ws: WebSocket | null = null
let wsReconnectTimer: number | null = null
let wsRefreshTimer: number | null = null
let wsConnectionGeneration = 0
let initializeInFlight: Promise<void> | null = null
let assetsRequestGeneration = 0
const assetRequestGenerations = new Map<string, number>()
const jobListeners = new Set<(event: JobEvent) => void>()

interface ToastTimerState {
  timeout: number
  remaining: number
  startedAt: number
  timer: number | null
}

const toastTimers = new Map<number, ToastTimerState>()
let toastStackPaused = false

export function subscribeJobEvents(listener: (event: JobEvent) => void): () => void {
  jobListeners.add(listener)
  return () => jobListeners.delete(listener)
}

function scheduleToastTimer(id: number, state: ToastTimerState): void {
  if (toastStackPaused) return
  state.startedAt = Date.now()
  state.timer = window.setTimeout(() => {
    state.remaining -= Date.now() - state.startedAt
    if (state.remaining <= 0) {
      removeToast(id)
      return
    }
    scheduleToastTimer(id, state)
  }, Math.max(1, state.remaining))
}

export function setToastStackPaused(paused: boolean): void {
  if (toastStackPaused === paused) return
  toastStackPaused = paused
  for (const [id, state] of toastTimers) {
    if (paused) {
      if (state.timer !== null) {
        window.clearTimeout(state.timer)
        state.timer = null
        state.remaining = Math.max(1, state.remaining - (Date.now() - state.startedAt))
      }
    } else if (state.timer === null) {
      scheduleToastTimer(id, state)
    }
  }
}

export function removeToast(id: number): void {
  const timer = toastTimers.get(id)
  if (timer?.timer != null) window.clearTimeout(timer.timer)
  toastTimers.delete(id)
  const index = store.toasts.findIndex((item) => item.id === id)
  if (index >= 0) store.toasts.splice(index, 1)
}

export function pushToast(
  message: string,
  tone: ToastMessage['tone'] = 'info',
  timeout = 3600,
  action?: ToastAction,
): void {
  const id = ++toastSerial
  store.toasts.push({ id, message, tone, ...(action ? { action } : {}) })
  const effectiveTimeout = Math.max(timeout, Math.min(20000, message.length * 115))
  const state: ToastTimerState = { timeout: effectiveTimeout, remaining: effectiveTimeout, startedAt: Date.now(), timer: null }
  toastTimers.set(id, state)
  scheduleToastTimer(id, state)
}

export function setStatusLeft(text: string): void {
  store.statusLeft = text
}

export function applyTheme(theme: 'dark' | 'light'): void {
  store.theme = theme
  document.documentElement.dataset.theme = theme
}

export async function loadAssets(): Promise<void> {
  const generation = ++assetsRequestGeneration
  const assets = await apiRequest<AssetRecord[]>('/api/assets')
  // A slow list response from startup/refresh must never overwrite a newer import or refresh.
  if (generation !== assetsRequestGeneration) return
  store.assets = assets
  if (store.selectedAssetId) {
    const match = assets.find((a) => a.id === store.selectedAssetId)
    if (match) {
      store.selectedAsset = match
    } else {
      store.selectedAssetId = null
      store.selectedAsset = null
    }
  }
  if (!store.selectedAssetId && assets.length) {
    const first = assets[0]
    store.selectedAssetId = first.id
    store.selectedAsset = first
    localStorage.setItem('was-selected-asset', first.id)
  } else if (!assets.length) {
    store.selectedAssetId = null
    store.selectedAsset = null
  }
  if (store.selectedAssetId) {
    try {
      const detail = await apiRequest<AssetRecord>(`/api/assets/${encodeURIComponent(store.selectedAssetId)}`)
      if (generation !== assetsRequestGeneration) return
      const index = store.assets.findIndex((item) => item.id === detail.id)
      if (index >= 0) store.assets.splice(index, 1, detail)
      else store.assets.unshift(detail)
      if (store.selectedAssetId === detail.id) store.selectedAsset = detail
    } catch {
      // The list remains usable even if the detail request races an asset removal.
    }
  }
}

export async function loadAsset(assetId: string): Promise<AssetRecord | null> {
  const generation = (assetRequestGenerations.get(assetId) ?? 0) + 1
  assetRequestGenerations.set(assetId, generation)
  const asset = await apiRequest<AssetRecord>(`/api/assets/${encodeURIComponent(assetId)}`)
  if (generation !== assetRequestGenerations.get(assetId)) {
    return store.assets.find((item) => item.id === assetId) ?? null
  }
  const index = store.assets.findIndex((a) => a.id === assetId)
  if (index >= 0) store.assets.splice(index, 1, asset)
  else store.assets.unshift(asset)
  if (store.selectedAssetId === assetId) store.selectedAsset = asset
  return asset
}

export async function selectAsset(assetId: string): Promise<void> {
  store.selectedAssetId = assetId
  localStorage.setItem('was-selected-asset', assetId)
  const cached = store.assets.find((a) => a.id === assetId)
  if (cached) store.selectedAsset = cached
  await loadAsset(assetId)
}

export function openAssetTab(assetId: string): void {
  if (!store.openAssetIds.includes(assetId)) store.openAssetIds.push(assetId)
  localStorage.setItem('was-open-assets', JSON.stringify(store.openAssetIds))
}

export function closeAssetTab(assetId: string): void {
  store.openAssetIds = store.openAssetIds.filter((id) => id !== assetId)
  delete store.assetRouteMemory[assetId]
  localStorage.setItem('was-open-assets', JSON.stringify(store.openAssetIds))
  localStorage.setItem('was-asset-routes', JSON.stringify(store.assetRouteMemory))
}

export function rememberAssetRoute(assetId: string, path: string): void {
  if (!assetId || !path) return
  if (store.assetRouteMemory[assetId] === path) return
  store.assetRouteMemory[assetId] = path
  localStorage.setItem('was-asset-routes', JSON.stringify(store.assetRouteMemory))
}

export function toggleBatchSelection(assetId: string): void {
  const index = store.batchSelectionIds.indexOf(assetId)
  if (index >= 0) store.batchSelectionIds.splice(index, 1)
  else store.batchSelectionIds.push(assetId)
  localStorage.setItem('was-batch-selection', JSON.stringify(store.batchSelectionIds))
}

export function setBatchSelection(assetIds: string[]): void {
  store.batchSelectionIds = Array.from(new Set(assetIds))
  localStorage.setItem('was-batch-selection', JSON.stringify(store.batchSelectionIds))
}

export function clearBatchSelection(): void {
  store.batchSelectionIds = []
  localStorage.removeItem('was-batch-selection')
}

export function rememberBatch(snapshotId: string): void {
  store.activeBatchId = snapshotId
  localStorage.setItem('was-active-batch', snapshotId)
}

export async function loadJobs(): Promise<void> {
  store.jobs = await apiRequest<JobRecord[]>('/api/jobs')
}

export async function refreshJob(jobId: string): Promise<JobRecord | null> {
  try {
    const job = await apiRequest<JobRecord>(`/api/jobs/${encodeURIComponent(jobId)}`)
    const index = store.jobs.findIndex((j) => j.id === jobId)
    if (index >= 0) store.jobs.splice(index, 1, job)
    else store.jobs.unshift(job)
    return job
  } catch {
    return null
  }
}

export async function runJob(type: string, assetId: string, params: Record<string, unknown> = {}): Promise<JobRecord> {
  const job = await apiRequest<JobRecord>('/api/jobs', {
    method: 'POST',
    body: { type, asset_id: assetId, params },
  })
  store.jobs.unshift(job)
  const labels: Record<string, string> = { rig: '模板绑定', static_export: '静态导出', inspect: '模型检查', equip: '装备装配', actions: '动作适配', action: '动作适配', mesh_repair: '网格修复', weight_edit: '权重修正', retarget_preview: '异构骨架重定向预览', bone_edit: '骨骼编辑' }
  pushToast(`${labels[type] ?? '资产处理'}任务已排队`, 'info')
  return waitForJob(job.id)
}

export async function retryJob(jobId: string): Promise<JobRecord> {
  const job = await apiRequest<JobRecord>(`/api/jobs/${encodeURIComponent(jobId)}/retry`, { method: 'POST' })
  pushToast('任务已重新排队，将从检查点继续', 'info')
  return waitForJob(job.id)
}

export async function waitForJob(jobId: string, timeoutMs = 240000): Promise<JobRecord> {
  const deadline = Date.now() + timeoutMs
  let last: JobRecord | null = null
  while (Date.now() < deadline) {
    last = await refreshJob(jobId)
    if (last && ['passed', 'failed', 'interrupted', 'cancelled'].includes(last.state)) {
      if (last.asset_id) await loadAsset(last.asset_id)
      await loadJobs()
      if (last.state === 'passed') pushToast(`${last.asset_name ?? '资产'}任务已完成`, 'success')
      else if (last.state === 'failed') {
        pushToast(last.error_message || '任务失败', 'error', 5000, { label: '打开任务中心', to: '/tasks' })
      }
      return last
    }
    await new Promise((resolve) => window.setTimeout(resolve, 280))
  }
  throw new Error('任务等待超时，请到任务中心查看')
}

export async function loadEnvironment(): Promise<void> {
  store.environment = await apiRequest<EnvironmentResponse>('/api/environment')
}

export async function loadLibrary(): Promise<void> {
  const [items, templates] = await Promise.all([
    apiRequest<Array<Record<string, any>>>('/api/library'),
    apiRequest<LibraryResponse>('/api/templates'),
  ])
  store.library = { ...templates, items }
}

export async function loadSettings(): Promise<void> {
  const settings = await apiRequest<Record<string, any>>('/api/settings')
  store.settings = settings
  if (settings.theme === 'light' || settings.theme === 'dark') applyTheme(settings.theme)
  else applyTheme('dark')
  store.preprocessDefaults = { ...store.preprocessDefaults, ...(settings.preprocess_defaults ?? {}) }
  store.renderDefaults = { ...store.renderDefaults, ...(settings.render_defaults ?? {}) }
}

export async function saveSetting(key: string, value: any): Promise<void> {
  await apiRequest(`/api/settings/${encodeURIComponent(key)}`, { method: 'PUT', body: { value } })
  store.settings[key] = value
  if (key === 'theme') applyTheme(value)
  if (key === 'preprocess_defaults') store.preprocessDefaults = value
  if (key === 'render_defaults') store.renderDefaults = value
}

export async function loadQueueState(): Promise<void> {
  const data = await apiRequest<{ queue_paused: boolean }>('/api/queue')
  store.queuePaused = Boolean(data.queue_paused)
}

export async function toggleQueuePause(): Promise<void> {
  const path = store.queuePaused ? '/api/queue/resume' : '/api/queue/pause'
  const data = await apiRequest<{ queue_paused: boolean }>(path, { method: 'POST' })
  store.queuePaused = Boolean(data.queue_paused)
  pushToast(store.queuePaused ? '队列已暂停：只停止新调度' : '队列已恢复', 'info')
}

function scheduleJobRefresh(): void {
  if (wsRefreshTimer !== null) return
  wsRefreshTimer = window.setTimeout(async () => {
    wsRefreshTimer = null
    try {
      await loadJobs()
      if (store.selectedAssetId) await loadAsset(store.selectedAssetId)
    } catch {
      // Reconnect flow will refresh again.
    }
  }, 180)
}

export function connectEventStream(): void {
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return
  const generation = ++wsConnectionGeneration
  buildWebSocketUrl(store.wsLastEventId)
    .then((url) => {
      if (generation !== wsConnectionGeneration) return
      const socket = new WebSocket(url)
      ws = socket
      markWebSocketOpened()
      socket.onopen = () => {
        store.wsConnected = true
      }
      socket.onmessage = (message) => {
        try {
          const payload = JSON.parse(String(message.data))
          if (payload.type === 'job_event' && payload.event) {
            const event = payload.event as JobEvent
            store.latestEvent = event
            store.wsLastEventId = Math.max(store.wsLastEventId, Number(payload.after_id ?? event.id ?? 0))
            for (const listener of jobListeners) listener(event)
            scheduleJobRefresh()
          }
        } catch {
          // Ignore malformed non-event heartbeat frames.
        }
      }
      socket.onclose = () => {
        if (generation !== wsConnectionGeneration) return
        markWebSocketClosed()
        store.wsConnected = false
        ws = null
        wsReconnectTimer = window.setTimeout(() => connectEventStream(), 1800)
      }
      socket.onerror = () => {
        store.wsConnected = false
      }
    })
    .catch(() => {
      store.wsConnected = false
      wsReconnectTimer = window.setTimeout(() => connectEventStream(), 2500)
    })
}

export function disconnectEventStream(): void {
  wsConnectionGeneration += 1
  if (wsReconnectTimer !== null) window.clearTimeout(wsReconnectTimer)
  wsReconnectTimer = null
  if (ws) {
    ws.onclose = null
    ws.close()
    ws = null
    markWebSocketClosed()
  }
  store.wsConnected = false
}

function readStoredUiState(): void {
  try {
    const savedRoutes = localStorage.getItem('was-asset-routes')
    if (savedRoutes) {
      const parsedRoutes = JSON.parse(savedRoutes)
      if (parsedRoutes && typeof parsedRoutes === 'object') store.assetRouteMemory = parsedRoutes as Record<string, string>
    }
  } catch {
    // ignore stale route memory
  }
  try {
    const savedSelection = localStorage.getItem('was-selected-asset')
    if (savedSelection) store.selectedAssetId = savedSelection
  } catch {
    // ignore stale selection
  }
  try {
    const savedBatch = localStorage.getItem('was-batch-selection')
    if (savedBatch) {
      const parsed = JSON.parse(savedBatch)
      if (Array.isArray(parsed)) store.batchSelectionIds = parsed.filter((x) => typeof x === 'string')
    }
    store.activeBatchId = localStorage.getItem('was-active-batch') || ''
  } catch {
    // ignore stale local batch selection
  }
  try {
    const savedTabs = localStorage.getItem('was-open-assets')
    if (savedTabs) {
      const ids = JSON.parse(savedTabs)
      if (Array.isArray(ids)) store.openAssetIds = [...new Set(ids.filter((x): x is string => typeof x === 'string'))]
    }
  } catch {
    // ignore stale local UI state
  }
}

export async function initializeStore(): Promise<void> {
  if (initializeInFlight) return initializeInFlight
  if (store.booted && !store.bootError && !store.loading) return

  const run = (async () => {
    store.loading = true
    store.bootError = ''
    if (!store.booted) readStoredUiState()
    try {
      await Promise.all([resolveConnection(), loadEnvironment(), loadLibrary(), loadSettings(), loadQueueState()])
      await Promise.all([loadAssets(), loadJobs()])
      store.booted = true
      connectEventStream()
    } catch (error) {
      store.bootError = error instanceof Error ? error.message : String(error)
      store.booted = true
    } finally {
      store.loading = false
    }
  })()
  initializeInFlight = run
  try {
    await run
  } finally {
    if (initializeInFlight === run) initializeInFlight = null
  }
}

export function invalidateAssetBlob(asset: AssetRecord | null = store.selectedAsset): void {
  if (!asset) return
  const version = latestVersion(asset)
  if (version?.glb_url) invalidateBlobUrl(version.glb_url)
}
