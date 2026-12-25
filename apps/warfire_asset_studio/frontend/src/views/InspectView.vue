<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import ModelSubnav from '../components/ModelSubnav.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { loadAsset, openAssetTab, pushToast, runJob, saveSetting, setStatusLeft, store } from '../store'
import type { InspectionCheck } from '../types'
import { latestVersion } from '../utils'

const router = useRouter()
const activeCheckId = ref('')
const wireframe = ref(false)
const busy = ref(false)
const busyLabel = ref('')

const asset = computed(() => store.selectedAsset)
const version = computed(() => latestVersion(asset.value))
const inspection = computed(() => version.value?.inspection ?? null)
const previewUrl = computed(() => version.value?.glb_url ?? null)
const checks = computed<InspectionCheck[]>(() => inspection.value?.checks ?? [])
const activeCheck = computed(() => checks.value.find((c) => c.id === activeCheckId.value) ?? checks.value[0] ?? null)
const isStaticRoute = computed(() => ['building', 'static', 'environment'].includes(asset.value?.kind ?? ''))
const isHumanoid = computed(() => ['humanoid', 'unit', 'character'].includes(asset.value?.kind ?? ''))
const hasWarning = computed(() => checks.value.some((c) => c.status === 'warn' || c.status === 'fail'))
const preprocess = computed(() => store.preprocessDefaults)
const canEnterRig = computed(() => Boolean(asset.value) && !busy.value)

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
  busy.value = true
  busyLabel.value = '正在重新检查…'
  try {
    await runJob('inspect', asset.value.id, {})
    if (store.selectedAssetId) await loadAsset(store.selectedAssetId)
    activeCheckId.value = ''
    pushToast('模型检查已更新', 'success')
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 4600)
  } finally {
    busy.value = false
    busyLabel.value = ''
  }
}

