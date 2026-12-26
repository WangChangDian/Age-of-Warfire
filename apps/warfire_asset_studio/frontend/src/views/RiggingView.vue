<script setup lang="ts">
import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import ModelSubnav from '../components/ModelSubnav.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { initializeStore, loadAsset, openAssetTab, pushToast, runJob, saveSetting, setStatusLeft, store } from '../store'
import { useTabAsset } from '../tabAsset'
import { useTabGuard } from '../tabGuards'
import type { VersionManifest } from '../types'
import { BONE_HIERARCHY, boneLabel, formatNumber, latestVersion } from '../utils'

const router = useRouter()
const tab = useTabAsset()
const selectedBone = ref('forearm.R')
const boneSearch = ref('')
const showSkeleton = ref(true)
const wireframe = ref(false)
const playingTest = ref(false)
const busy = ref(false)
const busyText = ref('')
const viewerKey = ref(0)
const selectedTemplate = ref('standard_humanoid_18')
const brushEnabled = ref(false)
const brushMode = ref<'add' | 'subtract' | 'smooth'>('add')
const brushRadius = ref(0.20)
const brushStrength = ref(0.50)
const weightStrokes = ref<WeightStroke[]>([])
const redoStrokes = ref<WeightStroke[]>([])
const weightPreviewVersionId = ref('')
const weightPreviewFingerprint = ref('')
const weightSummary = ref<Record<string, any> | null>(null)
const keydownActive = ref(false)
let componentActive = false
let componentMounted = false
let storeReady = false
let lifecycleEpoch = 0

function rigActive(epoch: number): boolean {
  return componentMounted && componentActive && epoch === lifecycleEpoch
}

interface WeightStroke {
  bone: string
  center: number[]
  radius: number
  strength: number
  mode: 'add' | 'subtract' | 'smooth'
  mesh: string
}

const asset = tab.asset
const version = computed(() => latestVersion(asset.value))
const weightPreviewVersion = computed(() => {
  if (!weightPreviewVersionId.value) return null
  return asset.value?.versions?.find((item) => item.version === weightPreviewVersionId.value) || null
})
const displayVersion = computed(() => weightPreviewVersion.value || version.value)
const inspection = computed(() => displayVersion.value?.inspection ?? null)
const previewUrl = computed(() => displayVersion.value?.glb_url ?? null)
const isStatic = computed(() => ['building', 'static', 'environment'].includes(asset.value?.kind ?? ''))
const isHumanoid = computed(() => ['humanoid', 'unit', 'character'].includes(asset.value?.kind ?? ''))
const hasSkin = computed(() => Boolean(inspection.value?.rig?.has_skin))
const clips = computed(() => inspection.value?.animations?.names ?? [])
const testClip = computed(() => (clips.value.includes('elbow_test') ? 'elbow_test' : clips.value[0] ?? null))
const manifest = computed(() => version.value?.manifest as VersionManifest | undefined)
const reusedExisting = computed(() => Boolean(manifest.value?.rig?.reused_existing_rig))
const savedRig = computed(() => version.value?.operation === 'rig' && hasSkin.value)

const templateOptions = computed(() => store.library?.rig_templates ?? [{ id: 'standard_humanoid_18', name: '标准人形', version: '1.0.0' }])

interface BoneRow { name: string; depth: number; parent: string | null; present: boolean }
const boneRows = computed<BoneRow[]>(() => {
  const present = new Set(inspection.value?.rig?.joint_names ?? [])
  const base = BONE_HIERARCHY.map((row) => ({ ...row, present: present.size ? present.has(row.name) : true }))
  if (present.size) {
    const known = new Set(base.map((r) => r.name))
    for (const name of present) {
      if (!known.has(name)) base.push({ name, depth: 0, parent: null, present: true })
    }
  }
  const q = boneSearch.value.trim().toLowerCase()
  return base.filter((r) => !q || r.name.toLowerCase().includes(q) || boneLabel(r.name).toLowerCase().includes(q))
})

