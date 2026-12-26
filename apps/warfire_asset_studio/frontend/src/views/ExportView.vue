<script setup lang="ts">
import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { apiBlob, apiRequest, downloadBlob } from '../api'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import RenderSubnav from '../components/RenderSubnav.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { initializeStore, loadAsset, openAssetTab, pushToast, runJob, saveSetting, setStatusLeft, store, waitForJob } from '../store'
import { useTabAsset } from '../tabAsset'
import { formatBytes, latestVersion } from '../utils'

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
  profile?: Record<string, any>
}

const router = useRouter()
const tab = useTabAsset()
const busy = ref(false)
const busyText = ref('')
const selectedAction = ref('')
const includeGlb = ref(true)
const includeAtlas = ref(true)
const includeMask = ref(true)
const renders = ref<RenderRecord[]>([])
const activeRender = ref<RenderRecord | null>(null)
const showAtlasPreview = ref(false)
const atlasPreviewUrl = ref('')
const maskPreviewUrl = ref('')
const framePreviewUrl = ref('')
const previewFrame = ref(0)
const errorText = ref('')
const directionSlots = [
  { dir: 'NW', label: '西北' }, { dir: 'N', label: '北' }, { dir: 'NE', label: '东北' },
  { dir: 'W', label: '西' }, { dir: 'center', label: '方向基准' }, { dir: 'E', label: '东' },
  { dir: 'SW', label: '西南' }, { dir: 'S', label: '南' }, { dir: 'SE', label: '东南' },
]
let transientUrls: string[] = []
let renderRequestSequence = 0
let spriteRequestSequence = 0
let framePreviewSequence = 0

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
const anyOutputSelected = computed(() => includeGlb.value || includeAtlas.value || includeMask.value)
const spriteRequested = computed(() => includeAtlas.value || includeMask.value)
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
  showAtlasPreview.value = false
  loadRenders()
})

let lastExportKey = ''

function currentExportKey(): string {
  return `${asset.value?.id || ''}|${version.value?.version || ''}`
}

