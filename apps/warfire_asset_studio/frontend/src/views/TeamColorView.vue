<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import RenderSubnav from '../components/RenderSubnav.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { pushToast, setStatusLeft, store } from '../store'
import { latestVersion } from '../utils'
const router = useRouter()
const asset = computed(() => store.selectedAsset)
const version = computed(() => latestVersion(asset.value))
const editMode = ref<'add' | 'erase' | 'smooth'>('add')
const keepLighting = ref(true)
const colors = ['#b72f3e', '#2d70b3', '#2c9b65', '#b99c30', '#8c4ec4', '#2ca6a8', '#c55b2e', '#8b8d95']
onMounted(() => setStatusLeft('阵营色编辑 · P3 阶段（遮罩编辑、羽化与 8 阵营复用待接入）'))
</script>

<template>
  <div class="team-shell">
    <RenderSubnav />
    <div class="page team-page">
      <aside class="team-regions panel">
        <div class="panel-head">可变色区域</div>
        <div class="team-panel-body">
          <div v-for="region in ['头巾蓝纹', '金属盔甲', '皮肤', '腰间布料', '盾面底色', '青铜短剑']" :key="region" class="region-row"><input type="checkbox" disabled /><span class="region-swatch" /><span>{{ region }}</span><span class="badge">P3</span></div>
          <div class="divider" />
          <div class="section-title">选择工具</div>
          <button class="tool-choice active" type="button" disabled><Icon name="eye" :size="15" /> 按颜色</button>
          <button class="tool-choice" type="button" disabled><Icon name="cube" :size="15" /> 按材质</button>
          <button class="tool-choice" type="button" disabled><Icon name="rotate" :size="15" /> 手动涂抹</button>
          <div class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>P3 将基于材质/颜色选择生成真实灰度遮罩；白色参与变色、黑色保持原样。</span></div>
        </div>
      </aside>

      <section class="team-center panel">
        <div class="panel-head"><span>对照预览</span><span class="badge">P3 阶段</span><span class="spacer" /><span class="small muted">遮罩编辑尚未启用</span></div>
        <div class="team-compare">
          <div class="viewer-frame">
            <span class="viewer-label">阵营效果（预览源）</span>
            <GlbViewer v-if="version?.glb_url" :glb-url="version.glb_url" :interactive="true" :show-grid="true" :show-axes="true" view-direction="SE" />
            <div v-else class="empty-state"><div class="empty-icon"><Icon name="render" :size="24" /></div><p>选择资产后查看真实模型</p><button class="btn btn-sm" type="button" @click="router.push('/library')">资产库</button></div>
          </div>
          <div class="viewer-frame mask-frame">
            <span class="viewer-label">黑白遮罩</span>
            <div class="mask-placeholder"><Icon name="layers" :size="36" /><span>P3 阶段生成 0/1 灰度遮罩</span><small>白色可变色 · 黑色禁染 · 灰色过渡</small></div>
          </div>
        </div>
        <div class="palette-row">
          <button v-for="(color, index) in colors" :key="color" class="faction-chip" :class="{ active: index === 0 }" type="button" disabled :style="{ '--chip': color }"><span class="faction-preview" /><small>{{ index === 0 ? '朱红' : `阵营 ${index + 1}` }}</small></button>
        </div>
      </section>

      <aside class="team-inspector panel">
        <div class="panel-head">遮罩属性</div>
        <div class="team-panel-body">
          <div class="mask-thumb"><div><Icon name="shield" :size="34" /><span>未生成遮罩</span></div><p>白色区域参与变色<br />黑色区域保持原样</p></div>
          <div class="divider" />
          <div class="section-title">编辑方式</div>
          <div class="segmented edit-modes"><button type="button" disabled :class="{ active: editMode === 'add' }">添加</button><button type="button" disabled :class="{ active: editMode === 'erase' }">擦除</button><button type="button" disabled :class="{ active: editMode === 'smooth' }">平滑</button></div>
          <div class="form-row"><label>笔刷大小</label><input type="number" value="64" disabled /><span class="small muted">px</span></div>
          <div class="form-row"><label>边缘羽化</label><input type="range" min="0" max="32" value="8" disabled /></div>
          <div class="form-row"><label>保留原始明暗</label><ToggleSwitch v-model="keepLighting" disabled /></div>
          <div class="divider" />
          <div class="form-row"><label>当前阵营</label><select disabled><option>朱红（P3）</option></select></div>
          <div class="phase-banner warning compact-banner"><Icon name="warning" :size="14" /><span>遮罩与基础图必须共用相机、裁切、锚点和图集页；错位将阻止导出。</span></div>
        </div>
        <div class="team-footer"><button class="btn btn-primary btn-wide btn-lg" type="button" disabled>保存遮罩（P3）</button></div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.team-shell { min-height: 100%; display: flex; flex-direction: column; }