const bindingStatusLabel = computed(() => {
  if (isStatic.value) return '静态跳过'
  if (busy.value) return '绑定中…'
  if (savedRig.value) return hasSkin.value ? `已绑定 · ${inspection.value?.rig?.joint_count ?? 0} 骨` : '已保存'
  if (hasSkin.value) return `已有绑定 · ${inspection.value?.rig?.joint_count ?? 0} 骨`
  return '待绑定'
})
const bindingStatusTone = computed(() => {
  if (isStatic.value) return 'muted'
  if (busy.value) return 'info'
  if (hasSkin.value) return 'pass'
  return 'warn'
})
const selectedBoneLabel = computed(() => `${boneLabel(selectedBone.value)}（${selectedBone.value}）`)
const targetHeight = computed(() => Number(store.preprocessDefaults.targetHeight || 1.8))
const presentJoints = computed(() => new Set(inspection.value?.rig?.joint_names ?? []))
const selectedBoneAvailable = computed(() => hasSkin.value && presentJoints.value.has(selectedBone.value))
const brushActive = computed(() => Boolean(hasSkin.value && selectedBoneAvailable.value && brushEnabled.value && !busy.value))
const weightStrokesFingerprint = computed(() => JSON.stringify(weightStrokes.value))
const weightPreviewMatches = computed(() => Boolean(weightPreviewVersionId.value && weightPreviewFingerprint.value === weightStrokesFingerprint.value))
const weightDirty = computed(() => weightStrokes.value.length > 0)
const weightPreviewBusy = computed(() => busy.value && busyText.value.includes('权重预览'))
const weightApplyBusy = computed(() => busy.value && busyText.value.includes('应用权重'))

function handleBrushStroke(stroke: { center: number[]; radius: number; strength: number; mode: string; mesh: string }): void {
  if (!brushActive.value || busy.value) return
  if (weightStrokes.value.length >= 500) {
    pushToast('单次权重修正最多 500 笔，请先应用或清空笔迹', 'error')
    return
  }
  const mode = ['add', 'subtract', 'smooth'].includes(stroke.mode) ? stroke.mode as WeightStroke['mode'] : 'add'
  weightStrokes.value.push({
    bone: selectedBone.value,
    center: [...stroke.center],
    radius: stroke.radius,
    strength: stroke.strength,
    mode,
    mesh: stroke.mesh,
  })
  redoStrokes.value = []
  weightPreviewVersionId.value = ''
  weightPreviewFingerprint.value = ''
}

function invalidateWeightPreview(): void {
  weightPreviewVersionId.value = ''
  weightPreviewFingerprint.value = ''
}

function undoWeightStroke(): void {
  if (!weightStrokes.value.length || busy.value) return
  const stroke = weightStrokes.value.pop()
  if (stroke) redoStrokes.value.push(stroke)
  invalidateWeightPreview()
}

function redoWeightStroke(): void {
  if (!redoStrokes.value.length || busy.value) return
  const stroke = redoStrokes.value.pop()
  if (stroke) weightStrokes.value.push(stroke)
  invalidateWeightPreview()
}

function clearWeightStrokes(): void {
  if (busy.value) return
  weightStrokes.value = []
  redoStrokes.value = []
  invalidateWeightPreview()
  weightSummary.value = null
  pushToast('已清空未保存的权重笔迹，模型保持当前版本权重', 'info')
}

function onWeightKeydown(event: KeyboardEvent): void {
  if (!componentActive || !componentMounted) return
  const target = event.target as HTMLElement | null
  if (target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)) return
  if (!(event.metaKey || event.ctrlKey) || event.key.toLowerCase() !== 'z') return
  event.preventDefault()
  if (event.shiftKey) redoWeightStroke()
  else undoWeightStroke()
}

