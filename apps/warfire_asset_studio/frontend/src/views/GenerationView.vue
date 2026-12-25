<script setup lang="ts">
import { useRouter } from 'vue-router'
import Icon from '../components/Icon.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { setStatusLeft } from '../store'
import { onMounted } from 'vue'
const router = useRouter()
onMounted(() => setStatusLeft('AI 建模 · P4 阶段（当前云端默认关闭，不发起收费请求）'))
</script>

<template>
  <div class="page generation-page">
    <aside class="gen-groups panel">
      <div class="panel-head">资产组</div>
      <div class="gen-group-body">
        <div class="empty-state small-empty"><div class="empty-icon"><Icon name="ai" :size="23" /></div><p>尚未创建参考图组</p></div>
        <button class="btn btn-wide" type="button" disabled title="P4 阶段接入参考图分组；P1 不发起付费请求"><Icon name="plus" :size="15" /> 添加图片 / 文件夹</button>
      </div>
    </aside>

    <section class="gen-center panel">
      <div class="panel-head"><span>参考视图</span><span class="badge badge-warning">P4 阶段</span><span class="spacer" /><button class="btn btn-sm" type="button" disabled><Icon name="plus" :size="14" /> 添加图片</button></div>
      <div class="gen-reference-grid">
        <div v-for="label in ['主图', '正面', '左侧', '背面']" :key="label" class="reference-slot">
          <span class="reference-tag">{{ label }}</span>
          <div class="reference-empty"><Icon name="ai" :size="34" /><span>{{ label === '主图' ? '选择主参考图后显示' : '多视角参考槽位' }}</span></div>
        </div>
      </div>
      <div class="gen-bottom-info"><span>已选 0 组 · 使用 0 张视图 · 生成 0 个模型</span></div>
      <div class="gen-phase-banner phase-banner info"><Icon name="info" :size="16" /><span>P4 才会接入 fal 异步队列与静态建模入口。当前开发和自动测试禁止实际发出收费请求；已有 GLB 可直接走本地生产线。</span><button class="btn btn-sm" type="button" @click="router.push('/library')">去导入已有 GLB</button></div>
    </section>

    <aside class="gen-params panel inspector-panel">
      <div class="panel-head">建模参数</div>
      <div class="panel-body">
        <div class="form-row"><label>建模模型</label><select disabled><option>默认关闭 · P4 接入</option></select></div>
        <div class="form-row"><label>输入方式</label><select disabled><option>单图 / 多视图（P4）</option></select></div>
        <div class="form-field"><label class="field-label">提示词 <span class="help-dot" title="P4 将按具体模型能力限制长度与语言">?</span></label><textarea disabled placeholder="P4 阶段开放；当前不会上传任何文字或图片" /></div>
        <div class="form-row"><label>输出格式</label><select disabled><option>GLB</option></select></div>
        <div class="form-row"><label>PBR 材质</label><ToggleSwitch :model-value="false" disabled title="P4 按模型能力显示" /></div>
        <div class="form-row"><label>服务状态</label><span class="status-pill muted"><i class="dot" /> 未配置（默认离线）</span></div>
        <div class="phase-banner warning compact-banner"><Icon name="warning" :size="15" /><span>禁止自动续费、后处理收费、重复提交；仅用户主动点击单件/分组生成时才允许产生费用。</span></div>
      </div>
      <div class="inspector-footer"><button class="btn btn-primary btn-lg btn-wide" type="button" disabled>生成 0 个模型</button><div class="small muted center-note">当前不会发起网络或付费请求</div></div>
    </aside>
  </div>
</template>

<style scoped>
.generation-page { display: grid; grid-template-columns: 242px minmax(0, 1fr) 310px; gap: 12px; height: calc(100vh - 108px); min-height: 560px; }
.gen-groups, .gen-params { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.gen-group-body { padding: 12px; display: flex; flex-direction: column; gap: 10px; }
.small-empty { min-height: 210px; }
.gen-center { display: flex; flex-direction: column; min-width: 0; min-height: 0; overflow: hidden; }
.gen-reference-grid { flex: 1; min-height: 0; display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: 1fr 1fr; gap: 10px; padding: 12px 18px 10px; }
.reference-slot { position: relative; min-height: 150px; border: 1px solid var(--stroke); border-radius: 7px; background: #1b222d; overflow: hidden; }
.reference-tag { position: absolute; top: 9px; left: 9px; z-index: 2; padding: 3px 8px; border-radius: 4px; background: var(--accent); color: var(--on-accent); font-size: 11px; font-weight: 700; }
.reference-slot:not(:first-child) .reference-tag { background: var(--raised-2); color: var(--text-secondary); }
.reference-empty { width: 100%; height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 7px; color: var(--text-muted); font-size: 12px; }
.gen-bottom-info { text-align: center; padding: 7px 0 10px; color: var(--text-secondary); font-size: 13px; border-top: 1px solid var(--stroke-soft); }
.gen-phase-banner { margin: 0 18px 16px; align-items: center; flex-wrap: wrap; }
.gen-params .panel-body { padding: 14px; }
.compact-banner { margin-top: 14px; padding: 9px 10px; font-size: 11.5px; }
.center-note { text-align: center; margin-top: 7px; }
@media (max-width: 1150px) { .generation-page { grid-template-columns: 205px minmax(0, 1fr) 270px; } }
@media (max-width: 900px) { .generation-page { grid-template-columns: 1fr; } .gen-groups, .gen-params { display: none; } }
</style>
