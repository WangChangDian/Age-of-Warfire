<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { openAssetTab, pushToast, setStatusLeft, store } from '../store'
import { latestVersion } from '../utils'

const router = useRouter()
const asset = computed(() => store.selectedAsset)
const version = computed(() => latestVersion(asset.value))
const inspection = computed(() => version.value?.inspection ?? null)
const previewUrl = computed(() => version.value?.glb_url ?? null)
const isStatic = computed(() => ['building', 'static', 'environment'].includes(asset.value?.kind ?? ''))
const clips = computed(() => inspection.value?.animations?.names ?? [])
const clipItems = computed(() => inspection.value?.animations?.items ?? clips.value.map((name) => ({ name, channels: 0, duration_seconds: 1 })))
const actionSearch = ref('')
const visibleClips = computed(() => {
  const q = actionSearch.value.trim().toLowerCase()
  return clipItems.value.filter((item) => !q || item.name.toLowerCase().includes(q) || actionLabel(item.name).toLowerCase().includes(q))
})
const selectedClip = ref<string>('')
const checkedClips = reactive(new Set<string>())
const playing = ref(false)
const loop = ref(false)
const speed = ref(1)
const time = ref(0)
const duration = ref(0)
const showGrid = ref(true)
const wireframe = ref(false)

function actionLabel(name: string): string {
  if (name === 'elbow_test') return '肘部测试'
  if (name === 'idle') return '待机'
  if (name === 'walk') return '行走'
  if (name === 'run') return '奔跑'
  if (name === 'attack') return '近战攻击'
  if (name === 'ranged_attack') return '远程攻击'
  if (name === 'hit') return '受击'
  if (name === 'death') return '死亡'
  return name
}

function clipDuration(name: string): number {
  return Number(clipItems.value.find((x) => x.name === name)?.duration_seconds || duration.value || 1)
}

const currentLabel = computed(() => selectedClip.value ? actionLabel(selectedClip.value) : '未选择动作')
const playheadPercent = computed(() => (duration.value > 0 ? Math.min(100, Math.max(0, (time.value / duration.value) * 100)) : 0))
const rulerTicks = computed(() => {
  const total = duration.value || 1
  const count = Math.max(6, Math.min(12, Math.round(total * 10)))
  return Array.from({ length: count + 1 }, (_, index) => ({ index, label: ((total * index) / count).toFixed(1), percent: (index / count) * 100 }))
})
const hasAnimations = computed(() => clips.value.length > 0 && Boolean(inspection.value?.rig?.has_skin) && !isStatic.value)

watch(
  clips,
  (list) => {
    for (const c of [...checkedClips]) if (!list.includes(c)) checkedClips.delete(c)
    for (const name of list) checkedClips.add(name)
    if (!selectedClip.value || !list.includes(selectedClip.value)) selectedClip.value = list.includes('elbow_test') ? 'elbow_test' : (list[0] ?? '')
  },
  { immediate: true },
)

watch(selectedClip, (name) => {
  time.value = 0
  playing.value = false
  loop.value = false
  duration.value = name ? clipDuration(name) : 0
})

function selectClip(name: string): void {
  if (selectedClip.value === name) return
  selectedClip.value = name
}

function toggleChecked(name: string, event?: Event): void {
  event?.stopPropagation()
  if (checkedClips.has(name)) checkedClips.delete(name)
  else checkedClips.add(name)
}

function selectAll(): void {
  for (const item of clipItems.value) checkedClips.add(item.name)
}

function invertSelection(): void {
  for (const item of clipItems.value) {
    if (checkedClips.has(item.name)) checkedClips.delete(item.name)
    else checkedClips.add(item.name)
  }
}

function togglePlay(): void {
  if (!hasAnimations.value || !selectedClip.value) {
    pushToast(isStatic.value ? '静态资产跳过动作播放' : '请先完成骨骼绑定并生成动作', 'info')
    return
  }
  if (!playing.value && duration.value > 0 && time.value >= duration.value - 0.01) time.value = 0
  playing.value = !playing.value
}

function playClip(name: string): void {
  selectedClip.value = name
  time.value = 0
  playing.value = true
}

