<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../components/Icon.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { setStatusLeft, store } from '../store'
import type { AssetRecord } from '../types'
import { kindLabel, latestVersion } from '../utils'
const router = useRouter()
const selected = reactive(new Set<string>())
const skipBlocked = ref(true)
const keepValidRigs = ref(true)
const stepRig = ref(true)
const stepEquip = ref(true)
const stepAction = ref(true)
const rows = computed(() => store.assets)
onMounted(() => setStatusLeft('批量制作 · P2 阶段（当前可查看真实资产；批量执行与三独立步骤在 P2 接入）'))

function toggle(asset: AssetRecord): void {
  if (selected.has(asset.id)) selected.delete(asset.id)
  else selected.add(asset.id)
}
function boneText(asset: AssetRecord): string {
  const v = latestVersion(asset)
  if (v?.inspection?.rig?.has_skin) return `已绑定 ${v.inspection.rig.joint_count} 骨`
  if (['building', 'static', 'environment'].includes(asset.kind)) return '静态跳过'
  return '待绑定'
}
function rowState(asset: AssetRecord): { label: string; tone: string } {
  if (!selected.has(asset.id)) return { label: '已排除', tone: 'muted' }
  if (['building', 'static', 'environment'].includes(asset.kind)) return { label: '静态旁路', tone: 'info' }
  if (!latestVersion(asset)?.inspection?.rig?.has_skin) return { label: '待补齐', tone: 'warn' }
  return { label: '就绪', tone: 'pass' }
}
</script>

