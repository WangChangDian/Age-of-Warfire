<script setup lang="ts">
import TermHelp from '../components/TermHelp.vue'
import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { apiBlob, apiRequest, saveBlobAs } from '../api'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import RenderSubnav from '../components/RenderSubnav.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { initializeStore, loadAsset, loadJobs, openAssetTab, pushToast, saveSetting, setStatusLeft, store } from '../store'
import { useTabAsset } from '../tabAsset'
import { formatBytes, latestVersion } from '../utils'

interface RenderRecord {
  id: string
  asset_id: string
  source_version: string
  action: string
  job_id?: string
  state: string
  frame_size: number
  fps: number
  frame_count: number
  direction_count: number
  created_at?: string
  updated_at?: string
  loop?: boolean | number
  atlas_url?: string
  mask_atlas_url?: string
  manifest?: Record<string, any>
  quality?: Record<string, any>
  godot?: Record<string, any>
  profile?: Record<string, any>
  [key: string]: any
}

interface ExportRequestSnapshot {
  asset_id: string
  asset_name: string
  source_version: string
  action: string
  fps: number
  frame_size: number
  frame_count_expected: number
  loop: boolean
  render_id: string
  job_id: string
}

const router = useRouter()
const tab = useTabAsset()
const busy = ref(false)
const busyText = ref('')
const selectedAction = ref('')
const includeGlb = ref(true)
const includeAtlas = ref(true)
const includeMask = ref(true)
const loopOverride = ref<'inherit' | 'loop' | 'once'>('inherit')
const renders = ref<RenderRecord[]>([])
const activeRender = ref<RenderRecord | null>(null)
const showAtlasPreview = ref(false)
const atlasPreviewUrl = ref('')
const maskPreviewUrl = ref('')
const framePreviewUrl = ref('')
const previewFrame = ref(0)
const errorText = ref('')
const dualExportError = ref('')
const directionSlots = [
  { dir: 'NW', label: '西北' }, { dir: 'N', label: '北' }, { dir: 'NE', label: '东北' },
  { dir: 'W', label: '西' }, { dir: 'center', label: '方向基准' }, { dir: 'E', label: '东' },
  { dir: 'SW', label: '西南' }, { dir: 'S', label: '南' }, { dir: 'SE', label: '东南' },
]
let transientUrls: string[] = []
let renderRequestSequence = 0
let spriteRequestSequence = 0
let framePreviewSequence = 0
let selectionEpoch = 0
let componentMounted = false
let componentActive = false
let activatedBefore = false

const asset = tab.asset
const version = computed(() => latestVersion(asset.value))
const inspection = computed(() => version.value?.inspection ?? null)
const clips = computed(() => inspection.value?.animations?.items ?? [])
const isStatic = computed(() => ['building', 'static', 'environment'].includes(asset.value?.kind ?? ''))
const isHumanoid = computed(() => ['humanoid', 'unit', 'character'].includes(asset.value?.kind ?? ''))
const hasDynamic = computed(() => Boolean(inspection.value?.rig?.has_skin) && !isStatic.value)
const verified = computed(() => Boolean(version.value?.manifest?.godot?.ok))
const exportPath = computed(() => version.value?.glb_path ?? '')
const renderDefaults = computed(() => store.renderDefaults)
const animationTotal = computed(() => clips.value.reduce((sum, item) => sum + Number(item.duration_seconds || 0), 0))
const effectiveOutputs = computed(() => ({
  glb: includeGlb.value,
  atlas: includeAtlas.value,
  mask: includeAtlas.value && includeMask.value,
}))
const anyOutputSelected = computed(() => {
  const outputs = effectiveOutputs.value
  return outputs.glb || outputs.atlas || outputs.mask
})
const spriteRequested = computed(() => effectiveOutputs.value.atlas || effectiveOutputs.value.mask)
const hasDualContract = computed(() => Boolean(activeRender.value?.manifest?.dual_export || activeRender.value?.manifest?.artifact_contract_version === 'was-dual-artifact-export-v1'))
const dualReady = computed(() => Boolean(activeRender.value?.manifest?.dual_export?.complete && activeRender.value?.manifest?.glb_godot?.ok && activeRender.value?.godot?.ok))
const dualSummary = computed(() => {
  const render = activeRender.value
  const manifest = render?.manifest || {}
  const glb = manifest.source_glb || {}
  const directions = Number(manifest.profile?.direction_count || 0)
  const frames = Number(manifest.profile?.frame_count || 0)
  const sha = String(glb.sha256 || '').slice(0, 12) || '—'
  return render ? `版本 ${render.source_version} · GLB ${sha}… · ${frames} 帧/方向 × ${directions} 方向 · ${manifest.static ? '静态单帧' : `${manifest.profile?.fps || render.fps} FPS`}` : ''
})
const outputSummary = computed(() => {
  const outputs = effectiveOutputs.value
  return [outputs.glb ? 'GLB' : '', outputs.atlas ? '图集' : '', outputs.mask ? '遮罩' : ''].filter(Boolean).join(' + ') || '未选择'
})

function profileBoolean(value: unknown): boolean | null {
  return typeof value === 'boolean' ? value : null
}

const templateActions = computed<Record<string, any>[]>(() => {
  const library = store.library as Record<string, any> | null | undefined
  return Array.isArray(library?.actions) ? library!.actions as Record<string, any>[] : []
})
const selectedClipItem = computed<Record<string, any> | null>(() => {
  const name = selectedAction.value
  if (!name) return null
  return clips.value.find((item: Record<string, any>) => item?.name === name) ?? null
})
const templateClip = computed<Record<string, any> | null>(() => {
  if (isStatic.value) return null
  return templateActions.value.find((item) => String(item?.id || item?.name || '') === selectedAction.value) ?? null
})
const profileLoop = computed<boolean | null>(() => {
  if (isStatic.value) return false
  const fromInspection = profileBoolean(selectedClipItem.value?.loop)
  if (fromInspection !== null) return fromInspection
  const fromTemplate = profileBoolean(templateClip.value?.loop)
  if (fromTemplate !== null) return fromTemplate
  return null
})
const profileSource = computed(() => {
  if (isStatic.value) return 'static'
  if (profileBoolean(selectedClipItem.value?.loop) !== null) return 'inspection'
  if (profileBoolean(templateClip.value?.loop) !== null) return 'template'
  return 'unresolved'
})
const profileDuration = computed(() => {
  const value = Number(selectedClipItem.value?.duration_seconds ?? templateClip.value?.duration_seconds ?? 0)
  return Number.isFinite(value) && value >= 0 ? value : 0
})
const effectiveFps = computed(() => {
  const profileFps = Number(selectedClipItem.value?.fps ?? templateClip.value?.fps ?? 0)
  if (Number.isFinite(profileFps) && profileFps > 0) return profileFps
  const rendered = Number(renderDefaults.value.fps || 0)
  if (Number.isFinite(rendered) && rendered > 0) return rendered
  return 12
})
const effectiveLoop = computed<boolean | null>(() => {
  if (isStatic.value) return null
  if (loopOverride.value === 'loop') return true
  if (loopOverride.value === 'once') return false
  return profileLoop.value
})
const loopResolved = computed(() => effectiveLoop.value !== null)
const loopSource = computed(() => {
  if (isStatic.value) return 'static'
  if (loopOverride.value !== 'inherit') return 'explicit'
  return profileSource.value
})
const loopSummary = computed(() => {
  if (isStatic.value) return '静态单帧'
  if (effectiveLoop.value === null) return '待显式选择'
  return effectiveLoop.value ? '循环' : '单次'
})
const loopOverrideText = computed(() => {
  if (isStatic.value) return '静态单帧'
  if (!loopResolved.value) return '待显式选择'
  if (loopSource.value === 'explicit') return '手动覆盖'
  return profileSource.value === 'inspection' ? '动作 profile' : '渲染模板'
})
function clipLoopHint(item: Record<string, any>): string {
  const direct = profileBoolean(item?.loop)
  if (direct !== null) return direct ? '循环' : '单次'
  const template = templateActions.value.find((action) => String(action?.id || action?.name || '') === String(item?.name || ''))
  const templateLoop = profileBoolean(template?.loop)
  if (templateLoop !== null) return templateLoop ? '循环' : '单次'
  return '待定'
}
const currentAtlasWidth = computed(() => Number(activeRender.value?.manifest?.atlas?.width || 0))
const currentAtlasHeight = computed(() => Number(activeRender.value?.manifest?.atlas?.height || 0))
const frameCount = computed(() => Number(activeRender.value?.manifest?.profile?.frame_count || 0))
const frameSize = computed(() => Number(activeRender.value?.manifest?.profile?.frame_size || 128))

