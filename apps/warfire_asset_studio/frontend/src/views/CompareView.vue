<script setup lang="ts">
import { computed, nextTick, onActivated, onBeforeUnmount, onDeactivated, onMounted, reactive, ref, watch } from 'vue'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import ModelSubnav from '../components/ModelSubnav.vue'
import { loadAssets, loadLibrary, pushToast, setStatusLeft, store } from '../store'
import type { AssetRecord, VersionRecord } from '../types'

type CompareSlot = 'A' | 'B' | 'C' | 'D'
type WindowCount = 2 | 4
type PerfStatus = 'idle' | 'warmup' | 'sampling' | 'ok' | 'slow' | 'degraded' | 'paused' | 'paused-hidden' | 'paused-offscreen' | 'unavailable'

interface SlotSelection {
  assetId: string
  versionId: string
  direction: string
}

interface PlaybackState {
  clip: string
  time: number
  playing: boolean
  speed: number
}

interface PaneInfo {
  slot: CompareSlot
  asset: AssetRecord | null
  version: VersionRecord | null
  url: string | null
  clips: string[]
  height: number
  missing: boolean
  direction: string
}

interface SavedCompareGroup {
  name: string
  a: string
  b: string
  c?: string
  d?: string
  versionA?: string
  versionB?: string
  versionC?: string
  versionD?: string
  windowCount?: WindowCount
  savedAt: string
}

interface CapabilityInfo {
  checked: boolean
  webgl: boolean
  gpuRenderer: string | null
  maxTextureSize: number | null
  deviceMemoryGb: number | null
  hardwareConcurrency: number | null
  pixelRatio: number | null
}

const SLOT_LIST: readonly CompareSlot[] = ['A', 'B', 'C', 'D']
const TWO_SLOTS: readonly CompareSlot[] = ['A', 'B']
const DIRECTIONS = [
  { value: 'N', label: '北 N' }, { value: 'NE', label: '东北 NE' }, { value: 'E', label: '东 E' }, { value: 'SE', label: '东南 SE' },
  { value: 'S', label: '南 S' }, { value: 'SW', label: '西南 SW' }, { value: 'W', label: '西 W' }, { value: 'NW', label: '西北 NW' },
]
const DIRECTION_YAWS: Record<string, number> = { N: 0, NE: Math.PI / 4, E: Math.PI / 2, SE: (3 * Math.PI) / 4, S: Math.PI, SW: (-3 * Math.PI) / 4, W: -Math.PI / 2, NW: -Math.PI / 4 }

// 四窗性能采样参数：每个窗口 1.2 秒，连续 2 个窗口超过 50ms（<20fps）才自动降级。
const PERF_WARMUP_MS = 500
const PERF_SAMPLE_WINDOW_MS = 1200
const PERF_SLOW_FRAME_MS = 50
const PERF_SLOW_WINDOWS_REQUIRED = 2
const PERF_WARMUP_SECONDS = (PERF_WARMUP_MS / 1000).toFixed(1)
const PERF_SAMPLE_SECONDS = (PERF_SAMPLE_WINDOW_MS / 1000).toFixed(1)
const PERF_SLOW_FPS = Math.round(1000 / PERF_SLOW_FRAME_MS)
const CAPABILITY_MIN_TEXTURE_SIZE = 4096
const CAPABILITY_MIN_DEVICE_MEMORY_GB = 2

const assets = computed(() => store.assets)
const selection = reactive<Record<CompareSlot, SlotSelection>>({
  A: { assetId: '', versionId: '', direction: 'SE' },
  B: { assetId: '', versionId: '', direction: 'SE' },
  C: { assetId: '', versionId: '', direction: 'SE' },
  D: { assetId: '', versionId: '', direction: 'SE' },
})
const focusedSlot = ref<CompareSlot>('A')
const windowCount = ref<WindowCount>(2)
const fourDegradedReason = ref('')
const syncView = ref(true)
const syncPlay = ref(true)
const showGrid = ref(true)
const showSkeleton = ref(true)
const unifyScale = ref(false)
const direction = ref('SE')
const cameraDistance = ref(0)
const cameraYaw = ref<number | null>(null)
const cameraElevation = ref<number | null>(null)
const sharedPlayback = reactive<PlaybackState>({ clip: '', time: 0, playing: false, speed: 1 })
const panePlayback = reactive<Record<CompareSlot, PlaybackState>>({
  A: { clip: '', time: 0, playing: false, speed: 1 },
  B: { clip: '', time: 0, playing: false, speed: 1 },
  C: { clip: '', time: 0, playing: false, speed: 1 },
  D: { clip: '', time: 0, playing: false, speed: 1 },
})
const savedGroups = ref<SavedCompareGroup[]>([])
const perfStatus = ref<PerfStatus>('idle')
const perfAverageMs = ref<number | null>(null)
const perfSampleFrames = ref(0)
const perfCompletedWindows = ref(0)
const perfSlowStreak = ref(0)
const capability = reactive<CapabilityInfo>({
  checked: false,
  webgl: false,
  gpuRenderer: null,
  maxTextureSize: null,
  deviceMemoryGb: null,
  hardwareConcurrency: null,
  pixelRatio: null,
})

let capabilityChecked = false
let perfRunToken = 0
let perfRafId = 0
let viewportCheckRaf = 0
let viewActive = true
const paneElements = new Map<CompareSlot, HTMLElement>()

function setPaneElement(slot: CompareSlot, element: unknown): void {
  if (element instanceof HTMLElement) paneElements.set(slot, element)
  else paneElements.delete(slot)
}

function effectiveClipFor(slot: CompareSlot): string {
  return syncPlay.value ? sharedPlayback.clip : panePlayback[slot].clip
}

function effectiveTimeFor(slot: CompareSlot): number {
  return syncPlay.value ? sharedPlayback.time : panePlayback[slot].time
}

function effectivePlayingFor(slot: CompareSlot): boolean {
  return syncPlay.value ? sharedPlayback.playing : panePlayback[slot].playing
}

function effectiveSpeedFor(slot: CompareSlot): number {
  return syncPlay.value ? sharedPlayback.speed : panePlayback[slot].speed
}

function pickVersion(asset: AssetRecord | null, version: string): VersionRecord | null {
  if (!asset) return null
  if (version && asset.versions?.length) return asset.versions.find((item) => item.version === version) || asset.latest || asset.versions[0]
  return asset.latest || asset.versions?.[0] || null
}

function clipsOf(version: VersionRecord | null): string[] {
  if (!version) return []
  const fromManifest = version.manifest?.actions
  if (Array.isArray(fromManifest) && fromManifest.length) return fromManifest.map(String)
  return version.inspection?.animations?.names || []
}

function durationOf(version: VersionRecord | null, clip: string): number {
  if (!version || !clip) return 1
  const manifestActions = (version.manifest as any)?.animations
  if (Array.isArray(manifestActions)) {
    const match = manifestActions.find((item: any) => item?.name === clip)
    if (match?.duration_seconds) return Number(match.duration_seconds)
  }
  const detail = (version.inspection?.animations as any)?.items?.find((item: any) => item?.name === clip)
  return Number(detail?.duration_seconds) || 1
}