function stepFrame(direction: -1 | 1): void {
  if (!duration.value) return
  playing.value = false
  const step = 1 / 12
  time.value = Math.max(0, Math.min(duration.value, time.value + direction * step))
}

function onDuration(value: number): void {
  duration.value = value || duration.value
}

function onViewerTime(value: number): void {
  time.value = Number.isFinite(value) ? value : 0
}

function seekByEvent(event: MouseEvent): void {
  const target = event.currentTarget as HTMLElement
  const rect = target.getBoundingClientRect()
  if (!rect.width || !duration.value) return
  const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width))
  playing.value = false
  time.value = ratio * duration.value
}

function applySelectedClips(): void {
  if (!checkedClips.size) {
    pushToast('请至少勾选一个动作', 'info')
    return
  }
  pushToast(`当前版本已包含 ${checkedClips.size} 个真实动作片段；动作库批量编辑在 P2 接入`, 'success')
}

watch(
  () => [asset.value?.name, selectedClip.value, checkedClips.size],
  () => setStatusLeft(`${asset.value?.name ?? '未选择资产'} · 动画制作 · ${checkedClips.size} 个动作 · ${selectedClip.value || '未选择'}`),
  { immediate: true },
)

onMounted(() => {
  if (asset.value) openAssetTab(asset.value.id)
})
</script>