watch(clips, (items) => {
  if (!selectedAction.value || !items.some((item) => item.name === selectedAction.value)) {
    selectedAction.value = items.some((item) => item.name === 'idle') ? 'idle' : (items[0]?.name ?? '')
  }
}, { immediate: true })

watch(selectedAction, () => {
  loopOverride.value = 'inherit'
  selectionEpoch += 1
  showAtlasPreview.value = false
  activeRender.value = null
  revokeTransientUrls()
  void loadRenders()
})

watch(includeAtlas, (enabled) => {
  // Mask output depends on the beauty atlas; drop the raw selection when atlas is off.
  if (!enabled) includeMask.value = false
})

let lastExportKey = ''

function currentExportKey(): string {
  return `${asset.value?.id || ''}|${version.value?.version || ''}`
}

watch(currentExportKey, (key) => {
  if (key === lastExportKey) return
  lastExportKey = key
  selectionEpoch += 1
  activeRender.value = null
  showAtlasPreview.value = false
  revokeTransientUrls()
  void loadRenders()
})

function revokeTransientUrls(): void {
  spriteRequestSequence += 1
  framePreviewSequence += 1
  for (const url of transientUrls) URL.revokeObjectURL(url)
  transientUrls = []
  atlasPreviewUrl.value = ''
  maskPreviewUrl.value = ''
  framePreviewUrl.value = ''
}

async function urlFromRender(renderId: string, kind: string, direction?: string, frame?: number): Promise<string> {
  const params = new URLSearchParams({ kind })
  if (direction) params.set('direction', direction)
  if (frame !== undefined) params.set('frame', String(frame))
  const blob = await apiBlob(`/api/renders/${encodeURIComponent(renderId)}/file?${params.toString()}`)
  return URL.createObjectURL(blob)
}

function sortRenderRecords(list: RenderRecord[]): RenderRecord[] {
  return [...list].sort((left, right) => {
    const created = String(right.created_at || '').localeCompare(String(left.created_at || ''))
    if (created !== 0) return created
    return String(right.id || '').localeCompare(String(left.id || ''))
  })
}

async function loadRenders(options: { strict?: boolean; includePreview?: boolean } = {}): Promise<RenderRecord[] | null> {
  const requestSequence = ++renderRequestSequence
  const targetAsset = asset.value
  const targetVersion = version.value
  const targetAction = selectedAction.value
  if (!targetAsset || !targetVersion) {
    renders.value = []
    activeRender.value = null
    revokeTransientUrls()
    return []
  }
  try {
    const actionQuery = targetAction && !isStatic.value ? `&action=${encodeURIComponent(targetAction)}` : ''
    const list = await apiRequest<RenderRecord[]>(`/api/assets/${encodeURIComponent(targetAsset.id)}/renders?source_version=${encodeURIComponent(targetVersion.version)}${actionQuery}`)
    if (
      requestSequence !== renderRequestSequence || !componentMounted || !componentActive
      || asset.value?.id !== targetAsset.id || version.value?.version !== targetVersion.version || selectedAction.value !== targetAction
    ) {
      if (options.strict) throw new Error('渲染列表请求已过期，已停止导出，请重试')
      return null
    }
    const passed = sortRenderRecords((Array.isArray(list) ? list : []).filter((item) => item && item.state === 'passed'))
    renders.value = passed
    if (passed.length) {
      const detail = await apiRequest<RenderRecord>(`/api/renders/${encodeURIComponent(passed[0].id)}`)
      if (
        requestSequence !== renderRequestSequence || !componentMounted || !componentActive
        || asset.value?.id !== targetAsset.id || version.value?.version !== targetVersion.version || selectedAction.value !== targetAction
      ) {
        if (options.strict) throw new Error('渲染详情请求已过期，已停止导出，请重试')
        return null
      }
      if (!detail || detail.id !== passed[0].id || detail.asset_id !== targetAsset.id || detail.source_version !== targetVersion.version) {
        throw new Error('渲染列表详情归属不一致，已停止导出，请重试')
      }
      activeRender.value = detail
      previewFrame.value = 0
      if (options.includePreview !== false) await refreshSpriteUrls()
    } else {
      activeRender.value = null
      revokeTransientUrls()
    }
    return passed
  } catch (error) {
    if (requestSequence === renderRequestSequence) {
      activeRender.value = null
      revokeTransientUrls()
      errorText.value = error instanceof Error ? error.message : String(error)
    }
    if (options.strict) throw error
    return null
  }
}

function assertRenderDetail(detail: RenderRecord | null | undefined, snapshot: ExportRequestSnapshot): RenderRecord {
  if (!detail || typeof detail !== 'object') throw new Error('渲染详情为空，已停止导出，请重试')
  function fail(message: string): never { throw new Error(message) }
  if (String(detail.id || '') !== snapshot.render_id) fail(`渲染详情 ID 不匹配：期望 ${snapshot.render_id}，实际 ${detail.id || '无'}`)
  if (String(detail.asset_id || '') !== snapshot.asset_id) fail('渲染详情资产归属不一致，已停止导出')
  if (String(detail.source_version || '') !== snapshot.source_version) fail('渲染详情版本归属不一致，已停止导出')
  if (String(detail.action || '') !== snapshot.action) fail('渲染详情动作归属不一致，已停止导出')
  if (String(detail.job_id || '') !== snapshot.job_id) fail('渲染详情 job 归属不一致，已停止导出')
  if (String(detail.state || '') !== 'passed') fail(`渲染任务尚未通过：${detail.state || '未知状态'}`)
  if (Number(detail.frame_size) !== snapshot.frame_size) fail('渲染详情帧尺寸与本次请求不一致，已停止导出')
  if (Number(detail.fps) !== snapshot.fps) fail('渲染详情帧率与本次请求不一致，已停止导出')
  if (detail.loop !== undefined && Boolean(detail.loop) !== snapshot.loop) fail('渲染详情循环语义与本次请求不一致，已停止导出')
  const manifest = detail.manifest
  if (!manifest || typeof manifest !== 'object') fail('渲染详情缺少 manifest，无法校验本次结果')
  if (String(manifest.asset_id || '') !== snapshot.asset_id) fail('manifest 资产归属不一致，已停止导出')
  if (String(manifest.source_version || '') !== snapshot.source_version) fail('manifest 版本归属不一致，已停止导出')
  if (String(manifest.action || '') !== snapshot.action) fail('manifest 动作归属不一致，已停止导出')
  const profile = manifest.profile
  if (!profile || typeof profile !== 'object') fail('manifest 缺少有效 profile，无法校验本次结果')
  if (Boolean(profile.loop) !== snapshot.loop) fail('manifest 循环语义与本次请求不一致，已停止导出')
  if (Number(profile.frame_size) !== snapshot.frame_size) fail('manifest 帧尺寸与本次请求不一致，已停止导出')
  if (Number(profile.fps) !== snapshot.fps) fail('manifest 帧率与本次请求不一致，已停止导出')
  if (Number(detail.frame_count) !== Number(profile.frame_count)) fail('渲染详情与 manifest 帧数不一致，已停止导出')
  if (snapshot.frame_count_expected > 0 && Number(profile.frame_count) !== snapshot.frame_count_expected) {
    fail(`渲染帧数与有效 profile 不一致：期望 ${snapshot.frame_count_expected}，实际 ${profile.frame_count}`)
  }
  const atlasHash = String(manifest.atlas?.sha256 || '')
  const maskHash = String(manifest.mask_atlas?.sha256 || '')
  if (!/^[0-9a-f]{64}$/i.test(atlasHash) || !/^[0-9a-f]{64}$/i.test(maskHash)) fail('manifest 缺少有效的图集/遮罩 SHA-256')
  return detail
}