function boundsOf(version: VersionRecord | null): { height?: number } {
  const inspection = version?.inspection as any
  const manifestInspection = (version?.manifest as any)?.inspection
  return inspection?.bounds || manifestInspection?.bounds || {}
}

const paneMap = computed<Record<CompareSlot, PaneInfo>>(() => {
  const result = {} as Record<CompareSlot, PaneInfo>
  for (const slot of SLOT_LIST) {
    const current = selection[slot]
    const asset = assets.value.find((item) => item.id === current.assetId) || null
    const version = pickVersion(asset, current.versionId)
    const clips = clipsOf(version)
    const clip = effectiveClipFor(slot)
    result[slot] = {
      slot,
      asset,
      version,
      url: version?.glb_url || null,
      clips,
      height: Math.max(0.1, Number(boundsOf(version).height) || 1),
      missing: Boolean(clip && !clips.includes(clip)),
      direction: syncView.value ? direction.value : current.direction,
    }
  }
  return result
})

const visibleSlots = computed<CompareSlot[]>(() => windowCount.value === 4 ? ['A', 'B', 'C', 'D'] : ['A', 'B'])
const activePanes = computed(() => visibleSlots.value.map((slot) => paneMap.value[slot]))
const activeAssetPanes = computed(() => activePanes.value.filter((pane) => Boolean(pane.asset)))
const loadedActivePanes = computed(() => activePanes.value.filter((pane) => Boolean(pane.version && pane.url)))
const focusedPane = computed(() => paneMap.value[focusedSlot.value])
const canSaveGroup = computed(() => Boolean(paneMap.value.A.asset && paneMap.value.B.asset))
const canTogglePlayback = computed(() => loadedActivePanes.value.length > 0)

const commonClips = computed(() => {
  const sources = loadedActivePanes.value.filter((pane) => pane.clips.length > 0)
  if (!sources.length) return []
  return sources[0].clips.filter((name) => sources.slice(1).every((pane) => pane.clips.includes(name)))
})

function firstActiveClip(): string {
  return loadedActivePanes.value.find((pane) => pane.clips.length > 0)?.clips[0] || ''
}

const activeClipChoices = computed<Array<{ value: string; label: string }>>(() => {
  const base = syncPlay.value ? commonClips.value : focusedPane.value.clips
  const current = effectiveClipFor(focusedSlot.value)
  const choices = base.map((clip) => ({ value: clip, label: clip }))
  if (current && !base.includes(current)) {
    choices.unshift({
      value: current,
      label: syncPlay.value ? `${current}（当前·部分窗缺失）` : `${current}（当前窗缺失）`,
    })
  }
  return choices
})

const syncMaxDuration = computed(() => {
  if (!loadedActivePanes.value.length) return 1
  return Math.max(0.1, ...loadedActivePanes.value.map((pane) => durationOf(pane.version, sharedPlayback.clip)))
})

const focusedMaxDuration = computed(() => {
  const pane = focusedPane.value
  const clip = panePlayback[focusedSlot.value].clip
  return Math.max(0.1, durationOf(pane.version, clip))
})

const timelineMaxDuration = computed(() => syncPlay.value ? syncMaxDuration.value : focusedMaxDuration.value)

const activeClip = computed<string>({
  get: () => syncPlay.value ? sharedPlayback.clip : panePlayback[focusedSlot.value].clip,
  set: (value) => {
    if (syncPlay.value) {
      sharedPlayback.clip = value
      sharedPlayback.time = 0
    } else {
      panePlayback[focusedSlot.value].clip = value
      panePlayback[focusedSlot.value].time = 0
    }
  },
})

const activeTime = computed<number>({
  get: () => syncPlay.value ? sharedPlayback.time : panePlayback[focusedSlot.value].time,
  set: (value) => {
    const clamped = Math.max(0, Math.min(Number(value) || 0, timelineMaxDuration.value))
    if (syncPlay.value) sharedPlayback.time = clamped
    else panePlayback[focusedSlot.value].time = clamped
  },
})

const activePlaying = computed<boolean>({
  get: () => syncPlay.value ? sharedPlayback.playing : panePlayback[focusedSlot.value].playing,
  set: (value) => {
    if (syncPlay.value) sharedPlayback.playing = value
    else panePlayback[focusedSlot.value].playing = value
  },
})

const activeSpeed = computed<number>({
  get: () => syncPlay.value ? sharedPlayback.speed : panePlayback[focusedSlot.value].speed,
  set: (value) => {
    const next = Number(value) || 1
    if (syncPlay.value) sharedPlayback.speed = next
    else panePlayback[focusedSlot.value].speed = next
  },
})

const maxActiveHeight = computed(() => {
  if (!loadedActivePanes.value.length) return 1
  return Math.max(0.1, ...loadedActivePanes.value.map((pane) => pane.height))
})

const realScaleDistance = computed(() => Math.max(2.5, maxActiveHeight.value * 4.2))
const heightSummary = computed(() => activePanes.value.map((pane) => `${pane.slot} ${pane.height.toFixed(2)}m`).join(' · '))

const capabilityWarnings = computed<string[]>(() => {
  const warnings: string[] = []
  if (capability.deviceMemoryGb !== null && capability.deviceMemoryGb <= CAPABILITY_MIN_DEVICE_MEMORY_GB) {
    warnings.push(`浏览器设备内存提示 ${capability.deviceMemoryGb}GB（≤${CAPABILITY_MIN_DEVICE_MEMORY_GB}GB）`)
  }
  if (capability.maxTextureSize !== null && capability.maxTextureSize < CAPABILITY_MIN_TEXTURE_SIZE) {
    warnings.push(`WebGL 最大纹理 ${capability.maxTextureSize}px（<${CAPABILITY_MIN_TEXTURE_SIZE}px）`)
  }
  if (capability.gpuRenderer && /swiftshader|llvmpipe|software/i.test(capability.gpuRenderer)) {
    warnings.push('检测到软件 WebGL 渲染器')
  }
  return warnings
})

const blockingCapabilityReason = computed(() => {
  const reasons: string[] = []
  if (capability.deviceMemoryGb !== null && capability.deviceMemoryGb <= CAPABILITY_MIN_DEVICE_MEMORY_GB) {
    reasons.push(`浏览器设备内存提示 ${capability.deviceMemoryGb}GB ≤ ${CAPABILITY_MIN_DEVICE_MEMORY_GB}GB`)
  }
  if (capability.maxTextureSize !== null && capability.maxTextureSize < CAPABILITY_MIN_TEXTURE_SIZE) {
    reasons.push(`WebGL 最大纹理 ${capability.maxTextureSize}px < ${CAPABILITY_MIN_TEXTURE_SIZE}px`)
  }
  return reasons.join('；')
})

