<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import RenderSubnav from '../components/RenderSubnav.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { downloadBlob } from '../api'
import { loadAsset, openAssetTab, pushToast, runJob, saveSetting, setStatusLeft, store } from '../store'
import { formatBytes, latestVersion } from '../utils'

const router = useRouter()
const busy = ref(false)
const busyText = ref('')
const checkedActions = reactive(new Set<string>())
const directionSlots = [
  { dir: 'NW', label: '西北' },
  { dir: 'N', label: '北' },
  { dir: 'NE', label: '东北' },
  { dir: 'W', label: '西' },
  { dir: 'center', label: '方向基准' },
  { dir: 'E', label: '东' },
  { dir: 'SW', label: '西南' },
  { dir: 'S', label: '南' },
  { dir: 'SE', label: '东南' },
]

const asset = computed(() => store.selectedAsset)
const version = computed(() => latestVersion(asset.value))
const inspection = computed(() => version.value?.inspection ?? null)
const previewUrl = computed(() => version.value?.glb_url ?? null)
const clips = computed(() => inspection.value?.animations?.items ?? [])
const isStatic = computed(() => ['building', 'static', 'environment'].includes(asset.value?.kind ?? ''))
const isHumanoid = computed(() => ['humanoid', 'unit', 'character'].includes(asset.value?.kind ?? ''))
const hasDynamic = computed(() => Boolean(inspection.value?.rig?.has_skin) && !isStatic.value)
const verified = computed(() => Boolean(version.value?.manifest?.godot?.ok))
const exportPath = computed(() => version.value?.glb_path ?? '')
const renderDefaults = computed(() => store.renderDefaults)
const primaryClip = computed(() => clips.value[0]?.name ?? (inspection.value?.animations?.names?.[0] ?? ''))
const exportReady = computed(() => Boolean(asset.value) && (isStatic.value || hasDynamic.value))
const animationTotal = computed(() => clips.value.reduce((sum, item) => sum + Number(item.duration_seconds || 0), 0))

watch(
  clips,
  (items) => {
    for (const name of [...checkedActions]) if (!items.some((item) => item.name === name)) checkedActions.delete(name)
    for (const item of items) checkedActions.add(item.name)
  },
  { immediate: true },
)

function toggleAction(name: string): void {
  if (checkedActions.has(name)) checkedActions.delete(name)
  else checkedActions.add(name)
}

function updateRenderDefault(key: string, value: any): void {
  store.renderDefaults[key] = value
  saveSetting('render_defaults', { ...store.renderDefaults }).catch(() => undefined)
}

