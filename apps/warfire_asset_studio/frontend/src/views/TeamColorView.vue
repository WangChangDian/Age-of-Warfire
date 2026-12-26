<script setup lang="ts">
import { computed, nextTick, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { apiBlob, apiRequest, ApiError } from '../api'
import { hasOpenModalDialog } from '../a11y'
import Icon from '../components/Icon.vue'
import RenderSubnav from '../components/RenderSubnav.vue'
import { initializeStore, openAssetTab, pushToast, setStatusLeft } from '../store'
import { useTabAsset } from '../tabAsset'
import { useTabGuard } from '../tabGuards'
import type { BatchRow } from '../types'
import { latestVersion } from '../utils'

interface RenderRecord {
  id: string
  asset_id: string
  source_version: string
  action: string
  state: string
  frame_size: number
  fps: number
  frame_count: number
  direction_count: number
  atlas_url?: string
  mask_atlas_url?: string
  manifest?: Record<string, any>
  quality?: Record<string, any>
  godot?: Record<string, any>
}

const router = useRouter()
const tab = useTabAsset()
const asset = tab.asset
const version = computed(() => latestVersion(asset.value))
const renders = ref<RenderRecord[]>([])
const activeRender = ref<RenderRecord | null>(null)
const loading = ref(false)
const saving = ref(false)
const errorText = ref('')
const selectedDirection = ref('SE')
const selectedFrame = ref(0)
const editMode = ref<'add' | 'erase' | 'smooth'>('add')
const brushSize = ref(18)
const feather = ref(6)
const keepLighting = ref(true)
const activeColorIndex = ref(0)
const colors = [
  { name: '朱红', value: '#c54848' }, { name: '王室蓝', value: '#4478d0' }, { name: '森林绿', value: '#48a267' },
  { name: '赭金', value: '#c79d3e' }, { name: '紫罗兰', value: '#8d63c9' }, { name: '青绿', value: '#36aba6' },
  { name: '玫红', value: '#ca6896' }, { name: '铁灰', value: '#8f98a4' },
]
const maskCanvas = ref<HTMLCanvasElement | null>(null)
const previewCanvas = ref<HTMLCanvasElement | null>(null)
const maskThumbCanvas = ref<HTMLCanvasElement | null>(null)
const directionOptions = computed(() => (activeRender.value?.manifest?.profile?.directions as string[]) || ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'])
const frameCount = computed(() => Number(activeRender.value?.manifest?.profile?.frame_count || 1))
const frameSize = computed(() => Number(activeRender.value?.manifest?.profile?.frame_size || 128))
const maskCoverage = ref(0)
const dirty = ref(false)
const undoCount = ref(0)
const redoCount = ref(0)
const MAX_HISTORY = 50
const undoStack: ImageData[] = []
const redoStack: ImageData[] = []

let beautyBitmap: ImageBitmap | null = null
let coverageAlpha: Uint8ClampedArray | null = null
let baselinePixels: Uint8ClampedArray | null = null
let painting = false
let lastPoint: { x: number; y: number } | null = null
let componentActive = false
let componentMounted = false
let componentReady = false
let renderRequestSequence = 0
let frameRequestSequence = 0
let saveRequestSequence = 0
let versionReloadPending = false
let editRevision = 0

function updateHistoryCounts(): void {
  undoCount.value = undoStack.length
  redoCount.value = redoStack.length
}

function clearHistory(): void {
  undoStack.length = 0
  redoStack.length = 0
  updateHistoryCounts()
}

function samePixels(a: Uint8ClampedArray, b: Uint8ClampedArray | null): boolean {
  if (!b || a.length !== b.length) return false
  for (let index = 0; index < a.length; index += 1) {
    if (a[index] !== b[index]) return false
  }
  return true
}

function pushUndoSnapshot(ctx: CanvasRenderingContext2D, size: number): void {
  undoStack.push(ctx.getImageData(0, 0, size, size))
  if (undoStack.length > MAX_HISTORY) undoStack.shift()
  redoStack.length = 0
  updateHistoryCounts()
}

function moveHistory(direction: 'undo' | 'redo'): void {
  if (!componentActive || loading.value || saving.value) return
  const canvas = maskCanvas.value
  if (!canvas) return
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  if (!ctx) return
  const from = direction === 'undo' ? undoStack : redoStack
  const to = direction === 'undo' ? redoStack : undoStack
  const snapshot = from.pop()
  if (!snapshot) return
  to.push(ctx.getImageData(0, 0, canvas.width, canvas.height))
  if (to.length > MAX_HISTORY) to.shift()
  ctx.putImageData(snapshot, 0, 0)
  editRevision += 1
  dirty.value = !samePixels(ctx.getImageData(0, 0, canvas.width, canvas.height).data, baselinePixels)
  renderPreview()
  updateMaskThumbnail()
  updateHistoryCounts()
}

function undoMask(): void {
  moveHistory('undo')
}

function redoMask(): void {
  moveHistory('redo')
}

function onHistoryKeydown(event: KeyboardEvent): void {
  if (!componentActive || !activeRender.value || loading.value || saving.value) return
  if (hasOpenModalDialog()) return
  const target = event.target as HTMLElement | null
  if (target && (['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName) || target.isContentEditable)) return
  const modifier = event.metaKey || event.ctrlKey
  if (!modifier || event.altKey) return
  const key = event.key.toLowerCase()
  if (key === 'z' && !event.shiftKey) {
    event.preventDefault()
    undoMask()
  } else if (key === 'y' || (key === 'z' && event.shiftKey)) {
    event.preventDefault()
    redoMask()
  }
}

function renderFrameUrl(kind: 'frame' | 'mask_frame'): string {
  if (!activeRender.value) return ''
  const params = new URLSearchParams({ kind, direction: selectedDirection.value, frame: String(selectedFrame.value) })
  return `/api/renders/${encodeURIComponent(activeRender.value.id)}/file?${params.toString()}`
}

function releaseBitmap(): void {
  if (beautyBitmap) {
    beautyBitmap.close()
    beautyBitmap = null
  }
}

async function fetchRenderDetail(record: RenderRecord): Promise<RenderRecord> {
  const detail = await apiRequest<RenderRecord>(`/api/renders/${encodeURIComponent(record.id)}`)
  return detail
}

async function loadRenders(selectFirst = true): Promise<boolean> {
  const requestSequence = ++renderRequestSequence
  const targetAsset = asset.value
  const targetVersion = version.value
  if (!targetAsset || !targetVersion) {
    if (requestSequence === renderRequestSequence) {
      renders.value = []
      activeRender.value = null
    }
    return false
  }
  loading.value = true
  errorText.value = ''
  try {
    const list = await apiRequest<RenderRecord[]>(`/api/assets/${encodeURIComponent(targetAsset.id)}/renders?source_version=${encodeURIComponent(targetVersion.version)}`)
    if (requestSequence !== renderRequestSequence || asset.value?.id !== targetAsset.id || version.value?.version !== targetVersion.version) return false
    renders.value = list.filter((r) => r.state === 'passed')
    if ((!activeRender.value || !renders.value.some((r) => r.id === activeRender.value?.id)) && renders.value.length) {
      const detail = await fetchRenderDetail(renders.value[0])
      if (requestSequence !== renderRequestSequence || version.value?.version !== targetVersion.version) return false
      activeRender.value = detail
    }
    if (!renders.value.length) activeRender.value = null
    if (activeRender.value && selectFirst) {
      const dirs = activeRender.value.manifest?.profile?.directions || ['SE']
      if (!dirs.includes(selectedDirection.value)) selectedDirection.value = dirs.includes('SE') ? 'SE' : dirs[0]
      selectedFrame.value = Math.min(selectedFrame.value, frameCount.value - 1)
    }
    return true
  } catch (error) {
    if (requestSequence === renderRequestSequence) errorText.value = error instanceof Error ? error.message : String(error)
    return false
  } finally {
    if (requestSequence === renderRequestSequence) loading.value = false
  }
}

function clearFrameState(): void {
  frameRequestSequence += 1
  editRevision += 1
  releaseBitmap()
  coverageAlpha = null
  baselinePixels = null
  maskCoverage.value = 0
  clearHistory()
  dirty.value = false
  const mCanvas = maskCanvas.value
  if (mCanvas) {
    const ctx = mCanvas.getContext('2d', { willReadFrequently: true })
    ctx?.clearRect(0, 0, mCanvas.width, mCanvas.height)
  }
  const pCanvas = previewCanvas.value
  if (pCanvas) {
    const ctx = pCanvas.getContext('2d')
    ctx?.clearRect(0, 0, pCanvas.width, pCanvas.height)
  }
  updateMaskThumbnail()
}

async function loadSelectedFrame(): Promise<boolean> {
  const render = activeRender.value
  if (!render) return false
  const requestSequence = ++frameRequestSequence
  const startRevision = editRevision
  const targetRenderId = render.id
  const frameUrl = renderFrameUrl('frame')
  const maskUrl = renderFrameUrl('mask_frame')
  loading.value = true
  errorText.value = ''
  let nextBeauty: ImageBitmap | null = null
  let nextMask: ImageBitmap | null = null
  try {
    const [beautyBlob, maskBlob] = await Promise.all([apiBlob(frameUrl), apiBlob(maskUrl)])
    if (requestSequence !== frameRequestSequence || editRevision !== startRevision) return false
    nextBeauty = await createImageBitmap(beautyBlob)
    if (requestSequence !== frameRequestSequence || editRevision !== startRevision) return false
    nextMask = await createImageBitmap(maskBlob)
    if (requestSequence !== frameRequestSequence || editRevision !== startRevision) return false
    await nextTick()
    if (requestSequence !== frameRequestSequence || activeRender.value?.id !== targetRenderId || editRevision !== startRevision) return false
    const size = frameSize.value
    const mCanvas = maskCanvas.value
    const pCanvas = previewCanvas.value
    if (!mCanvas || !pCanvas) throw new Error('遮罩画布尚未挂载')
    const staging = document.createElement('canvas')
    staging.width = size
    staging.height = size
    const stagingContext = staging.getContext('2d', { willReadFrequently: true })
    if (!stagingContext) throw new Error('无法创建遮罩画布')
    stagingContext.clearRect(0, 0, size, size)
    stagingContext.drawImage(nextMask, 0, 0, size, size)
    const source = stagingContext.getImageData(0, 0, size, size)
    const nextCoverage = new Uint8ClampedArray(source.data.length)
    let covered = 0
    for (let i = 0; i < source.data.length; i += 4) {
      const a = source.data[i + 3]
      nextCoverage[i + 3] = a
      if (a > 0) covered += 1
    }
    if (requestSequence !== frameRequestSequence || activeRender.value?.id !== targetRenderId || editRevision !== startRevision) return false
    for (const canvas of [mCanvas, pCanvas]) {
      canvas.width = size
      canvas.height = size
    }
    const mctx = mCanvas.getContext('2d', { willReadFrequently: true })
    if (!mctx) throw new Error('无法创建遮罩画布')
    mctx.clearRect(0, 0, size, size)
    mctx.putImageData(source, 0, 0)
    if (beautyBitmap) beautyBitmap.close()
    beautyBitmap = nextBeauty
    nextBeauty = null
    coverageAlpha = nextCoverage
    baselinePixels = new Uint8ClampedArray(source.data)
    maskCoverage.value = covered
    clearHistory()
    dirty.value = false
    renderPreview()
    updateMaskThumbnail()
    return true
  } catch (error) {
    if (requestSequence === frameRequestSequence) errorText.value = error instanceof Error ? error.message : String(error)
    return false
  } finally {
    nextBeauty?.close()
    nextMask?.close()
    if (requestSequence === frameRequestSequence) loading.value = false
  }
}

function hexToRgb(hex: string): [number, number, number] {
  const text = hex.replace('#', '')
  return [parseInt(text.slice(0, 2), 16), parseInt(text.slice(2, 4), 16), parseInt(text.slice(4, 6), 16)]
}

function updateMaskThumbnail(): void {
  const source = maskCanvas.value
  const thumb = maskThumbCanvas.value
  if (!source || !thumb) return
  thumb.width = source.width
  thumb.height = source.height
  const ctx = thumb.getContext('2d')
  if (!ctx) return
  ctx.clearRect(0, 0, thumb.width, thumb.height)
  ctx.drawImage(source, 0, 0)
}

function renderPreview(): void {
  const pCanvas = previewCanvas.value
  const mCanvas = maskCanvas.value
  if (!pCanvas || !mCanvas || !beautyBitmap) return
  const size = frameSize.value
  const pctx = pCanvas.getContext('2d')
  const mctx = mCanvas.getContext('2d', { willReadFrequently: true })
  if (!pctx || !mctx) return
  pctx.clearRect(0, 0, size, size)
  pctx.drawImage(beautyBitmap, 0, 0, size, size)
  const beautyData = pctx.getImageData(0, 0, size, size)
  const maskData = mctx.getImageData(0, 0, size, size)
  const [tr, tg, tb] = hexToRgb(colors[activeColorIndex.value].value)
  for (let i = 0; i < beautyData.data.length; i += 4) {
    const factor = maskData.data[i] / 255
    if (factor <= 0.002 || maskData.data[i + 3] <= 0) continue
    const br = beautyData.data[i], bg = beautyData.data[i + 1], bb = beautyData.data[i + 2]
    const luma = (0.2126 * br + 0.7152 * bg + 0.0722 * bb) / 255
    const shade = keepLighting.value ? 0.50 + Math.min(0.58, luma) * 1.02 : 0.88
    beautyData.data[i] = Math.round(br * (1 - factor) + tr * shade * factor)
    beautyData.data[i + 1] = Math.round(bg * (1 - factor) + tg * shade * factor)
    beautyData.data[i + 2] = Math.round(bb * (1 - factor) + tb * shade * factor)
  }
  pctx.putImageData(beautyData, 0, 0)
}

function pointFromEvent(event: PointerEvent): { x: number; y: number } {
  const canvas = maskCanvas.value!
  const rect = canvas.getBoundingClientRect()
  return {
    x: Math.max(0, Math.min(canvas.width - 1, Math.round(((event.clientX - rect.left) / rect.width) * canvas.width))),
    y: Math.max(0, Math.min(canvas.height - 1, Math.round(((event.clientY - rect.top) / rect.height) * canvas.height))),
  }
}

function applyBrush(x: number, y: number): void {
  const canvas = maskCanvas.value
  if (!canvas || !coverageAlpha) return
  const size = frameSize.value
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  if (!ctx) return
  const image = ctx.getImageData(0, 0, size, size)
  const data = image.data
  if (editMode.value === 'smooth') {
    const snapshot = new Uint8ClampedArray(data)
    const radius = brushSize.value
    for (let py = Math.max(0, y - radius); py <= Math.min(size - 1, y + radius); py += 1) {
      for (let px = Math.max(0, x - radius); px <= Math.min(size - 1, x + radius); px += 1) {
        const idx = (py * size + px) * 4
        if (coverageAlpha[idx + 3] <= 0) continue
        let total = 0
        let count = 0
        for (let sy = Math.max(0, py - 2); sy <= Math.min(size - 1, py + 2); sy += 1) {
          for (let sx = Math.max(0, px - 2); sx <= Math.min(size - 1, px + 2); sx += 1) {
            total += snapshot[(sy * size + sx) * 4]
            count += 1
          }
        }
        const avg = total / Math.max(1, count)
        const value = Math.round(snapshot[idx] * 0.45 + avg * 0.55)
        data[idx] = data[idx + 1] = data[idx + 2] = value
      }
    }
    ctx.putImageData(image, 0, 0)
    editRevision += 1
    dirty.value = true
    renderPreview()
    updateMaskThumbnail()
    return
  }
  const radius = brushSize.value
  const softness = Math.min(radius, feather.value)
  const target = editMode.value === 'add' ? 255 : 0
  for (let py = Math.max(0, y - radius); py <= Math.min(size - 1, y + radius); py += 1) {
    for (let px = Math.max(0, x - radius); px <= Math.min(size - 1, x + radius); px += 1) {
      const idx = (py * size + px) * 4
      if (coverageAlpha[idx + 3] <= 0) continue
      const distance = Math.hypot(px - x, py - y)
      if (distance > radius) continue
      let weight = 1
      if (softness > 0 && distance > radius - softness) weight = Math.max(0, (radius - distance) / softness)
      const current = data[idx]
      const value = Math.round(current + (target - current) * weight)
      data[idx] = data[idx + 1] = data[idx + 2] = value
    }
  }
  ctx.putImageData(image, 0, 0)
  editRevision += 1
  dirty.value = true
  renderPreview()
  updateMaskThumbnail()
}

function onPointerDown(event: PointerEvent): void {
  if (!componentActive || !activeRender.value || loading.value || saving.value) return
  const canvas = maskCanvas.value
  if (!canvas) return
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  if (ctx) pushUndoSnapshot(ctx, canvas.width)
  painting = true
  try { (event.target as HTMLCanvasElement).setPointerCapture?.(event.pointerId) } catch { /* synthetic/headless pointer */ }
  const point = pointFromEvent(event)
  lastPoint = point
  applyBrush(point.x, point.y)
}

function onPointerMove(event: PointerEvent): void {
  if (!componentActive || saving.value || !painting) return
  const point = pointFromEvent(event)
  if (lastPoint) {
    const dx = point.x - lastPoint.x
    const dy = point.y - lastPoint.y
    const steps = Math.max(1, Math.ceil(Math.hypot(dx, dy) / Math.max(2, brushSize.value * 0.3)))
    for (let i = 1; i <= steps; i += 1) {
      applyBrush(Math.round(lastPoint.x + (dx * i) / steps), Math.round(lastPoint.y + (dy * i) / steps))
    }
  }
  lastPoint = point
}

function onPointerUp(event: PointerEvent): void {
  if (!painting) return
  painting = false
  lastPoint = null
  try { (event.target as HTMLCanvasElement).releasePointerCapture?.(event.pointerId) } catch { /* ignore */ }
}

function setColor(index: number): void {
  activeColorIndex.value = index
  renderPreview()
}

function resetFrame(): void {
  // Do not clear dirty before the replacement frame actually loads successfully.
  if (loading.value || saving.value) return
  void loadSelectedFrame()
}

async function saveMask(): Promise<boolean> {
  if (!activeRender.value || !maskCanvas.value || loading.value || saving.value) return false
  const requestSequence = ++saveRequestSequence
  const targetRender = activeRender.value
  const targetDirection = selectedDirection.value
  const targetFrame = selectedFrame.value
  const snapshotRevision = editRevision
  saving.value = true
  errorText.value = ''
  try {
    const png = maskCanvas.value.toDataURL('image/png')
    const updated = await apiRequest<RenderRecord>(`/api/renders/${encodeURIComponent(targetRender.id)}/mask`, {
      method: 'PUT',
      body: { direction: targetDirection, frame: targetFrame, mask_png_base64: png },
    })
    if (requestSequence !== saveRequestSequence || !componentMounted) return false
    if (activeRender.value?.id === targetRender.id) activeRender.value = updated
    if (editRevision !== snapshotRevision) {
      dirty.value = true
      pushToast('遮罩已提交，但保存期间画布已有新修改；已保留当前像素，请重新保存', 'warning', 5200)
      return false
    }
    const revisionBeforeReload = editRevision
    const loaded = await loadSelectedFrame()
    if (!loaded) {
      if (editRevision !== revisionBeforeReload) {
        dirty.value = true
        pushToast('遮罩已提交，但重新载入期间画布已有新修改；已保留当前像素，请重新保存', 'warning', 5200)
        return false
      }
      throw new Error(errorText.value || '遮罩已提交，但重新载入帧失败；未清除未保存状态，请重试')
    }
    pushToast('遮罩帧已保存并重新打包图集，质量门禁通过', 'success')
    return true
  } catch (error) {
    errorText.value = error instanceof ApiError ? error.message : error instanceof Error ? error.message : String(error)
    return false
  } finally {
    if (requestSequence === saveRequestSequence) saving.value = false
  }
}

async function selectRender(): Promise<void> {
  if (!activeRender.value || activeRender.value.manifest) {
    await loadSelectedFrame()
    return
  }
  loading.value = true
  errorText.value = ''
  try {
    const detail = await fetchRenderDetail(activeRender.value)
    activeRender.value = detail
    await loadSelectedFrame()
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    loading.value = false
  }
}

async function selectRenderById(renderId: string): Promise<void> {
  if (dirty.value || loading.value || saving.value) return
  const record = renders.value.find((item) => item.id === renderId)
  if (!record) return
  const requestSequence = ++renderRequestSequence
  loading.value = true
  errorText.value = ''
  try {
    const detail = await fetchRenderDetail(record)
    if (requestSequence !== renderRequestSequence) return
    activeRender.value = detail
    selectedFrame.value = 0
    await loadSelectedFrame()
  } catch (error) {
    if (requestSequence === renderRequestSequence) errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    if (requestSequence === renderRequestSequence) loading.value = false
  }
}

async function reloadForVersion(): Promise<void> {
  const targetVersion = version.value?.version
  if (!targetVersion) {
    renderRequestSequence += 1
    frameRequestSequence += 1
    renders.value = []
    activeRender.value = null
    clearFrameState()
    return
  }
  activeRender.value = null
  renders.value = []
  selectedFrame.value = 0
  clearFrameState()
  const loaded = await loadRenders()
  if (!loaded || !activeRender.value) return
  await loadSelectedFrame()
}

watch(() => version.value?.version, (next, previous) => {
  if (!componentReady || next === previous) return
  if (!componentActive) {
    versionReloadPending = true
    return
  }
  void reloadForVersion()
})
watch(() => [selectedDirection.value, selectedFrame.value], () => {
  if (componentReady && activeRender.value && !dirty.value) void loadSelectedFrame()
})
watch(keepLighting, () => renderPreview())

onMounted(async () => {
  componentMounted = true
  componentActive = true
  window.addEventListener('keydown', onHistoryKeydown)
  await initializeStore()
  if (!componentMounted || !componentActive) return
  if (tab.assetId.value) openAssetTab(tab.assetId.value)
  componentReady = true
  await reloadForVersion()
  if (!componentMounted || !componentActive) return
  setStatusLeft('阵营色编辑 · 白色参与变色 / 黑色禁染 / 灰色过渡 · 真实遮罩帧编辑')
})

onActivated(() => {
  componentActive = true
  if (componentReady && versionReloadPending) {
    versionReloadPending = false
    void reloadForVersion()
  }
})

onDeactivated(() => {
  componentActive = false
  versionReloadPending = false
  painting = false
  lastPoint = null
})

onBeforeUnmount(() => {
  componentMounted = false
  componentActive = false
  renderRequestSequence += 1
  frameRequestSequence += 1
  saveRequestSequence += 1
  editRevision += 1
  window.removeEventListener('keydown', onHistoryKeydown)
  releaseBitmap()
  coverageAlpha = null
  baselinePixels = null
  maskCoverage.value = 0
  clearHistory()
  dirty.value = false
  activeRender.value = null
  renders.value = []
  for (const canvas of [maskCanvas.value, previewCanvas.value, maskThumbCanvas.value]) {
    if (!canvas) continue
    canvas.width = 0
    canvas.height = 0
  }
})

useTabGuard({
  key: tab.guardKey('team-color'),
  path: '/render/team-color',
  tabKey: tab.tabKey,
  assetId: tab.assetId,
  label: '队伍色遮罩像素编辑',
  dirty,
  save: saveMask,
  discard: resetFrame,
})
</script>

<template>
  <div class="team-shell">
    <RenderSubnav />
    <div class="page team-page">
      <aside class="team-regions panel">
        <div class="panel-head">图集与遮罩记录 <span class="spacer" /><span class="badge">{{ renders.length }}</span></div>
        <div class="team-panel-body">
          <div class="form-row"><label>当前版本</label><div class="readonly-box mono">{{ version?.version || '—' }}</div></div>
          <div class="form-row"><label>渲染记录</label><select :value="activeRender?.id || ''" :disabled="!renders.length || loading || dirty" :title="dirty ? '请先保存或重新载入当前帧' : ''" @change="selectRenderById(($event.target as HTMLSelectElement).value)"><option v-if="!renders.length" value="">暂无已完成渲染</option><option v-for="r in renders" :key="r.id" :value="r.id">{{ r.action }} · {{ r.frame_size }}px · {{ r.id }}</option></select></div>
          <div class="form-row"><label>方向</label><select v-model="selectedDirection" :disabled="!activeRender || dirty" :title="dirty ? '请先保存或重新载入当前帧' : ''"><option v-for="dir in directionOptions" :key="dir" :value="dir">{{ dir }}</option></select></div>
          <div class="form-row"><label>帧</label><input v-model.number="selectedFrame" type="number" min="0" :max="Math.max(0, frameCount - 1)" :disabled="!activeRender || dirty" :title="dirty ? '请先保存或重新载入当前帧' : ''" /></div>
          <div v-if="!activeRender" class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>还没有精灵图集。先到 08 渲染导出生成基础帧与同位遮罩。</span><button class="link-button" type="button" @click="router.push('/render/export')">前往 08</button></div>
          <template v-else>
            <div class="section-title">遮罩语义</div>
            <div class="legend-row"><span class="legend-box white" /><span>255 白色：完全参与阵营色</span></div>
            <div class="legend-row"><span class="legend-box black" /><span>0 黑色：保持原始材质/皮肤</span></div>
            <div class="legend-row"><span class="legend-box gray" /><span>灰度：过渡/半透明混合</span></div>
            <div class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>只在原始模型轮廓内绘制；保存后服务端重新打包 mask 图集并复验遮罩与基础帧对齐。</span></div>
            <div class="render-meta">
              <span>动作</span><b class="mono">{{ activeRender.action }}</b>
              <span>画布</span><b class="mono">{{ frameSize }} × {{ frameSize }}</b>
              <span>遮罩覆盖</span><b class="mono">{{ maskCoverage }} px</b>
              <span>质量门禁</span><b :class="activeRender.quality?.ok ? 'ok-text' : 'warn-text'">{{ activeRender.quality?.ok ? '通过' : '待验' }}</b>
            </div>
          </template>
        </div>
      </aside>

      <section class="team-center panel">
        <div class="panel-head">
          <span>对照预览</span><span class="badge" :class="activeRender ? 'badge-accent' : ''">{{ activeRender ? `${selectedDirection} / 帧 ${selectedFrame}` : '等待渲染' }}</span>
          <span class="spacer" /><span class="small muted">{{ activeRender ? `Godot: ${activeRender.godot?.ok ? '已验证' : '待验'}` : '使用真实图集帧，不使用占位截图' }}</span>
        </div>
        <div v-if="activeRender" class="team-compare">
          <div class="viewer-frame canvas-frame">
            <span class="viewer-label">阵营效果预览（{{ colors[activeColorIndex].name }}）</span>
            <canvas ref="previewCanvas" class="edit-canvas preview-canvas" :style="{ aspectRatio: '1 / 1' }" />
          </div>
          <div class="viewer-frame mask-frame canvas-frame">
            <span class="viewer-label">灰度遮罩（可编辑）</span>
            <canvas
              ref="maskCanvas"
              class="edit-canvas mask-canvas"
              :class="editMode"
              :style="{ aspectRatio: '1 / 1' }"
              @pointerdown="onPointerDown"
              @pointermove="onPointerMove"
              @pointerup="onPointerUp"
              @pointercancel="onPointerUp"
            />
            <div v-if="loading" class="canvas-loading"><span class="spinner" /> 加载真实帧…</div>
          </div>
          <div v-if="errorText" class="canvas-error" role="alert"><Icon name="warning" :size="14" /> {{ errorText }}</div>
        </div>
        <div v-else class="empty-state team-empty">
          <div class="empty-icon"><Icon name="layers" :size="28" /></div>
          <h3>当前版本还没有可编辑的遮罩</h3>
          <p>先在 08 渲染导出生成八方向基础帧与同相机、同裁切、同锚点的阵营色遮罩。</p>
          <button class="btn btn-primary" type="button" @click="router.push('/render/export')">前往 08 渲染导出</button>
        </div>
        <div class="palette-row">
          <button v-for="(color, index) in colors" :key="color.value" class="faction-chip" :class="{ active: index === activeColorIndex }" type="button" :disabled="!activeRender" @click="setColor(index)">
            <span class="faction-preview" :style="{ '--chip': color.value }" /><small>{{ color.name }}</small>
          </button>
        </div>
      </section>

      <aside class="team-inspector panel">
        <div class="panel-head">遮罩属性</div>
        <div class="team-panel-body">
          <div class="mask-thumb">
            <canvas v-if="activeRender && maskCanvas" ref="maskThumbCanvas" class="thumb-canvas" :width="frameSize" :height="frameSize" />
            <div><Icon name="shield" :size="30" /><span>{{ activeRender ? (dirty ? '有未保存修改' : activeRender.manifest?.mask_overrides?.length ? '已人工编辑' : '自动遮罩已生成') : '未生成遮罩' }}</span></div>
            <p>白色参与变色<br />黑色保持原样</p>
          </div>
          <div class="divider" />
          <div class="section-title">编辑工具</div>
          <div class="segmented edit-modes">
            <button type="button" :class="{ active: editMode === 'add' }" :disabled="!activeRender" @click="editMode = 'add'">添加</button>
            <button type="button" :class="{ active: editMode === 'erase' }" :disabled="!activeRender" @click="editMode = 'erase'">擦除</button>
            <button type="button" :class="{ active: editMode === 'smooth' }" :disabled="!activeRender" @click="editMode = 'smooth'">平滑</button>
          </div>
          <div class="history-actions">
            <button class="btn btn-sm btn-wide" type="button" :disabled="!activeRender || loading || saving || undoCount === 0" title="撤销上一笔（⌘/Ctrl+Z）" @click="undoMask"><Icon name="undo" :size="13" /> 撤销（{{ undoCount }}）</button>
            <button class="btn btn-sm btn-wide" type="button" :disabled="!activeRender || loading || saving || redoCount === 0" title="重做（⇧⌘/Ctrl+Shift+Z）" @click="redoMask"><Icon name="redo" :size="13" /> 重做（{{ redoCount }}）</button>
          </div>
          <div class="form-row"><label>笔刷大小</label><input v-model.number="brushSize" type="range" min="2" max="64" :disabled="!activeRender" /><span class="small muted mono">{{ brushSize }}px</span></div>
          <div class="form-row"><label>边缘羽化</label><input v-model.number="feather" type="range" min="0" max="32" :disabled="!activeRender || editMode === 'smooth'" /><span class="small muted mono">{{ feather }}px</span></div>
          <label class="check-row"><input v-model="keepLighting" type="checkbox" :disabled="!activeRender" /> 保留原始明暗（使用 Beauty 亮度调制阵营色）</label>
          <div class="divider" />
          <div class="form-row"><label>当前阵营</label><select :value="activeColorIndex" :disabled="!activeRender" @change="setColor(Number(($event.target as HTMLSelectElement).value))"><option v-for="(color, idx) in colors" :key="color.value" :value="idx">{{ color.name }}</option></select></div>
          <div class="phase-banner warning compact-banner"><Icon name="warning" :size="14" /><span>遮罩与基础图共用相机、自动裁切、锚点和图集页；保存时若错位/空白/非灰度会阻止导出。</span></div>
        </div>
        <div class="team-footer">
          <button class="btn btn-wide" type="button" :disabled="!activeRender || loading || saving" @click="resetFrame"><Icon name="refresh" :size="14" /> 重新载入该帧</button>
          <button class="btn btn-primary btn-wide btn-lg" type="button" :disabled="!activeRender || loading || saving || !dirty" @click="saveMask"><Icon name="save" :size="15" /> {{ saving ? '保存并复验…' : '保存遮罩并重打包' }}</button>
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.team-shell { min-height: 100%; display: flex; flex-direction: column; }
.team-page { flex: 1; display: grid; grid-template-columns: 250px minmax(0, 1fr) 292px; gap: 12px; height: calc(100vh - 148px); min-height: 580px; padding-top: 12px; }
.team-regions, .team-center, .team-inspector { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.team-panel-body { flex: 1; min-height: 0; overflow: auto; padding: 12px; display: flex; flex-direction: column; gap: 9px; }
.readonly-box { padding: 6px 8px; border-radius: 4px; background: var(--input-bg); font-size: 12px; }
.legend-row { display: flex; align-items: center; gap: 8px; font-size: 11.5px; color: var(--text-secondary); }
.legend-box { width: 22px; height: 15px; border: 1px solid var(--stroke-soft); border-radius: 2px; flex: none; }
.legend-box.white { background: #fff; }.legend-box.black { background: #000; }.legend-box.gray { background: #888; }
.render-meta { display: grid; grid-template-columns: auto 1fr; gap: 5px 9px; padding-top: 9px; border-top: 1px solid var(--stroke-soft); font-size: 11.5px; color: var(--text-muted); }
.render-meta b { color: var(--text); font-weight: 500; text-align: right; }
.link-button { border: 0; background: transparent; color: var(--accent); cursor: pointer; font: inherit; text-decoration: underline; margin-left: 5px; }
.team-compare { flex: 1; min-height: 0; display: grid; grid-template-columns: 1.1fr 1fr; gap: 11px; padding: 11px; position: relative; }
.viewer-frame { position: relative; border: 1px solid var(--stroke-soft); border-radius: 7px; background: var(--surface-viewer); min-height: 0; overflow: hidden; }
.canvas-frame { display: flex; align-items: center; justify-content: center; padding: 26px 10px 8px; }
.viewer-label { position: absolute; left: 8px; top: 6px; z-index: 2; color: var(--text-secondary); font-size: 10.5px; }
.edit-canvas { max-width: 100%; max-height: 100%; width: min(100%, 500px); height: auto; border-radius: 3px; image-rendering: auto; touch-action: none; }
.preview-canvas { background: repeating-conic-gradient(var(--surface-checker-light-a) 0% 25%, var(--surface-checker-light-b) 0% 50%) 50% / 18px 18px; }
.mask-canvas { background: repeating-conic-gradient(var(--surface-checker-a) 0% 25%, var(--surface-checker-b) 0% 50%) 50% / 18px 18px; cursor: crosshair; }
.mask-canvas.add { cursor: cell; }.mask-canvas.erase { cursor: not-allowed; }.mask-canvas.smooth { cursor: grab; }
.history-actions { display: flex; gap: 8px; }
.canvas-loading { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; gap: 8px; background: var(--viewer-overlay); color: var(--text-secondary); font-size: 12px; }
.canvas-error { position: absolute; left: 20px; bottom: 18px; right: 20px; display: flex; align-items: center; gap: 6px; padding: 7px 10px; border-radius: 5px; background: var(--surface-danger-overlay); color: var(--danger); font-size: 11.5px; }
.team-empty { flex: 1; }
.palette-row { display: flex; gap: 8px; padding: 0 12px 12px; overflow-x: auto; flex: none; }
.faction-chip { flex: 1; min-width: 62px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); padding: 4px 4px 5px; display: flex; flex-direction: column; align-items: center; gap: 4px; }
.faction-chip.active { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent-soft); }
.faction-preview { width: 100%; height: 32px; border-radius: 3px; background: linear-gradient(125deg, var(--surface-checker-b) 0 28%, var(--chip) 29% 64%, var(--surface-checker-a) 65%); }
.faction-chip small { font-size: 10px; color: var(--text-secondary); }
.mask-thumb { display: flex; align-items: center; gap: 10px; padding: 9px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--surface-subtle-strong); color: var(--text-secondary); font-size: 11px; }
.mask-thumb canvas { width: 72px; height: 72px; object-fit: contain; border: 1px solid var(--stroke-soft); background: repeating-conic-gradient(var(--surface-checker-light-a) 0% 25%, var(--surface-checker-light-b) 0% 50%) 50% / 10px 10px; }
.mask-thumb > div { display: flex; flex-direction: column; align-items: center; gap: 4px; min-width: 80px; color: var(--text-muted); font-size: 10px; }
.mask-thumb p { margin: 0; line-height: 1.5; }
.edit-modes { width: 100%; display: flex; }
.edit-modes button { flex: 1; }
.team-inspector .form-row { grid-template-columns: 82px minmax(0, 1fr) auto; }
.check-row { display: flex; align-items: center; gap: 6px; font-size: 11.5px; color: var(--text-secondary); }
.compact-banner { margin-top: 4px; padding: 8px 9px; font-size: 11px; }
.team-footer { padding: 10px 12px 12px; border-top: 1px solid var(--stroke-soft); display: flex; flex-direction: column; gap: 7px; }
.ok-text { color: var(--accent) !important; }.warn-text { color: var(--warning) !important; }
@media (max-width: 1100px) { .team-page { grid-template-columns: 220px minmax(0, 1fr) 260px; } }
@media (max-width: 900px) { .team-page { grid-template-columns: 1fr; } .team-regions, .team-inspector { display: none; } }
@media (max-width: 720px) {
  .team-page { grid-template-columns: minmax(0, 1fr); height: auto; min-height: 0; padding: 8px 0 0; overflow-x: hidden; }
  .team-regions, .team-center, .team-inspector { min-width: 0; }
  .team-regions, .team-inspector { display: flex; }
  .team-regions { max-height: 300px; }
  .team-center { min-height: 520px; }
  .team-compare { grid-template-columns: minmax(0, 1fr); overflow: auto; }
  .mask-thumb { flex-wrap: wrap; }
  .team-inspector .form-row { grid-template-columns: 76px minmax(0, 1fr); }
}
</style>