const capabilitySummary = computed(() => {
  if (!capability.checked) return '尚未检测'
  const parts: string[] = []
  if (!capability.webgl) parts.push('WebGL 能力未提供（未测）')
  else {
    if (capability.pixelRatio !== null) parts.push(`像素比 ${capability.pixelRatio}`)
    if (capability.gpuRenderer) parts.push(`渲染器 ${capability.gpuRenderer}`)
    if (capability.maxTextureSize !== null) parts.push(`最大纹理 ${capability.maxTextureSize}px`)
  }
  if (capability.deviceMemoryGb !== null) parts.push(`浏览器设备内存提示 ${capability.deviceMemoryGb}GB`)
  else parts.push('设备内存未提供（未测）')
  if (capability.hardwareConcurrency !== null) parts.push(`${capability.hardwareConcurrency} 逻辑核`)
  parts.push('显存：浏览器未提供（未测）')
  return parts.join(' · ')
})

const perfCompactText = computed(() => {
  if (fourDegradedReason.value) return '四窗性能降级'
  if (windowCount.value === 2) return '双窗'
  if (perfStatus.value === 'unavailable') return '性能未测'
  if (perfStatus.value === 'paused' || perfStatus.value === 'paused-hidden' || perfStatus.value === 'paused-offscreen') return '四窗采样暂停'
  if (perfAverageMs.value !== null) return `四窗 ${perfAverageMs.value.toFixed(1)} ms`
  return '四窗采样中'
})

const perfDetailText = computed(() => {
  const average = perfAverageMs.value
  const averageText = average !== null
    ? `平均帧耗时 ${average.toFixed(1)} ms（约 ${(1000 / Math.max(average, 0.01)).toFixed(1)} fps）`
    : ''
  switch (perfStatus.value) {
    case 'unavailable':
      return '未测：当前环境不支持真实 requestAnimationFrame 帧采样'
    case 'paused-hidden':
      return '已暂停：标签页不可见，隐藏期间的帧间隔不计入采样'
    case 'paused':
      return '已暂停：当前页面不在活动标签，恢复后重新预热采样'
    case 'paused-offscreen':
      return '已暂停：存在离屏或不可见的活跃窗，隐藏期间的帧间隔不计入采样'
    case 'warmup':
      return `四窗已开启，真实 rAF 采样预热中${averageText ? `；上次${averageText}` : ''}`
    case 'sampling':
      return `真实 rAF 采样中，已完成 ${perfCompletedWindows.value} 个窗口${averageText ? `；最近${averageText}` : ''}`
    case 'slow':
      return `性能告警：连续 ${perfSlowStreak.value}/${PERF_SLOW_WINDOWS_REQUIRED} 个窗口超过 ${PERF_SLOW_FRAME_MS} ms；${averageText}`
    case 'ok':
      return `四窗性能正常：${averageText}（${perfSampleFrames.value} 帧样本）`
    case 'degraded':
      return `已自动降级为双窗${averageText ? `：最近${averageText}` : ''}；C/D 选择已保留`
    default:
      return windowCount.value === 4 ? '四窗待采样' : '当前双窗；切换到四窗后启动真实 rAF 帧采样'
  }
})

const perfTone = computed(() => {
  if (perfStatus.value === 'degraded' || perfStatus.value === 'slow') return 'is-warn'
  if (perfStatus.value === 'ok') return 'is-ok'
  if (perfStatus.value === 'unavailable' || perfStatus.value === 'idle' || perfStatus.value === 'paused' || perfStatus.value === 'paused-hidden' || perfStatus.value === 'paused-offscreen') return 'is-muted'
  return 'is-info'
})

function syncDirectionToCamera(): void {
  if (!syncView.value) return
  cameraYaw.value = DIRECTION_YAWS[direction.value] ?? DIRECTION_YAWS.SE
  cameraElevation.value = 0.28
}

function onCamera(state: { yaw: number; elevation: number; distance: number; target: number[] }): void {
  if (!syncView.value) return
  cameraYaw.value = state.yaw
  cameraElevation.value = state.elevation
  if (Number.isFinite(state.distance) && Math.abs(cameraDistance.value - state.distance) > 0.01) cameraDistance.value = state.distance
}

function focusPane(slot: CompareSlot, focusDom = false): void {
  if (!visibleSlots.value.includes(slot)) return
  focusedSlot.value = slot
  if (!focusDom) return
  void nextTick(() => {
    const element = paneElements.get(slot)
    if (element?.isConnected) element.focus({ preventScroll: true })
  })
}

function onPaneKeydown(event: KeyboardEvent, slot: CompareSlot): void {
  if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return
  if (event.target !== event.currentTarget) return
  const visible = visibleSlots.value
  const index = visible.indexOf(slot)
  if (index < 0) return
  const columns = 2
  const rows = Math.ceil(visible.length / columns)
  let targetIndex = index
  if (event.key === 'ArrowRight') {
    const rowStart = Math.floor(index / columns) * columns
    const rowEnd = Math.min(visible.length - 1, rowStart + columns - 1)
    targetIndex = index >= rowEnd ? rowStart : index + 1
  } else if (event.key === 'ArrowLeft') {
    const rowStart = Math.floor(index / columns) * columns
    targetIndex = index <= rowStart ? Math.min(visible.length - 1, rowStart + columns - 1) : index - 1
  } else if (event.key === 'ArrowDown') {
    const below = index + columns
    targetIndex = below < visible.length ? below : index % columns
  } else if (event.key === 'ArrowUp') {
    const above = index - columns
    if (above >= 0) targetIndex = above
    else {
      const bottom = index + (rows - 1) * columns
      targetIndex = bottom < visible.length ? bottom : index
    }
  } else if (event.key === 'Home') {
    targetIndex = 0
  } else if (event.key === 'End') {
    targetIndex = visible.length - 1
  } else {
    return
  }
  event.preventDefault()
  const targetSlot = visible[targetIndex]
  if (targetSlot) focusPane(targetSlot, true)
}

function resetSlotPlayback(slot: CompareSlot): void {
  if (syncPlay.value) {
    sharedPlayback.time = 0
    sharedPlayback.playing = false
  } else {
    panePlayback[slot].time = 0
    panePlayback[slot].playing = false
  }
}

function ensureClipAfterAssetChange(slot: CompareSlot): void {
  if (syncPlay.value) {
    if (!commonClips.value.includes(sharedPlayback.clip)) {
      sharedPlayback.clip = commonClips.value[0] || firstActiveClip()
    }
    return
  }
  const pane = paneMap.value[slot]
  if (!pane.clips.includes(panePlayback[slot].clip)) {
    panePlayback[slot].clip = pane.clips[0] || ''
  }
}

function ensureClipAfterVersionChange(slot: CompareSlot): void {
  if (syncPlay.value) {
    if (!sharedPlayback.clip) sharedPlayback.clip = commonClips.value[0] || firstActiveClip()
    return
  }
  if (!panePlayback[slot].clip) panePlayback[slot].clip = paneMap.value[slot].clips[0] || ''
}

function onPickAsset(slot: CompareSlot): void {
  const asset = assets.value.find((item) => item.id === selection[slot].assetId) || null
  selection[slot].versionId = asset?.latest?.version || asset?.versions?.[0]?.version || ''
  resetSlotPlayback(slot)
  ensureClipAfterAssetChange(slot)
}

