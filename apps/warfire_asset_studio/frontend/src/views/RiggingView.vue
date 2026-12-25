<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import ModelSubnav from '../components/ModelSubnav.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { loadAsset, openAssetTab, pushToast, runJob, saveSetting, setStatusLeft, store } from '../store'
import type { VersionManifest } from '../types'
import { BONE_HIERARCHY, boneLabel, formatNumber, latestVersion } from '../utils'

const router = useRouter()
const selectedBone = ref('forearm.R')
const boneSearch = ref('')
const showSkeleton = ref(true)
const showWeights = ref(false)
const wireframe = ref(false)
const playingTest = ref(false)
const busy = ref(false)
const busyText = ref('')
const viewerKey = ref(0)
const selectedTemplate = ref('standard_humanoid_18')
const weightMode = ref<'add' | 'subtract' | 'smooth'>('smooth')

const asset = computed(() => store.selectedAsset)
const version = computed(() => latestVersion(asset.value))
const inspection = computed(() => version.value?.inspection ?? null)
const previewUrl = computed(() => version.value?.glb_url ?? null)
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

async function performBind(): Promise<void> {
  if (!asset.value || busy.value || isStatic.value) return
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
    if (job.state !== 'passed') throw new Error(job.error_message || '绑定任务未通过')
    await loadAsset(asset.value.id)
    showSkeleton.value = true
    viewerKey.value += 1
    selectedBone.value = 'forearm.R'
    pushToast(reusedExisting.value ? '已复用原骨架与动作，并发布新版本' : '绑定已完成，动态 GLB 通过 Godot 验证', 'success')
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 5200)
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

