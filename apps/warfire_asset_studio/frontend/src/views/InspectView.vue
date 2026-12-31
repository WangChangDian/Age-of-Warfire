<script setup lang="ts">
import TermHelp from '../components/TermHelp.vue'
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import ModelSubnav from '../components/ModelSubnav.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { initializeStore, loadAsset, openAssetTab, pushToast, runJob, saveSetting, setStatusLeft, store } from '../store'
import { useTabAsset } from '../tabAsset'
import type { InspectionCheck } from '../types'
import { latestVersion } from '../utils'
import { operationPrecondition, preconditionIssue, preconditionRecovery } from '../workflow'

const router = useRouter()
const tab = useTabAsset()
const activeCheckId = ref('')
const wireframe = ref(false)
const busy = ref(false)
const busyLabel = ref('')
const repairFillHoles = ref(false)
const repairRecalcNormals = ref(false)
const repairDecimate = ref(false)
const repairDecimateRatio = ref(0.5)
const repairPreviewVersionId = ref('')
const repairPreviewFingerprint = ref('')
const repairPreviewResult = ref<Record<string, any> | null>(null)

const asset = tab.asset
const version = computed(() => latestVersion(asset.value))
const previewVersion = computed(() => {
  if (!repairPreviewVersionId.value) return null
  return asset.value?.versions?.find((item) => item.version === repairPreviewVersionId.value) || null
})
const displayVersion = computed(() => previewVersion.value || version.value)
const inspection = computed(() => displayVersion.value?.inspection ?? null)
const previewUrl = computed(() => displayVersion.value?.glb_url ?? null)
const checks = computed<InspectionCheck[]>(() => inspection.value?.checks ?? [])
const activeCheck = computed(() => checks.value.find((c) => c.id === activeCheckId.value) ?? checks.value[0] ?? null)
const isStaticRoute = computed(() => ['building', 'static', 'environment'].includes(asset.value?.kind ?? ''))
const isHumanoid = computed(() => ['humanoid', 'unit', 'character'].includes(asset.value?.kind ?? ''))
const hasWarning = computed(() => checks.value.some((c) => c.status === 'warn' || c.status === 'fail'))
const preprocess = computed(() => store.preprocessDefaults)
const repairPrecondition = computed(() => operationPrecondition(asset.value, 'mesh_repair', version.value?.version))
const repairIssue = computed(() => preconditionIssue(repairPrecondition.value))
const repairRecovery = computed(() => preconditionRecovery(repairPrecondition.value))
const staticExportPrecondition = computed(() => operationPrecondition(asset.value, 'static_export', version.value?.version))
const staticExportIssue = computed(() => isStaticRoute.value ? preconditionIssue(staticExportPrecondition.value) : '')
const staticExportRecovery = computed(() => preconditionRecovery(staticExportPrecondition.value))
const canEnterRig = computed(() => Boolean(asset.value) && !busy.value && !staticExportIssue.value)
const hasRepairSelection = computed(() => repairFillHoles.value || repairRecalcNormals.value || repairDecimate.value)
const repairParams = computed<Record<string, unknown>>(() => ({
  source_version: version.value?.version,
  fill_holes: repairFillHoles.value,
  recalc_normals: repairRecalcNormals.value,
  decimate: repairDecimate.value,
  decimate_ratio: Number(repairDecimateRatio.value),
  max_hole_edges: 64,
}))
const repairFingerprint = computed(() => JSON.stringify(repairParams.value))
const repairPreviewMatches = computed(() => Boolean(repairPreviewVersionId.value && repairPreviewFingerprint.value === repairFingerprint.value))
const canPreviewRepair = computed(() => Boolean(asset.value && version.value && hasRepairSelection.value && !busy.value && !repairIssue.value))
const canApplyRepair = computed(() => Boolean(repairPreviewMatches.value && !busy.value && !repairIssue.value))

function checkIcon(status: InspectionCheck['status']): string {
  if (status === 'pass') return 'check'
  if (status === 'warn') return 'warning'
  if (status === 'fail') return 'x'
  return 'minus'
}