<template>
  <div class="page animation-page">
    <template v-if="asset">
      <aside class="animation-library panel">
        <div class="panel-head">公共动作库</div>
        <div class="library-filter-stack">
          <div class="search-field"><Icon name="search" :size="14" /><input v-model="actionSearch" type="search" placeholder="搜索动作" /></div>
          <select aria-label="动作分类"><option>当前资产：{{ asset.name }}</option></select>
          <div class="row two-actions"><button class="btn btn-sm btn-wide" type="button" @click="selectAll">全选</button><button class="btn btn-sm btn-wide" type="button" @click="invertSelection">反选</button></div>
        </div>
        <div class="action-list">
          <div v-if="!visibleClips.length" class="empty-state small-empty"><div class="empty-icon"><Icon name="animation" :size="22" /></div><p>{{ isStatic ? '静态资产不包含动作' : '尚无动作片段；请先在骨骼绑定中导出动态 GLB' }}</p></div>
          <div v-for="item in visibleClips" :key="item.name" class="action-row" :class="{ selected: selectedClip === item.name }" role="button" tabindex="0" @click="selectClip(item.name)" @keydown.enter="selectClip(item.name)">
            <input type="checkbox" :checked="checkedClips.has(item.name)" :aria-label="`勾选动作 ${actionLabel(item.name)}`" @click="toggleChecked(item.name, $event)" />
            <span class="action-glyph"><Icon :name="item.name.includes('attack') ? 'sword' : item.name === 'elbow_test' ? 'bone' : 'animation'" :size="21" /></span>
            <span class="action-copy"><b>{{ actionLabel(item.name) }}</b><small class="mono">{{ item.name }} · {{ item.duration_seconds.toFixed(2) }}s</small></span>
            <button class="action-play" type="button" title="预览动作" @click.stop="playClip(item.name)"><Icon name="play" :size="14" /></button>
          </div>
          <div v-if="hasAnimations" class="phase-banner info slim-banner"><Icon name="info" :size="14" /><span>P1 动作来自已导出的动态 GLB；更多标准动作库与编辑在 P2 接入。</span></div>
        </div>
        <div class="panel-footer action-footer">
          <button class="btn btn-primary btn-wide btn-lg" type="button" :disabled="!checkedClips.size || !hasAnimations" @click="applySelectedClips">应用 {{ checkedClips.size }} 个动作</button>
        </div>
      </aside>

      <section class="animation-center">
        <div class="animation-viewer panel">
          <div class="animation-viewer-head"><span>动作预览 <span class="muted">/ {{ currentLabel }}</span></span><span class="spacer" /><span class="badge" v-if="selectedClip">{{ selectedClip }}</span></div>
          <div class="animation-stage viewer-frame">
            <template v-if="hasAnimations && selectedClip">
              <GlbViewer
                :glb-url="previewUrl"
                :interactive="true"
                :show-grid="showGrid"
                :show-axes="true"
                :show-skeleton="false"
                :wireframe="wireframe"
                :clip-name="selectedClip"
                :playing="playing"
                :loop="loop"
                :speed="speed"
                :time="time"
                view-direction="SE"
                @time="onViewerTime"
                @duration="onDuration"
                @ended="playing = false"
              />
              <div class="viewer-label">{{ currentLabel }} · {{ selectedClip }}</div>
              <div class="viewer-meta-right">{{ time.toFixed(2) }} / {{ (duration || clipDuration(selectedClip)).toFixed(2) }} 秒</div>
            </template>
            <div v-else class="empty-state animation-empty">
              <div class="empty-icon"><Icon :name="isStatic ? 'cube' : 'bone'" :size="26" /></div>
              <h3>{{ isStatic ? '静态资产跳过动画' : '尚无可用动态动作' }}</h3>
              <p>{{ isStatic ? '建筑与环境资产只保留静态交付。' : '请先在骨骼绑定页完成模板绑定并导出动态 GLB。' }}</p>
              <button v-if="!isStatic" class="btn btn-primary" type="button" @click="router.push('/model/rigging')">前往骨骼绑定</button>
            </div>
          </div>
        </div>

        <div class="timeline panel">
          <div class="timeline-head">
            <span class="timeline-title">时间轴</span>
            <div class="timeline-controls">
              <button type="button" title="回到开头" :disabled="!hasAnimations || !selectedClip" @click="time = 0"><Icon name="back" :size="14" /></button>
              <button type="button" title="上一帧" :disabled="!hasAnimations || !selectedClip" @click="stepFrame(-1)"><Icon name="arrowLeft" :size="14" /></button>
              <button class="timeline-play" type="button" title="播放/暂停" :disabled="!hasAnimations || !selectedClip" @click="togglePlay"><Icon :name="playing ? 'pause' : 'play'" :size="16" /></button>
              <button type="button" title="下一帧" :disabled="!hasAnimations || !selectedClip" @click="stepFrame(1)"><Icon name="arrowRight" :size="14" /></button>
              <button type="button" title="循环" :class="{ active: loop }" :disabled="!hasAnimations || !selectedClip" @click="loop = !loop"><Icon name="loop" :size="14" /></button>
            </div>
            <span class="timeline-time mono">{{ time.toFixed(2) }} / {{ (duration || (selectedClip ? clipDuration(selectedClip) : 0)).toFixed(2) }} 秒</span>
          </div>
          <div class="timeline-content">
            <div class="timeline-labels">
              <div class="ruler-spacer" />
              <div class="track-label"><Icon name="animation" :size="14" /> 人物动作</div>
              <div class="track-label"><Icon name="cube" :size="14" /> 装备</div>
              <div class="track-label"><Icon name="sound" :size="14" /> 音效</div>
              <div class="track-label"><Icon name="diamond" :size="14" /> 事件</div>
            </div>
            <div class="timeline-tracks">
              <div class="ruler" role="slider" aria-label="时间轴" @click="seekByEvent">
                <span v-for="tick in rulerTicks" :key="tick.index" class="tick" :style="{ left: `${tick.percent}%` }"><i /><b v-if="tick.index % 2 === 0">{{ tick.label }}</b></span>
                <span class="playhead" :style="{ left: `${playheadPercent}%` }"><i /></span>
              </div>
              <div class="track-row">
                <div v-if="hasAnimations && selectedClip" class="clip-bar action-bar" :style="{ width: `${Math.max(8, (clipDuration(selectedClip) / (duration || clipDuration(selectedClip))) * 100)}%` }"><Icon name="animation" :size="12" /> {{ actionLabel(selectedClip) }}</div>
                <span v-else class="track-empty">无动作片段</span>
              </div>
              <div class="track-row"><span class="track-empty">P1 尚未装配装备挂点</span></div>
              <div class="track-row"><span class="track-empty">P1 未绑定音效事件</span></div>
              <div class="track-row"><span class="track-empty">P1 没有帧事件</span></div>
            </div>
          </div>
        </div>
      </section>

      <aside class="animation-props inspector-panel panel">
        <div class="panel-head">动作属性</div>
        <div class="panel-body">
          <div class="form-field"><label class="field-label" for="anim-name">动作名称</label><input id="anim-name" type="text" :value="currentLabel" readonly /></div>
          <div class="form-row"><label>循环播放</label><ToggleSwitch :model-value="loop" :disabled="!hasAnimations || !selectedClip" @update:model-value="loop = $event" /></div>
          <div class="form-row"><label>原地播放</label><ToggleSwitch :model-value="true" disabled title="P1 内置肘部动作无根位移，预览保持原地" /></div>
          <div class="prop-slider"><div class="row"><label>播放速度</label><span class="mono small">{{ speed.toFixed(2) }}×</span></div><input v-model.number="speed" type="range" min="0.25" max="2" step="0.05" :disabled="!hasAnimations || !selectedClip" /></div>
          <div class="form-row"><label>双手约束</label><ToggleSwitch :model-value="false" disabled title="P2 装备握持约束后开放" /></div>
          <div class="divider" />
          <div class="section-title">选中事件</div>
          <div class="form-row"><label>音效</label><select disabled><option>P1 未绑定音效</option></select></div>
          <div class="form-row"><label>触发时间</label><input type="text" value="—" disabled /></div>
          <div class="test-row"><button class="btn btn-sm" type="button" disabled><Icon name="play" :size="13" /> 试听</button><span class="small muted">P3 音效轨阶段开放</span></div>
          <div class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>当前动态 GLB 已通过 Godot 导入与动作校验；保存动作编辑在 P2 动作库完善后启用。</span></div>
        </div>
        <div class="inspector-footer">
          <button class="btn btn-primary btn-wide btn-lg" type="button" disabled title="P1 仅预览已导出的动作片段">保存动作（P2 开放编辑）</button>
        </div>
      </aside>
    </template>

    <div v-else class="empty-state panel full-empty">
      <div class="empty-icon"><Icon name="animation" :size="27" /></div>
      <h3>先从资产库选择资产</h3>
      <p>动画制作会读取真实动态 GLB 的动作片段，不会显示伪造的播放状态。</p>
      <button class="btn btn-primary" type="button" @click="router.push('/library')">返回资产库</button>
    </div>
  </div>
