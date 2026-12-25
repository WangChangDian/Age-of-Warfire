<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { apiRequest } from '../api'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import {
  loadAsset,
  loadAssets,
  loadJobs,
  openAssetTab,
  pushToast,
  refreshJob,
  retryJob,
  selectAsset,
  setStatusLeft,
  store,
  subscribeJobEvents,
  toggleQueuePause,
} from '../store'
import type { JobEvent, JobRecord } from '../types'
import { formatTime, jobStateLabel, jobTone, jobTypeLabel, latestVersion } from '../utils'

const router = useRouter()
const filter = ref<'all' | 'running' | 'pending' | 'done' | 'queued'>('all')
const selectedJobId = ref('')
const onlyErrors = ref(false)
const busyAction = ref('')
let timer: number | null = null
let unsubscribe: (() => void) | null = null
const assetCache = computed(() => new Map(store.assets.map((a) => [a.id, a])))

const counts = computed(() => ({
  all: store.jobs.length,
  running: store.jobs.filter((j) => j.state === 'running').length,
  pending: store.jobs.filter((j) => ['failed', 'interrupted'].includes(j.state)).length,
  done: store.jobs.filter((j) => j.state === 'passed').length,
  queued: store.jobs.filter((j) => j.state === 'queued').length,
}))

const filteredJobs = computed(() => {
  if (filter.value === 'all') return store.jobs
  if (filter.value === 'pending') return store.jobs.filter((j) => ['failed', 'interrupted'].includes(j.state))
  if (filter.value === 'done') return store.jobs.filter((j) => j.state === 'passed')
  if (filter.value === 'running') return store.jobs.filter((j) => j.state === 'running')
  return store.jobs.filter((j) => j.state === 'queued')
})

const selectedJob = computed<JobRecord | null>(() => store.jobs.find((j) => j.id === selectedJobId.value) ?? filteredJobs.value[0] ?? store.jobs[0] ?? null)
const selectedAsset = computed(() => (selectedJob.value?.asset_id ? assetCache.value.get(selectedJob.value.asset_id) ?? null : null))
const selectedLatest = computed(() => latestVersion(selectedAsset.value))
const previewUrl = computed(() => selectedLatest.value?.glb_url ?? null)
const events = computed<JobEvent[]>(() => selectedJob.value?.events ?? [])
const visibleEvents = computed(() => {
  const list = onlyErrors.value ? events.value.filter((e) => ['error', 'warning'].includes(e.level) || ['failed', 'interrupted', 'cancelled'].includes(e.event_type)) : events.value
  return list.slice().sort((a, b) => b.seq - a.seq)
})
const canRetry = computed(() => Boolean(selectedJob.value && ['failed', 'interrupted', 'cancelled'].includes(selectedJob.value.state)))
const canCancel = computed(() => Boolean(selectedJob.value && ['queued', 'running'].includes(selectedJob.value.state)))

function stateIcon(job: JobRecord): string {
  if (job.state === 'passed') return 'check'
  if (job.state === 'running') return 'play'
  if (job.state === 'queued') return 'clock'
  if (job.state === 'cancelled') return 'x'
  return 'warning'
}

function stateBadge(job: JobRecord): string {
  if (job.state === 'passed') return 'badge-accent'
  if (job.state === 'running') return 'badge-info'
  if (job.state === 'failed' || job.state === 'interrupted') return 'badge-warning'
  return 'badge'
}

function progressValue(job: JobRecord): number {
  return Math.max(0, Math.min(100, Number(job.progress) || 0))
}

function assetName(job: JobRecord): string {
  return job.asset_name || (job.asset_id ? assetCache.value.get(job.asset_id)?.name : '') || '未命名资产'
}

function shortId(id: string): string {
  return id.length > 15 ? `${id.slice(0, 8)}…${id.slice(-4)}` : id
}

async function chooseJob(job: JobRecord): Promise<void> {
  selectedJobId.value = job.id
  await refreshJob(job.id)
  await loadJobs()
}

async function doRetry(): Promise<void> {
  if (!selectedJob.value || busyAction.value) return
  busyAction.value = 'retry'
  try {
    const job = await retryJob(selectedJob.value.id)
    if (job.state === 'passed' && job.asset_id) {
      await loadAsset(job.asset_id)
      await loadAssets()
    }
    await refreshJob(job.id)
    await loadJobs()
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 5200)
  } finally {
    busyAction.value = ''
  }
}