<template>
  <div class="page batch-page">
    <div class="batch-title-row"><h1>批量制作</h1><span class="badge badge-warning">P2 阶段</span><span class="spacer" /><button class="btn" type="button" @click="router.push('/library')"><Icon name="library" :size="15" /> 资产库</button></div>
    <div class="batch-layout">
      <section class="batch-center">
        <div class="batch-toolbar"><button class="btn btn-sm" type="button" @click="rows.forEach(toggle)"><Icon name="check" :size="14" /> 全选当前资产</button><button class="btn btn-sm" type="button" @click="selected.clear()">清空选择</button><span class="spacer" /><span class="small muted">当前选中 {{ selected.size }} 项 · 共 {{ rows.length }} 项</span></div>
        <div class="batch-table-wrap panel">
          <table class="table batch-table">
            <thead><tr><th style="width: 36px" /><th>资产名称</th><th>骨架</th><th>右手</th><th>左手</th><th>检查结果</th></tr></thead>
            <tbody>
              <tr v-if="!rows.length"><td colspan="6"><div class="empty-state mini-empty"><p>还没有资产；P1 中先从资产库导入一个 GLB。</p></div></td></tr>
              <tr v-for="asset in rows" :key="asset.id" :class="{ selected: selected.has(asset.id) }" @click="toggle(asset)">
                <td><input type="checkbox" :checked="selected.has(asset.id)" @click.stop="toggle(asset)" /></td>
                <td><div class="batch-asset"><span class="batch-thumb"><Icon :name="asset.kind === 'building' ? 'cube' : 'model'" :size="18" /></span><div><b>{{ asset.name }}</b><small class="mono">{{ kindLabel(asset.kind) }} · {{ asset.latest_version || '—' }}</small></div></div></td>
                <td>{{ boneText(asset) }}</td><td>—</td><td>—</td><td><span class="status-pill" :class="rowState(asset).tone"><Icon :name="rowState(asset).tone === 'pass' ? 'check' : rowState(asset).tone === 'warn' ? 'warning' : rowState(asset).tone === 'muted' ? 'minus' : 'info'" :size="14" /> {{ rowState(asset).label }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="batch-bottom panel">
          <div class="batch-exception"><div><b>异常处理</b><small>跳过异常项，继续处理其余角色</small></div><ToggleSwitch v-model="skipBlocked" disabled /></div>
          <div class="batch-counts"><span>已选 <b>{{ selected.size }}</b> 项</span><span>可执行 <b class="ok-text">—</b> 项</span><span>待处理 <b class="warn-text">—</b> 项</span><span class="small muted">P2 才计算真实预检</span></div>
        </div>
      </section>

      <aside class="batch-steps panel">
        <div class="step-card"><div class="step-head"><input type="checkbox" v-model="stepRig" disabled /><b><span class="mono">01</span> 批量绑骨</b><span class="spacer" /><Icon name="arrowDown" :size="14" /></div><select disabled><option>标准人形（P2）</option></select><label class="small muted"><input type="checkbox" v-model="keepValidRigs" disabled /> 保留已有骨架</label></div>
        <div class="step-card"><div class="step-head"><input type="checkbox" v-model="stepEquip" disabled /><b><span class="mono">02</span> 批量装配</b><span class="spacer" /><Icon name="arrowDown" :size="14" /></div><select disabled><option>按文明匹配（P2）</option></select><div class="step-row-disabled"><Icon name="sword" :size="15" /> 右手 · 单手剑</div><div class="step-row-disabled"><Icon name="shield" :size="15" /> 左手 · 盾牌</div></div>
        <div class="step-card"><div class="step-head"><input type="checkbox" v-model="stepAction" disabled /><b><span class="mono">03</span> 批量动作</b><span class="spacer" /><Icon name="arrowDown" :size="14" /></div><select disabled><option>剑盾兵模板（P2）</option></select><div class="action-chip-grid"><span>待机</span><span>行走</span><span>攻击</span><span>格挡</span><span>受击</span><span>死亡</span></div></div>
        <div class="batch-step-footer"><button class="btn btn-wide" type="button" disabled>预览首个角色（P2）</button><button class="btn btn-primary btn-lg btn-wide" type="button" disabled>执行 {{ selected.size }} 项</button><div class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>P2 将按 6/5/3/2/1 样例完成选择集、单行覆盖、模板切换和失败项重试。</span></div></div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.batch-page { height: calc(100vh - 108px); min-height: 590px; display: flex; flex-direction: column; gap: 12px; padding: 12px 16px 14px; }
.batch-title-row { display: flex; align-items: center; gap: 10px; }
.batch-title-row h1 { margin: 0; font-size: 24px; line-height: 1.2; }
.batch-layout { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 12px; }
.batch-center { min-height: 0; display: flex; flex-direction: column; gap: 10px; }
.batch-toolbar { display: flex; align-items: center; gap: 7px; }
.batch-table-wrap { flex: 1; min-height: 0; overflow: auto; }
.batch-table { min-width: 680px; }
.batch-table tbody tr { cursor: pointer; }
.batch-asset { display: flex; align-items: center; gap: 8px; }
.batch-asset > div { display: flex; flex-direction: column; gap: 1px; }
.batch-asset b { font-size: 13px; }
.batch-asset small { font-size: 10px; color: var(--text-muted); }
.batch-thumb { width: 35px; height: 32px; display: inline-flex; align-items: center; justify-content: center; border-radius: 5px; background: var(--raised); color: var(--accent); }
.batch-bottom { flex: none; padding: 11px 14px; display: flex; flex-direction: column; gap: 10px; }
.batch-exception { display: flex; align-items: center; gap: 10px; }
.batch-exception > div { flex: 1; display: flex; flex-direction: column; gap: 2px; }
.batch-exception b { font-size: 13px; }
.batch-exception small { color: var(--text-muted); font-size: 11px; }
.batch-counts { display: flex; align-items: center; justify-content: space-around; gap: 9px; padding: 7px 4px 2px; border-top: 1px solid var(--stroke-soft); font-size: 12px; color: var(--text-secondary); }
.batch-counts b { font-size: 16px; margin: 0 2px; color: var(--text); }
.ok-text { color: var(--accent) !important; }
.warn-text { color: var(--warning) !important; }
.batch-steps { min-height: 0; display: flex; flex-direction: column; gap: 8px; overflow: hidden; }
.step-card { padding: 10px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--panel); display: flex; flex-direction: column; gap: 8px; }
.step-head { display: flex; align-items: center; gap: 7px; font-size: 13px; }
.step-head b { flex: 1; }
.step-head .mono { color: var(--accent); margin-right: 4px; }
.step-card select { width: 100%; }
.step-row-disabled { display: flex; align-items: center; gap: 7px; height: 32px; padding: 0 9px; border-radius: 5px; border: 1px solid var(--stroke-soft); color: var(--text-secondary); font-size: 12px; opacity: 0.78; }
.action-chip-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.action-chip-grid span { padding: 5px 8px; border-radius: 4px; background: var(--input-bg); border: 1px solid var(--stroke-soft); color: var(--text-muted); font-size: 11px; }
.batch-step-footer { margin-top: auto; padding: 10px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--panel); display: flex; flex-direction: column; gap: 8px; }
.compact-banner { padding: 8px 9px; font-size: 11px; }
.mini-empty { min-height: 180px; }
@media (max-width: 1050px) { .batch-layout { grid-template-columns: 1fr; } .batch-steps { display: none; } }
</style>
