<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { loadAsset, setStatusLeft, store } from '../store'
import { latestVersion } from '../utils'
const assetA = ref('')
const assetB = ref('')
const syncView = ref(true)
const syncPlay = ref(true)
const unifyScale = ref(true)
const showGrid = ref(true)
const showSkeleton = ref(false)
const assets = computed(() => store.assets)
const a = computed(() => assets.value.find((x) => x.id === assetA.value) ?? null)
const b = computed(() => assets.value.find((x) => x.id === assetB.value) ?? null)
const urlA = computed(() => latestVersion(a.value)?.glb_url ?? null)
const urlB = computed(() => latestVersion(b.value)?.glb_url ?? null)
watch([assets, () => store.selectedAssetId], () => {
  if (!assetA.value || !assets.value.some((x) => x.id === assetA.value)) assetA.value = store.selectedAssetId ?? assets.value[0]?.id ?? ''
  if (!assetB.value || !assets.value.some((x) => x.id === assetB.value)) assetB.value = assets.value.find((x) => x.id !== assetA.value)?.id ?? ''
}, { immediate: true })
onMounted(() => setStatusLeft('多模型对比预览 · P2/P6 阶段（当前展示真实双视口；镜头与动作联动在后续完善）'))
async function onPickA(): Promise<void> { if (assetA.value && !store.assets.find((x) => x.id === assetA.value)?.versions) await loadAsset(assetA.value) }
</script>

<template>
  <div class="page compare-page">
    <div class="compare-head panel">
      <b>模型对比</b><span class="badge badge-warning">P2/P6</span><span class="spacer" /><span class="small muted">同步视角</span><ToggleSwitch v-model="syncView" disabled /><span class="small muted">同步播放</span><ToggleSwitch v-model="syncPlay" disabled />
    </div>
    <div class="compare-layout">
      <section class="compare-main">
        <div class="compare-pane panel">
          <div class="compare-select"><b>A</b><select v-model="assetA" @change="onPickA"><option value="">选择资产 A</option><option v-for="asset in assets" :key="asset.id" :value="asset.id">{{ asset.name }}</option></select><span class="spacer" /><span class="badge">{{ a?.latest_version || '—' }}</span></div>
          <div class="compare-viewer"><GlbViewer v-if="urlA" :glb-url="urlA" :interactive="true" :show-grid="showGrid" :show-axes="true" :show-skeleton="showSkeleton" view-direction="SE" /><div v-else class="empty-state"><div class="empty-icon"><Icon name="model" :size="24" /></div><p>选择资产 A 查看真实模型</p></div></div>
        </div>
        <div class="compare-pane panel">
          <div class="compare-select"><b>B</b><select v-model="assetB"><option value="">选择资产 B</option><option v-for="asset in assets" :key="asset.id" :value="asset.id">{{ asset.name }}</option></select><span class="spacer" /><span class="badge">{{ b?.latest_version || '—' }}</span></div>
          <div class="compare-viewer"><GlbViewer v-if="urlB" :glb-url="urlB" :interactive="true" :show-grid="showGrid" :show-axes="true" :show-skeleton="showSkeleton" view-direction="SE" /><div v-else class="empty-state"><div class="empty-icon"><Icon name="model" :size="24" /></div><p>选择资产 B 查看真实模型</p></div></div>
        </div>
      </section>
      <aside class="compare-settings panel">
        <div class="panel-head">对比设置</div>
        <div class="panel-body">
          <div class="form-row"><label>对齐方式</label><select><option>脚底对齐</option></select></div>
          <div class="form-row"><label>统一比例</label><ToggleSwitch v-model="unifyScale" disabled /></div>
          <div class="form-row"><label>显示网格</label><ToggleSwitch v-model="showGrid" /></div>
          <div class="form-row"><label>显示骨骼</label><ToggleSwitch v-model="showSkeleton" /></div>
          <div class="divider" />
          <div class="section-title">动作预览</div>
          <div class="form-row"><label>动作</label><select disabled><option>P2/P3 同步动作库</option></select></div>
          <div class="form-row"><label>播放速度</label><input type="range" min="0.25" max="2" step="0.05" value="0.5" disabled /></div>
          <div class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>当前双视口显示真实模型；镜头联动、统一比例与动作同步校验将在后续阶段实测。</span></div>
        </div>
        <div class="inspector-footer"><button class="btn btn-primary btn-wide btn-lg" type="button" disabled>保存对比组（后续）</button></div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.compare-page { height: calc(100vh - 108px); min-height: 570px; display: flex; flex-direction: column; gap: 10px; padding: 12px 14px 14px; }
.compare-head { height: 46px; flex: none; display: flex; align-items: center; gap: 10px; padding: 0 13px; font-size: 14px; }
.compare-head .small { font-size: 11px; }
.compare-head :deep(.toggle) { transform: scale(.78); margin: 0 2px; }
.compare-layout { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(0, 1fr) 270px; gap: 12px; }
.compare-main { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; min-height: 0; }
.compare-pane { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.compare-select { height: 44px; display: flex; align-items: center; gap: 8px; padding: 0 10px; border-bottom: 1px solid var(--stroke-soft); }
.compare-select b { width: 23px; height: 23px; border-radius: 5px; background: var(--raised); display: inline-flex; align-items: center; justify-content: center; font-size: 12px; color: var(--accent); }
.compare-select select { flex: 1; min-width: 0; height: 30px; }
.compare-viewer { flex: 1; min-height: 0; }
.compare-viewer :deep(.glb-viewer) { border-radius: 0; }
.compare-settings { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.compare-settings .panel-body { padding: 13px 14px; }
.compare-settings .form-row { grid-template-columns: 90px minmax(0, 1fr); }
.compare-settings .form-row select { width: 100%; }
.compact-banner { margin-top: 12px; padding: 9px 10px; font-size: 11.5px; }
@media (max-width: 950px) { .compare-layout { grid-template-columns: 1fr; } .compare-settings { display: none; } }
</style>
