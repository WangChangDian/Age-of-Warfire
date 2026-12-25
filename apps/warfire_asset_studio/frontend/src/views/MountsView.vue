<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import ModelSubnav from '../components/ModelSubnav.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { setStatusLeft, store } from '../store'
import { latestVersion } from '../utils'
const router = useRouter()
const asset = computed(() => store.selectedAsset)
const version = computed(() => latestVersion(asset.value))
onMounted(() => setStatusLeft('骑乘与载具装配 · P5 阶段（组合骨架、座位与乘员约束待接入）'))
</script>

<template>
  <div class="mount-shell">
    <ModelSubnav />
    <div class="page mount-page">
      <aside class="mount-tree panel">
        <div class="panel-head">组合结构</div>
        <div class="mount-tree-body">
          <div class="combo-root"><Icon name="layers" :size="17" /><b>尚未创建组合</b><span class="badge">P5</span></div>
          <div class="combo-placeholder"><span>车体 / 坐骑</span><small>拖入或选择一个载体</small></div>
          <div class="combo-placeholder"><span>乘员 01</span><small>驾驶员 / 驭手</small></div>
          <div class="combo-placeholder"><span>乘员 02</span><small>弓箭手 / 副手</small></div>
          <div class="phase-banner info"><Icon name="info" :size="14" /><span>P5 接入独立坐骑、战车、车轮轴、座位挂点与最多两名乘员；P1/P2 不会把骑乘资产强套标准人形骨架。</span></div>
        </div>
      </aside>

      <section class="mount-center panel">
        <div class="panel-head"><span>组合预览</span><span class="badge">P5 阶段</span><span class="spacer" /><span class="small muted">第一版不伪造组合与座位</span></div>
        <div class="mount-viewer">
          <GlbViewer v-if="version?.glb_url" :glb-url="version.glb_url" :interactive="true" :show-grid="true" :show-axes="true" view-direction="SE" />
          <div v-else class="empty-state"><div class="empty-icon"><Icon name="model" :size="28" /></div><h3>先选择一个资产</h3><p>战马、战象、战车和乘员将在 P5 以独立组件组合。</p><button class="btn" type="button" @click="router.push('/library')">返回资产库</button></div>
          <div v-if="version?.glb_url" class="phase-overlay"><Icon name="info" :size="15" /> P5 组合根节点、座位与乘员约束尚未启用</div>
        </div>
      </section>

      <aside class="mount-inspector panel">
        <div class="panel-head">乘员装配 <span class="capacity">已使用 0 / 2</span></div>
        <div class="mount-inspector-body">
          <div class="seat-row selected"><span class="seat-no">01</span><div><b>驾驶员 / 驭手</b><small>尚未放置乘员</small></div><Icon name="arrowRight" :size="15" /></div>
          <div class="seat-row"><span class="seat-no">02</span><div><b>副乘员 / 射手</b><small>尚无可选乘员</small></div><Icon name="arrowRight" :size="15" /></div>
          <div class="divider" />
          <div class="form-row"><label>乘员姿势</label><select disabled><option>站立 / 跨骑（P5）</option></select></div>
          <div class="form-row"><label>脚底贴合</label><ToggleSwitch :model-value="false" disabled /></div>
          <div class="form-row"><label>同步转向</label><ToggleSwitch :model-value="false" disabled /></div>
          <div class="phase-banner warning compact-banner"><Icon name="warning" :size="14" /><span>最多 2 名乘员；第三乘员必须被拒绝；牵引马不占乘员座位。</span></div>
        </div>
        <div class="mount-footer"><button class="btn btn-primary btn-wide btn-lg" type="button" disabled>保存组合（P5）</button></div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.mount-shell { min-height: 100%; display: flex; flex-direction: column; }
.mount-page { flex: 1; display: grid; grid-template-columns: 242px minmax(0, 1fr) 300px; gap: 12px; height: calc(100vh - 148px); min-height: 540px; padding-top: 0; }
.mount-tree, .mount-center, .mount-inspector { display: flex; flex-direction: column; min-height: 0; overflow: hidden; border-radius: 0 0 8px 8px; }
.mount-tree-body, .mount-inspector-body { flex: 1; min-height: 0; overflow: auto; padding: 12px; display: flex; flex-direction: column; gap: 8px; }
.combo-root { display: flex; align-items: center; gap: 7px; padding: 8px 4px; }
.combo-root b { flex: 1; font-size: 13px; }
.combo-placeholder { padding: 10px 12px; margin-left: 18px; border: 1px dashed var(--stroke); border-radius: 6px; display: flex; flex-direction: column; gap: 2px; color: var(--text-secondary); font-size: 12px; }
.combo-placeholder small { color: var(--text-muted); font-size: 10.5px; }
.mount-viewer { flex: 1; min-height: 0; position: relative; overflow: hidden; }
.phase-overlay { position: absolute; left: 50%; bottom: 16px; transform: translateX(-50%); display: flex; align-items: center; gap: 7px; padding: 7px 11px; border-radius: 6px; border: 1px solid rgba(109, 184, 255, 0.3); background: rgba(15, 24, 37, 0.88); color: var(--info); font-size: 12px; white-space: nowrap; }
.capacity { margin-left: auto; font-size: 11px; font-weight: 400; color: var(--text-muted); }
.seat-row { display: flex; align-items: center; gap: 9px; min-height: 55px; padding: 7px 9px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); }
.seat-row.selected { border-color: rgba(97, 234, 195, 0.28); background: var(--selection); }
.seat-row > div { flex: 1; display: flex; flex-direction: column; gap: 2px; }
.seat-row b { font-size: 12.5px; }
.seat-row small { color: var(--text-muted); font-size: 10.5px; }
.seat-no { font-family: var(--mono); color: var(--accent); font-size: 12px; }
.compact-banner { margin-top: 8px; padding: 9px 10px; font-size: 11.5px; }
.mount-footer { padding: 12px; border-top: 1px solid var(--stroke-soft); }
@media (max-width: 1100px) { .mount-page { grid-template-columns: 210px minmax(0, 1fr) 265px; } }
@media (max-width: 900px) { .mount-page { grid-template-columns: 1fr; } .mount-tree, .mount-inspector { display: none; } }
</style>