function onPickVersion(slot: CompareSlot): void {
  resetSlotPlayback(slot)
  ensureClipAfterVersionChange(slot)
}

function onTime(slot: CompareSlot, value: number): void {
  if (!visibleSlots.value.includes(slot)) return
  const numeric = Number(value) || 0
  if (syncPlay.value) {
    sharedPlayback.time = Math.max(0, Math.min(numeric, syncMaxDuration.value))
    return
  }
  const max = Math.max(0.1, durationOf(paneMap.value[slot].version, panePlayback[slot].clip))
  panePlayback[slot].time = Math.max(0, Math.min(numeric, max))
}

function togglePlay(): void {
  if (!canTogglePlayback.value) return
  if (!activePlaying.value && activeTime.value >= timelineMaxDuration.value - 0.01) activeTime.value = 0
  activePlaying.value = !activePlaying.value
}

function resetTime(): void {
  activePlaying.value = false
  activeTime.value = 0
}

function ensureFocusedSlotVisible(): void {
  if (!visibleSlots.value.includes(focusedSlot.value)) focusedSlot.value = 'A'
}

function inspectCapabilities(): void {
  if (capabilityChecked || typeof window === 'undefined') return
  capabilityChecked = true
  capability.checked = true
  capability.pixelRatio = Number(window.devicePixelRatio) || null
  const nav = navigator as Navigator & { deviceMemory?: number }
  capability.hardwareConcurrency = Number.isFinite(navigator.hardwareConcurrency) && navigator.hardwareConcurrency > 0
    ? navigator.hardwareConcurrency
    : null
  if (typeof nav.deviceMemory === 'number' && Number.isFinite(nav.deviceMemory)) capability.deviceMemoryGb = nav.deviceMemory
  try {
    const canvas = document.createElement('canvas')
    let gl: WebGLRenderingContext | WebGL2RenderingContext | null = null
    try {
      gl = canvas.getContext('webgl2') as WebGL2RenderingContext | null
    } catch { /* try webgl1 below */ }
    if (!gl) {
      try {
        gl = canvas.getContext('webgl') as WebGLRenderingContext | null
      } catch { /* leave capability unavailable */ }
    }
    if (gl) {
      capability.webgl = true
      const textureSize = Number(gl.getParameter(gl.MAX_TEXTURE_SIZE))
      capability.maxTextureSize = Number.isFinite(textureSize) && textureSize > 0 ? textureSize : null
      const debugInfo = gl.getExtension('WEBGL_debug_renderer_info')
      const renderer = debugInfo
        ? gl.getParameter(debugInfo.UNMASKED_RENDERER_WEBGL)
        : gl.getParameter(gl.RENDERER)
      capability.gpuRenderer = renderer ? String(renderer).trim().slice(0, 140) : null
      const loseContext = gl.getExtension('WEBGL_lose_context')
      if (loseContext) loseContext.loseContext()
    }
  } catch {
    capability.webgl = false
  }
}

function allActivePanesVisible(): boolean {
  if (typeof document === 'undefined' || !viewActive || windowCount.value !== 4 || document.hidden) return false
  const slots = visibleSlots.value
  const panes = slots.map((slot) => document.querySelector<HTMLElement>(`.compare-pane[data-slot="${slot}"]`))
  if (panes.some((pane) => !pane)) return false
  return (panes as HTMLElement[]).every((pane) => {
    const style = window.getComputedStyle(pane)
    if (style.display === 'none' || style.visibility === 'hidden' || style.visibility === 'collapse' || pane.hidden) return false
    const rect = pane.getBoundingClientRect()
    return rect.width > 0 && rect.height > 0 && rect.bottom > 0 && rect.right > 0 && rect.top < window.innerHeight && rect.left < window.innerWidth
  })
}

function scheduleViewportCheck(): void {
  if (viewportCheckRaf || typeof window === 'undefined' || typeof window.requestAnimationFrame !== 'function') return
  viewportCheckRaf = window.requestAnimationFrame(() => {
    viewportCheckRaf = 0
    if (!viewActive || windowCount.value !== 4) return
    if (typeof document !== 'undefined' && document.hidden) {
      stopPerformanceSampling()
      perfStatus.value = 'paused-hidden'
      return
    }
    if (allActivePanesVisible()) {
      if (perfStatus.value === 'paused-offscreen' || perfStatus.value === 'paused') {
        startPerformanceSampling(false)
      }
      return
    }
    if (perfRafId) {
      stopPerformanceSampling()
      perfStatus.value = 'paused-offscreen'
    }
  })
}

function rafAvailable(): boolean {
  return typeof window !== 'undefined'
    && typeof window.requestAnimationFrame === 'function'
    && typeof window.cancelAnimationFrame === 'function'
    && typeof performance !== 'undefined'
}

function stopPerformanceSampling(): void {
  perfRunToken += 1
  if (perfRafId) {
    if (typeof window !== 'undefined' && typeof window.cancelAnimationFrame === 'function') {
      window.cancelAnimationFrame(perfRafId)
    }
    perfRafId = 0
  }
}

function startPerformanceSampling(resetStats = true): void {
  stopPerformanceSampling()
  if (windowCount.value !== 4) return
  if (!viewActive) {
    perfStatus.value = 'paused'
    return
  }
  if (typeof document !== 'undefined' && document.hidden) {
    perfStatus.value = 'paused-hidden'
    return
  }
  if (!allActivePanesVisible()) {
    perfStatus.value = 'paused-offscreen'
    return
  }
  if (!rafAvailable()) {
    perfStatus.value = 'unavailable'
    return
  }
  if (resetStats) {
    perfAverageMs.value = null
    perfSampleFrames.value = 0
    perfCompletedWindows.value = 0
  }
  perfSlowStreak.value = 0
  perfStatus.value = 'warmup'
  const token = perfRunToken
  const warmupUntil = performance.now() + PERF_WARMUP_MS
  let previousFrame = 0
  let windowStartedAt = 0
  let windowDeltas: number[] = []

  const tick = (now: number): void => {
    if (token !== perfRunToken || windowCount.value !== 4 || !viewActive) return
    if (typeof document !== 'undefined' && document.hidden) {
      stopPerformanceSampling()
      perfStatus.value = 'paused-hidden'
      return
    }
    if (!allActivePanesVisible()) {
      stopPerformanceSampling()
      perfStatus.value = 'paused-offscreen'
      return
    }
    if (previousFrame > 0) {
      const delta = now - previousFrame
      if (Number.isFinite(delta) && delta > 0 && now >= warmupUntil) {
        if (windowStartedAt === 0) windowStartedAt = now
        windowDeltas.push(delta)
      }
    }
    previousFrame = now
    if (now >= warmupUntil) {
      if (perfStatus.value === 'warmup') perfStatus.value = 'sampling'
      if (windowStartedAt > 0 && now - windowStartedAt >= PERF_SAMPLE_WINDOW_MS && windowDeltas.length > 0) {
        const average = windowDeltas.reduce((sum, value) => sum + value, 0) / windowDeltas.length
        perfAverageMs.value = average
        perfSampleFrames.value = windowDeltas.length
        perfCompletedWindows.value += 1
        if (average > PERF_SLOW_FRAME_MS) {
          perfSlowStreak.value += 1
          perfStatus.value = 'slow'
        } else {
          perfSlowStreak.value = 0
          perfStatus.value = 'ok'
        }
        if (perfSlowStreak.value >= PERF_SLOW_WINDOWS_REQUIRED) {
          const fps = average > 0 ? 1000 / average : 0
          degradeFourWindows(
            `连续 ${PERF_SLOW_WINDOWS_REQUIRED} 个 ${PERF_SAMPLE_SECONDS} 秒采样窗口平均帧耗时超过 ${PERF_SLOW_FRAME_MS} ms（最近 ${average.toFixed(1)} ms，约 ${fps.toFixed(1)} fps）`,
          )
          return
        }
        windowDeltas = []
        windowStartedAt = 0
      }
    }
    perfRafId = window.requestAnimationFrame(tick)
  }
  perfRafId = window.requestAnimationFrame(tick)
}