async function doCancel(): Promise<void> {
  if (!selectedJob.value || busyAction.value) return
  busyAction.value = 'cancel'
  try {
    await apiRequest(`/api/jobs/${encodeURIComponent(selectedJob.value.id)}/cancel`, { method: 'POST' })
    await refreshJob(selectedJob.value.id)
    await loadJobs()
    pushToast('已请求取消任务', 'info')
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error')
  } finally {
    busyAction.value = ''
  }
}

async function locateAndFix(): Promise<void> {
  const job = selectedJob.value
  if (!job?.asset_id) return
  await selectAsset(job.asset_id)
  openAssetTab(job.asset_id)
  await router.push('/model/inspect')
}

async function refreshAll(): Promise<void> {
  await loadJobs()
  if (selectedJobId.value) await refreshJob(selectedJobId.value)
}

watch(
  () => [filteredJobs.value.length, store.jobs.length],
  () => {
    if (selectedJobId.value && store.jobs.some((j) => j.id === selectedJobId.value)) return
    selectedJobId.value = filteredJobs.value[0]?.id ?? store.jobs[0]?.id ?? ''
  },
  { immediate: true },
)

watch(
  () => [selectedJob.value?.id, selectedJob.value?.state, selectedJob.value?.step, selectedJob.value?.asset_name],
  () => {
    const job = selectedJob.value
    setStatusLeft(job ? `任务 ${shortId(job.id)} · ${assetName(job)} · ${jobStateLabel(job.state)} · ${job.step || jobTypeLabel(job.type)}` : '任务中心 · 暂无任务')
  },
  { immediate: true },
)

onMounted(async () => {
  await refreshAll()
  if (!selectedJobId.value && store.jobs.length) selectedJobId.value = store.jobs[0].id
  if (selectedJobId.value) await refreshJob(selectedJobId.value)
  timer = window.setInterval(() => {
    if (document.visibilityState === 'visible') refreshAll().catch(() => undefined)
  }, 1600)
  unsubscribe = subscribeJobEvents((event) => {
    if (event.job_id === selectedJobId.value) refreshJob(event.job_id).catch(() => undefined)
    loadJobs().catch(() => undefined)
  })
})

onBeforeUnmount(() => {
  if (timer !== null) window.clearInterval(timer)
  unsubscribe?.()
})
</script>