async function sha256Hex(blob: Blob): Promise<string> {
  if (!globalThis.crypto?.subtle) throw new Error('浏览器不支持 SHA-256 校验，已停止导出')
  const digest = await globalThis.crypto.subtle.digest('SHA-256', await blob.arrayBuffer())
  return Array.from(new Uint8Array(digest)).map((byte) => byte.toString(16).padStart(2, '0')).join('')
}

async function downloadVerifiedFile(path: string, filename: string, expectedSha256?: string): Promise<void> {
  const blob = await apiBlob(path)
  if (!blob || blob.size <= 0) throw new Error(`下载文件为空：${filename}`)
  if (expectedSha256) {
    const actual = await sha256Hex(blob)
    if (actual.toLowerCase() !== String(expectedSha256).toLowerCase()) {
      throw new Error(`下载文件 SHA-256 校验失败：${filename}`)
    }
  }
  saveBlobAs(blob, filename)
}

async function waitForRenderJob(jobId: string, timeoutMs = 240000): Promise<Record<string, any>> {
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    const job = await apiRequest<Record<string, any>>(`/api/jobs/${encodeURIComponent(jobId)}`)
    if (job && ['passed', 'failed', 'interrupted', 'cancelled'].includes(String(job.state))) return job
    await new Promise((resolve) => window.setTimeout(resolve, 280))
  }
  throw new Error('渲染任务等待超时，请到任务中心查看')
}

async function refreshSpriteUrls(): Promise<void> {
  if (!activeRender.value) return
  revokeTransientUrls()
  const requestSequence = spriteRequestSequence
  const renderId = activeRender.value.id
  try {
    const [atlasUrl, maskUrl] = await Promise.all([
      urlFromRender(renderId, 'atlas'),
      urlFromRender(renderId, 'mask_atlas'),
    ])
    if (requestSequence !== spriteRequestSequence || activeRender.value?.id !== renderId) {
      URL.revokeObjectURL(atlasUrl)
      URL.revokeObjectURL(maskUrl)
      return
    }
    atlasPreviewUrl.value = atlasUrl
    maskPreviewUrl.value = maskUrl
    transientUrls.push(atlasUrl, maskUrl)
    await refreshFramePreview()
  } catch (error) {
    if (requestSequence === spriteRequestSequence) errorText.value = error instanceof Error ? error.message : String(error)
  }
}

async function refreshFramePreview(): Promise<void> {
  if (!activeRender.value) return
  const renderId = activeRender.value.id
  const requestSequence = ++framePreviewSequence
  if (framePreviewUrl.value) {
    const index = transientUrls.indexOf(framePreviewUrl.value)
    if (index >= 0) transientUrls.splice(index, 1)
    URL.revokeObjectURL(framePreviewUrl.value)
    framePreviewUrl.value = ''
  }
  const dirs: string[] = activeRender.value.manifest?.profile?.directions || ['S']
  const direction = dirs.includes('SE') ? 'SE' : dirs[0]
  const frame = Math.max(0, Math.min(previewFrame.value, Math.max(0, frameCount.value - 1)))
  try {
    const url = await urlFromRender(renderId, 'frame', direction, frame)
    if (requestSequence !== framePreviewSequence || activeRender.value?.id !== renderId) {
      URL.revokeObjectURL(url)
      return
    }
    framePreviewUrl.value = url
    transientUrls.push(url)
  } catch (error) {
    if (requestSequence === framePreviewSequence) errorText.value = error instanceof Error ? error.message : String(error)
  }
}

function updateRenderDefault(key: string, value: any): void {
  store.renderDefaults[key] = value
  saveSetting('render_defaults', { ...store.renderDefaults }).catch(() => undefined)
}

function frameSizeValue(): number {
  const raw = String(renderDefaults.value.frameSize || '128x128')
  const parsed = Number(raw.split('x')[0])
  return Number.isFinite(parsed) && parsed >= 32 ? parsed : 128
}

async function ensureStaticVersion(): Promise<void> {
  if (!asset.value) return
  if (isStatic.value && latestVersion(asset.value)?.operation !== 'static_export') {
    const targetId = asset.value.id
    const job = await apiRequest<{ id: string }>('/api/jobs', {
      method: 'POST',
      body: { type: 'static_export', asset_id: targetId, params: {} },
    })
    if (!job?.id) throw new Error('静态导出任务创建失败')
    const done = await waitForRenderJob(job.id)
    if (done?.id && String(done.id) !== String(job.id)) throw new Error('静态导出任务回执与本次 job 不一致')
    if (String(done?.state || '') !== 'passed') throw new Error(done?.error_message || '静态导出未通过')
    await loadAsset(targetId)
    await loadJobs().catch(() => undefined)
  }
}