function degradeFourWindows(reason: string): void {
  if (windowCount.value !== 4) return
  stopPerformanceSampling()
  fourDegradedReason.value = reason
  perfStatus.value = 'degraded'
  windowCount.value = 2
  ensureFocusedSlotVisible()
  pushToast('四窗性能不足，已自动降级为双窗，C/D 选择已保留', 'warning')
  setStatusLeft('多模型对比 · 四窗已自动降级为双窗（保留 C/D 选择，不改变任何导出规格）')
}

async function setWindowMode(mode: WindowCount): Promise<void> {
  if (mode === 2) {
    stopPerformanceSampling()
    fourDegradedReason.value = ''
    perfStatus.value = 'idle'
    windowCount.value = 2
    ensureFocusedSlotVisible()
    setStatusLeft('多模型对比 · 双真实 Three.js 视口与共享时间轴')
    return
  }
  inspectCapabilities()
  stopPerformanceSampling()
  fourDegradedReason.value = ''
  windowCount.value = 4
  ensureFocusedSlotVisible()
  if (blockingCapabilityReason.value) {
    degradeFourWindows(`设备能力告警：${blockingCapabilityReason.value}`)
    return
  }
  await nextTick()
  if (windowCount.value !== 4) return
  startPerformanceSampling(true)
  setStatusLeft('多模型对比 · 四真实 Three.js 视口（真实 rAF 性能监控中）')
}

function restoreFourWindows(): void {
  void setWindowMode(4)
}

function handleVisibilityChange(): void {
  if (typeof document === 'undefined') return
  if (document.hidden) {
    stopPerformanceSampling()
    if (windowCount.value === 4) perfStatus.value = 'paused-hidden'
    return
  }
  if (viewActive && windowCount.value === 4) {
    if (allActivePanesVisible()) startPerformanceSampling(false)
    else perfStatus.value = 'paused-offscreen'
  }
}

function normalizeSavedGroup(value: unknown): SavedCompareGroup | null {
  if (!value || typeof value !== 'object') return null
  const item = value as Record<string, unknown>
  if (typeof item.a !== 'string' || typeof item.b !== 'string') return null
  const optionalString = (key: string): string | undefined => typeof item[key] === 'string' ? item[key] as string : undefined
  return {
    name: typeof item.name === 'string' ? item.name : '已保存对比组',
    a: item.a,
    b: item.b,
    c: optionalString('c'),
    d: optionalString('d'),
    versionA: optionalString('versionA'),
    versionB: optionalString('versionB'),
    versionC: optionalString('versionC'),
    versionD: optionalString('versionD'),
    windowCount: item.windowCount === 4 ? 4 : (item.windowCount === 2 ? 2 : undefined),
    savedAt: typeof item.savedAt === 'string' ? item.savedAt : '',
  }
}

function saveGroup(): void {
  if (!canSaveGroup.value) return
  const activeNames = activePanes.value
    .filter((pane) => pane.asset)
    .map((pane) => pane.asset?.name || pane.slot)
  const group: SavedCompareGroup = {
    name: activeNames.length ? activeNames.join(' vs ') : '对比组',
    a: selection.A.assetId,
    b: selection.B.assetId,
    c: selection.C.assetId || undefined,
    d: selection.D.assetId || undefined,
    versionA: selection.A.versionId || undefined,
    versionB: selection.B.versionId || undefined,
    versionC: selection.C.versionId || undefined,
    versionD: selection.D.versionId || undefined,
    windowCount: windowCount.value,
    savedAt: new Date().toISOString(),
  }
  const groups = [...savedGroups.value.filter((item) => !(item.a === group.a && item.b === group.b)), group].slice(0, 8)
  savedGroups.value = groups
  localStorage.setItem('was-compare-groups', JSON.stringify(groups))
  pushToast('对比组已保存在本机', 'success')
}

function loadSavedGroup(): void {
  const group = savedGroups.value[0]
  if (!group) return
  const assetIds: Record<CompareSlot, string> = {
    A: group.a || '',
    B: group.b || '',
    C: group.c || '',
    D: group.d || '',
  }
  const versionIds: Record<CompareSlot, string> = {
    A: group.versionA || '',
    B: group.versionB || '',
    C: group.versionC || '',
    D: group.versionD || '',
  }
  for (const slot of SLOT_LIST) {
    const assetId = assets.value.some((item) => item.id === assetIds[slot]) ? assetIds[slot] : ''
    selection[slot].assetId = assetId
    const asset = assets.value.find((item) => item.id === assetId) || null
    const requestedVersion = versionIds[slot]
    const exactVersion = requestedVersion && asset?.versions?.some((version) => version.version === requestedVersion)
      ? requestedVersion
      : ''
    selection[slot].versionId = exactVersion || asset?.latest?.version || asset?.versions?.[0]?.version || ''
  }
  sharedPlayback.time = 0
  sharedPlayback.playing = false
  sharedPlayback.speed = 1
  for (const slot of SLOT_LIST) {
    panePlayback[slot].time = 0
    panePlayback[slot].playing = false
    panePlayback[slot].speed = 1
  }
  setWindowMode(group.windowCount === 4 ? 4 : 2)
  sharedPlayback.clip = commonClips.value[0] || firstActiveClip()
  for (const slot of SLOT_LIST) panePlayback[slot].clip = paneMap.value[slot].clips[0] || ''
  pushToast('已载入保存的对比组', 'info')
}

watch(syncPlay, (enabled, previous) => {
  if (enabled === previous) return
  if (!enabled) {
    for (const slot of SLOT_LIST) {
      panePlayback[slot].clip = sharedPlayback.clip
      panePlayback[slot].time = sharedPlayback.time
      panePlayback[slot].playing = sharedPlayback.playing
      panePlayback[slot].speed = sharedPlayback.speed
    }
    return
  }
  const focused = panePlayback[focusedSlot.value]
  const common = commonClips.value
  sharedPlayback.clip = common.includes(focused.clip) ? focused.clip : (common[0] || firstActiveClip() || focused.clip)
  sharedPlayback.playing = focused.playing
  sharedPlayback.speed = focused.speed
  sharedPlayback.time = Math.max(0, Math.min(focused.time, syncMaxDuration.value))
})