async function exportOrPrepare(): Promise<void> {
  if (!asset.value || busy.value) return
  if (isHumanoid.value && !hasDynamic.value) {
    pushToast('请先在「骨骼绑定与蒙皮」完成模板绑定并导出动态 GLB', 'info', 3800)
    await router.push('/model/rigging')
    return
  }
  busy.value = true
  busyText.value = isStatic.value && version.value?.operation !== 'static_export' ? '静态导出并验证中…' : '导出已校验 GLB…'
  try {
    if (isStatic.value && version.value?.operation !== 'static_export') {
      const job = await runJob('static_export', asset.value.id, {})
      if (job.state !== 'passed') throw new Error(job.error_message || '静态导出未通过')
      await loadAsset(asset.value.id)
    }
    const latest = latestVersion(asset.value!)
    if (!latest?.glb_url) throw new Error('没有可导出的 GLB 版本')
    const filename = `${asset.value.name}_${latest.version}.glb`
    await downloadBlob(latest.glb_url, filename)
    pushToast(`已导出 ${filename}（Godot 验证状态：${latest.manifest?.godot?.ok ? '通过' : '尚未验证'}）`, 'success', 4200)
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 5200)
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

function previewAtlas(): void {
  pushToast('P3 阶段将生成真实的 8 方向精灵图集与阵营色遮罩；P1 先提供真实动态 GLB 导出', 'info', 3800)
}

watch(
  () => [asset.value?.name, version.value?.version, checkedActions.size, verified.value],
  () => setStatusLeft(`${asset.value?.name ?? '未选择资产'} · 多方向渲染与导出 · ${version.value?.version ?? '—'} · ${verified.value ? 'Godot 已验证' : '等待验证'}`),
  { immediate: true },
)

onMounted(() => {
  if (asset.value) openAssetTab(asset.value.id)
})
</script>

<template>
  <div class="render-shell">
    <RenderSubnav />
    <div class="page export-page">
      <template v-if="asset">
        <aside class="export-actions panel">
          <div class="panel-head">导出动作</div>
          <div class="export-panel-body">
            <div class="form-field export-template"><label class="field-label">模板</label><select><option>{{ isStatic ? '静态建筑 / 环境' : '当前绑定模板 · standard_humanoid_18' }}</option></select></div>
            <div class="export-clip-list">
              <div v-if="!clips.length" class="empty-state mini-empty"><div class="small muted">{{ isStatic ? '静态资产无动作片段' : '尚无动作；先在骨骼绑定中导出' }}</div></div>
              <button v-for="item in clips" :key="item.name" class="export-clip-row" :class="{ selected: checkedActions.has(item.name) }" type="button" @click="toggleAction(item.name)">
                <input type="checkbox" :checked="checkedActions.has(item.name)" :aria-label="`导出动作 ${item.name}`" @click.stop="toggleAction(item.name)" />
                <span class="export-clip-icon"><Icon :name="item.name.includes('attack') ? 'sword' : item.name === 'elbow_test' ? 'bone' : 'animation'" :size="18" /></span>
                <span class="export-clip-copy"><b>{{ item.name === 'elbow_test' ? '肘部测试' : item.name }}</b><small class="mono">{{ item.name }} · {{ item.duration_seconds.toFixed(2) }}s</small></span>
              </button>
            </div>
            <div class="divider" />
            <div class="section-title">导出内容</div>
            <label class="export-check-row"><input type="checkbox" checked /> <span>动态 GLB</span><span class="badge badge-accent">P1</span></label>
            <label class="export-check-row disabled" title="P3 双产物阶段生成"><input type="checkbox" disabled /> <span>精灵图集</span><span class="badge">P3</span></label>
            <label class="export-check-row disabled" title="P3 双产物阶段生成"><input type="checkbox" disabled /> <span>阵营色遮罩</span><span class="badge">P3</span></label>
            <label class="export-check-row disabled" title="P3/P6 游戏集成阶段验证"><input type="checkbox" disabled /> <span>Godot 配置</span><span class="badge">P3</span></label>
            <div class="export-summary">
              <span>动作</span><b class="mono">{{ clips.length }} 个</b>
              <span>总时长</span><b class="mono">{{ animationTotal.toFixed(2) }} 秒</b>
              <span>输出</span><b>动态 GLB</b>
            </div>
          </div>
        </aside>

        <section class="export-center panel">
          <div class="export-center-head"><span>{{ clips.length ? `八方向预览 · ${clips[0].name === 'elbow_test' ? '肘部测试' : clips[0].name}` : (isStatic ? '静态资产预览 · 1 方向' : '等待动态模型') }}</span><span class="spacer" /><span class="badge" :class="verified ? 'badge-accent' : 'badge-muted'">{{ verified ? 'Godot 4.8 已验证' : '尚未 Godot 验证' }}</span></div>
          <div class="direction-grid">
            <template v-for="slot in directionSlots" :key="slot.dir">
              <div v-if="slot.dir === 'center'" class="direction-center">
                <svg viewBox="0 0 120 120" aria-hidden="true">
                  <circle cx="60" cy="60" r="12" fill="none" stroke="currentColor" stroke-width="2" />
                  <g stroke="currentColor" stroke-width="3" stroke-linecap="round" fill="none">
                    <path d="M60 48V24M54 31l6-7 6 7M60 72v24M54 89l6 7 6-7M48 60H24M31 54l-7 6 7 6M72 60h24M89 54l7 6-7 6" />
                    <path d="m43 43-11-11m2 12V32h12M77 43l11-11m-2 12V32H74M43 77 32 88m12-2H32V74M77 77l11 11m-2-12h-12v12" opacity=".72" />
                  </g>
                </svg>
                <span>{{ slot.label }}</span>
              </div>
              <div v-else class="direction-cell viewer-frame">
                <span class="dir-label">{{ slot.dir }}</span>
                <GlbViewer
                  v-if="previewUrl"
                  :glb-url="previewUrl"
                  :interactive="false"
                  :compact="true"
                  :show-grid="false"
                  :show-axes="false"
                  :show-skeleton="false"
                  :clip-name="primaryClip"
                  :playing="false"
                  :time="0"
                  :view-direction="slot.dir"
                />
                <div v-else class="direction-placeholder"><Icon name="cube" :size="22" /></div>
              </div>
            </template>
          </div>
          <div class="frames-panel">
            <div class="frames-head"><span>帧预览</span><span class="spacer" /><span class="small muted">P1 真实 3D 多方向视口 · 精灵帧序列在 P3 生成</span></div>
            <div class="frames-strip">
              <div class="frame-chip muted-frame"><Icon name="play" :size="14" /></div>
              <div v-for="i in 6" :key="i" class="frame-chip placeholder-chip"><Icon name="image" :size="13" /><span>P3</span></div>
            </div>
          </div>
        </section>

        <aside class="export-settings inspector-panel panel">
          <div class="panel-head">渲染参数</div>
          <div class="panel-body">
            <div class="form-row"><label>投影方式</label><select :value="renderDefaults.projection" @change="updateRenderDefault('projection', ($event.target as HTMLSelectElement).value)"><option value="orthographic">正交</option><option value="perspective" disabled>透视（P3）</option></select></div>
            <div class="form-row"><label>方向</label><select :value="renderDefaults.directions" @change="updateRenderDefault('directions', Number(($event.target as HTMLSelectElement).value))"><option :value="8">8 方向</option><option :value="1" disabled>1 方向（静态建筑）</option></select></div>
            <div class="form-row"><label>帧率</label><select :value="renderDefaults.fps" @change="updateRenderDefault('fps', Number(($event.target as HTMLSelectElement).value))"><option :value="12">12 FPS</option><option :value="24" disabled>24 FPS（P3）</option></select></div>
            <div class="form-row"><label>单帧尺寸</label><select :value="renderDefaults.frameSize" @change="updateRenderDefault('frameSize', ($event.target as HTMLSelectElement).value)"><option value="128x128">128 × 128</option><option value="256x256" disabled>256 × 256（P3）</option></select></div>
            <div class="form-row"><label>透明背景</label><ToggleSwitch :model-value="Boolean(renderDefaults.transparent)" @update:model-value="updateRenderDefault('transparent', $event)" /></div>
            <div class="form-row"><label>自动裁切</label><ToggleSwitch :model-value="Boolean(renderDefaults.autoCrop)" @update:model-value="updateRenderDefault('autoCrop', $event)" /></div>
            <div class="form-row"><label>统一落脚点</label><ToggleSwitch :model-value="Boolean(renderDefaults.unifiedAnchor)" @update:model-value="updateRenderDefault('unifiedAnchor', $event)" /></div>
            <div class="divider" />
            <div class="section-title">图集设置</div>
            <div class="form-row"><label>尺寸</label><select disabled><option>自动（P3）</option></select></div>
            <div class="form-row"><label>格式</label><select disabled><option>PNG</option></select></div>
            <div class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>动态 GLB 已包含原始材质、骨架与动作；8 方向精灵图集和遮罩将在 P3 生成并单独验收。</span></div>
            <div class="export-meta" v-if="inspection?.summary">
              <div><span>当前版本</span><b class="mono">{{ version?.version }}</b></div>
              <div><span>动作片段</span><b class="mono">{{ clips.length }}</b></div>
              <div><span>输出大小</span><b class="mono">{{ formatBytes(version?.manifest?.glb?.bytes ?? inspection.bytes) }}</b></div>
              <div><span>Godot</span><b :class="verified ? 'ok-text' : 'muted'">{{ verified ? '已导入验证' : '未验证' }}</b></div>
            </div>
            <div v-if="exportPath" class="path-note"><span class="small muted">工作区输出</span><code class="mono">{{ exportPath }}</code></div>
          </div>
          <div class="inspector-footer primary-stack">
            <div class="row export-buttons">
              <button class="btn" type="button" :disabled="!exportReady" @click="previewAtlas">预览图集</button>
              <button class="btn btn-primary" type="button" :disabled="!asset || busy" @click="exportOrPrepare">{{ busy ? busyText : (isHumanoid && !hasDynamic ? '先完成绑定' : isStatic && version?.operation !== 'static_export' ? '执行静态导出' : '渲染并导出') }}</button>
            </div>
            <div class="small muted center-note">{{ isHumanoid && !hasDynamic ? '人形资产需先通过真实 Blender 绑定与 Godot 验证。' : 'P1 导出动态/静态 GLB；图集与遮罩在 P3 阶段生成。' }}</div>
          </div>
        </aside>
      </template>

      <div v-else class="empty-state panel full-empty">
        <div class="empty-icon"><Icon name="render" :size="27" /></div>
        <h3>先从资产库选择资产</h3>
        <p>渲染导出会读取真实的 GLB 版本和已通过验证的产物，不使用占位图冒充输出。</p>
        <button class="btn btn-primary" type="button" @click="router.push('/library')">返回资产库</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.render-shell { min-height: 100%; display: flex; flex-direction: column; }
.export-page { flex: 1; min-height: 0; display: grid; grid-template-columns: 250px minmax(0, 1fr) 292px; gap: 12px; height: calc(100vh - 148px); min-height: 570px; padding-top: 12px; }
.export-actions { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.export-panel-body { flex: 1; min-height: 0; overflow: auto; padding: 12px; }
.export-template { margin-bottom: 10px; }
.export-template select { width: 100%; }
.export-clip-list { display: flex; flex-direction: column; gap: 5px; }
.export-clip-row { display: flex; align-items: center; gap: 8px; width: 100%; min-height: 43px; padding: 4px 8px; border: 1px solid transparent; border-radius: 6px; background: transparent; color: var(--text-secondary); text-align: left; }
.export-clip-row:hover { background: var(--raised); color: var(--text); }
.export-clip-row.selected { background: var(--selection); color: var(--text); border-color: rgba(97, 234, 195, 0.25); }
.export-clip-icon { color: var(--text-secondary); display: inline-flex; }
.export-clip-row.selected .export-clip-icon { color: var(--accent); }
.export-clip-copy { min-width: 0; display: flex; flex-direction: column; }
.export-clip-copy b { font-size: 12.5px; font-weight: 600; }
.export-clip-copy small { color: var(--text-muted); font-size: 10px; }
.export-check-row { display: flex; align-items: center; gap: 8px; height: 31px; font-size: 12.5px; color: var(--text-secondary); }
.export-check-row .badge { margin-left: auto; height: 18px; padding: 0 5px; font-size: 10px; }
.export-check-row.disabled { opacity: 0.66; }
.export-summary { display: grid; grid-template-columns: 1fr auto; gap: 6px 10px; margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--stroke-soft); font-size: 12px; color: var(--text-muted); }
.export-summary b { color: var(--text); font-weight: 500; }
.mini-empty { min-height: 56px; padding: 8px; }
.export-center { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.export-center-head { height: 42px; display: flex; align-items: center; padding: 0 13px; font-weight: 650; font-size: 14px; border-bottom: 1px solid var(--stroke-soft); }
.direction-grid { flex: 1; min-height: 0; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); grid-template-rows: repeat(3, minmax(0, 1fr)); gap: 5px; padding: 8px 10px 5px; }
.direction-cell { min-height: 0; overflow: hidden; border-radius: 4px; border: 1px solid var(--stroke-soft); background: #171d26; }
.direction-cell :deep(.glb-viewer) { border-radius: 0; }
.dir-label { position: absolute; left: 7px; top: 5px; z-index: 3; padding: 2px 5px; border-radius: 4px; color: var(--accent); font-size: 10px; font-weight: 700; background: rgba(15, 21, 29, 0.7); }
.direction-placeholder { height: 100%; display: flex; align-items: center; justify-content: center; color: var(--text-muted); }
.direction-center { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px; color: var(--accent); border-radius: 4px; background: radial-gradient(circle, rgba(97, 234, 195, 0.08), transparent 70%); font-size: 10.5px; }
.direction-center svg { width: 74px; height: 74px; color: var(--accent); opacity: 0.94; }
.frames-panel { flex: none; padding: 5px 12px 10px; border-top: 1px solid var(--stroke-soft); }
.frames-head { display: flex; align-items: center; font-size: 12px; margin-bottom: 6px; }
.frames-strip { display: flex; gap: 8px; overflow: hidden; }
.frame-chip { width: 74px; height: 49px; flex: none; border: 1px solid var(--stroke-soft); border-radius: 5px; display: flex; align-items: center; justify-content: center; gap: 4px; background: var(--input-bg); color: var(--text-muted); font-size: 10px; }
.muted-frame { color: var(--accent); }
.placeholder-chip { border-style: dashed; }
.export-settings .panel-body { padding: 10px 13px 12px; }
.export-settings .form-row { grid-template-columns: 78px minmax(0, 1fr); min-height: 34px; }
.export-settings .form-row select { width: 100%; }
.export-meta { display: grid; grid-template-columns: 1fr auto; gap: 6px 10px; padding-top: 10px; margin-top: 12px; border-top: 1px solid var(--stroke-soft); font-size: 11.5px; color: var(--text-muted); }
.export-meta b { color: var(--text); font-weight: 500; }
.ok-text { color: var(--accent) !important; }
.path-note { display: flex; flex-direction: column; gap: 4px; margin-top: 11px; padding: 8px; border: 1px solid var(--stroke-soft); border-radius: 5px; background: var(--input-bg); }
.path-note code { color: var(--text-secondary); font-size: 10px; word-break: break-all; }
.export-buttons { display: grid; grid-template-columns: 1fr 1.3fr; gap: 7px; }
.export-buttons .btn { padding: 0 8px; }
.full-empty { grid-column: 1 / -1; height: 100%; }
@media (max-width: 1200px) { .export-page { grid-template-columns: 220px minmax(0, 1fr) 265px; } }
@media (max-width: 980px) { .export-page { grid-template-columns: 200px minmax(0, 1fr); } .export-settings { display: none; } }
</style>