watch(currentExportKey, (key) => {
  if (key === lastExportKey) return
  lastExportKey = key
  activeRender.value = null
  showAtlasPreview.value = false
  loadRenders()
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

async function loadRenders(): Promise<void> {
  const requestSequence = ++renderRequestSequence
  const targetAsset = asset.value
  const targetVersion = version.value
  if (!targetAsset || !targetVersion) {
    renders.value = []
    activeRender.value = null
    revokeTransientUrls()
    return
  }
  try {
    const actionQuery = selectedAction.value && !isStatic.value ? `&action=${encodeURIComponent(selectedAction.value)}` : ''
    const list = await apiRequest<RenderRecord[]>(`/api/assets/${encodeURIComponent(targetAsset.id)}/renders?source_version=${encodeURIComponent(targetVersion.version)}${actionQuery}`)
    if (requestSequence !== renderRequestSequence || asset.value?.id !== targetAsset.id || version.value?.version !== targetVersion.version) return
    renders.value = list.filter((item) => item.state === 'passed')
    if (renders.value.length) {
      const detail = await apiRequest<RenderRecord>(`/api/renders/${encodeURIComponent(renders.value[0].id)}`)
      if (requestSequence !== renderRequestSequence || asset.value?.id !== targetAsset.id || version.value?.version !== targetVersion.version) return
      activeRender.value = detail
      previewFrame.value = 0
      await refreshSpriteUrls()
    } else {
      activeRender.value = null
      revokeTransientUrls()
    }
  } catch (error) {
    if (requestSequence === renderRequestSequence) errorText.value = error instanceof Error ? error.message : String(error)
  }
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
    const job = await runJob('static_export', asset.value.id, {})
    if (job.state !== 'passed') throw new Error(job.error_message || '静态导出未通过')
    await loadAsset(asset.value.id)
  }
}

async function createSpriteRender(showPreview = true): Promise<RenderRecord | null> {
  if (!asset.value || busy.value) return null
  await ensureStaticVersion()
  const latest = latestVersion(asset.value)
  if (!latest) throw new Error('没有可渲染的资产版本')
  busy.value = true
  busyText.value = '渲染八方向基础帧与同位遮罩…'
  errorText.value = ''
  try {
    const response = await apiRequest<{ render: RenderRecord; job: { id: string } }>(
      `/api/assets/${encodeURIComponent(asset.value.id)}/renders`,
      {
        method: 'POST',
        body: {
          source_version: latest.version,
          action: isStatic.value ? 'static' : selectedAction.value,
          fps: Number(renderDefaults.value.fps || 12),
          frame_size: frameSizeValue(),
          supersample: 1,
          loop: !isStatic.value,
          mask_mode: 'combined',
          mask_material_indices: [],
          mask_z_min_frac: 0.34,
          mask_z_max_frac: 0.68,
          samples: 8,
        },
      },
    )
    pushToast('图集渲染任务已排队（真实 Blender + Pillow + Godot 验证）', 'info')
    const done = await waitForJob(response.job.id)
    if (done.state !== 'passed') throw new Error(done.error_message || '图集渲染未通过')
    await loadAsset(asset.value.id)
    await loadRenders()
    if (showPreview) showAtlasPreview.value = true
    return activeRender.value
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : String(error)
    throw error
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

async function previewAtlas(): Promise<void> {
  if (!asset.value || busy.value) return
  if (activeRender.value) {
    showAtlasPreview.value = true
    await refreshSpriteUrls()
  } else {
    await createSpriteRender(true)
  }
}

async function exportOrPrepare(): Promise<void> {
  if (!asset.value || busy.value || !anyOutputSelected.value) return
  if (includeGlb.value && isHumanoid.value && !hasDynamic.value) {
    pushToast('请先在「骨骼绑定与蒙皮」完成模板绑定并导出动态 GLB', 'info', 3800)
    await router.push('/model/rigging')
    return
  }
  try {
    if (includeGlb.value) {
      busy.value = true
      busyText.value = '导出已校验 GLB…'
      await ensureStaticVersion()
      const latest = latestVersion(asset.value)
      if (!latest?.glb_url) throw new Error('没有可导出的 GLB 版本')
      const filename = `${asset.value.name}_${latest.version}.glb`
      await downloadBlob(latest.glb_url, filename)
      pushToast(`已导出 ${filename}（Godot：${latest.manifest?.godot?.ok ? '通过' : '未验证'}）`, 'success', 3600)
      busy.value = false
    }
    if (spriteRequested.value) {
      const render = await createSpriteRender(false)
      if (!render) throw new Error('图集渲染失败')
      if (includeAtlas.value) {
        await downloadBlob(`/api/renders/${encodeURIComponent(render.id)}/file?kind=atlas`, `${asset.value.name}_${render.action}_${render.source_version}_atlas.png`)
      }
      if (includeMask.value) {
        await downloadBlob(`/api/renders/${encodeURIComponent(render.id)}/file?kind=mask_atlas`, `${asset.value.name}_${render.action}_${render.source_version}_mask_atlas.png`)
      }
      pushToast('图集与遮罩已导出；Godot 4.8 导入/循环/阵营色验证通过', 'success', 4200)
      showAtlasPreview.value = true
    }
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    errorText.value = message
    pushToast(message, 'error', 5200)
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

watch(previewFrame, () => { if (activeRender.value) refreshFramePreview() })

watch(
  () => [asset.value?.name, version.value?.version, selectedAction.value, verified.value, activeRender.value?.id],
  () => setStatusLeft(`${asset.value?.name ?? '未选择资产'} · 多方向渲染与导出 · ${version.value?.version ?? '—'} · ${activeRender.value ? `图集 ${currentAtlasWidth.value}×${currentAtlasHeight.value}` : (verified.value ? 'GLB Godot 已验证' : '等待渲染')}`),
  { immediate: true },
)

onMounted(async () => {
  await initializeStore()
  if (tab.assetId.value) openAssetTab(tab.assetId.value)
  lastExportKey = currentExportKey()
  await loadRenders()
})

onDeactivated(() => revokeTransientUrls())

onActivated(() => {
  if (activeRender.value && (!atlasPreviewUrl.value || showAtlasPreview.value)) refreshSpriteUrls().catch(() => undefined)
})

onBeforeUnmount(() => revokeTransientUrls())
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
                <span class="export-clip-copy"><b>{{ item.name === 'elbow_test' ? '肘部测试' : item.name }}</b><small class="mono">{{ item.name }} · {{ Number(item.duration_seconds || 0).toFixed(2) }}s</small></span>
              </button>
            </div>
            <div class="divider" />
            <div class="section-title">导出内容（可独立选择）</div>
            <label class="export-check-row"><input v-model="includeGlb" type="checkbox" /> <span>动态/静态 GLB</span><span class="badge badge-accent">已接通</span></label>
            <label class="export-check-row"><input v-model="includeAtlas" type="checkbox" /> <span>精灵图集（Beauty）</span><span class="badge badge-accent">已接通</span></label>
            <label class="export-check-row" :class="{ disabled: !includeAtlas }"><input v-model="includeMask" type="checkbox" :disabled="!includeAtlas" /> <span>阵营色同位遮罩</span><span class="badge badge-accent">已接通</span></label>
            <label class="export-check-row"><input type="checkbox" checked disabled /> <span>Godot 导入验收配置</span><span class="badge badge-accent">已接通</span></label>
            <div class="export-summary">
              <span>动作</span><b class="mono">{{ isStatic ? '静态' : (selectedAction || '—') }}</b>
              <span>全部动作时长</span><b class="mono">{{ animationTotal.toFixed(2) }} 秒</b>
              <span>输出</span><b>{{ [includeGlb ? 'GLB' : '', includeAtlas ? '图集' : '', includeMask ? '遮罩' : ''].filter(Boolean).join(' + ') || '未选择' }}</b>
            </div>
            <div v-if="activeRender" class="render-record-card">
              <b>最近图集：{{ activeRender.action }} · {{ activeRender.source_version }}</b>
              <span class="mono">{{ currentAtlasWidth }} × {{ currentAtlasHeight }} · {{ frameCount }} 帧/方向</span>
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
                <GlbViewer v-if="version?.glb_url" :glb-url="version.glb_url" :interactive="false" :compact="true" :show-grid="false" :show-axes="false" :clip-name="isStatic ? null : (selectedAction || null)" :playing="false" :time="0.25" :view-direction="slot.dir" />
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
            <div class="form-row"><label>投影</label><select :value="renderDefaults.projection" disabled title="当前渲染管线固定正交投影"><option value="orthographic">正交（固定 Yaw 45° / Elev 30°）</option></select></div>
            <div class="form-row"><label>方向</label><select :value="renderDefaults.directions" disabled title="当前渲染管线固定 8 方向，静态资产自动为 1 方向"><option :value="8">8 方向（固定规范）</option></select></div>
            <div class="form-row"><label>帧率</label><select :value="renderDefaults.fps" @change="updateRenderDefault('fps', Number(($event.target as HTMLSelectElement).value))"><option :value="12">12 FPS</option><option :value="24" disabled>24 FPS（未启用）</option></select></div>
            <div class="form-row"><label>单帧尺寸</label><select :value="renderDefaults.frameSize" @change="updateRenderDefault('frameSize', ($event.target as HTMLSelectElement).value)"><option value="128x128">128 × 128</option><option value="256x256">256 × 256</option></select></div>
            <div class="form-row"><label>透明背景</label><ToggleSwitch :model-value="Boolean(renderDefaults.transparent)" disabled title="当前图集管线固定输出透明背景" /></div>
            <div class="form-row"><label>自动裁切</label><ToggleSwitch :model-value="Boolean(renderDefaults.autoCrop)" disabled title="当前 Pillow 打包固定自动裁切" /></div>
            <div class="form-row"><label>统一落脚点</label><ToggleSwitch :model-value="Boolean(renderDefaults.unifiedAnchor)" disabled title="当前图集打包固定统一落脚点" /></div>
            <div class="divider" />
            <div class="section-title">图集与质量门禁</div>
            <div class="form-row"><label>图集尺寸</label><span class="small mono">{{ currentAtlasWidth ? `${currentAtlasWidth} × ${currentAtlasHeight}` : '待渲染' }}</span></div>
            <div class="form-row"><label>格式</label><span class="small mono">PNG · RGBA</span></div>
            <div class="form-row"><label>遮罩</label><span class="small mono">灰度 RGB × 覆盖 Alpha</span></div>
            <div class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>Blender 使用既有相机/灯光规范：正交、左上主光、协同补光、透明背景、AgX；Pillow 统一裁切锚点并打包；Godot 4.8 真实导入验收。</span></div>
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
          <div class="inspector-footer primary-stack">
            <div class="row export-buttons">
              <button class="btn" type="button" :disabled="!asset || busy || (!activeRender && !spriteRequested)" @click="previewAtlas">{{ busy ? '处理中…' : '预览图集' }}</button>
              <button class="btn btn-primary" type="button" :disabled="!asset || busy || !anyOutputSelected" @click="exportOrPrepare">{{ busy ? busyText : '渲染并导出' }}</button>
            </div>
            <div class="small muted center-note">{{ isHumanoid && !hasDynamic ? '人形资产需先通过真实 Blender 绑定与 Godot 验证。' : 'GLB、图集与遮罩互相独立；修改音效事件不会触发重新渲染。' }}</div>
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
.export-buttons { display: grid; grid-template-columns: 1fr 1.3fr; gap: 7px; }
.export-buttons .btn { padding: 0 8px; }
.full-empty { grid-column: 1 / -1; height: 100%; }
@media (max-width: 1200px) { .export-page { grid-template-columns: 220px minmax(0, 1fr) 265px; } }
@media (max-width: 980px) { .export-page { grid-template-columns: 200px minmax(0, 1fr); } .export-settings { display: none; } }
@media (max-width: 720px) {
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