watch(syncView, (enabled) => {
  if (enabled) syncDirectionToCamera()
  else {
    cameraYaw.value = null
    cameraElevation.value = null
  }
})

watch(unifyScale, (enabled) => {
  cameraDistance.value = enabled ? realScaleDistance.value : 0
})

watch(realScaleDistance, (distance) => {
  if (unifyScale.value) cameraDistance.value = distance
})

onMounted(async () => {
  viewActive = true
  if (typeof document !== 'undefined') document.addEventListener('visibilitychange', handleVisibilityChange)
  if (typeof window !== 'undefined') {
    window.addEventListener('resize', scheduleViewportCheck)
    window.addEventListener('scroll', scheduleViewportCheck, true)
  }
  inspectCapabilities()
  if (!store.library) await loadLibrary().catch(() => undefined)
  if (!store.assets.length) await loadAssets().catch(() => undefined)
  try {
    const raw = JSON.parse(localStorage.getItem('was-compare-groups') || '[]')
    if (Array.isArray(raw)) {
      savedGroups.value = raw.map(normalizeSavedGroup).filter((item): item is SavedCompareGroup => Boolean(item)).slice(0, 8)
    }
  } catch { /* ignore stale local group */ }
  const defaults: Record<CompareSlot, string> = {
    A: assets.value[0]?.id || '',
    B: assets.value[1]?.id || assets.value[0]?.id || '',
    C: assets.value[2]?.id || assets.value[1]?.id || assets.value[0]?.id || '',
    D: assets.value[3]?.id || assets.value[2]?.id || assets.value[1]?.id || assets.value[0]?.id || '',
  }
  for (const slot of SLOT_LIST) {
    selection[slot].assetId = defaults[slot]
    const asset = assets.value.find((item) => item.id === defaults[slot]) || null
    selection[slot].versionId = asset?.latest?.version || asset?.versions?.[0]?.version || ''
  }
  for (const slot of SLOT_LIST) panePlayback[slot].clip = paneMap.value[slot].clips[0] || ''
  sharedPlayback.clip = commonClips.value[0] || firstActiveClip()
  syncDirectionToCamera()
  setStatusLeft('多模型对比 · 支持双/四窗、A-D 独立选材与共享时间轴')
})

onActivated(() => {
  viewActive = true
  void nextTick().then(() => {
    if (viewActive && windowCount.value === 4) startPerformanceSampling(false)
  })
})

onDeactivated(() => {
  viewActive = false
  stopPerformanceSampling()
  if (windowCount.value === 4) perfStatus.value = 'paused'
})

onBeforeUnmount(() => {
  viewActive = false
  stopPerformanceSampling()
  if (viewportCheckRaf && typeof window !== 'undefined') window.cancelAnimationFrame(viewportCheckRaf)
  viewportCheckRaf = 0
  if (typeof document !== 'undefined') document.removeEventListener('visibilitychange', handleVisibilityChange)
  if (typeof window !== 'undefined') {
    window.removeEventListener('resize', scheduleViewportCheck)
    window.removeEventListener('scroll', scheduleViewportCheck, true)
  }
})
</script>