.team-page { flex: 1; display: grid; grid-template-columns: 250px minmax(0, 1fr) 287px; gap: 12px; height: calc(100vh - 148px); min-height: 560px; padding-top: 12px; }
.team-regions, .team-center, .team-inspector { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.team-panel-body { flex: 1; min-height: 0; overflow: auto; padding: 12px; display: flex; flex-direction: column; gap: 8px; }
.region-row { display: flex; align-items: center; gap: 8px; min-height: 37px; padding: 0 6px; border: 1px solid var(--stroke-soft); border-radius: 5px; background: var(--input-bg); opacity: 0.75; font-size: 12px; }
.region-row .badge { margin-left: auto; height: 17px; font-size: 10px; }
.region-swatch { width: 24px; height: 21px; border-radius: 3px; background: linear-gradient(135deg, #c79c3b, #25468d 55%, #b62e3d); border: 1px solid var(--stroke-soft); }
.tool-choice { display: flex; align-items: center; gap: 8px; height: 36px; padding: 0 10px; border: 1px solid var(--stroke-soft); border-radius: 5px; background: var(--input-bg); color: var(--text-secondary); font-size: 12.5px; }
.tool-choice.active { color: var(--accent); border-color: rgba(97, 234, 195, 0.28); background: var(--accent-soft); }
.compact-banner { margin-top: 5px; padding: 9px 10px; font-size: 11.5px; }
.team-compare { flex: 1; min-height: 0; display: grid; grid-template-columns: 1.25fr 1fr; gap: 11px; padding: 11px; }
.team-compare .viewer-frame { min-height: 0; }
.mask-frame { background: #0e1319; }
.mask-placeholder { width: 100%; height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; color: var(--text-muted); font-size: 12.5px; text-align: center; }
.mask-placeholder small { color: var(--text-muted); font-size: 10.5px; }
.palette-row { display: flex; gap: 8px; padding: 0 12px 12px; overflow-x: auto; }
.faction-chip { flex: 1; min-width: 65px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); padding: 4px 4px 5px; display: flex; flex-direction: column; align-items: center; gap: 4px; opacity: 0.78; }
.faction-chip.active { border-color: var(--accent); }
.faction-preview { width: 100%; height: 46px; border-radius: 3px; background: linear-gradient(135deg, #d5b15f 0%, var(--chip) 48%, #2a426d 100%); }
.faction-chip small { font-size: 10px; color: var(--text-secondary); }
.mask-thumb { display: flex; align-items: center; gap: 12px; padding: 10px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: #0d1218; color: var(--text-secondary); font-size: 12px; }
.mask-thumb > div { display: flex; flex-direction: column; align-items: center; gap: 4px; min-width: 92px; color: var(--text-muted); font-size: 10px; }
.mask-thumb p { margin: 0; line-height: 1.5; }
.edit-modes { width: 100%; display: flex; }
.edit-modes button { flex: 1; }
.team-inspector .form-row { grid-template-columns: 88px minmax(0, 1fr) auto; }
.team-footer { padding: 12px; border-top: 1px solid var(--stroke-soft); }
@media (max-width: 1100px) { .team-page { grid-template-columns: 220px minmax(0, 1fr) 255px; } }
@media (max-width: 900px) { .team-page { grid-template-columns: 1fr; } .team-regions, .team-inspector { display: none; } }
</style>