async function previewWeights(): Promise<void> {
  if (!asset.value || !version.value || !weightStrokes.value.length || busy.value) return
  const epoch = lifecycleEpoch
  busy.value = true
  busyText.value = '正在生成权重预览并复检…'
  playingTest.value = false
  try {
    const job = await runJob('weight_edit', asset.value.id, {
      source_version: version.value.version,
      strokes: weightStrokes.value,
      preview: true,
    })
    if (!rigActive(epoch)) return
    if (job.state !== 'passed') throw new Error(job.error_message || '权重预览任务未通过')
    const result = (job.result || {}) as Record<string, any>
    weightPreviewVersionId.value = String(result.version || '')
    weightPreviewFingerprint.value = weightStrokesFingerprint.value
    weightSummary.value = (result.weight_edit || {}) as Record<string, any>
    await loadAsset(asset.value.id)
    if (!rigActive(epoch)) return
    pushToast(`权重候选 ${result.version || ''} 已通过归一化与变形复检，尚未发布`, 'success')
  } catch (error) {
    if (rigActive(epoch)) pushToast(error instanceof Error ? error.message : String(error), 'error', 5600)
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

async function applyWeights(showSuccess = true): Promise<boolean> {
  if (!asset.value || !version.value || !weightStrokes.value.length || busy.value) return false
  const epoch = lifecycleEpoch
  busy.value = true
  busyText.value = '正在应用权重并复检…'
  playingTest.value = false
  try {
    const job = await runJob('weight_edit', asset.value.id, {
      source_version: version.value.version,
      strokes: weightStrokes.value,
      preview: false,
    })
    if (!rigActive(epoch)) return false
    if (job.state !== 'passed') throw new Error(job.error_message || '权重修正未通过')
    const result = (job.result || {}) as Record<string, any>
    weightSummary.value = (result.weight_edit || {}) as Record<string, any>
    weightStrokes.value = []
    redoStrokes.value = []
    invalidateWeightPreview()
    await loadAsset(asset.value.id)
    if (!rigActive(epoch)) return false
    viewerKey.value += 1
    if (showSuccess) pushToast(`权重修正版本 ${result.version || ''} 已通过复检并发布`, 'success')
    return true
  } catch (error) {
    if (rigActive(epoch)) pushToast(error instanceof Error ? error.message : String(error), 'error', 5600)
    return false
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

async function performBind(): Promise<void> {
  if (!asset.value || busy.value || isStatic.value) return
  const epoch = lifecycleEpoch
  busy.value = true
  busyText.value = '正在模板绑定、自动权重、导出与 Godot 验证…'
  playingTest.value = false
  try {
    const params: Record<string, unknown> = {
      template_id: selectedTemplate.value,
      auto_ground: Boolean(store.preprocessDefaults.autoGround),
    }
    if (store.preprocessDefaults.normalizeSize) params.target_height = targetHeight.value
    const job = await runJob('rig', asset.value.id, params)
    if (!rigActive(epoch)) return
    if (job.state !== 'passed') throw new Error(job.error_message || '绑定任务未通过')
    await loadAsset(asset.value.id)
    if (!rigActive(epoch)) return
    showSkeleton.value = true
    viewerKey.value += 1
    selectedBone.value = 'forearm.R'
    pushToast(reusedExisting.value ? '已复用原骨架与动作，并发布新版本' : '绑定已完成，动态 GLB 通过 Godot 验证', 'success')
  } catch (error) {
    if (rigActive(epoch)) pushToast(error instanceof Error ? error.message : String(error), 'error', 5200)
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

async function exportStatic(): Promise<void> {
  if (!asset.value || busy.value) return
  const epoch = lifecycleEpoch
  busy.value = true
  busyText.value = '正在执行静态导出与 Godot 导入验证…'
  try {
    const job = await runJob('static_export', asset.value.id, {})
    if (!rigActive(epoch)) return
    if (job.state !== 'passed') throw new Error(job.error_message || '静态导出未通过')
    await loadAsset(asset.value.id)
    if (!rigActive(epoch)) return
    viewerKey.value += 1
    pushToast('静态资产已跳过绑骨并导出，Godot 验证通过', 'success')
  } catch (error) {
    if (rigActive(epoch)) pushToast(error instanceof Error ? error.message : String(error), 'error', 5200)
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

function updateNormalizeSize(value: boolean): void {
  store.preprocessDefaults.normalizeSize = value
  saveSetting('preprocess_defaults', { ...store.preprocessDefaults }).catch(() => undefined)
}

watch(
  () => [asset.value?.name, version.value?.version, bindingStatusLabel.value, selectedBone.value],
  () => setStatusLeft(`${asset.value?.name ?? '未选择资产'} / ${isStatic.value ? '静态跳过绑骨' : bindingStatusLabel.value} / ${selectedBoneLabel.value}`),
  { immediate: true },
)

watch(
  () => asset.value?.id,
  () => {
    weightStrokes.value = []
    redoStrokes.value = []
    brushEnabled.value = false
    invalidateWeightPreview()
    weightSummary.value = null
  },
)

watch(
  () => selectedBone.value,
  () => {
    if (!selectedBoneAvailable.value) brushEnabled.value = false
  },
)

useTabGuard({
  key: tab.guardKey('model-rigging-weight-edit'),
  path: '/model/rigging',
  tabKey: tab.tabKey,
  assetId: tab.assetId,
  label: '蒙皮权重笔刷',
  dirty: weightDirty,
  save: () => applyWeights(false),
  discard: () => {
    weightStrokes.value = []
    redoStrokes.value = []
    invalidateWeightPreview()
  },
})

function attachWeightKeydown(): void {
  if (!componentMounted) return
  componentActive = true
  keydownActive.value = true
  window.addEventListener('keydown', onWeightKeydown)
}

function detachWeightKeydown(): void {
  componentActive = false
  keydownActive.value = false
  lifecycleEpoch += 1
  window.removeEventListener('keydown', onWeightKeydown)
}

function syncRigActivation(): void {
  if (!componentMounted || !componentActive || !storeReady) return
  if (tab.assetId.value) openAssetTab(tab.assetId.value)
  const templates = templateOptions.value
  if (templates.length && !templates.some((t) => t.id === selectedTemplate.value)) selectedTemplate.value = String(templates[0].id)
}

onMounted(async () => {
  componentMounted = true
  attachWeightKeydown()
  await initializeStore()
  storeReady = true
  syncRigActivation()
})

onActivated(() => {
  attachWeightKeydown()
  syncRigActivation()
})
onDeactivated(() => detachWeightKeydown())
onBeforeUnmount(() => {
  componentMounted = false
  detachWeightKeydown()
})
</script>

<template>
  <div class="rig-shell" :data-keydown-active="keydownActive ? 'true' : 'false'" :data-weight-strokes="weightStrokes.length">
    <ModelSubnav />
    <div class="page rig-page">
      <template v-if="asset">
        <aside class="rig-tree panel">
          <div class="panel-head">骨骼层级</div>
          <div class="tree-search search-field"><Icon name="search" :size="15" /><input v-model="boneSearch" type="search" placeholder="搜索骨骼" /></div>
          <div class="bone-list">
            <button
              v-for="row in boneRows"
              :key="row.name"
              class="bone-row"
              :class="{ selected: selectedBone === row.name, missing: !row.present }"
              :style="{ paddingLeft: `${12 + row.depth * 15}px` }"
              type="button"
              @click="selectedBone = row.name"
            >
              <span class="bone-caret" :style="{ opacity: row.depth === 0 || row.present ? 1 : 0.2 }"><Icon name="arrowDown" :size="11" /></span>
              <Icon name="bone" :size="15" />
              <span class="bone-label ellipsis">{{ boneLabel(row.name) }}</span>
              <span class="bone-id mono ellipsis">{{ row.name }}</span>
            </button>
          </div>
          <div class="bone-legend">
            <span class="small muted">模板：{{ hasSkin ? (reusedExisting ? '已复用现有骨架' : 'standard_humanoid_18') : isStatic ? '静态资产跳过' : '待执行绑定' }}</span>
          </div>
        </aside>

        <section class="rig-center panel">
          <div class="rig-viewer-wrap">
            <GlbViewer
              :key="viewerKey"
              :glb-url="previewUrl"
              :interactive="true"
              :show-grid="true"
              :show-axes="true"
              :show-skeleton="showSkeleton && hasSkin"
              :wireframe="wireframe"
              :clip-name="testClip"
              :playing="playingTest"
              :loop="true"
              :weight-brush="brushActive"
              :brush-radius="brushRadius"
              :brush-strength="brushStrength"
              :brush-mode="brushMode"
              view-direction="FRONT"
              @brush="handleBrushStroke"
              @ended="playingTest = false"
            />
            <div class="viewer-label">{{ isStatic ? '静态资产预览' : hasSkin ? '三维预览 · 骨架叠加' : '三维预览 · 等待绑定' }}</div>
            <div class="viewer-meta-right" v-if="inspection?.bounds">{{ formatNumber(inspection.summary?.triangle_count) }} 三角面 · 高 {{ inspection.bounds.height.toFixed(3) }} m</div>
            <div class="rig-toolbar viewer-toolbar">
              <button type="button" :class="{ active: wireframe }" @click="wireframe = !wireframe"><Icon name="cube" :size="14" /> 线框</button>
              <button type="button" :class="{ active: showSkeleton && hasSkin }" :disabled="!hasSkin" @click="showSkeleton = !showSkeleton"><Icon name="bone" :size="14" /> 骨骼</button>
              <button type="button" @click="viewerKey += 1"><Icon name="focus" :size="14" /> 重置视角</button>
            </div>
            <div class="weight-legend" :class="{ active: brushActive }">
              <span>{{ brushActive ? `权重笔刷 · ${selectedBone} · 已记录 ${weightStrokes.length} 笔（半径 ${brushRadius.toFixed(2)} m）` : '权重笔刷已关闭；开启后在模型表面左键拖动' }}</span>
            </div>
            <div v-if="isStatic" class="rig-bypass-banner"><Icon name="info" :size="15" /> 静态建筑 / 环境资产自动跳过绑骨与动作，直接进入静态导出。</div>
            <div v-else-if="!hasSkin" class="rig-bypass-banner"><Icon name="info" :size="15" /> 尚未绑定：点击右侧「保存绑定」将由 Blender 后台执行模板绑定与自动权重。</div>
          </div>
          <div class="rig-footer-line">
            <span class="ellipsis"><Icon name="cube" :size="14" /> {{ asset.source_filename || asset.name }} <span class="muted">/ {{ asset.id }}</span></span>
            <span class="spacer" />
            <span class="small muted">当前版本 {{ version?.version ?? '—' }} · {{ version?.operation === 'rig' ? '绑定版本' : version?.operation === 'static_export' ? '静态导出版本' : '原始导入' }}</span>
          </div>
        </section>

        <aside class="rig-inspector inspector-panel panel">
          <div class="panel-head">骨骼与蒙皮</div>
          <div class="panel-body">
            <div class="form-row"><label>骨架模板</label><select v-model="selectedTemplate" :disabled="isStatic || busy"><option v-for="tpl in templateOptions" :key="String(tpl.id)" :value="String(tpl.id)">{{ tpl.name }}（{{ String(tpl.id) }}）</option></select></div>
            <div class="form-row"><label>绑定状态</label><span class="status-pill" :class="bindingStatusTone"><i class="dot" /> {{ bindingStatusLabel }}</span></div>
            <div class="form-row"><label>显示骨骼</label><ToggleSwitch :model-value="showSkeleton && hasSkin" :disabled="!hasSkin || isStatic" @update:model-value="showSkeleton = $event" /></div>
            <div class="form-row"><label>权重笔刷</label><ToggleSwitch :model-value="brushActive" :disabled="!hasSkin || !selectedBoneAvailable || busy" title="开启后在模型表面左键拖动落笔；关闭后可旋转查看" @update:model-value="brushEnabled = $event" /></div>
            <div class="divider" />
            <div class="form-row"><label>当前骨骼</label><select v-model="selectedBone" :disabled="isStatic"><option v-for="row in boneRows" :key="row.name" :value="row.name">{{ boneLabel(row.name) }} · {{ row.name }}</option></select></div>
            <div class="form-row"><label>统一尺寸</label><ToggleSwitch :model-value="Boolean(store.preprocessDefaults.normalizeSize)" :disabled="isStatic || busy" title="绑定时按目标身高等比归一化" @update:model-value="updateNormalizeSize" /></div>
            <div class="form-row" v-if="store.preprocessDefaults.normalizeSize"><label>目标身高</label><input v-model.number="store.preprocessDefaults.targetHeight" type="number" step="0.01" min="0.3" max="4" :disabled="isStatic || busy" /></div>
            <div class="divider" />
            <div class="subhead-row"><span class="section-title">权重修正</span><span class="help-dot" title="真实修改目标骨骼权重；应用前先归一化并限制最多 4 个影响；先预览后发布新版本">?</span></div>
            <div class="segmented weight-modes">
              <button type="button" :class="{ active: brushMode === 'add' }" :disabled="!hasSkin || busy" @click="brushMode = 'add'">增加</button>
              <button type="button" :class="{ active: brushMode === 'subtract' }" :disabled="!hasSkin || busy" @click="brushMode = 'subtract'">减少</button>
              <button type="button" :class="{ active: brushMode === 'smooth' }" :disabled="!hasSkin || busy" @click="brushMode = 'smooth'">平滑</button>
            </div>
            <div class="slider-row" :class="{ disabled: !hasSkin || busy }"><label>笔刷半径</label><input v-model.number="brushRadius" type="range" min="0.03" max="0.6" step="0.01" :disabled="!hasSkin || busy" /><span class="mono">{{ brushRadius.toFixed(2) }}m</span></div>
            <div class="slider-row" :class="{ disabled: !hasSkin || busy }"><label>笔刷强度</label><input v-model.number="brushStrength" type="range" min="0.05" max="1" step="0.05" :disabled="!hasSkin || busy" /><span class="mono">{{ brushStrength.toFixed(2) }}</span></div>
            <div v-if="hasSkin && !selectedBoneAvailable" class="phase-banner warning compact-banner"><Icon name="warning" :size="14" /><span>当前骨骼 {{ selectedBone }} 不在此模型骨架中，不能作为笔刷目标。</span></div>
            <div class="weight-history-row">
              <button class="btn btn-sm" type="button" :disabled="!weightStrokes.length || busy" @click="undoWeightStroke"><Icon name="undo" :size="13" /> 撤销</button>
              <button class="btn btn-sm" type="button" :disabled="!redoStrokes.length || busy" @click="redoWeightStroke"><Icon name="redo" :size="13" /> 重做</button>
              <button class="btn btn-sm" type="button" :disabled="!weightStrokes.length || busy" @click="clearWeightStrokes">清空</button>
              <span class="small muted">{{ weightStrokes.length }} 笔待应用</span>
            </div>
            <div v-if="weightStrokes.length" class="weight-edit-box">
              <div class="small muted">{{ weightPreviewMatches ? `候选 ${weightPreviewVersionId} 已通过复检，尚未发布` : '先预览检查变形；预览只生成候选版本，不改变当前正式版本' }}</div>
              <div class="weight-action-row">
                <button class="btn btn-sm" type="button" :disabled="busy" @click="previewWeights"><Icon name="search" :size="13" /> {{ weightPreviewBusy ? '预览中…' : '预览权重' }}</button>
                <button class="btn btn-primary btn-sm" type="button" :disabled="busy || !weightPreviewMatches" @click="applyWeights(true)"><Icon name="check" :size="13" /> {{ weightApplyBusy ? '应用中…' : '应用并发布' }}</button>
              </div>
            </div>
            <div v-if="weightSummary" class="weight-summary small muted">
              最近结果：修改 {{ weightSummary.changed_vertices ?? 0 }} 顶点；未绑定 {{ weightSummary.weight_validation?.unweighted_vertices ?? 0 }}；最大影响 {{ weightSummary.weight_validation?.max_influences ?? 0 }}；变形位移 {{ weightSummary.deformation_check?.max_displacement ?? 0 }} m
            </div>
            <div class="divider" />
            <div class="subhead-row"><span class="section-title">测试动作</span></div>
            <div class="test-action-row">
              <select :value="testClip ?? ''" disabled><option :value="testClip ?? ''">{{ testClip === 'elbow_test' ? '肘部测试（elbow_test）' : testClip || '尚无动作' }}</option></select>
              <button class="btn btn-icon" type="button" :disabled="!hasSkin || !testClip || busy" :title="playingTest ? '暂停测试动作' : '播放测试动作'" @click="playingTest = !playingTest"><Icon :name="playingTest ? 'pause' : 'play'" :size="16" /></button>
            </div>
            <div class="rig-note"><Icon name="info" :size="14" /><span>{{ reusedExisting ? '检测到有效蒙皮：默认复用原骨架与动作，不重复重建。' : '当前使用标准模板 + Blender 自动权重；UniRig/Kimodo 保持可选探测。' }}</span></div>
            <div v-if="hasSkin && inspection?.rig" class="rig-stats">
              <div><span>骨骼</span><b class="mono">{{ inspection.rig.joint_count }}</b></div>
              <div><span>未绑定顶点</span><b class="mono">{{ inspection.rig.unweighted_vertices }}</b></div>
              <div><span>最大影响</span><b class="mono">{{ inspection.rig.max_influences }}</b></div>
              <div><span>权重误差</span><b class="mono">{{ inspection.rig.max_weight_error.toExponential(1) }}</b></div>
            </div>
          </div>
          <div class="inspector-footer primary-stack">
            <button v-if="isStatic" class="btn btn-primary btn-lg btn-wide" type="button" :disabled="busy" @click="exportStatic"><Icon name="download" :size="17" /> {{ busy ? busyText : '静态导出并验证' }}</button>
            <button v-else class="btn btn-primary btn-lg btn-wide" type="button" :disabled="busy || weightDirty" :title="weightDirty ? '请先应用或放弃未保存的权重笔迹' : ''" @click="performBind"><Icon name="save" :size="17" /> {{ busy ? busyText : savedRig ? '用当前设置生成新绑定版本' : '保存绑定' }}</button>
            <button v-if="savedRig" class="btn btn-wide" type="button" @click="router.push('/animation')"><Icon name="animation" :size="16" /> 进入动画制作</button>
            <div class="small muted center-note">{{ isStatic ? '跳过绑骨 / 动作，生成 1 方向静态交付。' : '输出动态 GLB 并通过 Godot 4.8 实例化播放验证。' }}</div>
          </div>
        </aside>
      </template>

      <div v-else class="empty-state panel full-empty">
        <div class="empty-icon"><Icon name="bone" :size="27" /></div>
        <h3>先从资产库选择一个模型</h3>
        <p>骨架绑定需要明确的资产类别与源 GLB，不能在空上下文里凭空创建绑定。</p>
        <button class="btn btn-primary" type="button" @click="router.push('/library')">返回资产库</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.rig-shell { min-height: 100%; display: flex; flex-direction: column; }
.rig-page { flex: 1; min-height: 0; display: grid; grid-template-columns: 232px minmax(0, 1fr) 316px; gap: 12px; height: calc(100vh - 148px); min-height: 540px; padding-top: 0; }
.rig-tree { display: flex; flex-direction: column; min-height: 0; overflow: hidden; border-top-left-radius: 0; border-top-right-radius: 0; }
.tree-search { margin: 10px 10px 8px; }
.tree-search input { width: 100%; }
.bone-list { flex: 1; min-height: 0; overflow: auto; padding: 0 7px 6px; }
.bone-row { display: flex; align-items: center; gap: 6px; width: 100%; height: 34px; padding-right: 8px; border: 1px solid transparent; border-radius: 6px; background: transparent; color: var(--text-secondary); text-align: left; font-size: 12.5px; }
.bone-row:hover { background: var(--raised); color: var(--text); }
.bone-row.selected { background: var(--accent); color: var(--on-accent); font-weight: 700; }
.bone-row.selected .bone-id { color: var(--on-accent-muted); }
.bone-row.missing { opacity: 0.58; }
.bone-row :deep(svg) { flex: none; }
.bone-caret { width: 12px; display: inline-flex; align-items: center; }
.bone-label { min-width: 0; flex: 1; }
.bone-id { max-width: 86px; font-size: 10px; color: var(--text-muted); }
.bone-legend { padding: 10px 12px; border-top: 1px solid var(--stroke-soft); font-size: 11px; }
.rig-center { display: flex; flex-direction: column; min-height: 0; overflow: hidden; border-top-left-radius: 0; border-top-right-radius: 0; }
.rig-viewer-wrap { position: relative; flex: 1; min-height: 0; overflow: hidden; }
.rig-viewer-wrap :deep(.glb-viewer) { border-radius: 0; }
.rig-toolbar { background: var(--viewer-toolbar-bg); }
.weight-legend { position: absolute; left: 14px; bottom: 14px; z-index: 4; display: inline-flex; align-items: center; gap: 7px; font-size: 11px; color: var(--text-secondary); opacity: 0.82; }
.weight-legend.active { color: var(--accent); opacity: 1; }
.weight-gradient { width: 74px; height: 7px; display: block; border-radius: 3px; background: linear-gradient(90deg, #225adf 0%, #25d9d0 28%, #f8d23c 55%, #ff8d3a 78%, #d81e45 100%); }
.rig-bypass-banner { position: absolute; left: 50%; bottom: 46px; transform: translateX(-50%); z-index: 5; display: flex; align-items: center; gap: 8px; padding: 8px 12px; border: 1px solid rgba(109, 184, 255, 0.3); background: var(--surface-info-overlay); color: var(--info); border-radius: 6px; font-size: 12px; white-space: nowrap; max-width: calc(100% - 28px); overflow: hidden; text-overflow: ellipsis; }
.rig-footer-line { height: 34px; display: flex; align-items: center; gap: 8px; padding: 0 13px; border-top: 1px solid var(--stroke-soft); color: var(--text-secondary); font-size: 11.5px; }
.rig-footer-line > span:first-child { display: inline-flex; align-items: center; gap: 5px; min-width: 0; }
.rig-inspector { border-top-left-radius: 0; border-top-right-radius: 0; }
.rig-inspector .panel-body { padding: 10px 14px 12px; }
.rig-inspector .form-row { grid-template-columns: 90px minmax(0, 1fr); }
.rig-inspector .form-row > select, .rig-inspector .form-row > input { width: 100%; }
.dot { width: 7px; height: 7px; border-radius: 50%; background: currentColor; display: inline-block; }
.subhead-row { display: flex; align-items: center; gap: 5px; }
.subhead-row .section-title { margin: 0; }
.weight-modes { width: 100%; display: flex; margin: 8px 0 9px; }
.weight-modes button { flex: 1; }
.slider-row { display: grid; grid-template-columns: 80px 1fr 38px; align-items: center; gap: 8px; height: 30px; font-size: 12px; color: var(--text-secondary); }
.slider-row label { color: var(--text-secondary); }
.slider-row input { width: 100%; }
.slider-row.disabled { opacity: 0.62; }
.weight-history-row { display: flex; align-items: center; gap: 6px; margin: 7px 0 5px; flex-wrap: wrap; }
.weight-history-row .small { margin-left: auto; }
.weight-edit-box { display: flex; flex-direction: column; gap: 7px; margin: 6px 0 8px; padding: 8px 9px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); }
.weight-action-row { display: flex; gap: 6px; }
.weight-action-row .btn { flex: 1; }
.weight-summary { margin: 4px 0 8px; line-height: 1.4; }
.test-action-row { display: flex; gap: 7px; margin-top: 7px; }
.test-action-row select { flex: 1; min-width: 0; }
.test-action-row .btn-icon { flex: none; height: 34px; width: 42px; border-color: rgba(97, 234, 195, 0.35); color: var(--accent); }
.rig-note { display: flex; align-items: flex-start; gap: 7px; margin-top: 12px; color: var(--text-muted); font-size: 11.5px; line-height: 1.4; }
.rig-note :deep(svg) { flex: none; margin-top: 1px; color: var(--info); }
.rig-stats { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-top: 12px; }
.rig-stats div { padding: 7px 8px; border: 1px solid var(--stroke-soft); border-radius: 5px; background: var(--input-bg); display: flex; flex-direction: column; gap: 2px; }
.rig-stats span { color: var(--text-muted); font-size: 10px; }
.rig-stats b { font-size: 11.5px; }
.rig-inspector .inspector-footer { padding-top: 11px; }
.full-empty { grid-column: 1 / -1; height: 100%; }
@media (max-width: 1200px) { .rig-page { grid-template-columns: 205px minmax(0, 1fr) 285px; } }
@media (max-width: 980px) { .rig-page { grid-template-columns: 190px minmax(0, 1fr); } .rig-inspector { display: none; } }
@media (max-width: 720px) {
  .rig-page { grid-template-columns: minmax(0, 1fr); height: auto; min-height: 0; padding: 8px 0 0; overflow-x: hidden; }
  .rig-tree, .rig-viewer-wrap, .rig-inspector { min-width: 0; }
  .rig-tree { max-height: 300px; }
  .rig-viewer-wrap { min-height: 360px; }
  .rig-inspector { display: flex; }
  .rig-footer-line { flex-wrap: wrap; gap: 6px; }
}
</style>