</template>

<style scoped>
.animation-page { display: grid; grid-template-columns: 270px minmax(0, 1fr) 295px; gap: 12px; height: calc(100vh - 108px); min-height: 570px; padding: 12px 14px 14px; }
.animation-library { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.library-filter-stack { display: flex; flex-direction: column; gap: 8px; padding: 10px 11px 9px; }
.library-filter-stack select { width: 100%; }
.two-actions { gap: 7px; }
.action-list { flex: 1; min-height: 0; overflow: auto; padding: 0 9px 8px; }
.action-row { display: flex; align-items: center; gap: 8px; min-height: 44px; padding: 3px 8px; margin-bottom: 3px; border: 1px solid transparent; border-radius: 6px; cursor: pointer; }
.action-row:hover { background: var(--raised); }
.action-row.selected { background: var(--selection); border-color: rgba(97, 234, 195, 0.28); }
.action-glyph { display: inline-flex; color: var(--text-secondary); }
.action-row.selected .action-glyph { color: var(--accent); }
.action-copy { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 1px; }
.action-copy b { font-size: 12.5px; font-weight: 600; }
.action-copy small { font-size: 10.5px; color: var(--text-muted); }
.action-play { width: 25px; height: 25px; display: inline-flex; align-items: center; justify-content: center; border-radius: 5px; border: 1px solid transparent; color: var(--text-muted); background: transparent; }
.action-row.selected .action-play { color: var(--accent); border-color: rgba(97, 234, 195, 0.35); background: var(--accent-soft); }
.slim-banner { margin-top: 8px; padding: 8px 9px; font-size: 11px; }
.action-footer { padding: 11px; border-top: 1px solid var(--stroke-soft); }
.animation-center { display: flex; flex-direction: column; gap: 10px; min-width: 0; min-height: 0; }
.animation-viewer { flex: 1; min-height: 0; display: flex; flex-direction: column; overflow: hidden; }
.animation-viewer-head { height: 42px; display: flex; align-items: center; padding: 0 14px; font-size: 15px; font-weight: 650; border-bottom: 1px solid var(--stroke-soft); }
.animation-stage { flex: 1; min-height: 0; border: 0; border-radius: 0; background: #131922; }
.animation-empty { min-height: 100%; }
.timeline { height: 210px; flex: none; display: flex; flex-direction: column; overflow: hidden; }
.timeline-head { height: 42px; display: flex; align-items: center; gap: 14px; padding: 0 14px; border-bottom: 1px solid var(--stroke-soft); }
.timeline-title { font-size: 14px; font-weight: 650; }
.timeline-controls { display: flex; align-items: center; gap: 4px; margin-left: auto; }
.timeline-controls button { width: 29px; height: 28px; display: inline-flex; align-items: center; justify-content: center; border: 1px solid transparent; border-radius: 5px; color: var(--text-secondary); background: transparent; }
.timeline-controls button:hover:not(:disabled) { background: var(--raised); color: var(--text); }
.timeline-controls button.active { color: var(--accent); border-color: rgba(97, 234, 195, 0.35); background: var(--accent-soft); }
.timeline-controls .timeline-play { width: 36px; color: var(--accent); border-color: rgba(97, 234, 195, 0.28); background: var(--accent-soft); }
.timeline-time { color: var(--text-secondary); font-size: 12px; min-width: 114px; text-align: right; }
.timeline-content { flex: 1; min-height: 0; display: grid; grid-template-columns: 112px minmax(0, 1fr); padding: 0 12px 8px 10px; }
.timeline-labels { display: flex; flex-direction: column; color: var(--text-secondary); font-size: 11.5px; }
.ruler-spacer { height: 28px; }
.track-label { height: 32px; display: flex; align-items: center; gap: 7px; border-top: 1px solid var(--stroke-soft); }
.track-label :deep(svg) { color: var(--text-muted); }
.timeline-tracks { position: relative; min-width: 0; overflow: hidden; }
.ruler { position: relative; height: 28px; border-bottom: 1px solid var(--stroke-soft); cursor: crosshair; }
.tick { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--stroke-soft); }
.tick i { position: absolute; left: 0; bottom: 0; width: 1px; height: 5px; background: var(--stroke-strong); }
.tick b { position: absolute; top: 1px; left: 4px; font-size: 9.5px; font-weight: 400; color: var(--text-muted); white-space: nowrap; }
.playhead { position: absolute; top: 0; bottom: -175px; width: 1px; background: var(--warning); z-index: 5; pointer-events: none; }
.playhead i { position: absolute; top: -1px; left: -4px; width: 9px; height: 9px; border-radius: 50%; background: var(--warning); }
.track-row { position: relative; height: 32px; border-bottom: 1px solid var(--stroke-soft); display: flex; align-items: center; }
.clip-bar { height: 21px; display: flex; align-items: center; gap: 6px; padding: 0 9px; border-radius: 4px; color: #06271f; font-size: 11.5px; font-weight: 600; white-space: nowrap; overflow: hidden; }
.action-bar { background: var(--accent); }
.track-empty { color: var(--text-muted); font-size: 11px; }
.animation-props .panel-body { padding: 14px 14px 12px; }
.animation-props .form-field input[readonly] { color: var(--text); background: var(--input-bg); }
.prop-slider { display: flex; flex-direction: column; gap: 6px; margin: 12px 0; font-size: 12.5px; }
.prop-slider input { width: 100%; }
.test-row { display: flex; align-items: center; gap: 9px; margin-top: 8px; }
.compact-banner { margin-top: 16px; padding: 9px 10px; font-size: 11.5px; }
.full-empty { grid-column: 1 / -1; height: 100%; }
.small-empty { min-height: 150px; }
@media (max-width: 1200px) { .animation-page { grid-template-columns: 235px minmax(0, 1fr) 270px; } }
@media (max-width: 960px) { .animation-page { grid-template-columns: 230px minmax(0, 1fr); } .animation-props { display: none; } }
</style>