function updatePreprocess(key: string, value: any): void {
  store.preprocessDefaults[key] = value
  saveSetting('preprocess_defaults', { ...store.preprocessDefaults }).catch((error) => {
    pushToast(error instanceof Error ? error.message : String(error), 'error')
  })
}

async function refreshInspection(): Promise<void> {
  if (!asset.value || busy.value) return
  const targetAssetId = asset.value.id
  busy.value = true
  busyLabel.value = '正在重新检查…'
  repairPreviewVersionId.value = ''
  repairPreviewFingerprint.value = ''
  try {
    const job = await runJob('inspect', targetAssetId, {})
    if (job.state !== 'passed') throw new Error(job.error_message || '模型检查任务未通过')
    await loadAsset(targetAssetId)
    activeCheckId.value = ''
    pushToast('模型检查已更新', 'success')
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 4600)
  } finally {
    busy.value = false
    busyLabel.value = ''
  }
}

async function previewRepair(): Promise<void> {
  if (!asset.value || !version.value || !canPreviewRepair.value) return
  busy.value = true
  busyLabel.value = '正在生成网格修复候选…'
  try {
    const params = { ...repairParams.value, preview: true }
    const job = await runJob('mesh_repair', asset.value.id, params)
    if (job.state !== 'passed') throw new Error(job.error_message || '网格修复预览未通过')
    const result = (job.result || {}) as Record<string, any>
    repairPreviewVersionId.value = String(result.version || '')
    repairPreviewFingerprint.value = repairFingerprint.value
    repairPreviewResult.value = (result.repair || {}) as Record<string, any>
    await loadAsset(asset.value.id)
    pushToast(`已生成修复候选 ${String(result.version || '')}，尚未发布；请检查后确认应用`, 'success')
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 5600)
  } finally {
    busy.value = false
    busyLabel.value = ''
  }
}

async function applyRepair(): Promise<void> {
  if (!asset.value || !version.value || !canApplyRepair.value) return
  busy.value = true
  busyLabel.value = '正在应用修复并复检发布…'
  try {
    const params = { ...repairParams.value, preview: false }
    const job = await runJob('mesh_repair', asset.value.id, params)
    if (job.state !== 'passed') throw new Error(job.error_message || '网格修复应用未通过')
    const result = (job.result || {}) as Record<string, any>
    repairPreviewResult.value = (result.repair || repairPreviewResult.value || {}) as Record<string, any>
    repairPreviewVersionId.value = ''
    repairPreviewFingerprint.value = ''
    await loadAsset(asset.value.id)
    activeCheckId.value = ''
    pushToast(`修复版本 ${String(result.version || '')} 已通过复检并设为当前版本`, 'success')
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 5600)
  } finally {
    busy.value = false
    busyLabel.value = ''
  }
}

function cancelRepairPreview(): void {
  repairPreviewVersionId.value = ''
  repairPreviewFingerprint.value = ''
  pushToast('已取消修复预览，未发布候选版本；原始文件未改动', 'info')
}

function openRecovery(route?: string): void {
  if (route) void router.push(route)
}

async function startStaticExport(): Promise<void> {
  if (!asset.value || busy.value) return
  if (staticExportIssue.value) {
    pushToast(staticExportIssue.value, 'warning', 5200)
    return
  }
  const targetAssetId = asset.value.id
  busy.value = true
  busyLabel.value = '静态导出并验证中…'
  try {
    const job = await runJob('static_export', targetAssetId, {})
    if (job.state !== 'passed') throw new Error(job.error_message || '静态导出任务未通过')
    await loadAsset(targetAssetId)
    activeCheckId.value = ''
    pushToast('静态导出已完成并通过 Godot 导入验证', 'success')
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 5200)
  } finally {
    busy.value = false
    busyLabel.value = ''
  }
}

async function enterNext(): Promise<void> {
  if (!asset.value) return
  if (isStaticRoute.value) {
    await startStaticExport()
    return
  }
  openAssetTab(asset.value.id)
  await router.push('/model/rigging')
}