async function createSpriteRender(showPreview = true): Promise<RenderRecord | null> {
  if (!asset.value || busy.value) return null
  if (!spriteRequested.value) throw new Error('当前未选择图集或遮罩散件')
  if (!isStatic.value && !loopResolved.value) throw new Error('未知外部 GLB 动作缺少循环语义，请先显式选择“循环”或“单次”')
  const epoch = selectionEpoch
  busy.value = true
  busyText.value = '渲染八方向基础帧与同位遮罩…'
  errorText.value = ''
  try {
    await ensureStaticVersion()
    if (!componentMounted || !componentActive) throw new Error('页面已失活，渲染已停止，请重试')
    if (epoch !== selectionEpoch) throw new Error('渲染期间选择已变更，已停止，请重试')
    const targetAsset = asset.value
    const latest = latestVersion(targetAsset ?? undefined)
    if (!targetAsset || !latest) throw new Error('没有可渲染的资产版本')
    const action = isStatic.value ? 'static' : selectedAction.value
    if (!isStatic.value && !action) throw new Error('请先选择要渲染的动作')
    const loop = isStatic.value ? false : effectiveLoop.value
    if (loop === null) throw new Error('未知外部 GLB 动作缺少循环语义，请先显式选择“循环”或“单次”')
    const fps = isStatic.value ? 1 : effectiveFps.value
    const frameSize = frameSizeValue()
    const duration = profileDuration.value
    const expectedFrames = isStatic.value
      ? 1
      : (duration > 0 ? (loop ? Math.max(2, Math.round(duration * fps)) : Math.max(2, Math.round(duration * fps) + 1)) : 0)
    const snapshot: ExportRequestSnapshot = {
      asset_id: targetAsset.id,
      asset_name: targetAsset.name,
      source_version: latest.version,
      action,
      fps,
      frame_size: frameSize,
      frame_count_expected: expectedFrames,
      loop,
      render_id: '',
      job_id: '',
    }
    const response = await apiRequest<{ render: RenderRecord; job: { id: string } }>(
      `/api/assets/${encodeURIComponent(targetAsset.id)}/renders`,
      {
        method: 'POST',
        body: {
          source_version: snapshot.source_version,
          action: snapshot.action,
          fps: snapshot.fps,
          frame_size: snapshot.frame_size,
          supersample: 1,
          loop: snapshot.loop,
          mask_mode: 'combined',
          mask_material_indices: [],
          mask_z_min_frac: 0.34,
          mask_z_max_frac: 0.68,
          samples: 8,
        },
      },
    )
    if (!componentMounted || !componentActive) throw new Error('页面已失活，渲染已停止，请重试')
    if (!response || !response.render || !response.job) throw new Error('渲染接口响应缺少 render/job，已停止')
    const renderId = String(response.render.id || '')
    const jobId = String(response.job.id || '')
    if (!renderId || !jobId) throw new Error('渲染接口未返回本次 render/job 标识，已停止')
    if (response.render.asset_id && String(response.render.asset_id) !== snapshot.asset_id) throw new Error('渲染记录资产归属不一致，已停止')
    if (response.render.source_version && String(response.render.source_version) !== snapshot.source_version) throw new Error('渲染记录版本归属不一致，已停止')
    if (response.render.action && String(response.render.action) !== snapshot.action) throw new Error('渲染记录动作归属不一致，已停止')
    if (response.render.job_id && String(response.render.job_id) !== jobId) throw new Error('渲染记录 job 归属不一致，已停止')
    if (response.render.frame_size !== undefined && Number(response.render.frame_size) !== snapshot.frame_size) throw new Error('渲染记录尺寸归属不一致，已停止')
    if (response.render.fps !== undefined && Number(response.render.fps) !== snapshot.fps) throw new Error('渲染记录帧率归属不一致，已停止')
    if (response.render.loop !== undefined && Boolean(response.render.loop) !== snapshot.loop) throw new Error('渲染记录循环语义不一致，已停止')
    if (response.render.frame_count !== undefined && snapshot.frame_count_expected > 0 && Number(response.render.frame_count) !== snapshot.frame_count_expected) {
      throw new Error('渲染记录帧数与有效 profile 不一致，已停止')
    }
    snapshot.render_id = renderId
    snapshot.job_id = jobId
    // Clear the previous result before the new job starts so a later failure cannot leave a stale card.
    activeRender.value = null
    revokeTransientUrls()
    pushToast('图集渲染任务已排队（真实 Blender + Pillow + Godot 验证）', 'info')
    const done = await waitForRenderJob(jobId)
    if (done?.id && String(done.id) !== jobId) throw new Error('任务回执与本次 job 不一致，已停止')
    if (String(done?.state || '') !== 'passed') throw new Error(done?.error_message || '图集渲染未通过')
    await loadJobs().catch(() => undefined)
    if (!componentMounted || !componentActive) throw new Error('页面已失活，渲染已停止，请重试')
    if (epoch !== selectionEpoch) throw new Error('渲染期间选择已变更，已停止，请重试')
    await loadAsset(snapshot.asset_id)
    if (!componentMounted || !componentActive) throw new Error('页面已失活，渲染已停止，请重试')
    if (epoch !== selectionEpoch || asset.value?.id !== snapshot.asset_id) throw new Error('渲染期间选择已变更，已停止，请重试')
    const detail = await apiRequest<RenderRecord>(`/api/renders/${encodeURIComponent(snapshot.render_id)}`)
    if (!componentMounted || !componentActive) throw new Error('页面已失活，渲染已停止，请重试')
    const verifiedDetail = assertRenderDetail(detail, snapshot)
    // List refresh is part of the export gate: a failed refresh must stop before any file request or success toast.
    const refreshed = await loadRenders({ strict: true, includePreview: false })
    if (!refreshed) throw new Error('渲染列表刷新失败，已停止导出，请重试')
    if (!componentMounted || !componentActive) throw new Error('页面已失活，渲染已停止，请重试')
    if (epoch !== selectionEpoch || asset.value?.id !== snapshot.asset_id) throw new Error('渲染期间选择已变更，已停止，请重试')
    activeRender.value = verifiedDetail
    previewFrame.value = 0
    if (showPreview) {
      showAtlasPreview.value = true
      await refreshSpriteUrls()
    }
    return verifiedDetail
  } catch (error) {
    if (componentMounted) errorText.value = error instanceof Error ? error.message : String(error)
    throw error
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

async function previewAtlas(): Promise<void> {
  if (!asset.value || busy.value || !spriteRequested.value) return
  try {
    if (activeRender.value) {
      showAtlasPreview.value = true
      await refreshSpriteUrls()
    } else {
      await createSpriteRender(true)
    }
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    errorText.value = message
    pushToast(message, 'error', 5200)
  }
}

async function exportOrPrepare(): Promise<void> {
  if (!asset.value || busy.value || !anyOutputSelected.value) return
  const outputs = { ...effectiveOutputs.value }
  if (!outputs.glb && !outputs.atlas && !outputs.mask) return
  if (outputs.glb && isHumanoid.value && !hasDynamic.value) {
    pushToast('请先在「骨骼绑定与蒙皮」完成模板绑定并导出动态 GLB', 'info', 3800)
    await router.push('/model/rigging')
    return
  }
  if ((outputs.atlas || outputs.mask) && !isStatic.value && !loopResolved.value) {
    errorText.value = '未知外部 GLB 动作缺少循环语义，请先显式选择“循环”或“单次”'
    return
  }
  const targetAsset = asset.value
  const epoch = selectionEpoch
  const downloaded: string[] = []
  let glbVerified = false
  let atlasVerified = false
  errorText.value = ''
  try {
    if (outputs.glb) {
      busy.value = true
      busyText.value = '导出已校验 GLB…'
      await ensureStaticVersion()
      if (!componentMounted || !componentActive) throw new Error('页面已失活，导出已停止，请重试')
      if (epoch !== selectionEpoch || asset.value?.id !== targetAsset.id) throw new Error('导出期间选择已变更，已停止，请重试')
      const latest = latestVersion(asset.value)
      if (!latest?.glb_url) throw new Error('没有可导出的 GLB 版本')
      const filename = `${targetAsset.name}_${latest.version}.glb`
      const expectedGlbSha = String(latest.manifest?.glb?.sha256 || '')
      await downloadVerifiedFile(latest.glb_url, filename, expectedGlbSha || undefined)
      glbVerified = Boolean(latest.manifest?.godot?.ok)
      downloaded.push('GLB')
      busy.value = false
      busyText.value = ''
    }
    if (outputs.atlas || outputs.mask) {
      const render = await createSpriteRender(false)
      if (!render) throw new Error('图集渲染失败：未返回本次渲染结果')
      if (!componentMounted || !componentActive) throw new Error('页面已失活，导出已停止，请重试')
      if (epoch !== selectionEpoch || asset.value?.id !== targetAsset.id) throw new Error('导出期间选择已变更，已停止，请重试')
      const atlasSha = String(render.manifest?.atlas?.sha256 || '')
      const maskSha = String(render.manifest?.mask_atlas?.sha256 || '')
      if (outputs.atlas) {
        const filename = `${targetAsset.name}_${render.action}_${render.source_version}_atlas.png`
        await downloadVerifiedFile(`/api/renders/${encodeURIComponent(render.id)}/file?kind=atlas`, filename, atlasSha)
        downloaded.push('精灵图集')
      }
      if (outputs.mask) {
        const filename = `${targetAsset.name}_${render.action}_${render.source_version}_mask_atlas.png`
        await downloadVerifiedFile(`/api/renders/${encodeURIComponent(render.id)}/file?kind=mask_atlas`, filename, maskSha)
        downloaded.push('阵营色遮罩')
      }
      atlasVerified = Boolean(render.godot?.ok)
      showAtlasPreview.value = true
      refreshSpriteUrls().catch(() => undefined)
    }
    if (!downloaded.length) return
    const notes: string[] = []
    if (outputs.glb && !(outputs.atlas || outputs.mask)) notes.push(glbVerified ? 'GLB Godot 已验证' : 'GLB 尚未 Godot 验证')
    if ((outputs.atlas || outputs.mask) && atlasVerified) notes.push('图集 Godot 验收通过')
    const suffix = notes.length ? `（${notes.join('；')}）` : ''
    pushToast(`已导出散件：${downloaded.join('、')}${suffix}`, 'success', 4600)
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    if (componentMounted) errorText.value = message
    pushToast(downloaded.length ? `已导出 ${downloaded.join('、')}，但其余导出失败：${message}` : message, 'error', 5200)
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

async function exportDualPackage(): Promise<void> {
  if (!asset.value || busy.value || !activeRender.value) return
  const targetAsset = asset.value
  const epoch = selectionEpoch
  const downloaded: string[] = []
  dualExportError.value = ''
  errorText.value = ''
  let render: RenderRecord | null = activeRender.value
  try {
    if (!render) {
      render = await createSpriteRender(false)
      if (!render) return
    }
    if (!componentMounted || !componentActive) throw new Error('页面已失活，双产物导出已停止，请重试')
    if (epoch !== selectionEpoch || asset.value?.id !== targetAsset.id) throw new Error('导出期间选择已变更，已停止，请重试')
    busy.value = true
    busyText.value = '校验同版本双产物…'
    const status = await apiRequest<Record<string, any>>(`/api/renders/${encodeURIComponent(render.id)}/dual-export`)
    if (!status || status.ok !== true) {
      const reasons = Array.isArray(status?.errors) ? status.errors.join('；') : '同版本双产物校验失败'
      throw new Error(`双产物校验失败：${reasons}`)
    }
    const manifest = render.manifest || {}
    const base = `${targetAsset.name}_${render.source_version}_${render.action}`
    const manifestSha = String(status.manifest_sha256 || '')
    const glbSha = String(status.source_glb?.sha256 || manifest.source_glb?.sha256 || '')
    if (!glbSha || !manifestSha) throw new Error('双产物校验结果缺少 manifest/GLB SHA-256')
    await downloadVerifiedFile(`/api/renders/${encodeURIComponent(render.id)}/file?kind=manifest`, `${base}_manifest.json`, manifestSha)
    downloaded.push('清单')
    await downloadVerifiedFile(`/api/renders/${encodeURIComponent(render.id)}/file?kind=glb`, `${base}_model.glb`, glbSha)
    downloaded.push('动态 GLB')
    await downloadVerifiedFile(
      `/api/renders/${encodeURIComponent(render.id)}/file?kind=atlas`,
      `${base}_atlas.png`, String(manifest.atlas?.sha256 || ''),
    )
    downloaded.push('基础图集')
    await downloadVerifiedFile(
      `/api/renders/${encodeURIComponent(render.id)}/file?kind=mask_atlas`,
      `${base}_mask_atlas.png`, String(manifest.mask_atlas?.sha256 || ''),
    )
    downloaded.push('遮罩图集')
    await downloadVerifiedFile(
      `/api/renders/${encodeURIComponent(render.id)}/file?kind=events`,
      `${base}_events.json`, String(manifest.events_manifest_sha256 || ''),
    )
    downloaded.push('事件表')
    for (const sound of manifest.sounds || []) {
      const soundId = String(sound?.id || '')
      if (!soundId) continue
      const filename = String(sound?.path || '').split('/').pop() || `${soundId}.wav`
      await downloadVerifiedFile(
        `/api/renders/${encodeURIComponent(render.id)}/file?kind=sound&sound_id=${encodeURIComponent(soundId)}`,
        `${base}_${filename}`, String(sound?.sha256 || ''),
      )
      downloaded.push(`音效 ${soundId}`)
    }
    pushToast(`已导出同版本双产物：${downloaded.join('、')}`, 'success', 5200)
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    if (componentMounted) {
      dualExportError.value = message
      errorText.value = message
    }
    pushToast(message, 'error', 5200)
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

watch(previewFrame, () => { if (activeRender.value) refreshFramePreview() })
watch(() => activeRender.value?.id, () => { dualExportError.value = '' })

watch(
  () => [asset.value?.name, version.value?.version, selectedAction.value, verified.value, activeRender.value?.id],
  () => setStatusLeft(`${asset.value?.name ?? '未选择资产'} · 多方向渲染与导出 · ${version.value?.version ?? '—'} · ${activeRender.value ? `图集 ${currentAtlasWidth.value}×${currentAtlasHeight.value}` : (verified.value ? 'GLB Godot 已验证' : '等待渲染')}`),
  { immediate: true },
)

onMounted(async () => {
  componentMounted = true
  componentActive = true
  await initializeStore()
  if (!componentMounted || !componentActive) return
  if (tab.assetId.value) openAssetTab(tab.assetId.value)
  lastExportKey = currentExportKey()
  await loadRenders()
})

onDeactivated(() => {
  componentActive = false
  revokeTransientUrls()
})

onActivated(() => {
  componentActive = true
  if (activatedBefore && componentMounted) {
    void loadRenders()
  }
  activatedBefore = true
  if (activeRender.value && (!atlasPreviewUrl.value || showAtlasPreview.value)) refreshSpriteUrls().catch(() => undefined)
})

onBeforeUnmount(() => {
  componentMounted = false
  componentActive = false
  renderRequestSequence += 1
  spriteRequestSequence += 1
  framePreviewSequence += 1
  revokeTransientUrls()
})
</script>

<template>
  <div class="render-shell">
    <RenderSubnav />
    <div class="page export-page">
      <template v-if="asset">
        <aside class="export-actions panel">
          <div class="panel-head">导出动作</div>
          <div class="export-panel-body">
            <div class="form-field export-template"><label class="field-label">渲染模板</label><select disabled title="当前使用固定标准渲染模板"><option>{{ isStatic ? '静态建筑/环境 · 1 方向 1 帧' : '标准人形 · 8 方向 · 12 FPS · 透明背景' }}</option></select></div>
            <div class="export-clip-list">
              <div v-if="!clips.length" class="empty-state mini-empty"><div class="small muted">{{ isStatic ? '静态资产无动作片段，使用静态单帧渲染' : '尚无动作；先在骨骼绑定/动作制作中生成' }}</div></div>
              <button v-for="item in clips" :key="item.name" class="export-clip-row" :class="{ selected: selectedAction === item.name }" type="button" @click="selectedAction = item.name">
                <input type="radio" name="render-action" :checked="selectedAction === item.name" :aria-label="`渲染动作 ${item.name}`" @click.stop="selectedAction = item.name" />
                <span class="export-clip-icon"><Icon :name="item.name.includes('attack') ? 'sword' : item.name === 'elbow_test' ? 'bone' : 'animation'" :size="18" /></span>
                <span class="export-clip-copy"><b>{{ item.name === 'elbow_test' ? '肘部测试' : item.name }}</b><small class="mono">{{ item.name }} · {{ Number(item.duration_seconds || 0).toFixed(2) }}s · {{ clipLoopHint(item) }}</small></span>
              </button>
            </div>
            <div class="export-loop-field">
              <label class="field-label" for="export-loop-mode"><TermHelp term="动作循环语义" /></label>
              <select id="export-loop-mode" v-model="loopOverride" :disabled="isStatic || busy">
                <option value="inherit" :disabled="profileLoop === null">{{ profileLoop === null ? '跟随动作配置（未声明，需显式选择）' : `跟随动作配置（${profileLoop ? '循环' : '单次'}）` }}</option>
                <option value="loop">循环播放</option>
                <option value="once">单次播放（含末帧）</option>
              </select>
              <div class="small muted export-loop-hint">
                <template v-if="isStatic">静态资产使用单帧，无循环语义。</template>
                <template v-else>有效语义：<b :class="loopResolved ? 'ok-text' : 'warn-text'">{{ loopSummary }}</b>（{{ loopOverrideText }}）· {{ effectiveFps }} FPS · {{ profileDuration.toFixed(2) }}s</template>
                <span v-if="!isStatic && !loopResolved" class="warn-text"> 未知外部 GLB 必须显式选择循环或单次后才能渲染图集。</span>
              </div>
            </div>
            <div class="divider" />
            <div class="section-title">导出内容（仅散件，可独立选择）</div>
            <label class="export-check-row"><input v-model="includeGlb" type="checkbox" /> <span>动态/静态 GLB</span><span class="badge badge-accent">散件</span></label>
            <label class="export-check-row"><input v-model="includeAtlas" type="checkbox" /> <span>精灵图集（Beauty）</span><span class="badge badge-accent">散件</span></label>
            <label class="export-check-row" :class="{ disabled: !includeAtlas }"><input v-model="includeMask" type="checkbox" :disabled="!includeAtlas" /> <span>阵营色同位遮罩</span><span class="badge badge-accent">散件</span></label>
            <div class="export-scope-note">当前仅导出散件文件：GLB、Beauty 图集 PNG、阵营色遮罩 PNG。不包含 Godot 工程或验收配置、manifest.json、events.json、打包音效、SHA 清单。</div>
            <div class="export-scope-note">右侧「导出双产物」会把同一版本的 GLB、Beauty 图集、遮罩、清单 manifest、events.json 与打包音效一起校验后下载。</div>
            <div class="export-summary">
              <span>动作</span><b class="mono">{{ isStatic ? '静态' : (selectedAction || '—') }}</b>
              <span>动作语义</span><b>{{ loopSummary }}<template v-if="!isStatic && loopSource === 'explicit'">（手动覆盖）</template></b>
              <span>全部动作时长</span><b class="mono">{{ animationTotal.toFixed(2) }} 秒</b>
              <span>输出</span><b>{{ outputSummary }}</b>
            </div>
            <div v-if="activeRender" class="render-record-card">
              <b>最近图集：{{ activeRender.action }} · {{ activeRender.source_version }}</b>
              <span class="mono">{{ currentAtlasWidth }} × {{ currentAtlasHeight }} · {{ frameCount }} 帧/方向 · {{ activeRender.manifest?.profile?.loop ? '循环' : '单次' }}</span>
              <span class="mono" :title="activeRender.id">render {{ activeRender.id }}</span>
              <span :class="activeRender.quality?.ok ? 'ok-text' : 'warn-text'">技术门禁 {{ activeRender.quality?.ok ? '通过' : '待验' }} · Godot {{ activeRender.godot?.ok ? '通过' : '待验' }}</span>
            </div>
          </div>
        </aside>

        <section class="export-center panel">
          <div class="export-center-head">
            <span>{{ showAtlasPreview && activeRender ? `图集预览 · ${activeRender.action} · ${frameCount} 帧 × ${activeRender.profile?.direction_count || 1} 方向` : (selectedAction ? `八方向预览 · ${selectedAction}` : (isStatic ? '静态资产预览 · 1 方向' : '等待动作选择')) }}</span>
            <span class="spacer" />
            <div class="segmented preview-switch">
              <button type="button" :class="{ active: !showAtlasPreview }" @click="showAtlasPreview = false">8 向模型</button>
              <button type="button" :class="{ active: showAtlasPreview }" :disabled="!activeRender" @click="showAtlasPreview = true">图集/遮罩</button>
            </div>
            <span class="badge" :class="verified || activeRender?.godot?.ok ? 'badge-accent' : 'badge-muted'">{{ activeRender?.godot?.ok ? '图集 Godot 已验证' : verified ? 'GLB Godot 已验证' : '尚未 Godot 验证' }}</span>
          </div>
          <div v-if="showAtlasPreview && activeRender && atlasPreviewUrl" class="atlas-preview-grid">
            <div class="atlas-preview-card">
              <span class="viewer-label">Beauty 图集 · {{ currentAtlasWidth }}×{{ currentAtlasHeight }}</span>
              <img :src="atlasPreviewUrl" alt="真实渲染基础图集" />
            </div>
            <div class="atlas-preview-card dark">
              <span class="viewer-label">同位灰度遮罩图集</span>
              <img :src="maskPreviewUrl" alt="同位灰度阵营色遮罩" />
            </div>
            <div v-if="framePreviewUrl" class="atlas-frame-card">
              <span class="viewer-label">单帧预览 · {{ previewFrame }}</span>
              <img :src="framePreviewUrl" alt="归一化后的单帧" />
              <div class="small muted">锚点共享；Beauty 与 Mask 使用相同裁切与缩放</div>
            </div>
          </div>
          <div v-else class="direction-grid">
            <template v-for="slot in directionSlots" :key="slot.dir">
              <div v-if="slot.dir === 'center'" class="direction-center">
                <svg viewBox="0 0 120 120" aria-hidden="true">
                  <circle cx="60" cy="60" r="12" fill="none" stroke="currentColor" stroke-width="2" />
                  <g stroke="currentColor" stroke-width="3" stroke-linecap="round" fill="none">
                    <path d="M60 48V24M54 31l6-7 6 7M60 72v24M54 89l6 7 6-7M48 60H24M31 54l-7 6 7 6M72 60h24M89 54l7 6-7 6" />
                    <path d="m43 43-11-11m2 12V32h12M77 43l11-11m-2 12V32H74M43 77 32 88m12-2H32V74M77 77l11 11m-2-12h-12v12" opacity=".72" />
                  </g>
                </svg>
                <span>{{ slot.label }}</span>
              </div>
              <div v-else class="direction-cell viewer-frame">
                <span class="dir-label">{{ slot.label }} · {{ slot.dir }}</span>
                <GlbViewer v-if="version?.glb_url" :glb-url="version.glb_url" :interactive="false" :compact="true" :show-grid="false" :show-axes="false" :clip-name="isStatic ? null : (selectedAction || null)" :playing="false" :loop="effectiveLoop === true" :time="0.25" :view-direction="slot.dir" />
                <div v-else class="direction-placeholder">无 GLB</div>
              </div>
            </template>
          </div>
          <div class="frames-panel">
            <div class="frames-head"><span>帧与图集状态</span><span class="spacer" /><span class="small muted">{{ activeRender ? `${activeRender.fps} FPS · ${frameCount} 帧/方向 · ${frameSize}px 单元` : '尚未生成图集' }}</span></div>
            <div v-if="activeRender" class="frames-strip">
              <button v-for="index in frameCount" :key="index" class="frame-chip" :class="{ selected: previewFrame === index - 1 }" type="button" :title="`查看第 ${index - 1} 帧`" @click="previewFrame = index - 1">
                <Icon name="image" :size="14" /><span class="mono">f{{ String(index - 1).padStart(2, '0') }}</span>
              </button>
            </div>
            <div v-else class="frames-strip">
              <div class="frame-chip placeholder-chip"><Icon name="image" :size="15" /><span>生成后显示真实帧</span></div>
            </div>
          </div>
        </section>

        <aside class="export-settings panel">
          <div class="panel-head">渲染设置</div>
          <div class="panel-body">
            <div v-if="errorText" class="phase-banner error compact-banner" role="alert"><Icon name="warning" :size="14" /><span>{{ errorText }}</span></div>
            <div class="form-row"><label><TermHelp term="投影" /></label><select :value="renderDefaults.projection" disabled title="当前渲染管线固定正交投影"><option value="orthographic">正交（固定 Yaw 45° / Elev 30°）</option></select></div>
            <div class="form-row"><label>方向</label><select :value="renderDefaults.directions" disabled title="当前渲染管线固定 8 方向，静态资产自动为 1 方向"><option :value="8">8 方向（固定规范）</option></select></div>
            <div class="form-row"><label><TermHelp term="帧率" /></label><select :value="renderDefaults.fps" @change="updateRenderDefault('fps', Number(($event.target as HTMLSelectElement).value))"><option :value="12">12 FPS</option><option :value="24" disabled>24 FPS（未启用）</option></select></div>
            <div class="form-row"><label><TermHelp term="单帧尺寸" /></label><select :value="renderDefaults.frameSize" @change="updateRenderDefault('frameSize', ($event.target as HTMLSelectElement).value)"><option value="128x128">128 × 128</option><option value="256x256">256 × 256</option></select></div>
            <div class="form-row"><label>透明背景</label><ToggleSwitch :model-value="Boolean(renderDefaults.transparent)" disabled title="当前图集管线固定输出透明背景" /></div>
            <div class="form-row"><label><TermHelp term="自动裁切" /></label><ToggleSwitch :model-value="Boolean(renderDefaults.autoCrop)" disabled title="当前 Pillow 打包固定自动裁切" /></div>
            <div class="form-row"><label><TermHelp term="统一落脚点" /></label><ToggleSwitch :model-value="Boolean(renderDefaults.unifiedAnchor)" disabled title="当前图集打包固定统一落脚点" /></div>
            <div class="divider" />
            <div class="section-title">图集与质量门禁</div>
            <div class="form-row"><label><TermHelp term="图集尺寸" /></label><span class="small mono">{{ currentAtlasWidth ? `${currentAtlasWidth} × ${currentAtlasHeight}` : '待渲染' }}</span></div>
            <div class="form-row"><label>格式</label><span class="small mono">PNG · RGBA</span></div>
            <div class="form-row"><label><TermHelp term="遮罩" /></label><span class="small mono">灰度 RGB × 覆盖 Alpha</span></div>
            <div class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>Blender 使用既有相机/灯光规范：正交、左上主光、协同补光、透明背景、AgX；Pillow 统一裁切锚点并打包；Godot 4.8 验证图集播放/循环/阵营色（验证配置不随散件下载）。</span></div>
            <div class="export-meta" v-if="inspection?.summary">
              <div><span>当前版本</span><b class="mono">{{ version?.version }}</b></div>
              <div><span>GLB 大小</span><b class="mono">{{ formatBytes(version?.manifest?.glb?.bytes ?? inspection.bytes) }}</b></div>
              <div><span>动作时长</span><b class="mono">{{ animationTotal.toFixed(2) }} s</b></div>
              <div><span>图集帧数</span><b class="mono">{{ activeRender ? `${frameCount * Number(activeRender.profile?.direction_count || 1)} 帧` : '待渲染' }}</b></div>
              <div><span>图集大小</span><b class="mono">{{ activeRender ? formatBytes(activeRender.manifest?.atlas?.bytes) : '—' }}</b></div>
              <div><span>Godot 4.8</span><b :class="activeRender?.godot?.ok || verified ? 'ok-text' : 'muted'">{{ activeRender?.godot?.ok ? '图集通过' : verified ? 'GLB 通过' : '待验证' }}</b></div>
            </div>
            <div v-if="exportPath" class="path-note"><span class="small muted">GLB 工作区输出</span><code class="mono">{{ exportPath }}</code></div>
          </div>
          <div v-if="activeRender" class="dual-export-panel" data-dual-export-panel :data-dual-state="dualReady ? 'ready' : 'unverified'">
            <div class="dual-export-head"><span>同版本双产物</span><span class="badge" :class="dualReady ? 'badge-accent' : 'badge-muted'">{{ dualReady ? '同版本绑定通过' : '待校验' }}</span></div>
            <div class="small muted">{{ dualSummary }}</div>
            <div class="small muted mono">Godot 图集规则 {{ activeRender.manifest?.godot?.rule_version || '未记录' }} · GLB 规则 {{ activeRender.manifest?.glb_godot?.rule_version || '未记录' }}</div>
            <button class="btn btn-wide" type="button" data-dual-export-button :disabled="busy || !activeRender || !hasDualContract" @click="exportDualPackage">导出双产物（GLB+图集+遮罩+清单/事件/音效）</button>
            <div v-if="dualExportError" class="phase-banner error compact-banner" data-dual-export-error="true" role="alert">{{ dualExportError }}</div>
          </div>
          <div class="inspector-footer primary-stack">
            <div class="row export-buttons">
              <button class="btn" type="button" :disabled="!asset || busy || !spriteRequested || (!activeRender && !isStatic && !loopResolved)" @click="previewAtlas">{{ busy ? '处理中…' : '预览图集' }}</button>
              <button class="btn btn-primary" type="button" :disabled="!asset || busy || !anyOutputSelected || (spriteRequested && !isStatic && !loopResolved)" @click="exportOrPrepare">{{ busy ? busyText : '渲染并导出' }}</button>
            </div>
            <div class="small muted center-note">{{ isHumanoid && !hasDynamic ? '人形资产需先通过真实 Blender 绑定与 Godot 验证。' : '仅导出散件：GLB、图集 PNG、遮罩 PNG；不包含 Godot 工程/manifest/events/音效/验收配置。' }}</div>
          </div>
        </aside>
      </template>

      <div v-else class="empty-state panel full-empty">
        <div class="empty-icon"><Icon name="render" :size="27" /></div>
        <h3>先从资产库选择资产</h3>
        <p>渲染导出会读取真实 GLB 版本并生成可复现的图集与遮罩，不使用占位图冒充输出。</p>
        <button class="btn btn-primary" type="button" @click="router.push('/library')">返回资产库</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.render-shell { min-height: 100%; display: flex; flex-direction: column; }
.export-page { flex: 1; min-height: 0; display: grid; grid-template-columns: 250px minmax(0, 1fr) 292px; gap: 12px; height: calc(100vh - 148px); min-height: 570px; padding-top: 12px; }
.export-actions { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.export-panel-body { flex: 1; min-height: 0; overflow: auto; padding: 12px; }
.export-template { margin-bottom: 10px; }
.export-template select { width: 100%; }
.export-clip-list { display: flex; flex-direction: column; gap: 5px; }
.export-clip-row { display: flex; align-items: center; gap: 8px; width: 100%; min-height: 43px; padding: 4px 8px; border: 1px solid transparent; border-radius: 6px; background: transparent; color: var(--text-secondary); text-align: left; }
.export-clip-row:hover { background: var(--raised); color: var(--text); }
.export-clip-row.selected { background: var(--selection); color: var(--text); border-color: rgba(97, 234, 195, 0.25); }
.export-clip-icon { color: var(--text-secondary); display: inline-flex; }
.export-clip-row.selected .export-clip-icon { color: var(--accent); }
.export-clip-copy { min-width: 0; display: flex; flex-direction: column; }
.export-clip-copy b { font-size: 12.5px; font-weight: 600; }
.export-clip-copy small { color: var(--text-muted); font-size: 10px; }
.export-check-row { display: flex; align-items: center; gap: 8px; height: 31px; font-size: 12.5px; color: var(--text-secondary); }
.export-check-row .badge { margin-left: auto; height: 18px; padding: 0 5px; font-size: 10px; }
.export-check-row.disabled { opacity: 0.66; }
.export-loop-field { display: flex; flex-direction: column; gap: 5px; margin-top: 10px; padding-top: 9px; border-top: 1px solid var(--stroke-soft); }
.export-loop-field select { width: 100%; }
.export-loop-hint { line-height: 1.45; }
.export-scope-note { margin-top: 7px; padding: 7px 8px; border: 1px solid var(--stroke-soft); border-radius: 5px; background: var(--input-bg); color: var(--text-muted); font-size: 10.5px; line-height: 1.5; }
.export-summary { display: grid; grid-template-columns: 1fr auto; gap: 6px 10px; margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--stroke-soft); font-size: 12px; color: var(--text-muted); }
.export-summary b { color: var(--text); font-weight: 500; }
.mini-empty { min-height: 56px; padding: 8px; }
.export-center { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.export-center-head { height: 42px; display: flex; align-items: center; padding: 0 13px; font-weight: 650; font-size: 14px; border-bottom: 1px solid var(--stroke-soft); }
.direction-grid { flex: 1; min-height: 0; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); grid-template-rows: repeat(3, minmax(0, 1fr)); gap: 5px; padding: 8px 10px 5px; }
.direction-cell { min-height: 0; overflow: hidden; border-radius: 4px; border: 1px solid var(--stroke-soft); background: var(--surface-viewer); }
.direction-cell :deep(.glb-viewer) { border-radius: 0; }
.dir-label { position: absolute; left: 7px; top: 5px; z-index: 3; padding: 2px 5px; border-radius: 4px; color: var(--accent); font-size: 10px; font-weight: 700; background: var(--viewer-label-bg); }
.direction-placeholder { height: 100%; display: flex; align-items: center; justify-content: center; color: var(--text-muted); }
.direction-center { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px; color: var(--accent); border-radius: 4px; background: radial-gradient(circle, rgba(97, 234, 195, 0.08), transparent 70%); font-size: 10.5px; }
.direction-center svg { width: 74px; height: 74px; color: var(--accent); opacity: 0.94; }
.frames-panel { flex: none; padding: 5px 12px 10px; border-top: 1px solid var(--stroke-soft); }
.frames-head { display: flex; align-items: center; font-size: 12px; margin-bottom: 6px; }
.frames-strip { display: flex; gap: 8px; overflow: hidden; }
.frame-chip { width: 74px; height: 49px; flex: none; border: 1px solid var(--stroke-soft); border-radius: 5px; display: flex; align-items: center; justify-content: center; gap: 4px; background: var(--input-bg); color: var(--text-muted); font-size: 10px; }
.muted-frame { color: var(--accent); }
.placeholder-chip { border-style: dashed; }
.export-settings .panel-body { padding: 10px 13px 12px; }
.export-settings .form-row { grid-template-columns: 78px minmax(0, 1fr); min-height: 34px; }
.export-settings .form-row select { width: 100%; }
.export-meta { display: grid; grid-template-columns: 1fr auto; gap: 6px 10px; padding-top: 10px; margin-top: 12px; border-top: 1px solid var(--stroke-soft); font-size: 11.5px; color: var(--text-muted); }
.export-meta b { color: var(--text); font-weight: 500; }
.ok-text { color: var(--accent) !important; }
.path-note { display: flex; flex-direction: column; gap: 4px; margin-top: 11px; padding: 8px; border: 1px solid var(--stroke-soft); border-radius: 5px; background: var(--input-bg); }
.path-note code { color: var(--text-secondary); font-size: 10px; word-break: break-all; }
.dual-export-panel { flex: 0 0 auto; margin: 0 10px 8px; padding: 8px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); display: flex; flex-direction: column; gap: 5px; }
.dual-export-head { display: flex; align-items: center; justify-content: space-between; gap: 6px; font-size: 12px; font-weight: 650; color: var(--text); }
.dual-export-panel .btn { min-height: 30px; font-size: 11px; padding: 0 6px; white-space: normal; }
.export-buttons { display: grid; grid-template-columns: 1fr 1.3fr; gap: 7px; }
.export-buttons .btn { padding: 0 8px; }
.full-empty { grid-column: 1 / -1; height: 100%; }
@media (max-width: 1200px) { .export-page { grid-template-columns: 220px minmax(0, 1fr) 265px; } }
@media (max-width: 980px) {
  .export-page { grid-template-columns: minmax(0, 1fr); height: auto; min-height: 0; padding: 8px 0 0; overflow-x: hidden; }
  .export-actions, .export-center, .export-settings { min-width: 0; }
  .export-actions { max-height: 360px; }
  .export-center { min-height: 520px; }
  .export-settings { display: flex; }
  .export-settings .form-row { grid-template-columns: 92px minmax(0, 1fr); }
  .atlas-preview-grid { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto 180px 110px; }
  .export-center-head { height: auto; min-height: 46px; flex-wrap: wrap; padding: 6px 10px; gap: 5px; }
  .preview-switch { margin-right: 0; }
  .export-buttons { grid-template-columns: 1fr; }
}
</style>

<style scoped>
.render-record-card { margin-top: 12px; padding: 9px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); display: flex; flex-direction: column; gap: 4px; font-size: 11px; color: var(--text-muted); }
.render-record-card b { color: var(--text); font-size: 11.5px; }
.preview-switch { margin-right: 8px; }
.preview-switch button { height: 25px; padding: 0 8px; font-size: 11px; border: 0; background: transparent; color: var(--text-muted); }
.preview-switch button.active { background: var(--accent); color: var(--on-accent); }
.atlas-preview-grid { flex: 1; min-height: 0; display: grid; grid-template-columns: 1.3fr 1fr; grid-template-rows: 1fr 100px; gap: 8px; padding: 9px; }
.atlas-preview-card { position: relative; min-height: 0; border: 1px solid var(--stroke-soft); border-radius: 6px; background: repeating-conic-gradient(var(--surface-checker-a) 0% 25%, var(--surface-checker-b) 0% 50%) 50% / 16px 16px; display: flex; align-items: center; justify-content: center; padding: 26px 8px 8px; overflow: hidden; }
.atlas-preview-card.dark { background: var(--surface-deep); }
.atlas-preview-card img { max-width: 100%; max-height: 100%; image-rendering: auto; border: 1px solid rgba(255,255,255,.08); }
.atlas-frame-card { grid-column: 1 / -1; display: flex; align-items: center; gap: 10px; position: relative; padding: 20px 10px 6px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--surface-subtle-strong); }
.atlas-frame-card img { height: 70px; width: 70px; object-fit: contain; background: repeating-conic-gradient(var(--surface-checker-a) 0% 25%, var(--surface-checker-b) 0% 50%) 50% / 10px 10px; }
.frame-chip.selected { border-color: var(--accent); color: var(--accent); background: var(--accent-soft); }
.frames-strip { overflow-x: auto; }
</style>