async function startStaticExport(): Promise<void> {
  if (!asset.value || busy.value) return
  busy.value = true
  busyLabel.value = '静态导出并验证中…'
  try {
    await runJob('static_export', asset.value.id, {})
    if (store.selectedAssetId) await loadAsset(store.selectedAssetId)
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

onMounted(async () => {
  if (!store.selectedAssetId && store.assets.length) {
    await loadAsset(store.assets[0].id)
  }
  if (asset.value) openAssetTab(asset.value.id)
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
            <div class="small muted">{{ activeCheck.label }}</div>
            <div class="check-summary-title">{{ activeCheck.status === 'pass' ? '检查通过' : activeCheck.status === 'warn' ? '需要留意' : activeCheck.status === 'fail' ? '检查未通过' : 'P1 暂不处理' }}</div>
            <p>{{ activeCheck.detail }}</p>
            <button class="btn btn-sm btn-wide" type="button" @click="activeCheckId = activeCheck.id"><Icon name="focus" :size="14" /> 定位问题</button>
          </div>
          <div class="warnings-box" v-if="inspection?.warnings?.length">
            <div class="small muted">提示</div>
            <div v-for="w in inspection.warnings.slice(0, 3)" :key="w" class="warning-line"><Icon name="info" :size="13" /> {{ w }}</div>
          </div>
        </aside>

        <section class="inspect-center panel">
          <div class="panel-head"><span>修复前后对比</span><span class="badge">{{ version?.version }} · {{ version?.operation === 'import' ? '原始导入' : '已生成版本' }}</span><span class="spacer" /><span class="small muted">P1 只读取原始版本，不修改源文件</span></div>
          <div class="compare-viewers">
            <div class="viewer-frame">
              <span class="viewer-label">原始检查</span>
              <GlbViewer :glb-url="previewUrl" :interactive="true" :show-grid="true" :show-axes="true" :wireframe="wireframe" view-direction="SE" />
            </div>
            <div class="viewer-frame">
              <span class="viewer-label">当前检查预览</span>
              <GlbViewer :glb-url="previewUrl" :interactive="true" :show-grid="true" :show-axes="true" :wireframe="wireframe" view-direction="SE" />
            </div>
          </div>
          <div class="inspect-toolbar">
            <div class="viewer-toolbar static-toolbar">
              <button type="button" :class="{ active: wireframe }" @click="wireframe = !wireframe"><Icon name="cube" :size="15" /> 线框</button>
              <button type="button" @click="wireframe = false"><Icon name="focus" :size="15" /> 居中</button>
              <span class="toolbar-note"><Icon name="lock" :size="13" /> 联动视角</span>
            </div>
            <span class="inspect-file"><Icon name="cube" :size="14" /> {{ asset.source_filename || asset.name }} · {{ asset.id }}</span>
          </div>
        </section>

        <aside class="inspect-settings inspector-panel panel">
          <div class="panel-head">预处理设置</div>
          <div class="panel-body">
            <div class="setting-line"><span class="grow">统一尺寸</span><ToggleSwitch :model-value="Boolean(preprocess.normalizeSize)" title="绑定/导出时按目标身高等比归一化" @update:model-value="updatePreprocess('normalizeSize', $event)" /></div>
            <div class="setting-line compact"><span class="small muted">目标身高</span><span class="mono small">{{ preprocess.targetHeight }} m</span></div>
            <div class="setting-line"><span class="grow">自动贴地</span><ToggleSwitch :model-value="Boolean(preprocess.autoGround)" title="绑定前将脚底/最低点贴到 Z=0" @update:model-value="updatePreprocess('autoGround', $event)" /></div>
            <div class="setting-line"><span class="grow">校正朝向 <span class="muted small">P1 仅检查</span></span><ToggleSwitch :model-value="Boolean(preprocess.correctOrientation)" disabled title="P1 只做 Y-up 检查；自动朝向修正待后续阶段开放" /></div>
            <div class="divider" />
            <div class="setting-block-title">网格修复 <span class="help-dot" title="P1 仅定位问题，自动修复在后续阶段开放">?</span></div>
            <label class="check-line disabled"><input type="checkbox" disabled /> 填补小孔洞</label>
            <label class="check-line disabled"><input type="checkbox" disabled /> 修正法线</label>
            <label class="check-line disabled"><input type="checkbox" disabled /> 自动减面</label>
            <div class="phase-banner warning compact-banner"><Icon name="warning" :size="15" /><span>P1 不应用自动修复；原始 GLB 保持只读。{{ hasWarning ? '当前存在提示项，请先人工复核。' : '当前未发现阻断性结构问题。' }}</span></div>
            <div class="inspect-stats" v-if="inspection?.bounds">
              <div><span>高度</span><b class="mono">{{ inspection.bounds.height.toFixed(3) }} m</b></div>
              <div><span>贴地</span><b class="mono">{{ inspection.bounds.ground_y.toFixed(3) }} m</b></div>
              <div><span>三角面</span><b class="mono">{{ inspection.summary?.triangle_count ?? '—' }}</b></div>
              <div><span>骨骼</span><b class="mono">{{ inspection.rig?.has_skin ? `${inspection.rig.joint_count} 骨` : '未绑定' }}</b></div>
            </div>
          </div>
          <div class="inspector-footer primary-stack">
            <button class="btn btn-wide" type="button" :disabled="busy" @click="refreshInspection"><Icon name="refresh" :size="15" /> {{ busy && busyLabel === '正在重新检查…' ? busyLabel : '重新检测' }}</button>
            <button class="btn btn-primary btn-wide btn-lg" type="button" :disabled="!canEnterRig" @click="enterNext">
              <Icon :name="isStaticRoute ? 'download' : 'bone'" :size="17" />
              {{ busy ? busyLabel : isHumanoid ? '进入骨骼绑定' : '执行静态导出并复检' }}
            </button>
            <div v-if="isStaticRoute" class="small muted center-note">静态建筑/环境会跳过绑骨与动作，直接进入 Godot 静态验证。</div>
            <button v-else class="btn btn-wide btn-sm" type="button" disabled title="P1 没有自动修复计划；请先进入骨骼绑定查看导入与权重">应用修复并复检（P1 暂未开放）</button>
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
.check-summary { padding: 12px 13px; border-top: 1px solid var(--stroke-soft); background: rgba(15, 21, 29, 0.28); }
.check-summary-title { margin: 4px 0 5px; font-size: 14px; font-weight: 650; }
.check-summary p { margin: 0 0 10px; font-size: 12px; color: var(--text-secondary); line-height: 1.45; }
.warnings-box { padding: 10px 13px; border-top: 1px solid var(--stroke-soft); }
.warning-line { display: flex; align-items: flex-start; gap: 5px; margin-top: 5px; color: var(--warning); font-size: 11.5px; line-height: 1.35; }
.inspect-center { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.compare-viewers { flex: 1; min-height: 0; display: grid; grid-template-columns: 1.55fr 1fr; gap: 10px; padding: 10px; }
.compare-viewers .viewer-frame { min-height: 0; }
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
.compact-banner { padding: 9px 10px; font-size: 11.5px; margin: 9px 0 13px; }
.inspect-stats { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; }
.inspect-stats > div { display: flex; flex-direction: column; gap: 3px; padding: 8px 9px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); }
.inspect-stats span { color: var(--text-muted); font-size: 10.5px; }
.inspect-stats b { font-size: 12px; font-weight: 600; }
.center-note { text-align: center; margin-top: 7px; line-height: 1.35; }
.full-empty { height: 100%; }
.small-empty { min-height: 180px; }
@media (max-width: 1180px) { .inspect-page { grid-template-columns: 240px minmax(0, 1fr) 255px; } }
@media (max-width: 960px) { .inspect-page { grid-template-columns: 220px minmax(0, 1fr); } .inspect-settings { display: none; } }
</style>