watch(
  checks,
  (list) => {
    if (!activeCheckId.value || !list.some((c) => c.id === activeCheckId.value)) {
      activeCheckId.value = (list.find((c) => c.status === 'fail') ?? list.find((c) => c.status === 'warn') ?? list[0])?.id ?? ''
    }
  },
  { immediate: true },
)

watch(
  () => [asset.value?.name, version.value?.version, activeCheck.value?.label],
  () => setStatusLeft(`${asset.value?.name ?? '未选择资产'} · 模型检查 · ${version.value?.version ?? '—'} · ${activeCheck.value?.label ?? '等待检查'}`),
  { immediate: true },
)

watch(
  () => asset.value?.id,
  () => {
    repairPreviewVersionId.value = ''
    repairPreviewFingerprint.value = ''
    repairPreviewResult.value = null
  },
)

onMounted(async () => {
  await initializeStore()
  if (tab.assetId.value) openAssetTab(tab.assetId.value)
})
</script>

<template>
  <div class="inspect-shell">
    <ModelSubnav />
    <div class="page inspect-page">
      <template v-if="asset">
        <aside class="inspect-checks panel">
          <div class="panel-head">检查结果<span class="spacer" /><span class="badge" :class="inspection?.ok ? 'badge-accent' : 'badge-danger'">{{ inspection?.ok ? '技术通过' : '需处理' }}</span></div>
          <div class="inspect-check-body">
            <div v-if="!checks.length" class="empty-state small-empty"><div class="empty-icon"><Icon name="search" :size="22" /></div><p>尚未生成检查结果</p><button class="btn btn-sm" :disabled="busy" @click="refreshInspection">运行检查</button></div>
            <div v-else class="check-list">
              <button v-for="item in checks" :key="item.id" class="check-item" :class="{ selected: activeCheckId === item.id }" type="button" @click="activeCheckId = item.id">
                <span class="check-icon" :class="item.status"><Icon :name="checkIcon(item.status)" :size="16" /></span>
                <span class="check-copy"><span class="check-name">{{ item.label }}</span><span class="check-detail ellipsis">{{ item.detail }}</span></span>
              </button>
            </div>
          </div>
          <div v-if="activeCheck" class="check-summary">
            <div class="small muted"><TermHelp :term="activeCheck.label" /></div>
            <div class="check-summary-title">{{ activeCheck.status === 'pass' ? '检查通过' : activeCheck.status === 'warn' ? '需要留意' : activeCheck.status === 'fail' ? '检查未通过' : '未检查' }}</div>
            <p>{{ activeCheck.detail }}</p>
            <button class="btn btn-sm btn-wide" type="button" disabled title="当前检查器没有逐项 3D 定位接口；请按检查项文字人工复核"><Icon name="focus" :size="14" /> 3D 定位（未开放）</button>
          </div>
          <div class="warnings-box" v-if="inspection?.warnings?.length">
            <div class="small muted">提示</div>
            <div v-for="w in inspection.warnings.slice(0, 3)" :key="w" class="warning-line"><Icon name="info" :size="13" /> {{ w }}</div>
          </div>
        </aside>

        <section class="inspect-center panel">
          <div class="panel-head">
            <span>{{ previewVersion ? '修复候选预览' : '当前版本检查' }}</span>
            <span class="badge" :class="{ 'badge-accent': Boolean(previewVersion) }">{{ displayVersion?.version }} · {{ displayVersion?.operation === 'import' ? '原始导入' : previewVersion ? '候选未发布' : '已生成版本' }}</span>
            <span class="spacer" />
            <span class="small muted">{{ previewVersion ? '候选已通过技术门禁，等待确认发布' : '原始文件只读 · 修复先生成候选' }}</span>
          </div>
          <div class="inspect-viewer">
            <div class="viewer-frame">
              <span class="viewer-label">{{ previewVersion ? `修复候选 ${previewVersion.version} 预览` : '当前版本预览' }}</span>
              <GlbViewer :glb-url="previewUrl" :interactive="true" :show-grid="true" :show-axes="true" :wireframe="wireframe" view-direction="SE" />
            </div>
          </div>
          <div class="inspect-toolbar">
            <div class="viewer-toolbar static-toolbar">
              <button type="button" :class="{ active: wireframe }" @click="wireframe = !wireframe"><Icon name="cube" :size="15" /> 线框</button>
              <button type="button" disabled title="当前查看器未提供相机复位接口"><Icon name="focus" :size="15" /> 居中（未开放）</button>
              <span class="toolbar-note"><Icon name="info" :size="13" /> 单模型只读预览</span>
            </div>
            <span class="inspect-file"><Icon name="cube" :size="14" /> {{ asset.source_filename || asset.name }} · {{ asset.id }}</span>
          </div>
        </section>

        <aside class="inspect-settings inspector-panel panel">
          <div class="panel-head">预处理设置</div>
          <div class="panel-body">
            <div class="setting-line"><span class="grow"><TermHelp term="统一尺寸" /></span><ToggleSwitch :model-value="Boolean(preprocess.normalizeSize)" title="绑定/导出时按目标身高等比归一化" @update:model-value="updatePreprocess('normalizeSize', $event)" /></div>
            <div class="setting-line compact"><span class="small muted">目标身高</span><span class="mono small">{{ preprocess.targetHeight }} m</span></div>
            <div class="setting-line"><span class="grow"><TermHelp term="自动贴地" /></span><ToggleSwitch :model-value="Boolean(preprocess.autoGround)" title="绑定前将脚底/最低点贴到 Z=0" @update:model-value="updatePreprocess('autoGround', $event)" /></div>
            <div class="setting-line"><span class="grow">校正朝向 <span class="muted small">未开放</span></span><ToggleSwitch :model-value="Boolean(preprocess.correctOrientation)" disabled title="当前仅展示 Y-up 检查结果，自动朝向修正尚未实现" /></div>
            <div class="divider" />
            <div class="setting-block-title">网格修复 <span class="help-dot" title="在隔离副本中执行；先预览，确认后才发布新版本，原始文件不可覆盖">?</span></div>
            <label class="check-line" :class="{ disabled: busy || !version }">
              <input v-model="repairFillHoles" type="checkbox" :disabled="busy || !version" />
              填补闭合小孔洞
              <span class="muted small">边界 {{ version?.inspection?.topology?.boundary_edges ?? '—' }} 条</span>
            </label>
            <label class="check-line" :class="{ disabled: busy || !version }">
              <input v-model="repairRecalcNormals" type="checkbox" :disabled="busy || !version" />
              重算面法线方向
            </label>
            <label class="check-line" :class="{ disabled: busy || !version }">
              <input v-model="repairDecimate" type="checkbox" :disabled="busy || !version" />
              安全减面预览（默认关闭）
            </label>
            <div v-if="repairDecimate" class="decimate-row">
              <label><TermHelp term="保留比例" /></label>
              <input v-model.number="repairDecimateRatio" type="range" min="0.1" max="0.9" step="0.05" :disabled="busy" />
              <span class="mono">{{ Math.round(repairDecimateRatio * 100) }}%</span>
            </div>
            <div v-if="previewVersion && !repairPreviewMatches" class="phase-banner warning compact-banner"><Icon name="warning" :size="15" /><span>修复参数已变更，当前候选 {{ previewVersion.version }} 已过期；请重新预览后再应用。</span></div>
            <div v-else-if="previewVersion" class="phase-banner info compact-banner"><Icon name="info" :size="15" /><span>候选 {{ previewVersion.version }} 已通过 GLB 与 Godot 复检，尚未发布；应用后将创建/激活新版本，取消不改变源文件。</span></div>
            <div v-else class="phase-banner warning compact-banner"><Icon name="warning" :size="15" /><span>原始 GLB 保持只读。请选择操作并先“预览修复”，不会直接覆盖源文件。{{ hasWarning ? '当前有提示项，需人工复核贴图与轮廓。' : '当前未发现阻断性结构问题。' }}</span></div>
            <div v-if="repairPreviewResult" class="repair-result-box">
              <b>最近一次修复结果</b>
              <span>三角面 {{ repairPreviewResult.before_topology?.triangles ?? '—' }} → {{ repairPreviewResult.after_topology?.triangles ?? '—' }}</span>
              <span>边界边 {{ repairPreviewResult.before_topology?.boundary_edges ?? '—' }} → {{ repairPreviewResult.after_topology?.boundary_edges ?? '—' }}</span>
              <span v-for="warning in (repairPreviewResult.warnings || [])" :key="warning" class="warn-text">{{ warning }}</span>
            </div>
            <div class="inspect-stats" v-if="inspection?.bounds">
              <div><span>高度</span><b class="mono">{{ inspection.bounds.height.toFixed(3) }} m</b></div>
              <div><span>贴地</span><b class="mono">{{ inspection.bounds.ground_y.toFixed(3) }} m</b></div>
              <div><span>三角面</span><b class="mono">{{ inspection.summary?.triangle_count ?? '—' }}</b></div>
              <div><span>骨骼</span><b class="mono">{{ inspection.rig?.has_skin ? `${inspection.rig.joint_count} 骨` : '未绑定' }}</b></div>
            </div>
          </div>
          <div class="inspector-footer primary-stack">
            <button class="btn btn-wide" type="button" :disabled="busy" @click="refreshInspection"><Icon name="refresh" :size="15" /> {{ busy && busyLabel === '正在重新检查…' ? busyLabel : '重新检测' }}</button>
            <button class="btn btn-primary btn-wide btn-lg" type="button" :disabled="!canEnterRig" :title="staticExportIssue" @click="enterNext">
              <Icon :name="isStaticRoute ? 'download' : 'bone'" :size="17" />
              {{ busy ? busyLabel : isHumanoid ? '进入骨骼绑定' : '执行静态导出并复检' }}
            </button>
            <div v-if="isStaticRoute && staticExportIssue" class="small warn-text">{{ staticExportIssue }} <button v-if="staticExportRecovery" class="link-button" type="button" @click="openRecovery(staticExportRecovery.route)">{{ staticExportRecovery.label }}</button></div>
            <div v-else-if="isStaticRoute" class="small muted center-note">静态建筑/环境会跳过绑骨与动作，直接进入 Godot 静态验证。</div>
            <button class="btn btn-wide btn-sm" type="button" :disabled="!canPreviewRepair" :title="repairIssue" @click="previewRepair"><Icon name="search" :size="14" /> {{ busy && busyLabel.includes('修复候选') ? busyLabel : '预览修复（不发布）' }}</button>
            <button v-if="previewVersion" class="btn btn-primary btn-wide btn-sm" type="button" :disabled="!canApplyRepair" :title="repairIssue" @click="applyRepair"><Icon name="check" :size="14" /> {{ busy && busyLabel.includes('应用修复') ? busyLabel : '应用修复并复检' }}</button>
            <div v-if="repairIssue" class="small warn-text">{{ repairIssue }} <button v-if="repairRecovery && repairRecovery.route !== '/model/inspect'" class="link-button" type="button" @click="openRecovery(repairRecovery.route)">{{ repairRecovery.label }}</button></div>
            <button v-if="previewVersion" class="btn btn-wide btn-sm" type="button" :disabled="busy" @click="cancelRepairPreview">取消修复预览</button>
          </div>
        </aside>
      </template>

      <div v-else class="empty-state panel full-empty">
        <div class="empty-icon"><Icon name="model" :size="28" /></div>
        <h3>先从资产库选择一个 GLB</h3>
        <p>模型检查页只展示真实的 GLB 结构、材质、拓扑和骨骼摘要，不会在缺少资产时伪造结果。</p>
        <button class="btn btn-primary" type="button" @click="router.push('/library')">返回资产库</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.inspect-shell { min-height: 100%; display: flex; flex-direction: column; }