<template>
  <div class="phase-shell">
    <ModelSubnav />
    <div class="page compare-page" :data-window-count="windowCount">
      <div class="compare-head panel">
        <Icon name="compare" :size="17" />
        <b>{{ windowCount === 4 ? '四窗对比' : '双窗对比' }}</b>
        <span class="small muted">版本精确选择，不改写源模型</span>
        <div class="segmented window-mode-switch" role="group" aria-label="对比窗数量">
          <button type="button" :class="{ active: windowCount === 2 }" :aria-pressed="windowCount === 2" @click="setWindowMode(2)">2 窗</button>
          <button type="button" :class="{ active: windowCount === 4 }" :aria-pressed="windowCount === 4" @click="setWindowMode(4)">4 窗</button>
        </div>
        <span class="spacer" />
        <label class="head-check"><input v-model="syncView" type="checkbox" /> 同步镜头</label>
        <label class="head-check"><input v-model="syncPlay" type="checkbox" /> 同步播放</label>
        <select v-if="syncView" v-model="direction" class="direction-select" aria-label="同步镜头方向" @change="syncDirectionToCamera">
          <option v-for="item in DIRECTIONS" :key="item.value" :value="item.value">{{ item.label }}</option>
        </select>
        <span class="perf-chip" :class="perfTone" :title="perfDetailText">{{ perfCompactText }}</span>
        <button v-if="savedGroups.length" class="btn btn-sm" type="button" @click="loadSavedGroup">载入对比组</button>
      </div>

      <div v-if="fourDegradedReason" class="perf-degraded panel" role="alert" aria-live="polite" data-perf-degraded="true">
        <Icon name="warning" :size="17" />
        <div class="degraded-copy">
          <b>四窗已自动降级为双窗</b>
          <span>{{ fourDegradedReason }}。C/D 选择已保留；仅调整预览窗数量，不改变任何导出规格。</span>
        </div>
        <button class="btn btn-sm btn-primary" type="button" @click="restoreFourWindows">恢复四窗</button>
      </div>

      <div class="compare-layout">
        <section class="compare-main" :class="{ 'is-four': windowCount === 4 }">
          <div
            v-for="pane in activePanes"
            :key="pane.slot"
            :ref="(element) => setPaneElement(pane.slot, element)"
            class="compare-pane panel"
            :class="{ 'is-focused': !syncPlay && focusedSlot === pane.slot }"
            :data-slot="pane.slot"
            :data-focused="focusedSlot === pane.slot ? 'true' : 'false'"
            tabindex="0"
            role="group"
            :aria-label="`对比窗 ${pane.slot}${pane.asset ? `：${pane.asset.name}` : ''}`"
            aria-keyshortcuts="ArrowLeft ArrowRight ArrowUp ArrowDown Home End"
            @pointerdown="focusPane(pane.slot)"
            @focusin="focusPane(pane.slot)"
            @keydown="onPaneKeydown($event, pane.slot)"
          >
            <div class="compare-select">
              <b>{{ pane.slot }}</b>
              <select v-model="selection[pane.slot].assetId" :aria-label="`选择资产 ${pane.slot}`" @change="onPickAsset(pane.slot)">
                <option value="">选择资产 {{ pane.slot }}</option>
                <option v-for="asset in assets" :key="asset.id" :value="asset.id">{{ asset.name }}</option>
              </select>
              <select v-model="selection[pane.slot].versionId" :aria-label="`选择版本 ${pane.slot}`" :disabled="!pane.asset" @change="onPickVersion(pane.slot)">
                <option v-if="!pane.asset" value="">—</option>
                <option v-for="version in pane.asset?.versions || []" :key="version.version" :value="version.version">{{ version.version }} · {{ version.operation }}</option>
              </select>
              <select v-if="!syncView" v-model="selection[pane.slot].direction" :aria-label="`${pane.slot} 视角`">
                <option v-for="item in DIRECTIONS" :key="item.value" :value="item.value">{{ item.value }}</option>
              </select>
              <span v-if="!syncPlay" class="pane-focus-tag" :class="{ active: focusedSlot === pane.slot }" title="聚焦视窗后可用方向键切换焦点窗">{{ focusedSlot === pane.slot ? '当前控制' : '点击控制' }}</span>
            </div>
            <div class="compare-viewer">
              <GlbViewer
                v-if="pane.url"
                :glb-url="pane.url"
                :interactive="true"
                :show-grid="showGrid"
                :show-axes="true"
                :show-skeleton="showSkeleton"
                :clip-name="effectiveClipFor(pane.slot) || null"
                :playing="effectivePlayingFor(pane.slot) && !pane.missing"
                :time="effectiveTimeFor(pane.slot)"
                :loop="true"
                :speed="effectiveSpeedFor(pane.slot)"
                :view-direction="pane.direction"
                :camera-distance="cameraDistance"
                :camera-yaw="syncView ? cameraYaw : null"
                :camera-elevation="syncView ? cameraElevation : null"
                :align-feet="true"
                @camera="onCamera"
                @time="onTime(pane.slot, $event)"
              />
              <div v-else class="empty-state"><div class="empty-icon"><Icon name="model" :size="24" /></div><p>选择资产 {{ pane.slot }} 查看真实模型</p></div>
              <div v-if="pane.missing" class="compare-warning"><Icon name="warning" :size="14" /> {{ pane.slot }} 窗缺少动作「{{ effectiveClipFor(pane.slot) }}」，已停留</div>
            </div>
            <div class="pane-meta">
              <span class="pane-version">{{ pane.version?.version || '—' }} · {{ effectiveClipFor(pane.slot) || '未选动作' }}</span>
              <span class="mono pane-playback">{{ effectiveTimeFor(pane.slot).toFixed(2) }}s · {{ pane.clips.length }} 动作 · {{ pane.asset?.kind || '—' }}</span>
            </div>
          </div>
        </section>

        <aside class="compare-settings panel">
          <div class="panel-head">对比设置</div>
          <div class="panel-body">
            <div class="form-row"><label>脚底对齐</label><select disabled><option>已启用：按各 GLB 最低点对齐脚底</option></select></div>
            <div class="form-row"><label>真实世界比例</label><input v-model="unifyScale" type="checkbox" aria-label="真实世界比例" /></div>
            <div class="form-row"><label>模型高度</label><span class="mono small height-summary">{{ heightSummary }}</span></div>
            <div class="form-row"><label>统一镜头距离</label><input v-model.number="cameraDistance" type="range" min="0" max="20" step="0.25" aria-label="统一镜头距离" /></div>
            <div class="form-row"><label>显示网格</label><input v-model="showGrid" type="checkbox" /></div>
            <div class="form-row"><label>显示骨骼</label><input v-model="showSkeleton" type="checkbox" /></div>
            <div class="divider" />
            <div class="section-title">动作同步</div>
            <div class="form-row">
              <label>动作{{ syncPlay ? '（同步）' : `（${focusedSlot} 窗）` }}</label>
              <select v-model="activeClip" :disabled="!activeClipChoices.length" :aria-label="syncPlay ? '同步动作' : `${focusedSlot} 窗动作`">
                <option v-if="!activeClipChoices.length" value="">{{ syncPlay ? '无共同动作' : '无可用动作' }}</option>
                <option v-for="choice in activeClipChoices" :key="choice.value" :value="choice.value">{{ choice.label }}</option>
              </select>
            </div>
            <div class="form-row">
              <label>播放速度{{ syncPlay ? '' : `（${focusedSlot} 窗）` }}</label>
              <select v-model.number="activeSpeed" aria-label="播放速度">
                <option :value="0.5">0.5×</option>
                <option :value="1">1.0×</option>
                <option :value="1.5">1.5×</option>
                <option :value="2">2.0×</option>
              </select>
            </div>
            <div v-if="!syncPlay" class="phase-banner info compact-banner">
              <Icon name="info" :size="14" /><span>播放已解除同步：点击视窗或窗头，或聚焦视窗后按方向键切换，动作、速度与底部播放条只控制当前 {{ focusedSlot }} 窗。</span>
            </div>
            <div v-if="syncPlay && activeAssetPanes.length >= 2 && !commonClips.length" class="phase-banner warning compact-banner">
              <Icon name="warning" :size="14" /><span>活动窗没有同名动作；缺失动作的窗会停留并提示，可关闭“同步播放”后独立选择动作。</span>
            </div>
            <div class="phase-banner info compact-banner">
              <Icon name="info" :size="14" /><span>脚底对齐与真实比例只影响查看，不写回 GLB；开启真实比例时按活动窗最大高度统一镜头距离，关闭时各窗自动适应大小。</span>
            </div>

            <div class="divider" />
            <div class="section-title">四窗性能</div>
            <div
              class="perf-panel"
              :class="perfTone"
              :data-perf-status="perfStatus"
              :data-perf-average-ms="perfAverageMs !== null ? perfAverageMs.toFixed(2) : ''"
              :data-perf-threshold-ms="PERF_SLOW_FRAME_MS"
              :data-perf-window-ms="PERF_SAMPLE_WINDOW_MS"
              :data-perf-required-windows="PERF_SLOW_WINDOWS_REQUIRED"
            >
              <div class="perf-line"><b>当前状态</b>　{{ perfDetailText }}</div>
              <div class="perf-meta">自动降级阈值：连续 {{ PERF_SLOW_WINDOWS_REQUIRED }} 个 {{ PERF_SAMPLE_SECONDS }}s 窗口平均帧耗时 &gt; {{ PERF_SLOW_FRAME_MS }}ms（约 &lt;{{ PERF_SLOW_FPS }}fps）。</div>
              <div class="perf-meta">采样条件：预热 {{ PERF_WARMUP_SECONDS }}s；document.hidden（标签页隐藏）或离开页面时暂停且不计样本。</div>
              <div class="perf-meta">设备降级阈值：仅在浏览器真实提供时判断——设备内存 ≤{{ CAPABILITY_MIN_DEVICE_MEMORY_GB }}GB 或 WebGL 最大纹理 &lt;{{ CAPABILITY_MIN_TEXTURE_SIZE }}px。</div>
              <div class="perf-meta">设备信息：{{ capabilitySummary }}</div>
              <div v-if="capabilityWarnings.length" class="perf-line is-warn"><b>能力警示</b>　{{ capabilityWarnings.join('；') }}</div>
              <div class="perf-meta">性能降级仅减少预览窗，不降低或修改任何导出规格。</div>
            </div>
          </div>
          <div class="inspector-footer"><button class="btn btn-primary btn-wide btn-lg" type="button" :disabled="!canSaveGroup" @click="saveGroup"><Icon name="save" :size="14" /> 保存对比组</button></div>
        </aside>
      </div>

      <div class="playback-bar panel">
        <button class="btn btn-sm" type="button" :disabled="!canTogglePlayback" @click="togglePlay"><Icon :name="activePlaying ? 'pause' : 'play'" :size="15" /> {{ activePlaying ? '暂停' : '播放' }}</button>
        <button class="btn btn-sm" type="button" :disabled="!canTogglePlayback" @click="resetTime"><Icon name="stop" :size="14" /> 回到 0</button>
        <span class="mono small">{{ activeTime.toFixed(2) }} / {{ timelineMaxDuration.toFixed(2) }}s</span>
        <input v-model.number="activeTime" class="timeline-range" type="range" min="0" :max="timelineMaxDuration" step="0.01" :disabled="!canTogglePlayback" aria-label="播放时间" />
        <span class="small muted playback-summary">{{ activeClip || (syncPlay ? '未选择共同动作' : '当前窗未选择动作') }} · {{ syncView ? direction : selection[focusedSlot].direction }} · {{ syncPlay ? '同步播放' : `${focusedSlot} 窗独立` }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.phase-shell { height: 100%; min-height: 0; display: flex; flex-direction: column; }
.compare-page { flex: 1; min-height: 0; display: flex; flex-direction: column; gap: 9px; padding: 12px 14px 14px; }
.compare-head { min-height: 46px; flex: none; display: flex; align-items: center; gap: 8px; padding: 6px 13px; font-size: 13px; flex-wrap: wrap; }
.compare-head .small { font-size: 11px; }
.head-check { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; color: var(--text-secondary); white-space: nowrap; }
.window-mode-switch { flex: none; }
.window-mode-switch button { height: 25px; padding: 0 8px; font-size: 11.5px; }
.direction-select { width: 112px; height: 29px; }
.perf-chip { display: inline-flex; align-items: center; min-height: 24px; padding: 2px 8px; border: 1px solid var(--stroke-soft); border-radius: 999px; background: var(--surface-subtle); color: var(--text-muted); font-size: 11px; white-space: nowrap; }
.perf-chip.is-ok { color: var(--accent); border-color: var(--accent); background: var(--accent-soft); }
.perf-chip.is-info { color: var(--info); border-color: var(--info); background: var(--surface-info-overlay); }
.perf-chip.is-warn { color: var(--warning); border-color: var(--warning); background: var(--surface-warning-overlay); }
.perf-chip.is-muted { color: var(--text-muted); }
.perf-degraded { flex: none; display: flex; align-items: center; gap: 10px; padding: 8px 12px; border: 1px solid var(--warning); background: var(--surface-warning-overlay); color: var(--text); font-size: 12px; }
.perf-degraded > svg { flex: none; color: var(--warning); }
.degraded-copy { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; line-height: 1.45; }
.degraded-copy b { color: var(--warning); }
.compare-layout { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(0, 1fr) 286px; gap: 10px; }
.compare-main { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; min-height: 0; }
.compare-main.is-four { grid-template-rows: repeat(2, minmax(0, 1fr)); gap: 8px; }
.compare-pane { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.compare-pane.is-focused { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent-soft), inset 0 1px 0 var(--panel-highlight); }
.compare-pane:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.compare-select { min-height: 44px; display: flex; align-items: center; gap: 6px; padding: 6px 9px; border-bottom: 1px solid var(--stroke-soft); flex-wrap: wrap; }
.compare-select b { width: 23px; height: 23px; border-radius: 5px; background: var(--raised); display: inline-flex; align-items: center; justify-content: center; font-size: 12px; color: var(--accent); flex: none; }
.compare-select select { flex: 1; min-width: 86px; height: 29px; font-size: 11.5px; }
.pane-focus-tag { padding: 2px 6px; border: 1px solid var(--stroke-soft); border-radius: 999px; color: var(--text-muted); font-size: 10.5px; white-space: nowrap; }
.pane-focus-tag.active { color: var(--accent); border-color: var(--accent); background: var(--accent-soft); }
.compare-viewer { flex: 1; min-height: 0; position: relative; }
.compare-viewer :deep(.glb-viewer) { border-radius: 0; }
.compare-warning { position: absolute; left: 10px; bottom: 10px; display: flex; align-items: center; gap: 6px; padding: 6px 9px; border-radius: 5px; background: var(--surface-warning-overlay); color: var(--warning); font-size: 11px; z-index: 3; max-width: calc(100% - 20px); }
.pane-meta { height: 28px; display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 0 10px; border-top: 1px solid var(--stroke-soft); font-size: 11px; color: var(--text-muted); min-width: 0; }
.pane-meta span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pane-version { flex: 1; }
.pane-playback { flex: none; max-width: 62%; }
.compare-settings { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.compare-settings .panel-body { padding: 12px 13px; overflow: auto; }
.compare-settings .form-row { grid-template-columns: 88px minmax(0, 1fr); }
.compare-settings .form-row select { width: 100%; }
.height-summary { line-height: 1.45; overflow-wrap: anywhere; }
.phase-banner.warning { border-color: var(--warning); color: var(--warning); }
.compact-banner { margin-top: 10px; padding: 8px 9px; font-size: 11px; }
.perf-panel { display: flex; flex-direction: column; gap: 5px; padding: 8px 9px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--surface-subtle); }
.perf-panel .perf-line { color: var(--text-secondary); font-size: 11px; line-height: 1.45; overflow-wrap: anywhere; }
.perf-panel .perf-line b { color: var(--text); font-weight: 650; }
.perf-panel .perf-line.is-warn { color: var(--warning); }
.perf-panel .perf-meta { color: var(--text-muted); font-size: 10.5px; line-height: 1.45; overflow-wrap: anywhere; }
.playback-bar { flex: none; min-height: 44px; display: flex; align-items: center; gap: 9px; padding: 0 12px; }
.timeline-range { flex: 1; min-width: 48px; }
.playback-summary { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
@media (max-width: 1100px) { .compare-layout { grid-template-columns: minmax(0, 1fr) 264px; } }
@media (max-width: 1050px) { .compare-layout { grid-template-columns: 1fr; } .compare-settings { display: none; } }
@media (max-width: 820px) {
  .compare-main { grid-template-columns: 1fr; overflow: auto; }
  .compare-main.is-four { grid-template-rows: none; }
  .compare-pane { min-height: 310px; }
  .compare-main.is-four .compare-pane { min-height: 250px; }
}
@media (max-width: 720px) {
  .phase-shell { height: auto; min-height: 100%; }
  .compare-page { flex: none; height: auto; min-height: 0; padding: 8px; overflow-x: hidden; }
  .compare-layout { grid-template-columns: minmax(0, 1fr); }
  .compare-main, .compare-settings { min-width: 0; }
  .compare-settings { display: flex; }
  .compare-head { min-height: 36px; height: auto; flex-wrap: wrap; padding: 6px 10px; }
  .perf-degraded { align-items: flex-start; flex-wrap: wrap; }
  .degraded-copy { flex-basis: calc(100% - 32px); }
  .playback-bar { flex-wrap: wrap; padding: 6px 10px; }
  .playback-summary { flex-basis: 100%; }
}
</style>