async function exportStatic(): Promise<void> {
  if (!asset.value || busy.value) return
  busy.value = true
  busyText.value = '正在执行静态导出与 Godot 导入验证…'
  try {
    const job = await runJob('static_export', asset.value.id, {})
    if (job.state !== 'passed') throw new Error(job.error_message || '静态导出未通过')
    await loadAsset(asset.value.id)
    viewerKey.value += 1
    pushToast('静态资产已跳过绑骨并导出，Godot 验证通过', 'success')
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 5200)
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

function toggleWeightDisplay(): void {
  if (!hasSkin.value) {
    pushToast('尚未绑定：请先执行模板绑定与自动权重', 'info')
    return
  }
  showWeights.value = !showWeights.value
  pushToast('权重热力图在 P2 细化；当前可查看骨架叠加', 'info', 2600)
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

onMounted(async () => {
  if (!store.selectedAssetId && store.assets.length) await loadAsset(store.assets[0].id)
  if (asset.value) openAssetTab(asset.value.id)
  const templates = templateOptions.value
  if (templates.length && !templates.some((t) => t.id === selectedTemplate.value)) selectedTemplate.value = String(templates[0].id)
})
</script>

<template>
  <div class="rig-shell">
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
              view-direction="FRONT"
              @ended="playingTest = false"
            />
            <div class="viewer-label">{{ isStatic ? '静态资产预览' : hasSkin ? '三维预览 · 骨架叠加' : '三维预览 · 等待绑定' }}</div>
            <div class="viewer-meta-right" v-if="inspection?.bounds">{{ formatNumber(inspection.summary?.triangle_count) }} 三角面 · 高 {{ inspection.bounds.height.toFixed(3) }} m</div>
            <div class="rig-toolbar viewer-toolbar">
              <button type="button" :class="{ active: wireframe }" @click="wireframe = !wireframe"><Icon name="cube" :size="14" /> 线框</button>
              <button type="button" :class="{ active: showSkeleton && hasSkin }" :disabled="!hasSkin" @click="showSkeleton = !showSkeleton"><Icon name="bone" :size="14" /> 骨骼</button>
              <button type="button" @click="viewerKey += 1"><Icon name="focus" :size="14" /> 重置视角</button>
            </div>
            <div class="weight-legend" :class="{ active: showWeights }"><span>权重</span><i class="weight-gradient" /><span class="mono">0</span><span class="mono">1</span></div>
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
            <div class="form-row"><label>显示权重</label><ToggleSwitch :model-value="showWeights" :disabled="!hasSkin || isStatic" title="P1 显示骨架叠加；权重热力细化在 P2" @update:model-value="toggleWeightDisplay" /></div>
            <div class="divider" />
            <div class="form-row"><label>当前骨骼</label><select v-model="selectedBone" :disabled="isStatic"><option v-for="row in boneRows" :key="row.name" :value="row.name">{{ boneLabel(row.name) }} · {{ row.name }}</option></select></div>
            <div class="form-row"><label>统一尺寸</label><ToggleSwitch :model-value="Boolean(store.preprocessDefaults.normalizeSize)" :disabled="isStatic || busy" title="绑定时按目标身高等比归一化" @update:model-value="updateNormalizeSize" /></div>
            <div class="form-row" v-if="store.preprocessDefaults.normalizeSize"><label>目标身高</label><input v-model.number="store.preprocessDefaults.targetHeight" type="number" step="0.01" min="0.3" max="4" :disabled="isStatic || busy" /></div>
            <div class="divider" />
            <div class="subhead-row"><span class="section-title">权重修正</span><span class="help-dot" title="P2 将开放可撤销的权重笔刷；P1 使用 Blender 自动权重并校验归一化">?</span></div>
            <div class="segmented weight-modes">
              <button type="button" disabled :class="{ active: weightMode === 'add' }" @click="weightMode = 'add'">增加</button>
              <button type="button" disabled :class="{ active: weightMode === 'subtract' }" @click="weightMode = 'subtract'">减少</button>
              <button type="button" disabled :class="{ active: weightMode === 'smooth' }" @click="weightMode = 'smooth'">平滑</button>
            </div>
            <div class="slider-row disabled"><label>笔刷半径</label><input type="range" min="0.05" max="0.8" step="0.01" value="0.30" disabled /><span class="mono">0.30</span></div>
            <div class="slider-row disabled"><label>笔刷强度</label><input type="range" min="0.05" max="1" step="0.05" value="0.75" disabled /><span class="mono">0.75</span></div>
            <div class="divider" />
            <div class="subhead-row"><span class="section-title">测试动作</span></div>
            <div class="test-action-row">
              <select :value="testClip ?? ''" disabled><option :value="testClip ?? ''">{{ testClip === 'elbow_test' ? '肘部测试（elbow_test）' : testClip || '尚无动作' }}</option></select>
              <button class="btn btn-icon" type="button" :disabled="!hasSkin || !testClip || busy" :title="playingTest ? '暂停测试动作' : '播放测试动作'" @click="playingTest = !playingTest"><Icon :name="playingTest ? 'pause' : 'play'" :size="16" /></button>
            </div>
            <div class="rig-note"><Icon name="info" :size="14" /><span>{{ reusedExisting ? '检测到有效蒙皮：默认复用原骨架与动作，不重复重建。' : 'P1 使用标准模板 + Blender 自动权重；UniRig/Kimodo 为不可用可选能力。' }}</span></div>
            <div v-if="hasSkin && inspection?.rig" class="rig-stats">
              <div><span>骨骼</span><b class="mono">{{ inspection.rig.joint_count }}</b></div>
              <div><span>未绑定顶点</span><b class="mono">{{ inspection.rig.unweighted_vertices }}</b></div>
              <div><span>最大影响</span><b class="mono">{{ inspection.rig.max_influences }}</b></div>
              <div><span>权重误差</span><b class="mono">{{ inspection.rig.max_weight_error.toExponential(1) }}</b></div>
            </div>
          </div>
          <div class="inspector-footer primary-stack">
            <button v-if="isStatic" class="btn btn-primary btn-lg btn-wide" type="button" :disabled="busy" @click="exportStatic"><Icon name="download" :size="17" /> {{ busy ? busyText : '静态导出并验证' }}</button>
            <button v-else class="btn btn-primary btn-lg btn-wide" type="button" :disabled="busy" @click="performBind"><Icon name="save" :size="17" /> {{ busy ? busyText : savedRig ? '用当前设置生成新绑定版本' : '保存绑定' }}</button>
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
.bone-row.selected .bone-id { color: rgba(4, 36, 28, 0.68); }
.bone-row.missing { opacity: 0.58; }
.bone-row :deep(svg) { flex: none; }
.bone-caret { width: 12px; display: inline-flex; align-items: center; }
.bone-label { min-width: 0; flex: 1; }
.bone-id { max-width: 86px; font-size: 10px; color: var(--text-muted); }
.bone-legend { padding: 10px 12px; border-top: 1px solid var(--stroke-soft); font-size: 11px; }
.rig-center { display: flex; flex-direction: column; min-height: 0; overflow: hidden; border-top-left-radius: 0; border-top-right-radius: 0; }
.rig-viewer-wrap { position: relative; flex: 1; min-height: 0; overflow: hidden; }
.rig-viewer-wrap :deep(.glb-viewer) { border-radius: 0; }
.rig-toolbar { background: rgba(20, 27, 36, 0.88); }
.weight-legend { position: absolute; left: 14px; bottom: 14px; z-index: 4; display: inline-flex; align-items: center; gap: 7px; font-size: 11px; color: var(--text-secondary); opacity: 0.82; }
.weight-gradient { width: 74px; height: 7px; display: block; border-radius: 3px; background: linear-gradient(90deg, #225adf 0%, #25d9d0 28%, #f8d23c 55%, #ff8d3a 78%, #d81e45 100%); }
.rig-bypass-banner { position: absolute; left: 50%; bottom: 46px; transform: translateX(-50%); z-index: 5; display: flex; align-items: center; gap: 8px; padding: 8px 12px; border: 1px solid rgba(109, 184, 255, 0.3); background: rgba(15, 24, 37, 0.86); color: var(--info); border-radius: 6px; font-size: 12px; white-space: nowrap; max-width: calc(100% - 28px); overflow: hidden; text-overflow: ellipsis; }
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
</style>