<template>
  <div class="page tasks-page">
    <div class="tasks-main">
      <div class="tasks-header">
        <h1>任务中心</h1>
        <button class="btn queue-button" type="button" @click="toggleQueuePause"><Icon :name="store.queuePaused ? 'play' : 'pause'" :size="15" /> {{ store.queuePaused ? '恢复队列' : '暂停队列' }}</button>
      </div>

      <div class="task-filters">
        <button v-for="item in [{ key: 'all', label: '全部', count: counts.all }, { key: 'running', label: '执行中', count: counts.running }, { key: 'pending', label: '待处理', count: counts.pending }, { key: 'done', label: '已完成', count: counts.done }, { key: 'queued', label: '排队中', count: counts.queued }]" :key="item.key" class="filter-pill" :class="{ active: filter === item.key }" type="button" @click="filter = item.key as any">
          {{ item.label }} <span>{{ item.count }}</span>
        </button>
        <span class="spacer" />
        <span v-if="store.queuePaused" class="status-pill warn"><i class="dot" /> 队列已暂停新调度</span>
      </div>

      <section class="jobs-panel panel">
        <table class="table jobs-table">
          <thead><tr><th>资产名称</th><th>任务 / 当前步骤</th><th style="width: 170px">进度</th><th style="width: 116px">状态</th></tr></thead>
          <tbody>
            <tr v-if="!filteredJobs.length"><td colspan="4"><div class="empty-state mini-empty"><p>{{ store.jobs.length ? '当前筛选下没有任务' : '还没有任务记录。导入 GLB 后运行检查、绑定或导出。' }}</p></div></td></tr>
            <tr v-for="job in filteredJobs" :key="job.id" :class="{ selected: selectedJob?.id === job.id }" @click="chooseJob(job)">
              <td>
                <div class="job-asset-cell">
                  <div class="job-thumb"><Icon :name="selectedAsset?.kind === 'building' ? 'cube' : 'model'" :size="21" /></div>
                  <div><b class="ellipsis">{{ assetName(job) }}</b><small class="mono muted">{{ shortId(job.asset_id || job.id) }}</small></div>
                </div>
              </td>
              <td><b>{{ jobTypeLabel(job.type) }}</b><small class="job-step">{{ job.step || '等待调度' }}</small></td>
              <td><div class="progress job-progress" :class="{ 'is-info': job.state === 'running', 'is-warning': jobTone(job) === 'warn' }"><span :style="{ width: `${progressValue(job)}%` }" /></div><span class="progress-number mono">{{ progressValue(job).toFixed(0) }}%</span></td>
              <td><span class="status-pill" :class="jobTone(job)"><Icon :name="stateIcon(job)" :size="15" /> {{ jobStateLabel(job.state) }}</span></td>
            </tr>
          </tbody>
        </table>
      </section>

      <section class="logs-panel panel">
        <div class="logs-head"><span class="section-title">执行日志</span><span class="spacer" /><span class="small muted">仅看异常</span><button class="toggle mini-toggle" :class="{ 'is-on': onlyErrors }" type="button" aria-label="仅看异常" @click="onlyErrors = !onlyErrors" /></div>
        <div class="logs-list">
          <div v-if="!visibleEvents.length" class="empty-state mini-empty"><p>{{ selectedJob ? (onlyErrors ? '当前任务没有异常日志' : '任务还没有日志事件') : '选择一个任务查看日志' }}</p></div>
          <div v-for="event in visibleEvents" :key="event.id" class="log-line" :class="event.level">
            <span class="log-time mono">{{ formatTime(event.ts) }}</span>
            <span class="log-asset ellipsis">{{ selectedJob ? assetName(selectedJob) : '任务' }}</span>
            <span class="log-message">{{ event.message }}</span>
          </div>
        </div>
      </section>
    </div>

    <aside class="task-detail panel">
      <div class="panel-head">任务详情<span class="spacer" /><span v-if="selectedJob" class="badge" :class="stateBadge(selectedJob)">{{ jobStateLabel(selectedJob.state) }}</span></div>
      <template v-if="selectedJob">
        <div class="task-preview">
          <GlbViewer v-if="previewUrl" :glb-url="previewUrl" :interactive="true" :show-grid="true" :show-axes="true" :show-skeleton="false" view-direction="SE" />
          <div v-else class="task-preview-empty"><Icon name="cube" :size="32" /><span>暂无资产预览</span></div>
        </div>
        <div class="task-info">
          <div class="task-asset-line"><Icon :name="selectedAsset?.kind === 'building' ? 'cube' : 'model'" :size="17" /><b>{{ assetName(selectedJob) }}</b><span class="muted small">{{ selectedJob.id }}</span></div>
          <div v-if="selectedJob.error_message" class="task-error"><Icon name="warning" :size="15" /><span>{{ selectedJob.error_message }}</span></div>
          <div v-if="selectedJob.state === 'passed' && selectedJob.result?.version" class="task-success"><Icon name="check" :size="15" /><span>任务完成，版本 {{ selectedJob.result.version }} 已发布{{ selectedJob.result.cache_hit ? '（缓存命中）' : '' }}</span></div>
          <div class="task-steps">
            <div v-if="!selectedJob.steps?.length" class="small muted">暂无步骤明细（刷新任务可查看检查点）</div>
            <div v-for="step in selectedJob.steps" :key="step.name" class="task-step-row">
              <span class="step-dot" :class="step.state"><Icon :name="step.state === 'passed' ? 'check' : step.state === 'failed' ? 'warning' : step.state === 'running' ? 'play' : 'clock'" :size="12" /></span>
              <span class="grow">{{ step.name }}</span>
              <span class="small muted">{{ step.state === 'passed' ? '完成' : step.state === 'failed' ? '失败' : step.state === 'running' ? '执行中' : '等待' }}</span>
            </div>
          </div>
          <div class="task-meta-grid">
            <div><span>任务类型</span><b>{{ jobTypeLabel(selectedJob.type) }}</b></div>
            <div><span>尝试次数</span><b class="mono">{{ selectedJob.attempt }}</b></div>
            <div><span>创建时间</span><b class="mono">{{ formatTime(selectedJob.created_at) }}</b></div>
            <div><span>完成时间</span><b class="mono">{{ formatTime(selectedJob.finished_at) }}</b></div>
          </div>
        </div>
        <div class="task-actions">
          <div class="row task-action-row">
            <button class="btn btn-sm" type="button" :disabled="!selectedJob.asset_id" @click="locateAndFix"><Icon name="focus" :size="14" /> 定位并修复</button>
            <button v-if="canCancel" class="btn btn-sm btn-danger" type="button" :disabled="busyAction === 'cancel'" @click="doCancel"><Icon name="x" :size="14" /> 取消任务</button>
            <button v-else class="btn btn-sm btn-primary" type="button" :disabled="!canRetry || busyAction === 'retry'" :title="canRetry ? '从最后检查点继续' : '仅失败/中断/取消任务可重试'" @click="doRetry"><Icon name="refresh" :size="14" /> {{ busyAction === 'retry' ? '重试中…' : '重试' }}</button>
          </div>
          <button class="btn btn-primary btn-lg btn-wide" type="button" :disabled="!canRetry || busyAction === 'retry'" @click="doRetry">{{ canRetry ? '从检查点重试并复核' : selectedJob.state === 'running' ? '任务正在执行…' : selectedJob.state === 'queued' ? '等待队列调度…' : '任务已完成' }}</button>
        </div>
      </template>
      <div v-else class="empty-state detail-empty"><div class="empty-icon"><Icon name="tasks" :size="27" /></div><h3>还没有任务</h3><p>导入资产并运行检查/绑定后，任务详情与实时日志会出现在这里。</p></div>
    </aside>
  </div>
