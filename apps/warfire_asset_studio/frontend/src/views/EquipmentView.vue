<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import ModelSubnav from '../components/ModelSubnav.vue'
import { setStatusLeft, store } from '../store'
import { latestVersion } from '../utils'
const router = useRouter()
const asset = computed(() => store.selectedAsset)
const version = computed(() => latestVersion(asset.value))
onMounted(() => setStatusLeft('装备挂点 · P2 阶段（当前仅显示真实模型与路线说明，不伪造装配）'))
</script>

<template>
  <div class="phase-shell">
    <ModelSubnav />
    <div class="page phase-model-page">
      <aside class="phase-side panel">
        <div class="panel-head">装备库</div>
        <div class="phase-panel-body">
          <div class="search-field"><Icon name="search" :size="14" /><input type="search" placeholder="搜索装备" disabled /></div>
          <select disabled><option>古埃及</option></select>
          <div class="equipment-grid muted-grid">
            <div v-for="name in ['青铜短剑', '太阳圆盾', '长矛', '战斧', '复合弓', '木盾']" :key="name" class="equipment-tile"><Icon :name="name.includes('盾') ? 'shield' : name.includes('弓') ? 'soundWave' : 'sword'" :size="32" /><span>{{ name }}</span><small>P2</small></div>
          </div>
          <div class="phase-banner info"><Icon name="info" :size="14" /><span>装备挂点与握持校准在 P2 阶段接入；当前不会把装备静默挂到错误骨骼。</span></div>
        </div>
      </aside>

      <section class="phase-center panel">
        <div class="panel-head"><span>装配预览</span><span class="badge">P2 阶段</span><span class="spacer" /><span class="small muted">当前先检查已有模型与骨架</span></div>
        <div class="phase-viewer">
          <GlbViewer v-if="version?.glb_url" :glb-url="version.glb_url" :interactive="true" :show-grid="true" :show-axes="true" :show-skeleton="Boolean(version?.inspection?.rig?.has_skin)" view-direction="SE" />
          <div v-else class="empty-state"><div class="empty-icon"><Icon name="sword" :size="25" /></div><h3>先选择一个人形或装备资产</h3><p>P2 接入装备库后再装配；P1 可直接继续检查模型或骨骼绑定。</p><button class="btn" type="button" @click="router.push('/library')">返回资产库</button></div>
          <div v-if="version?.glb_url" class="phase-overlay"><Icon name="info" :size="15" /> P2 装备挂点与握持变换尚未启用</div>
        </div>
      </section>

      <aside class="phase-inspector panel">
        <div class="panel-head">挂点属性</div>
        <div class="phase-panel-body">
          <div class="form-row"><label>当前挂点</label><select disabled><option>右手 · 武器（P2）</option></select></div>
          <div class="form-row"><label>自动吸附</label><input type="checkbox" disabled /></div>
          <div class="section-title">局部变换</div>
          <div class="vec-grid"><span>位置</span><input disabled value="0.000" /><input disabled value="0.000" /><input disabled value="0.000" /><span>旋转</span><input disabled value="0.000" /><input disabled value="0.000" /><input disabled value="0.000" /><span>缩放</span><input disabled value="1.00" /><input disabled value="1.00" /><input disabled value="1.00" /></div>
          <button class="btn btn-wide" type="button" disabled><Icon name="rotate" :size="14" /> 重置变换</button>
          <div class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>P2 将支持拖放挂点、握持方向校准与逐帧测试动作。</span></div>
        </div>
        <div class="phase-footer"><button class="btn btn-primary btn-wide btn-lg" type="button" disabled>保存装配（P2）</button></div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.phase-shell { min-height: 100%; display: flex; flex-direction: column; }
.phase-model-page { flex: 1; display: grid; grid-template-columns: 248px minmax(0, 1fr) 300px; gap: 12px; height: calc(100vh - 148px); min-height: 540px; padding-top: 0; }
.phase-side, .phase-inspector { display: flex; flex-direction: column; min-height: 0; overflow: hidden; border-radius: 0 0 8px 8px; }
.phase-center { display: flex; flex-direction: column; min-height: 0; overflow: hidden; border-radius: 0 0 8px 8px; }
.phase-panel-body { flex: 1; min-height: 0; overflow: auto; padding: 12px; display: flex; flex-direction: column; gap: 9px; }
.equipment-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; }
.equipment-tile { display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 12px 4px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); color: var(--text-muted); font-size: 11.5px; }
.equipment-tile small { font-size: 10px; }
.phase-viewer { flex: 1; min-height: 0; position: relative; overflow: hidden; }
.phase-overlay { position: absolute; left: 50%; bottom: 16px; transform: translateX(-50%); display: flex; align-items: center; gap: 7px; padding: 7px 11px; border-radius: 6px; border: 1px solid rgba(109, 184, 255, 0.3); background: rgba(15, 24, 37, 0.88); color: var(--info); font-size: 12px; white-space: nowrap; }
.vec-grid { display: grid; grid-template-columns: 42px repeat(3, 1fr); gap: 5px; align-items: center; font-size: 11px; color: var(--text-muted); }
.vec-grid input { width: 100%; height: 29px; padding: 0 4px; font-size: 11px; text-align: center; }
.compact-banner { margin-top: 11px; padding: 9px 10px; font-size: 11.5px; }
.phase-footer { padding: 12px; border-top: 1px solid var(--stroke-soft); }
@media (max-width: 1100px) { .phase-model-page { grid-template-columns: 210px minmax(0, 1fr) 265px; } }
@media (max-width: 900px) { .phase-model-page { grid-template-columns: 1fr; } .phase-side, .phase-inspector { display: none; } }
</style>