.inspect-page { flex: 1; min-height: 0; display: grid; grid-template-columns: 286px minmax(0, 1fr) 292px; gap: 12px; height: calc(100vh - 148px); min-height: 540px; padding-top: 12px; }
.inspect-checks { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.inspect-check-body { flex: 1; min-height: 0; overflow: auto; padding: 8px; }
.inspect-check-body .check-item { padding: 9px 10px; }
.inspect-check-body .check-detail { max-width: 220px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.check-summary { padding: 12px 13px; border-top: 1px solid var(--stroke-soft); background: var(--surface-subtle); }
.check-summary-title { margin: 4px 0 5px; font-size: 14px; font-weight: 650; }
.check-summary p { margin: 0 0 10px; font-size: 12px; color: var(--text-secondary); line-height: 1.45; }
.warnings-box { padding: 10px 13px; border-top: 1px solid var(--stroke-soft); }
.warning-line { display: flex; align-items: flex-start; gap: 5px; margin-top: 5px; color: var(--warning); font-size: 11.5px; line-height: 1.35; }
.inspect-center { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.inspect-viewer { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; padding: 10px; }
.inspect-viewer .viewer-frame { min-height: 0; }
.inspect-toolbar { height: 46px; display: flex; align-items: center; padding: 0 12px; border-top: 1px solid var(--stroke-soft); position: relative; }
.static-toolbar { position: static; transform: none; margin: 0 auto; background: var(--input-bg); }
.toolbar-note { display: inline-flex; align-items: center; gap: 4px; padding: 0 8px; color: var(--text-muted); font-size: 11px; }
.inspect-file { margin-left: auto; display: inline-flex; align-items: center; gap: 6px; color: var(--text-muted); font-size: 11px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.inspect-settings .panel-body { padding: 13px 14px; }
.setting-line { display: flex; align-items: center; gap: 8px; min-height: 38px; color: var(--text); font-size: 13px; }
.setting-line.compact { min-height: 22px; padding-left: 3px; }
.setting-block-title { display: flex; align-items: center; gap: 5px; margin: 4px 0 9px; font-size: 13px; font-weight: 600; }
.check-line { display: flex; align-items: center; gap: 8px; height: 32px; font-size: 12.5px; color: var(--text-secondary); }
.check-line.disabled { opacity: 0.64; }
.check-line .muted { margin-left: auto; }
.decimate-row { display: grid; grid-template-columns: 58px minmax(0, 1fr) 40px; align-items: center; gap: 6px; height: 30px; color: var(--text-secondary); font-size: 11.5px; }
.decimate-row input { width: 100%; }
.repair-result-box { display: flex; flex-direction: column; gap: 4px; margin: 9px 0; padding: 9px 10px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); font-size: 11px; color: var(--text-secondary); }
.repair-result-box b { color: var(--text); font-size: 11.5px; }
.compact-banner { padding: 9px 10px; font-size: 11.5px; margin: 9px 0 13px; }
.inspect-stats { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; }
.inspect-stats > div { display: flex; flex-direction: column; gap: 3px; padding: 8px 9px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); }
.inspect-stats span { color: var(--text-muted); font-size: 10.5px; }
.inspect-stats b { font-size: 12px; font-weight: 600; }
.center-note { text-align: center; margin-top: 7px; line-height: 1.35; }
.full-empty { height: 100%; }
.small-empty { min-height: 180px; }
@media (max-width: 1180px) { .inspect-page { grid-template-columns: 240px minmax(0, 1fr) 255px; } }
@media (max-width: 960px) {
  .inspect-page { grid-template-columns: minmax(0, 1fr); height: auto; min-height: 0; padding: 8px 0 0; overflow-x: hidden; }
  .inspect-checks, .inspect-center, .inspect-settings { min-width: 0; }
  .inspect-checks { max-height: 330px; }
  .inspect-settings { display: flex; }
  .inspect-viewer { min-height: 360px; }
  .inspect-toolbar { height: auto; min-height: 46px; flex-wrap: wrap; gap: 6px; padding: 6px 10px; }
  .static-toolbar { margin: 0; max-width: 100%; }
  .inspect-file { margin-left: 0; max-width: 100%; white-space: normal; word-break: break-all; }
}
</style>