</template>

<style scoped>
.tasks-page { display: grid; grid-template-columns: minmax(0, 1fr) 344px; gap: 12px; height: calc(100vh - 108px); min-height: 570px; padding: 12px 14px 14px; }
.tasks-main { display: flex; flex-direction: column; min-width: 0; min-height: 0; gap: 9px; }
.tasks-header { display: flex; align-items: center; padding: 2px 4px 2px 0; }
.tasks-header h1 { margin: 0; font-size: 25px; line-height: 1.2; letter-spacing: -0.01em; }
.queue-button { margin-left: auto; height: 36px; color: var(--text-secondary); background: #1b222c; }
.task-filters { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.filter-pill { height: 32px; padding: 0 13px; border-radius: 6px; border: 1px solid var(--stroke); background: var(--panel); color: var(--text-secondary); font-size: 12.5px; }
.filter-pill span { margin-left: 5px; font-family: var(--mono); font-size: 11px; color: var(--text-muted); }
.filter-pill:hover { color: var(--text); background: var(--raised); }
.filter-pill.active { background: var(--accent); border-color: transparent; color: var(--on-accent); font-weight: 700; }
.filter-pill.active span { color: rgba(4, 42, 33, 0.65); }
.jobs-panel { flex: none; max-height: 44%; overflow: auto; }
.jobs-table { min-width: 560px; }
.jobs-table th { padding-top: 9px; padding-bottom: 9px; }
.jobs-table td { padding-top: 7px; padding-bottom: 7px; }
.jobs-table tbody tr { cursor: pointer; }
.jobs-table tbody tr.selected { background: var(--selection); }
.job-asset-cell { display: flex; align-items: center; gap: 9px; min-width: 0; }
.job-asset-cell > div:last-child { min-width: 0; display: flex; flex-direction: column; gap: 1px; }
.job-thumb { width: 37px; height: 34px; display: flex; align-items: center; justify-content: center; border-radius: 5px; color: var(--accent); background: var(--raised); border: 1px solid var(--stroke-soft); flex: none; }
.job-asset-cell b { font-size: 13px; }
.job-asset-cell small { font-size: 10px; }
.job-step { display: block; font-size: 11px; color: var(--text-muted); margin-top: 2px; }
.job-progress { width: 104px; display: inline-block; vertical-align: middle; margin-right: 8px; }
.progress-number { font-size: 11px; color: var(--text-secondary); }
.logs-panel { flex: 1; min-height: 150px; display: flex; flex-direction: column; overflow: hidden; }
.logs-head { display: flex; align-items: center; height: 42px; padding: 0 13px; border-bottom: 1px solid var(--stroke-soft); gap: 9px; }
.logs-head .section-title { margin: 0; }
.mini-toggle { width: 28px; height: 16px; }
.mini-toggle::after { width: 10px; height: 10px; top: 3px; left: 3px; }
.mini-toggle.is-on::after { transform: translateX(12px); }
.logs-list { flex: 1; min-height: 0; overflow: auto; padding: 7px 10px; }
.log-line { display: grid; grid-template-columns: 62px 105px minmax(0, 1fr); gap: 8px; align-items: baseline; min-height: 27px; padding: 4px 3px; border-bottom: 1px solid rgba(145, 163, 184, 0.08); font-size: 11.5px; }
.log-line:last-child { border-bottom: 0; }
.log-time { color: var(--text-muted); }
.log-asset { color: var(--text-secondary); }
.log-message { color: var(--text-secondary); line-height: 1.35; }
.log-line.error .log-message { color: var(--danger); }
.log-line.warning .log-message { color: var(--warning); }
.mini-empty { min-height: 78px; padding: 12px; }
.task-detail { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.task-preview { height: 242px; flex: none; margin: 10px 10px 0; border-radius: 5px; overflow: hidden; border: 1px solid var(--stroke-soft); background: #171d26; }
.task-preview-empty { width: 100%; height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; color: var(--text-muted); font-size: 12px; }
.task-info { padding: 11px 13px; overflow: auto; flex: 1; min-height: 0; }
.task-asset-line { display: flex; align-items: center; gap: 6px; min-width: 0; font-size: 13px; }
.task-asset-line b { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.task-asset-line .muted { margin-left: auto; font-family: var(--mono); font-size: 10px; max-width: 104px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.task-error, .task-success { display: flex; align-items: flex-start; gap: 7px; margin-top: 9px; padding: 8px 9px; border-radius: 6px; font-size: 12px; line-height: 1.4; }
.task-error { border: 1px solid rgba(255, 137, 139, 0.32); background: rgba(255, 137, 139, 0.08); color: var(--danger); }
.task-success { border: 1px solid rgba(97, 234, 195, 0.28); background: rgba(97, 234, 195, 0.08); color: var(--accent); }
.task-steps { margin-top: 10px; padding-top: 8px; border-top: 1px solid var(--stroke-soft); display: flex; flex-direction: column; gap: 1px; }
.task-step-row { display: flex; align-items: center; gap: 7px; min-height: 28px; font-size: 12px; color: var(--text-secondary); }
.step-dot { width: 21px; height: 21px; display: inline-flex; align-items: center; justify-content: center; border-radius: 50%; border: 1px solid var(--stroke); color: var(--text-muted); }
.step-dot.passed { border-color: rgba(97, 234, 195, 0.38); color: var(--accent); background: var(--accent-soft); }
.step-dot.failed { border-color: rgba(255, 137, 139, 0.4); color: var(--danger); }
.step-dot.running { border-color: rgba(109, 184, 255, 0.4); color: var(--info); }
.task-meta-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; margin-top: 10px; }
.task-meta-grid div { display: flex; flex-direction: column; gap: 2px; padding: 7px 8px; border: 1px solid var(--stroke-soft); border-radius: 5px; background: var(--input-bg); }
.task-meta-grid span { color: var(--text-muted); font-size: 10px; }
.task-meta-grid b { color: var(--text-secondary); font-size: 11px; font-weight: 500; }
.task-actions { padding: 10px 13px 14px; border-top: 1px solid var(--stroke-soft); display: flex; flex-direction: column; gap: 9px; }
.task-action-row { gap: 7px; }
.task-action-row .btn { flex: 1; padding: 0 7px; }
.detail-empty { flex: 1; min-height: 0; }
@media (max-width: 1080px) { .tasks-page { grid-template-columns: minmax(0, 1fr) 300px; } }
@media (max-width: 900px) { .tasks-page { grid-template-columns: 1fr; } .task-detail { display: none; } }
</style>
