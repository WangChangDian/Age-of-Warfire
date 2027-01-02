<script setup lang="ts">
import TermHelp from '../components/TermHelp.vue'
import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { apiBlob, apiRequest } from '../api'
import { initializeStore, runJob, store, openAssetTab, pushToast, setStatusLeft } from '../store'
import { markAudioStarted, markAudioStopped, markBlobUrlCreated, markBlobUrlRevoked } from '../lifecycle'
import { useTabAsset } from '../tabAsset'
import { useTabGuard } from '../tabGuards'
import { actionPrecondition, operationPrecondition, preconditionIssue, preconditionRecovery } from '../workflow'
import type { ActionDefinition } from '../types'
import { latestVersion } from '../utils'

interface ClipMotionSummary {
  hasHorizontalRootMotion: boolean
  maxHorizontalDisplacement: number
  maxVerticalDisplacement: number
  supported: boolean
  reason: string
  rootBones: string[]
  rootTranslationTracks: number
  rootRotationTracks: number
  nonRootRotationTracks: number
}

const router = useRouter()
const tab = useTabAsset()
const asset = tab.asset
const version = computed(() => latestVersion(asset.value))
// Heterogeneous skeleton retarget preview: a candidate preview version may be
// loaded into the real Three.js viewer without becoming latest/published.
const previewCandidateVersion = ref<any | null>(null)
const effectiveVersion = computed(() => previewCandidateVersion.value || version.value)
const inspection = computed(() => effectiveVersion.value?.inspection ?? null)
const previewUrl = computed(() => effectiveVersion.value?.glb_url ?? null)
// While a retarget preview candidate is open, the timeline/event panel is strictly
// read-only: candidate clips belong to the unpublished candidate version only and must
// never be written into the original published/imported version timeline.
const candidatePreviewActive = computed(() => Boolean(previewCandidateVersion.value))
const isStatic = computed(() => ['building', 'static', 'environment'].includes(asset.value?.kind ?? ''))
const clips = computed<string[]>(() => ((inspection.value as any)?.animations?.names ?? []) as string[])
const clipItems = computed<Array<{ name: string; channels: number; duration_seconds: number }>>(() => (((inspection.value as any)?.animations?.items ?? clips.value.map((name: string) => ({ name, channels: 0, duration_seconds: 1 }))) as Array<{ name: string; channels: number; duration_seconds: number }>))
const actionSearch = ref('')
const visibleClips = computed(() => {
  const q = actionSearch.value.trim().toLowerCase()
  return clipItems.value.filter((item) => !q || item.name.toLowerCase().includes(q) || actionLabel(item.name).toLowerCase().includes(q))
})
const selectedClip = ref<string>('')
const checkedClips = ref(new Set<string>())
const playing = ref(false)
const loop = ref(false)
const speed = ref(1)
const inPlacePreview = ref(false)
const clipMotion = ref<Record<string, ClipMotionSummary>>({})
const time = ref(0)
const duration = ref(0)
const showGrid = ref(true)
const wireframe = ref(false)
const showSkeleton = ref(false)
const skeletonXray = ref(true)
const translucentModel = ref(false)
const showBoneLabels = ref(false)
interface TimelineEvent {
  id?: string | null
  action: string
  time_seconds: number
  event_type: string
  label?: string | null
  sound_id?: string | null
  target?: Record<string, any>
  [key: string]: any
}
interface SoundItem { id: string; name: string }

const timelineEvents = ref<TimelineEvent[]>([])
const savedTimelineEvents = ref<TimelineEvent[]>([])
const sounds = ref<SoundItem[]>([])
const selectedEventId = ref<string>('')
const timelineBusy = ref(false)
const timelineError = ref('')
const eventTrack = ref<HTMLElement | null>(null)
const draggingEventKey = ref('')
let eventSequence = 0
let lastTimelineTime = 0
let firedEventKeys = new Set<string>()
let activeAudio: HTMLAudioElement | null = null
let dragEvent: TimelineEvent | null = null
const audioActive = ref(false)
let componentActive = false
let componentMounted = false
let visibilityAttached = false
let timelineRequestSequence = 0
let timelineLoadedKey = ''
let timelineStale = true
let audioRequestSequence = 0
let lifecycleEpoch = 0
const soundUrlCache = new Map<string, string>()
const selectedEvent = computed(() => timelineEvents.value.find((event) => event.id === selectedEventId.value) || null)
const timelineDirty = computed(() => JSON.stringify(timelineEvents.value) !== JSON.stringify(savedTimelineEvents.value))

function cloneTimeline(events: TimelineEvent[]): TimelineEvent[] {
  return events.map((event) => ({ ...event, target: { ...(event.target || {}) } }))
}

function timelineKey(): string {
  if (previewCandidateVersion.value) return `${asset.value?.id || ''}|candidate:${previewCandidateVersion.value.version}|${selectedClip.value || ''}`
  return `${asset.value?.id || ''}|${version.value?.version || ''}|${selectedClip.value || ''}`
}

function serializedTimelineEvents(events: TimelineEvent[]): Array<Record<string, unknown>> {
  return events.map((event) => ({
    id: event.id && !String(event.id).startsWith('draft_') ? event.id : undefined,
    time_seconds: Number(event.time_seconds || 0),
    event_type: event.event_type || 'event',
    label: event.label || '',
    sound_id: event.sound_id || null,
    target: event.target || {},
  }))
}

function ensureTimelineCurrent(): void {
  if (!componentActive || !timelineStale) return
  void loadTimeline()
}

function actionLabel(name: string): string {
  return store.library?.actions.find(item => item.id === name)?.name ?? name
}

const applying = ref(false)
const templates = computed(() => (store.library?.actions as ActionDefinition[] ?? [])
  .filter(item => item.rig_templates?.includes('standard_humanoid_18')))
const actionsPrecondition = computed(() => operationPrecondition(asset.value, 'actions', version.value?.version))
const needsMapping = computed(() => templates.value.length > 0 &&
  templates.value.every(item => actionPrecondition(asset.value, item.id, version.value?.version).code === 'missing_joint'))
const visibleTemplates = computed(() => templates.value.filter(item =>
  (item.name + ' ' + item.id).toLowerCase().includes(actionSearch.value.trim().toLowerCase())))
const bindingIssue = computed(() => isStatic.value ? '建筑和环境直接静态导出' : preconditionIssue(actionsPrecondition.value))
const bindingRecovery = computed(() => preconditionRecovery(actionsPrecondition.value))
function actionUiIssue(item: ActionDefinition): string {
  if (clips.value.includes(item.id)) return '已添加'
  return preconditionIssue(actionPrecondition(asset.value, item.id, version.value?.version))
}
const checkIssue = computed(() => {
  if (bindingIssue.value) return bindingIssue.value
  if (timelineDirty.value) return '先保存当前动作的事件与音效'
  if (timelineBusy.value) return '正在保存事件与音效'
  if (store.environment && !store.environment.offline_ready) return '请先到系统设置检查核心工具'
  if (store.queuePaused) return '请先在任务中心恢复队列'
  return ''
})
const selectable = computed(() => visibleTemplates.value.filter(item => !actionUiIssue(item)))
const toAdd = computed(() => templates.value.filter(item =>
  checkedClips.value.has(item.id) && !actionUiIssue(item)).map(item => item.id))
const checkedActionIssue = computed(() => {
  const checked = templates.value.find(item => checkedClips.value.has(item.id))
  return checked ? preconditionIssue(actionPrecondition(asset.value, checked.id, version.value?.version)) : ''
})
const checkedActionRecovery = computed(() => {
  const checked = templates.value.find(item => checkedClips.value.has(item.id))
  return checked ? preconditionRecovery(actionPrecondition(asset.value, checked.id, version.value?.version)) : null
})
const visibleActionIssueRecovery = computed(() => {
  for (const item of visibleTemplates.value) {
    const result = actionPrecondition(asset.value, item.id, version.value?.version)
    if (!result.ok && result.recovery) return result.recovery
  }
  return null
})
const actionFooterMessage = computed(() => {
  if (checkIssue.value) return checkIssue.value
  if (checkedActionIssue.value) return checkedActionIssue.value
  if (!isStatic.value && !toAdd.value.length) return '请先在内置人形动作中勾选至少 1 个可用动作（已添加或当前不可用的动作不会重复提交）。'
  return '生成新版本，保留原动作。需要武器或盾牌时需要先装装备；基础/占位动作不替代正式美术验收。'
})
function openRecovery(route?: string): void {
  if (route) void router.push(route)
}
watch([() => asset.value?.id, () => version.value?.version], () => checkedClips.value.clear())

async function applySelected() {
  if (!asset.value || !version.value || checkIssue.value || applying.value || !toAdd.value.length) return
  const assetId = asset.value.id
  const ids = [...toAdd.value]
  applying.value = true
  playing.value = false
  try {
    const job = await runJob('actions', assetId, {
      source_version: version.value.version, template_id: 'standard_humanoid_18',
      actions: ids, action_policy: 'only_missing',
    })
    if (job.state === 'passed' && componentActive && asset.value?.id === assetId && clips.value.includes(ids[0])) {
      checkedClips.value.clear()
      actionSearch.value = ''
      selectClip(ids[0])
    }
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error')
  } finally {
    applying.value = false
  }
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
const selectedClipMotion = computed(() => selectedClip.value ? clipMotion.value[selectedClip.value] || null : null)
const inPlaceSupported = computed(() => selectedClipMotion.value?.supported !== false)
const inPlaceAvailable = computed(() => Boolean(selectedClipMotion.value?.hasHorizontalRootMotion))
const inPlaceDisabledReason = computed(() => {
  if (!hasAnimations.value || !selectedClip.value) return '请先完成骨骼绑定并选择动作片段'
  if (!selectedClipMotion.value) return '正在读取该片段的根位移信息'
  if (!inPlaceSupported.value) return selectedClipMotion.value.reason || '该片段无法安全去根位移，已禁用原地预览'
  if (!inPlaceAvailable.value) return '当前片段没有根骨骼水平位移，无需原地预览；按原动作播放'
  return ''
})
const twoHandedCapability = computed(() => {
  const caps = (store.library as any)?.action_capabilities || {}
  return caps.two_handed_constraint || { supported: false, reason: '当前版本不支持双手约束' }
})
const twoHandedReason = computed(() => String(twoHandedCapability.value?.reason || '当前版本不支持双手约束'))
const selectedTemplateMeta = computed(() => templates.value.find((item) => item.id === selectedClip.value) || null)
const actionQualityNote = '内置 12 个标准人形动作均为基础/占位示意，不是正式战斗动作；握点、脚滑、循环、事件与局限见动作属性与质量表。'

interface RetargetPreviewVersion {
  version: string
  state: string
  state_label?: string
  parent_version?: string | null
  glb_url: string
  preview_actions: string[]
  original_actions: string[]
  correction?: Record<string, any> | null
  correction_applied?: Record<string, any> | null
  godot_geometry?: Record<string, any> | null
  validation?: Record<string, any> | null
  godot_deformation?: Record<string, any> | null
}
interface RetargetStatus {
  asset_id: string
  version: string
  status: string
  mapping_state: string
  message?: string
  analysis?: Record<string, any> | null
  record?: Record<string, any> | null
  gate?: Record<string, any> | null
  preview_precondition?: Record<string, any> | null
  preview_versions?: RetargetPreviewVersion[]
  candidate_version?: string | null
  supported_actions?: string[]
}
const RETARGET_STANDARD_ROLES = ['hips', 'spine', 'neck', 'head', 'clavicle.L', 'upper_arm.L', 'forearm.L', 'hand.L', 'clavicle.R', 'upper_arm.R', 'forearm.R', 'hand.R', 'thigh.L', 'shin.L', 'foot.L', 'thigh.R', 'shin.R', 'foot.R']
const retargetStatus = ref<RetargetStatus | null>(null)
const retargetLoading = ref(false)
const retargetSaving = ref(false)
const retargetRunning = ref(false)
const retargetError = ref('')
const retargetNotice = ref('')
const retargetActiveCandidate = ref('')
const retargetEligible = computed(() => {
  const rig = (inspection.value?.rig || null) as Record<string, any> | null
  if (!asset.value || isStatic.value || !rig?.has_skin) return false
  const names: string[] = Array.isArray(rig.joint_names) ? rig.joint_names.map(String) : []
  const standard = names.length === 18 && RETARGET_STANDARD_ROLES.every((name: string) => names.includes(name))
  return !standard
})
const retargetAnalysis = computed(() => (retargetStatus.value?.analysis || null) as Record<string, any> | null)
const retargetMappingState = computed(() => String(retargetStatus.value?.mapping_state || ''))
const retargetCanPreview = computed(() => retargetStatus.value?.status === 'mapped' && retargetMappingState.value === 'current' && Boolean(retargetStatus.value?.preview_precondition?.ok))
const retargetSaveLabel = computed(() => retargetMappingState.value === 'stale' ? '重新分析并保存映射' : '分析并保存映射')
const retargetCandidate = computed<RetargetPreviewVersion | null>(() => {
  const list = retargetStatus.value?.preview_versions || []
  if (!list.length) return null
  if (retargetActiveCandidate.value) return list.find((item) => item.version === retargetActiveCandidate.value) || list[list.length - 1]
  return list[list.length - 1]
})
const retargetUnmappedSummary = computed(() => {
  const items = (retargetAnalysis.value?.unmapped_bones || []) as Array<{ kind?: string }>
  const counts: Record<string, number> = {}
  for (const item of items) {
    const kind = String(item.kind || 'extra')
    counts[kind] = (counts[kind] || 0) + 1
  }
  return counts
})

async function loadRetarget(): Promise<void> {
  retargetError.value = ''
  if (!asset.value || !version.value || !retargetEligible.value) {
    retargetStatus.value = null
    return
  }
  retargetLoading.value = true
  const assetId = asset.value.id
  const versionName = version.value.version
  try {
    const base = '/api/assets/' + encodeURIComponent(assetId) + '/retarget?version=' + encodeURIComponent(versionName)
    const status = await apiRequest<RetargetStatus>(base)
    if (!componentActive || asset.value?.id !== assetId || version.value?.version !== versionName) return
    retargetStatus.value = status
    if (status.candidate_version && !retargetActiveCandidate.value) retargetActiveCandidate.value = String(status.candidate_version)
  } catch (error) {
    retargetError.value = error instanceof Error ? error.message : String(error)
  } finally {
    retargetLoading.value = false
  }
}

async function saveRetargetMapping(): Promise<void> {
  if (!asset.value || !version.value || retargetSaving.value) return
  retargetSaving.value = true
  retargetError.value = ''
  retargetNotice.value = ''
  try {
    const revision = retargetStatus.value?.record ? Number(retargetStatus.value.record.revision ?? 0) : 0
    const path = '/api/assets/' + encodeURIComponent(asset.value.id) + '/retarget/mapping'
    const saved = await apiRequest<Record<string, any>>(path, { method: 'PUT', body: { version: version.value.version, revision } })
    if (saved && saved.ok === false) {
      retargetNotice.value = String(saved.message || '骨架映射未通过，已保留原动作播放')
    } else {
      retargetNotice.value = '已保存骨架映射（revision ' + String(saved?.record?.revision ?? revision + 1) + '，与当前版本/SHA/骨集合/校正版本绑定）'
    }
    await loadRetarget()
  } catch (error) {
    retargetError.value = error instanceof Error ? error.message : String(error)
    await loadRetarget()
  } finally {
    retargetSaving.value = false
  }
}

async function openRetargetCandidate(versionName: string): Promise<void> {
  if (!asset.value) return
  const assetId = asset.value.id
  retargetActiveCandidate.value = versionName
  try {
    const path = '/api/assets/' + encodeURIComponent(assetId) + '/versions/' + encodeURIComponent(versionName) + '/report'
    const manifest = await apiRequest<Record<string, any>>(path)
    if (!componentActive || asset.value?.id !== assetId) return
    const insp = (manifest?.inspection || null) as Record<string, any> | null
    if (!insp) {
      retargetError.value = '预览候选缺少 inspection 证据'
      return
    }
    previewCandidateVersion.value = {
      version: versionName,
      state: 'candidate',
      glb_url: '/api/assets/' + encodeURIComponent(assetId) + '/versions/' + encodeURIComponent(versionName) + '/file',
      inspection: insp,
      manifest,
    }
    retargetNotice.value = '正在 Three.js 预览候选 ' + versionName + '（预览候选未发布；当前正式版本仍为 ' + String(version.value?.version || '') + '）'
    const names: string[] = insp?.animations?.names || []
    const preferred = names.find((name: string) => name === 'was_retarget_walk') || names.find((name: string) => name.startsWith('was_retarget_')) || names[0] || ''
    if (preferred) {
      checkedClips.value.clear()
      selectedClip.value = preferred
      window.setTimeout(() => {
        if (previewCandidateVersion.value?.version === versionName && selectedClip.value === preferred) {
          loop.value = true
          playing.value = true
        }
      }, 80)
    }
  } catch (error) {
    retargetError.value = error instanceof Error ? error.message : String(error)
  }
}

async function runRetargetPreview(actionIds: string[]): Promise<void> {
  if (!asset.value || !version.value || retargetRunning.value || !retargetCanPreview.value) return
  retargetRunning.value = true
  retargetError.value = ''
  retargetNotice.value = ''
  playing.value = false
  try {
    const job = await runJob('retarget_preview', asset.value.id, { source_version: version.value.version, actions: actionIds })
    if (job.state !== 'passed') {
      retargetError.value = String(job.error_message || '重定向预览任务失败')
      await loadRetarget()
      return
    }
    const candidate = String((job.result as any)?.version || '')
    retargetNotice.value = '重定向预览候选 ' + candidate + ' 已生成（仅预览，未发布；latest 仍为 ' + String(version.value.version) + '）'
    await loadRetarget()
    if (candidate) await openRetargetCandidate(candidate)
  } catch (error) {
    retargetError.value = error instanceof Error ? error.message : String(error)
    await loadRetarget()
  } finally {
    retargetRunning.value = false
  }
}

function keepOriginalActions(): void {
  previewCandidateVersion.value = null
  retargetActiveCandidate.value = ''
  playing.value = false
  const names = clips.value
  if (names.length) selectedClip.value = names[0]
  retargetNotice.value = '已切回原版本：保留原动作播放（未发布任何重定向结果）'
}

watch([() => asset.value?.id, () => version.value?.version], () => {
  previewCandidateVersion.value = null
  retargetActiveCandidate.value = ''
  retargetNotice.value = ''
  retargetError.value = ''
  void loadRetarget()
}, { immediate: true })

function actionGradeLabel(item: ActionDefinition | null | undefined): string {
  if (!item) return '既有/手工片段（未重新评估）'
  const grade = String(item.data_grade || 'basic_placeholder')
  if (grade === 'basic_placeholder') return '基础/占位'
  return grade
}

function clipGradeLabel(name: string): string {
  const meta = templates.value.find((item) => item.id === name)
  return meta ? actionGradeLabel(meta) : '既有/手工片段（未重新评估）'
}

function onClipMotion(summary: Record<string, ClipMotionSummary>): void {
  clipMotion.value = summary || {}
  if (!inPlaceAvailable.value || !inPlaceSupported.value) inPlacePreview.value = false
}

watch(
  clips,
  (list) => {
    if (!selectedClip.value || !list.includes(selectedClip.value)) selectedClip.value = list.includes('elbow_test') ? 'elbow_test' : (list[0] ?? '')
  },
  { immediate: true },
)

watch(selectedClip, (name) => {
  time.value = 0
  playing.value = false
  loop.value = false
  duration.value = name ? clipDuration(name) : 0
  if (!inPlaceAvailable.value || !inPlaceSupported.value) inPlacePreview.value = false
})

function selectClip(name: string): void {
  if (selectedClip.value === name) return
  if (timelineBusy.value) return
  if (timelineDirty.value) {
    pushToast('当前动作事件有未保存修改，请先保存后再切换动作', 'warning')
    return
  }
  selectedClip.value = name
}

function eventMaxTime(): number {
  return Math.max(0.05, duration.value || clipDuration(selectedClip.value) || 1)
}

function setEventTime(event: TimelineEvent, seconds: number): void {
  event.time_seconds = Math.round(Math.max(0, Math.min(eventMaxTime(), seconds)) * 100) / 100
  time.value = event.time_seconds
}

function timeFromPointer(clientX: number): number {
  const track = eventTrack.value
  if (!track) return 0
  const rect = track.getBoundingClientRect()
  if (!rect.width) return 0
  return Math.max(0, Math.min(1, (clientX - rect.left) / rect.width)) * eventMaxTime()
}

function onEventDragMove(event: PointerEvent): void {
  if (!dragEvent) return
  setEventTime(dragEvent, timeFromPointer(event.clientX))
}

function stopEventDrag(): void {
  window.removeEventListener('pointermove', onEventDragMove)
  window.removeEventListener('pointerup', stopEventDrag)
  window.removeEventListener('pointercancel', stopEventDrag)
  dragEvent = null
  draggingEventKey.value = ''
}

function startEventDrag(event: TimelineEvent, pointerEvent: PointerEvent): void {
  if (timelineBusy.value) return
  if (pointerEvent.button !== 0 && pointerEvent.pointerType === 'mouse') return
  selectEvent(event)
  stopEventDrag()
  dragEvent = event
  draggingEventKey.value = String(event.id || '')
  window.addEventListener('pointermove', onEventDragMove)
  window.addEventListener('pointerup', stopEventDrag)
  window.addEventListener('pointercancel', stopEventDrag)
  pointerEvent.preventDefault()
}

function nudgeEvent(event: TimelineEvent, delta: number): void {
  if (timelineBusy.value) return
  selectEvent(event)
  setEventTime(event, Number(event.time_seconds || 0) + delta)
}

function selectAll() {
  for (const item of selectable.value) checkedClips.value.add(item.id)
}

function invertSelection() {
  for (const item of selectable.value) {
    if (checkedClips.value.has(item.id)) checkedClips.value.delete(item.id)
    else checkedClips.value.add(item.id)
  }
}

function togglePlay(): void {
  if (!hasAnimations.value || !selectedClip.value) {
    pushToast(isStatic.value ? '静态资产跳过动作播放' : '请先完成骨骼绑定并生成动作', 'info')
    return
  }
  if (!playing.value && duration.value > 0 && time.value >= duration.value - 0.01) time.value = 0
  firedEventKeys = new Set<string>()
  lastTimelineTime = time.value
  playing.value = !playing.value
}

function playClip(name: string): void {
  if (timelineBusy.value) return
  if (selectedClip.value !== name && timelineDirty.value) {
    pushToast('当前动作事件有未保存修改，请先保存后再切换动作', 'warning')
    return
  }
  selectedClip.value = name
  time.value = 0
  playing.value = true
}

function stepFrame(direction: -1 | 1): void {
  if (!duration.value) return
  playing.value = false
  firedEventKeys = new Set<string>()
  const step = 1 / 12
  time.value = Math.max(0, Math.min(duration.value, time.value + direction * step))
  lastTimelineTime = time.value
}

function onDuration(value: number): void {
  duration.value = value || duration.value
}

function onViewerTime(value: number): void {
  const nextTime = Number.isFinite(value) ? value : 0
  if (playing.value && timelineEvents.value.length) {
    if (nextTime + 0.05 < lastTimelineTime) firedEventKeys = new Set<string>()
    for (const event of timelineEvents.value) {
      const eventTime = Number(event.time_seconds || 0)
      const key = String(event.id || `${event.event_type}@${eventTime}`)
      if (firedEventKeys.has(key)) continue
      const crossed = eventTime === 0 ? nextTime >= 0 : (lastTimelineTime <= eventTime && nextTime >= eventTime)
      if (crossed) {
        firedEventKeys.add(key)
        if (event.sound_id) playSound(event.sound_id)
      }
    }
  }
  time.value = nextTime
  lastTimelineTime = nextTime
}

async function loadTimeline(): Promise<void> {
  if (!componentMounted || !componentActive) {
    timelineStale = true
    return
  }
  const requestSequence = ++timelineRequestSequence
  timelineStale = false
  stopEventDrag()
  stopActiveAudio()
  playing.value = false
  timelineError.value = ''
  const targetAsset = asset.value
  const targetVersion = version.value
  const targetClip = selectedClip.value
  const key = timelineKey()
  timelineEvents.value = []
  savedTimelineEvents.value = []
  sounds.value = []
  selectedEventId.value = ''
  if (!targetAsset || !targetVersion || !targetClip || !hasAnimations.value) {
    timelineLoadedKey = key
    return
  }
  if (candidatePreviewActive.value) {
    // Candidate preview is read-only: never load/save the original version timeline while
    // a candidate clip (was_retarget_*) is selected.
    timelineLoadedKey = key
    return
  }
  try {
    const response = await apiRequest<{ events: TimelineEvent[]; sounds: SoundItem[]; source: string }>(
      `/api/assets/${encodeURIComponent(targetAsset.id)}/versions/${encodeURIComponent(targetVersion.version)}/timeline?action=${encodeURIComponent(targetClip)}`,
    )
    if (!componentMounted || !componentActive || requestSequence !== timelineRequestSequence || timelineKey() !== key) {
      if (!componentActive) timelineStale = true
      return
    }
    timelineEvents.value = response.events.map((event) => ({ ...event, id: event.id || `draft_${++eventSequence}` }))
    savedTimelineEvents.value = cloneTimeline(timelineEvents.value)
    sounds.value = response.sounds || []
    selectedEventId.value = timelineEvents.value[0]?.id || ''
    timelineLoadedKey = key
  } catch (error) {
    if (requestSequence !== timelineRequestSequence) return
    timelineLoadedKey = ''
    timelineStale = true
    if (!componentMounted || !componentActive) return
    timelineError.value = error instanceof Error ? error.message : String(error)
  }
}

function selectEvent(event: TimelineEvent): void {
  selectedEventId.value = String(event.id || '')
  playing.value = false
  time.value = Math.max(0, Math.min(duration.value || 1, Number(event.time_seconds || 0)))
}

function addTimelineEvent(): void {
  if (candidatePreviewActive.value) return
  if (!selectedClip.value) return
  const event: TimelineEvent = {
    id: `draft_${++eventSequence}`,
    action: selectedClip.value,
    time_seconds: Math.max(0, Math.min(duration.value || 1, time.value || 0)),
    event_type: 'event',
    label: '新事件',
    sound_id: sounds.value[0]?.id || '',
    target: {},
  }
  timelineEvents.value.push(event)
  selectedEventId.value = event.id || ''
}

function deleteSelectedEvent(): void {
  if (candidatePreviewActive.value) return
  if (!selectedEvent.value) return
  timelineEvents.value = timelineEvents.value.filter((event) => event.id !== selectedEventId.value)
  selectedEventId.value = timelineEvents.value[0]?.id || ''
}

async function saveTimeline(): Promise<boolean> {
  if (candidatePreviewActive.value) {
    timelineError.value = '候选预览只读：当前是未发布的预览候选，不能写入原版本时间轴；请先退出候选预览再编辑原动作。'
    pushToast('候选预览只读：未发布，退出候选后可编辑原动作', 'warning')
    return false
  }
  if (!asset.value || !version.value || !selectedClip.value || timelineBusy.value) return false
  const epoch = lifecycleEpoch
  const targetAsset = asset.value
  const targetVersion = version.value
  const targetClip = selectedClip.value
  const key = timelineKey()
  if (!key || timelineLoadedKey !== key) {
    timelineError.value = '当前动作事件尚未从服务端成功加载，不能把旧/空时间轴保存到新版本'
    return false
  }
  timelineBusy.value = true
  stopEventDrag()
  timelineError.value = ''
  const payloadEvents = serializedTimelineEvents(timelineEvents.value)
  const sentSignature = JSON.stringify(payloadEvents)
  try {
    const response = await apiRequest<{ events: TimelineEvent[]; sounds: SoundItem[] }>(
      `/api/assets/${encodeURIComponent(targetAsset.id)}/versions/${encodeURIComponent(targetVersion.version)}/timeline`,
      { method: 'PUT', body: { action: targetClip, events: payloadEvents } },
    )
    if (!componentMounted || !componentActive || epoch !== lifecycleEpoch) {
      timelineStale = true
      return false
    }
    if (timelineKey() !== key) return false
    const responseEvents = response.events.map((event) => ({ ...event, target: { ...(event.target || {}) } }))
    const currentSignature = JSON.stringify(serializedTimelineEvents(timelineEvents.value))
    savedTimelineEvents.value = cloneTimeline(responseEvents)
    if (currentSignature === sentSignature) {
      timelineEvents.value = responseEvents
      selectedEventId.value = responseEvents.find((event) => event.id === selectedEventId.value)?.id || responseEvents[0]?.id || ''
    }
    sounds.value = response.sounds || sounds.value
    pushToast('事件与音效已保存；不会触发图集重新渲染', 'success')
    return true
  } catch (error) {
    if (!componentMounted || !componentActive || epoch !== lifecycleEpoch) {
      timelineStale = true
      return false
    }
    timelineError.value = error instanceof Error ? error.message : String(error)
    return false
  } finally {
    timelineBusy.value = false
  }
}

function discardTimelineChanges(): void {
  stopEventDrag()
  timelineEvents.value = cloneTimeline(savedTimelineEvents.value)
  selectedEventId.value = timelineEvents.value[0]?.id || ''
  timelineError.value = ''
  playing.value = false
}

function stopActiveAudio(reset = false): void {
  if (!activeAudio) return
  const audio = activeAudio
  activeAudio = null
  audio.pause()
  if (reset) audio.currentTime = 0
  if (audioActive.value) {
    audioActive.value = false
    markAudioStopped()
  }
}

async function playSound(soundId: string | null | undefined): Promise<void> {
  if (!soundId || !componentMounted || !componentActive || document.hidden) return
  const requestSequence = ++audioRequestSequence
  try {
    let url = soundUrlCache.get(soundId)
    if (!url) {
      const blob = await apiBlob(`/api/sounds/${encodeURIComponent(soundId)}/file`)
      if (requestSequence !== audioRequestSequence || !componentMounted || !componentActive || document.hidden) return
      url = URL.createObjectURL(blob)
      markBlobUrlCreated()
      if (requestSequence !== audioRequestSequence || !componentMounted || !componentActive || document.hidden) {
        URL.revokeObjectURL(url)
        markBlobUrlRevoked()
        return
      }
      soundUrlCache.set(soundId, url)
    }
    if (requestSequence !== audioRequestSequence || !componentMounted || !componentActive || document.hidden) return
    stopActiveAudio(true)
    const audio = new Audio(url)
    activeAudio = audio
    audioActive.value = true
    markAudioStarted()
    audio.addEventListener('ended', () => {
      if (activeAudio === audio) stopActiveAudio()
    }, { once: true })
    try {
      await audio.play()
    } catch {
      if (activeAudio === audio) stopActiveAudio()
      return
      // Audio playback can be blocked before a user gesture; event data remains saved.
    }
    if (requestSequence !== audioRequestSequence || !componentMounted || !componentActive || document.hidden) {
      if (activeAudio === audio) stopActiveAudio(true)
    }
  } catch {
    // Keep saved event data available even if the sound blob cannot be fetched.
  }
}

function onDocumentVisibility(): void {
  if (document.hidden && componentActive) {
    playing.value = false
    audioRequestSequence += 1
    stopActiveAudio()
  }
}

function attachVisibilityListener(): void {
  if (visibilityAttached || !componentActive) return
  document.addEventListener('visibilitychange', onDocumentVisibility)
  visibilityAttached = true
}

function detachVisibilityListener(): void {
  if (!visibilityAttached) return
  document.removeEventListener('visibilitychange', onDocumentVisibility)
  visibilityAttached = false
}

function soundLabel(soundId: string | null | undefined): string {
  return sounds.value.find((sound) => sound.id === soundId)?.name || soundId || '无音效'
}

function eventPercent(event: TimelineEvent): number {
  const total = duration.value || clipDuration(selectedClip.value) || 1
  return Math.max(0, Math.min(100, (Number(event.time_seconds || 0) / total) * 100))
}

function seekTimeline(seconds: number): void {
  if (!duration.value) return
  playing.value = false
  firedEventKeys = new Set<string>()
  time.value = Math.max(0, Math.min(duration.value, Number(seconds) || 0))
  lastTimelineTime = time.value
}

function seekByEvent(event: MouseEvent): void {
  const target = event.currentTarget as HTMLElement
  const rect = target.getBoundingClientRect()
  if (!rect.width || !duration.value) return
  const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width))
  seekTimeline(ratio * duration.value)
}

watch(
  () => timelineKey(),
  (key, previousKey) => {
    if (key !== previousKey) {
      timelineRequestSequence += 1
      timelineStale = true
      timelineLoadedKey = ''
      timelineError.value = ''
      timelineEvents.value = []
      savedTimelineEvents.value = []
      sounds.value = []
      selectedEventId.value = ''
      playing.value = false
      audioRequestSequence += 1
      stopActiveAudio()
    }
    ensureTimelineCurrent()
  },
  { immediate: true },
)

onActivated(() => {
  componentActive = true
  attachVisibilityListener()
  ensureTimelineCurrent()
})

onDeactivated(() => {
  componentActive = false
  lifecycleEpoch += 1
  audioRequestSequence += 1
  detachVisibilityListener()
  playing.value = false
  stopEventDrag()
  stopActiveAudio()
})

onBeforeUnmount(() => {
  componentMounted = false
  componentActive = false
  lifecycleEpoch += 1
  timelineRequestSequence += 1
  audioRequestSequence += 1
  stopEventDrag()
  detachVisibilityListener()
  stopActiveAudio()
  for (const url of soundUrlCache.values()) {
    URL.revokeObjectURL(url)
    markBlobUrlRevoked()
  }
  soundUrlCache.clear()
  timelineEvents.value = []
  savedTimelineEvents.value = []
  sounds.value = []
  selectedEventId.value = ''
})

watch(
  () => [asset.value?.name, selectedClip.value, clips.value.length],
  () => setStatusLeft(`${asset.value?.name ?? '未选择资产'} · 动画制作 · ${clips.value.length} 个动作 · ${selectedClip.value || '未选择'}`),
  { immediate: true },
)

onMounted(async () => {
  componentMounted = true
  componentActive = true
  await initializeStore()
  if (!componentMounted || !componentActive) return
  if (tab.assetId.value) openAssetTab(tab.assetId.value)
  attachVisibilityListener()
  ensureTimelineCurrent()
})

useTabGuard({
  key: tab.guardKey('animation'),
  path: '/animation',
  tabKey: tab.tabKey,
  assetId: tab.assetId,
  label: '动画事件与音效',
  dirty: timelineDirty,
  save: saveTimeline,
  discard: discardTimelineChanges,
})
</script>

<template>
  <div class="page animation-page" :data-audio-active="audioActive ? 'true' : 'false'" :data-save-busy="timelineBusy ? 'true' : 'false'" :data-event-count="timelineEvents.length" :data-action-catalog-count="templates.length" :data-selected-action-count="checkedClips.size" :data-in-place="inPlacePreview ? 'true' : 'false'" :data-in-place-available="inPlaceAvailable ? 'true' : 'false'" :data-in-place-supported="inPlaceSupported ? 'true' : 'false'" :data-in-place-reason="inPlaceDisabledReason" :data-two-handed-supported="String(Boolean(twoHandedCapability?.supported))" :data-active-clip="selectedClip" :data-preview-candidate="previewCandidateVersion?.version || ''" :data-retarget-mapping-state="retargetMappingState" :data-retarget-status="retargetStatus?.status || ''" :data-playing="playing ? 'true' : 'false'" :data-playhead="Number(time).toFixed(3)" :data-timeline-readonly="candidatePreviewActive ? 'true' : 'false'" :data-timeline-version="candidatePreviewActive ? '' : (version?.version || '')">
    <template v-if="asset">
      <aside class="animation-library panel">
        <div class="panel-head">动作库</div>
        <div class="library-filter-stack">
          <div class="search-field"><Icon name="search" :size="14" /><input v-model="actionSearch" type="search" placeholder="搜索动作" /></div>
        </div>
        <div class="action-list">
          <div class="section-title">模型已有 · {{ clips.length }}</div>
          <p v-if="!visibleClips.length" class="small muted">{{ clips.length ? '没有匹配的片段' : '此模型还没有动作' }}</p>
          <div v-for="item in visibleClips" :key="item.name" class="action-row" :class="{ selected: selectedClip === item.name }" @click="selectClip(item.name)">
            <button class="action-select" type="button" :aria-pressed="selectedClip === item.name" :title="`选择动作 ${actionLabel(item.name)}`" @click.stop="selectClip(item.name)" @keydown.enter.prevent="selectClip(item.name)" @keydown.space.prevent="selectClip(item.name)">
              <span class="action-glyph"><Icon :name="item.name.includes('attack') ? 'sword' : item.name === 'elbow_test' ? 'bone' : 'animation'" :size="21" /></span>
              <span class="action-copy"><b>{{ actionLabel(item.name) }}</b><small class="mono">{{ item.name }} · {{ item.duration_seconds.toFixed(2) }}s</small><small class="action-grade" :data-grade="selectedTemplateMeta?.id === item.name ? String(selectedTemplateMeta?.data_grade || '') : ''">{{ clipGradeLabel(item.name) }}</small></span>
            </button>
            <button class="action-play" type="button" title="预览动作" :aria-label="`预览动作 ${actionLabel(item.name)}`" @click.stop="playClip(item.name)"><Icon name="play" :size="14" /></button>
          </div>
          <template v-if="!isStatic">
            <p class="small muted action-quality-note" data-action-quality-note>{{ actionQualityNote }}</p>
            <div class="section-title">内置人形动作 · {{ templates.length }}</div>
            <p v-if="needsMapping" class="small muted" data-mapping-hint>本模型的骨骼名称和模板不同。自带动作仍可预览；标准动作需先在右侧“异构骨架适配”面板确认静姿映射并生成重定向预览（仅预览候选，不自动发布）；无法适配时保留原动作播放。</p>
            <div v-else-if="!bindingIssue" class="row two-actions">
              <button class="btn btn-sm" :disabled="applying || !selectable.length" @click="selectAll">全选可用</button>
              <button class="btn btn-sm" :disabled="applying || !selectable.length" @click="invertSelection">反选</button>
            </div>
            <label v-for="item in visibleTemplates" :key="item.id" class="template-option" :title="`${item.description || item.name}｜${actionGradeLabel(item)}`" :data-template-id="item.id" :data-data-grade="String(item.data_grade || 'basic_placeholder')">
              <input type="checkbox" v-model="checkedClips" :value="item.id"
                :disabled="!!bindingIssue || !!actionUiIssue(item) || applying" />
              <span>{{ item.name }}</span>
              <small v-if="!needsMapping" class="muted">{{ actionUiIssue(item) || (item.loop ? '循环' : '单次') }} · {{ actionGradeLabel(item) }}</small>
            </label>
            <p v-if="!visibleTemplates.length" class="small muted">没有匹配的模板</p>
          </template>
        <div v-if="retargetEligible" class="panel retarget-panel" data-retarget-panel
          :data-retarget-status="retargetStatus?.status || 'loading'"
          :data-retarget-mapping-state="retargetStatus?.mapping_state || ''"
          :data-retarget-mapped="retargetAnalysis?.mapped_count ?? ''"
          :data-retarget-total="retargetAnalysis?.total_roles ?? ''"
          :data-retarget-candidate="retargetCandidate?.version || ''"
          :data-retarget-candidate-state="retargetCandidate?.state || ''">
          <div class="panel-head">异构骨架适配 <span class="muted small">（静姿语义映射 · 标准动作重定向预览）</span></div>
          <div class="retarget-body">
            <p v-if="retargetLoading && !retargetStatus" class="small muted" data-retarget-loading>正在分析骨架静姿映射…</p>
            <template v-else-if="retargetStatus">
              <p class="small" data-retarget-summary>
                核心角色映射 <b>{{ retargetAnalysis?.mapped_count ?? 0 }}/{{ retargetAnalysis?.total_roles ?? 18 }}</b>
                · 映射记录 <b>{{ retargetMappingState || 'unknown' }}</b>
                · 未驱动/透传 {{ retargetAnalysis?.unmapped_count ?? 0 }} 骨
                · 规则 {{ retargetAnalysis?.rule_version }}
              </p>
              <template v-if="retargetStatus.status === 'blocked'">
                <p class="small retarget-error" data-retarget-blocked-summary>
                  无法自动适配：{{ retargetStatus.message || '核心角色缺失或静姿校验失败' }}。已保留原动作播放（{{ clips.filter((n: string) => !n.startsWith('was_retarget_')).join(' / ') }}），标准动作已禁用，不会创建预览版本。
                </p>
                <ul class="retarget-blockers">
                  <li v-for="blocker in (retargetAnalysis?.blockers || [])" :key="blocker.role" data-retarget-blocker :data-role="blocker.role" :data-status="blocker.status">
                    <b>{{ blocker.label || blocker.role }}</b>（{{ blocker.role }}）：{{ blocker.message }}
                  </li>
                </ul>
              </template>
              <template v-else>
                <p class="small muted" data-retarget-correction>
                  校正 {{ retargetAnalysis?.correction?.correction_version }}：身高 {{ retargetAnalysis?.correction?.source_height_m }}m ×{{ retargetAnalysis?.correction?.height_scale }} → {{ retargetAnalysis?.correction?.scaled_height_m }}m；
                  髋高缩放后 {{ retargetAnalysis?.correction?.scaled_hip_height_m }}m（残差 {{ retargetAnalysis?.correction?.hip_height_residual_m }}m）；接地残差 {{ retargetAnalysis?.correction?.grounding_residual_m }}m；根朝向 {{ retargetAnalysis?.correction?.root_yaw_deg }}°；
                  旋转迁移 {{ retargetAnalysis?.correction?.rotation_transfer_rule }}。
                </p>
                <p class="small muted" data-retarget-unmapped>
                  未驱动/透传（不写轨道、不声称已驱动）：{{ retargetAnalysis?.unmapped_count }} 骨
                  <span v-for="(count, kind) in retargetUnmappedSummary" :key="kind"> · {{ kind }} {{ count }}</span>
                </p>
                <p v-if="retargetMappingState !== 'current'" class="small retarget-warn" data-retarget-mapping-warning>
                  {{ retargetMappingState === 'missing' ? '尚未保存骨架映射记录（将与当前版本 / GLB SHA / 字节数 / 源骨集合 / 校正版本绑定）。' : (retargetStatus.message || '已保存映射已失效，请重新分析保存。') }}
                </p>
                <div class="retarget-actions">
                  <button v-if="retargetMappingState !== 'current'" class="btn btn-primary btn-sm" type="button" :disabled="retargetSaving || retargetLoading" data-retarget-save @click="saveRetargetMapping">{{ retargetSaving ? '正在保存…' : retargetSaveLabel }}</button>
                  <template v-else>
                    <button class="btn btn-primary btn-sm" type="button" :disabled="retargetRunning || !retargetCanPreview" data-retarget-preview-action="idle" @click="runRetargetPreview(['idle'])">{{ retargetRunning ? '正在生成…' : '重定向预览：idle（待机）' }}</button>
                    <button class="btn btn-primary btn-sm" type="button" :disabled="retargetRunning || !retargetCanPreview" data-retarget-preview-action="walk" @click="runRetargetPreview(['walk'])">{{ retargetRunning ? '正在生成…' : '重定向预览：walk（行走）' }}</button>
                  </template>
                </div>
              </template>
              <div v-if="retargetCandidate" class="retarget-candidate" data-retarget-candidate-panel :data-version="retargetCandidate.version">
                <p class="small"><b>预览候选 {{ retargetCandidate.version }}</b> · {{ retargetCandidate.state_label || retargetCandidate.state }} · 仅预览不改 latest（当前 latest {{ version?.version }}）</p>
                <p class="small muted">保留原片段 {{ (retargetCandidate.original_actions || []).join(' / ') }}；新重定向片段 {{ (retargetCandidate.preview_actions || []).join(' / ') }}；Godot 形变证据 {{ retargetCandidate.godot_deformation ? Object.keys(retargetCandidate.godot_deformation).length : 0 }} 段。</p>
                <p v-if="retargetCandidate.correction_applied" class="small" data-retarget-correction-applied>
                  校正已实际应用到候选根节点 {{ retargetCandidate.correction_applied.wrapper_node }}：scale={{ retargetCandidate.correction_applied.height_scale }}
                  <span v-if="retargetCandidate.godot_geometry">；Godot 实测骨架缩放 {{ retargetCandidate.godot_geometry.skeleton_global_scale }}、世界网格总高 {{ retargetCandidate.godot_geometry.skinned_mesh_world_height_m }}m、hips 世界 Y {{ retargetCandidate.godot_geometry.hips_global_rest_y_m }}m</span>
                </p>
                <div class="retarget-actions">
                  <button class="btn btn-sm" type="button" data-retarget-open-candidate @click="openRetargetCandidate(retargetCandidate.version)">在 Three.js 预览候选</button>
                  <button class="btn btn-sm" type="button" data-retarget-keep-original @click="keepOriginalActions">保留原动作（退出候选预览）</button>
                </div>
              </div>
              <p v-if="retargetNotice" class="small" data-retarget-notice>{{ retargetNotice }}</p>
              <p v-if="retargetError" class="small retarget-error" data-retarget-error>{{ retargetError }}</p>
            </template>
          </div>
        </div>
        </div>
        <div class="panel-footer action-footer">
          <p class="small muted">{{ actionFooterMessage }}</p>
          <button v-if="bindingIssue && !isStatic && bindingRecovery" class="btn btn-wide" type="button" @click="openRecovery(bindingRecovery.route)">{{ bindingRecovery.label }}</button>
          <button v-if="!isStatic" class="btn btn-primary btn-wide" type="button" :disabled="!!bindingIssue || !!checkIssue || applying || !toAdd.length" @click="applySelected">
            {{ applying ? '正在添加…' : `添加选中的 ${toAdd.length} 个动作` }}
          </button>
          <button v-if="!bindingIssue && checkedActionIssue && checkedActionRecovery" class="btn btn-wide" type="button" @click="openRecovery(checkedActionRecovery.route)">{{ checkedActionRecovery.label }}</button>
          <button v-else-if="!bindingIssue && visibleActionIssueRecovery" class="btn btn-wide" type="button" @click="openRecovery(visibleActionIssueRecovery.route)">{{ visibleActionIssueRecovery.label }}</button>
        </div>
      </aside>

      <section class="animation-center">
        <div class="animation-viewer panel">
          <div class="animation-viewer-head">
            <span>动作预览 <span class="muted">/ {{ currentLabel }}</span></span>
            <span class="spacer" />
            <div class="animation-view-bones" role="group" aria-label="骨骼叠加显示设置">
              <button type="button" :class="{ active: showSkeleton }" :disabled="!hasAnimations" data-action="toggle-animation-skeleton" @click="showSkeleton = !showSkeleton"><Icon name="bone" :size="13" /> 骨骼</button>
              <button type="button" :class="{ active: skeletonXray }" :disabled="!hasAnimations || !showSkeleton" data-action="toggle-animation-xray" @click="skeletonXray = !skeletonXray">X-ray</button>
              <button type="button" :class="{ active: translucentModel }" :disabled="!hasAnimations" data-action="toggle-animation-translucent" @click="translucentModel = !translucentModel"><Icon name="layers" :size="13" /> 半透明</button>
              <button type="button" :class="{ active: showBoneLabels }" :disabled="!hasAnimations || !showSkeleton" data-action="toggle-animation-bone-labels" @click="showBoneLabels = !showBoneLabels">名称</button>
            </div>
            <span class="badge" v-if="selectedClip">{{ selectedClip }}</span>
          </div>
          <div class="animation-stage viewer-frame">
            <template v-if="hasAnimations && selectedClip">
              <GlbViewer
                :glb-url="previewUrl"
                :interactive="true"
                :show-grid="showGrid"
                :show-axes="true"
                :show-skeleton="showSkeleton && hasAnimations"
                :skeleton-xray="skeletonXray"
                :skeleton-opacity="0.84"
                :show-bone-labels="showBoneLabels"
                :model-opacity="translucentModel ? 0.36 : 1"
                :wireframe="wireframe"
                :clip-name="selectedClip"
                :playing="playing"
                :loop="loop"
                :speed="speed"
                :time="time"
                :in-place="inPlacePreview"
                view-direction="SE"
                @time="onViewerTime"
                @duration="onDuration"
                @ended="playing = false"
                @clip-motion="onClipMotion"
              />
              <div class="viewer-label">{{ currentLabel }} · {{ selectedClip }}</div>
              <div class="viewer-meta-right">{{ time.toFixed(2) }} / {{ (duration || clipDuration(selectedClip)).toFixed(2) }} 秒</div>
            </template>
            <div v-else class="empty-state animation-empty">
              <div class="empty-icon"><Icon :name="isStatic ? 'cube' : 'bone'" :size="26" /></div>
              <h3>{{ isStatic ? '静态资产跳过动画' : '尚无可用动态动作' }}</h3>
              <p>{{ isStatic ? '建筑与环境资产只保留静态交付。' : '请查看左侧动作库，完成绑定后选择要添加的动作。' }}</p>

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
              <div class="ruler" role="slider" tabindex="0" aria-label="时间轴" aria-orientation="horizontal" :aria-valuemin="0" :aria-valuemax="duration || 0" :aria-valuenow="Math.min(time, duration || 0)" :aria-valuetext="`${time.toFixed(2)} / ${(duration || 0).toFixed(2)} 秒`" @click="seekByEvent" @keydown.left.prevent="stepFrame(-1)" @keydown.right.prevent="stepFrame(1)" @keydown.up.prevent="stepFrame(1)" @keydown.down.prevent="stepFrame(-1)" @keydown.home.prevent="seekTimeline(0)" @keydown.end.prevent="seekTimeline(duration)">
                <span v-for="tick in rulerTicks" :key="tick.index" class="tick" :style="{ left: `${tick.percent}%` }"><i /><b v-if="tick.index % 2 === 0">{{ tick.label }}</b></span>
                <span class="playhead" :style="{ left: `${playheadPercent}%` }"><i /></span>
              </div>
              <div class="track-row">
                <div v-if="hasAnimations && selectedClip" class="clip-bar action-bar" :style="{ width: `${Math.max(8, (clipDuration(selectedClip) / (duration || clipDuration(selectedClip))) * 100)}%` }"><Icon name="animation" :size="12" /> {{ actionLabel(selectedClip) }}</div>
                <span v-else class="track-empty">无动作片段</span>
              </div>
              <div class="track-row">
                <span v-if="!(version?.manifest?.equipment_items as string[] | undefined)?.length" class="track-empty">当前版本未装配装备（在 04 装备挂点编辑）</span>
                <div v-else class="clip-bar equipment-bar"><Icon name="sword" :size="12" /> {{ (version?.manifest?.equipment_items as string[]).join(' · ') }}</div>
              </div>
              <div class="track-row event-track">
                <span v-if="!timelineEvents.some((event) => event.sound_id)" class="track-empty">尚未绑定音效</span>
                <button v-for="event in timelineEvents.filter((item) => item.sound_id)" :key="`sound-${event.id}`" class="timeline-event sound-event" :style="{ left: `${eventPercent(event)}%` }" type="button" :title="`${event.label || event.event_type} · ${soundLabel(event.sound_id)}`" @click="selectEvent(event)"><Icon name="sound" :size="11" /></button>
              </div>
              <div ref="eventTrack" class="track-row event-track">
                <span v-if="!timelineEvents.length" class="track-empty">尚未添加表现事件</span>
                <button v-for="event in timelineEvents" :key="`event-${event.id}`" class="timeline-event frame-event" :class="{ active: selectedEventId === event.id, dragging: draggingEventKey === String(event.id) }" :style="{ left: `${eventPercent(event)}%` }" :data-event-time="Number(event.time_seconds).toFixed(2)" type="button" :title="`${event.event_type} @ ${Number(event.time_seconds).toFixed(2)}s · 拖拽调整时间`" @pointerdown.stop="startEventDrag(event, $event)" @click="selectEvent(event)" @keydown.left.prevent="nudgeEvent(event, -0.05)" @keydown.right.prevent="nudgeEvent(event, 0.05)"><i /></button>
              </div>
            </div>
          </div>
        </div>
      </section>

      <aside class="animation-props inspector-panel panel" :inert="applying || undefined">
        <div class="panel-head">动作属性</div>
        <div class="panel-body">
          <div class="form-field"><label class="field-label" for="anim-name">动作名称</label><input id="anim-name" type="text" :value="currentLabel" readonly /></div>
          <div class="form-row"><label>循环播放</label><ToggleSwitch :model-value="loop" :disabled="!hasAnimations || !selectedClip" @update:model-value="loop = $event" /></div>
          <div class="form-row" data-setting="in-place-preview" :data-in-place-available="inPlaceAvailable ? 'true' : 'false'" :data-in-place-supported="inPlaceSupported ? 'true' : 'false'">
            <label><TermHelp term="原地播放" /></label>
            <ToggleSwitch :model-value="inPlacePreview" :disabled="!hasAnimations || !selectedClip || !inPlaceAvailable || !inPlaceSupported" label="原地预览（仅预览，不改文件）" :title="inPlaceDisabledReason || '仅预览，不改文件'" @update:model-value="inPlacePreview = $event" />
          </div>
          <p class="small muted in-place-note" data-in-place-note>{{ inPlaceDisabledReason || '仅预览，不改文件：移除根骨骼水平位移，保留非根旋转、关节形变与竖向运动；关闭后恢复原动作根位移。' }}</p>
          <div class="prop-slider"><div class="row"><label>播放速度</label><span class="mono small">{{ speed.toFixed(2) }}×</span></div><input v-model.number="speed" type="range" min="0.25" max="2" step="0.05" :disabled="!hasAnimations || !selectedClip" /></div>
          <div class="form-row" data-setting="two-handed-constraint" :data-supported="String(Boolean(twoHandedCapability?.supported))">
            <label><TermHelp term="双手约束" /></label>
            <ToggleSwitch :model-value="false" :disabled="true" label="双手约束（当前不支持）" :title="twoHandedReason" />
          </div>
          <p class="small muted constraint-note" data-two-handed-reason>{{ twoHandedReason }}</p>
          <div v-if="selectedTemplateMeta" class="action-quality-card" data-action-quality-card :data-data-grade="String(selectedTemplateMeta.data_grade || 'basic_placeholder')">
            <div class="section-title">质量与局限 · {{ actionGradeLabel(selectedTemplateMeta) }}</div>
            <p class="small muted">握点：{{ selectedTemplateMeta.quality?.grip || '未评估' }}</p>
            <p class="small muted">脚滑/落地：{{ selectedTemplateMeta.quality?.foot_slide || '未评估' }}</p>
            <p class="small muted">循环：{{ selectedTemplateMeta.quality?.loop || '未评估' }}；事件：{{ selectedTemplateMeta.quality?.events || '无' }}</p>
            <p v-if="selectedTemplateMeta.quality?.limitations?.length" class="small warn-text">局限：{{ selectedTemplateMeta.quality.limitations.join('；') }}</p>
          </div>
          <div class="divider" />
          <div class="section-title event-heading"><span>音效与表现事件（{{ timelineEvents.length }}）</span><span class="spacer" /><button class="btn btn-sm" type="button" :disabled="!hasAnimations || !selectedClip || timelineBusy || candidatePreviewActive" :data-candidate-disabled="candidatePreviewActive ? 'true' : 'false'" @click="addTimelineEvent"><Icon name="plus" :size="12" /> 新增</button></div>
          <div v-if="candidatePreviewActive" class="phase-banner info compact-banner" data-candidate-timeline-notice><Icon name="info" :size="14" /><span>候选预览只读：当前查看的是未发布预览候选（{{ previewCandidateVersion?.version }}），事件与音效不可编辑，也不会写入原版本 {{ version?.version }}。请退出候选预览后再编辑原动作事件。</span></div>
          <div v-if="timelineError" class="phase-banner error compact-banner" role="alert"><Icon name="warning" :size="14" /><span>{{ timelineError }}</span></div>
          <div v-if="!timelineEvents.length" class="event-empty small muted">当前片段没有事件。可添加脚步、命中、发射、装备切换等表现事件；不改变权威战斗判定。</div>
          <div v-else class="event-list">
            <button v-for="event in timelineEvents" :key="String(event.id)" class="event-item" :class="{ active: selectedEventId === event.id }" type="button" @click="selectEvent(event)">
              <span class="mono">{{ Number(event.time_seconds).toFixed(2) }}s</span>
              <b>{{ event.label || event.event_type }}</b>
              <small>{{ soundLabel(event.sound_id) }}</small>
            </button>
          </div>
          <template v-if="selectedEvent">
            <div class="form-row"><label><TermHelp term="触发时间" /></label><input v-model.number="selectedEvent.time_seconds" type="number" min="0" :max="duration || 1" step="0.01" :disabled="timelineBusy || candidatePreviewActive" /><span class="small muted">s</span></div>
            <div class="form-row"><label><TermHelp term="事件类型" /></label><input v-model="selectedEvent.event_type" type="text" :disabled="timelineBusy || candidatePreviewActive" /></div>
            <div class="form-row"><label>事件标签</label><input v-model="selectedEvent.label" type="text" :disabled="timelineBusy || candidatePreviewActive" /></div>
            <div class="form-row"><label>音效</label><select v-model="selectedEvent.sound_id" :disabled="timelineBusy || candidatePreviewActive"><option value="">无音效</option><option v-for="sound in sounds" :key="sound.id" :value="sound.id">{{ sound.name }}</option></select></div>
            <div class="test-row"><button class="btn btn-sm" type="button" :disabled="!selectedEvent.sound_id" @click="playSound(selectedEvent.sound_id)"><Icon name="play" :size="13" /> 试听</button><button class="btn btn-sm" type="button" :disabled="timelineBusy || candidatePreviewActive" @click="deleteSelectedEvent">删除事件</button></div>
          </template>
          <div class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>触发时间按秒计算。只改音效或标签时会保留原来的画面，不用重新出图。</span></div>
        </div>
        <div class="inspector-footer">
          <button class="btn btn-primary btn-wide btn-lg" type="button" :disabled="!hasAnimations || !selectedClip || timelineBusy || candidatePreviewActive" data-save-timeline @click="saveTimeline"><Icon name="save" :size="14" /> {{ timelineBusy ? '保存中…' : '保存事件与音效' }}</button>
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
.template-option { display: flex; gap: 8px; align-items: center; padding: 6px; font-size: 13px; }
.template-option:hover { background: var(--raised); }
.template-option small { margin-left: auto; }
.action-list .section-title { margin: 8px 0; }
.action-footer p { margin: 0 0 7px; }
.action-list { flex: 1; min-height: 0; overflow: auto; padding: 0 9px 8px; }
.action-row { display: flex; align-items: center; gap: 8px; min-height: 44px; padding: 3px 8px; margin-bottom: 3px; border: 1px solid transparent; border-radius: 6px; cursor: pointer; }
.action-row:hover { background: var(--raised); }
.action-row.selected { background: var(--selection); border-color: rgba(97, 234, 195, 0.28); }
.action-glyph { display: inline-flex; color: var(--text-secondary); }
.action-row.selected .action-glyph { color: var(--accent); }
.action-select { flex: 1; min-width: 0; display: flex; align-items: center; gap: 8px; padding: 0; border: 0; background: transparent; color: inherit; text-align: left; cursor: pointer; }
.action-select:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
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
.animation-view-bones { display: inline-flex; align-items: center; gap: 4px; margin-right: 9px; }
.animation-view-bones button { height: 26px; display: inline-flex; align-items: center; gap: 4px; padding: 0 7px; border: 1px solid var(--stroke-soft); border-radius: 5px; background: transparent; color: var(--text-secondary); font-size: 11px; }
.animation-view-bones button:hover:not(:disabled) { color: var(--text); background: var(--raised); }
.retarget-panel { margin-bottom: 10px; }
.retarget-body { display: flex; flex-direction: column; gap: 6px; padding: 8px 10px; }
.retarget-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.retarget-blockers { margin: 0; padding-left: 18px; font-size: 12px; color: var(--text); }
.retarget-blockers li { margin: 2px 0; }
.retarget-error { color: var(--danger, #c0392b); }
.retarget-warn { color: var(--warn, #b9770e); }
.retarget-candidate { border: 1px dashed var(--border, #555); border-radius: 6px; padding: 6px 8px; display: flex; flex-direction: column; gap: 4px; }
.animation-view-bones button.active { color: var(--accent); border-color: rgba(97, 234, 195, 0.38); background: var(--accent-soft); }
.animation-view-bones button:disabled { opacity: 0.48; }
.animation-stage { flex: 1; min-height: 0; border: 0; border-radius: 0; background: var(--surface-stage); }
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
.ruler:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.tick { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--stroke-soft); }
.tick i { position: absolute; left: 0; bottom: 0; width: 1px; height: 5px; background: var(--stroke-strong); }
.tick b { position: absolute; top: 1px; left: 4px; font-size: 9.5px; font-weight: 400; color: var(--text-muted); white-space: nowrap; }
.playhead { position: absolute; top: 0; bottom: -175px; width: 1px; background: var(--warning); z-index: 5; pointer-events: none; }
.playhead i { position: absolute; top: -1px; left: -4px; width: 9px; height: 9px; border-radius: 50%; background: var(--warning); }
.track-row { position: relative; height: 32px; border-bottom: 1px solid var(--stroke-soft); display: flex; align-items: center; }
.clip-bar { height: 21px; display: flex; align-items: center; gap: 6px; padding: 0 9px; border-radius: 4px; color: var(--on-accent); font-size: 11.5px; font-weight: 600; white-space: nowrap; overflow: hidden; }
.action-bar { background: var(--accent); }
.equipment-bar { background: var(--info); color: var(--on-info); }
.track-empty { color: var(--text-muted); font-size: 11px; }
.animation-props .panel-body { padding: 14px 14px 12px; }
.animation-props .form-field input[readonly] { color: var(--text); background: var(--input-bg); }
.prop-slider { display: flex; flex-direction: column; gap: 6px; margin: 12px 0; font-size: 12.5px; }
.prop-slider input { width: 100%; }
.test-row { display: flex; align-items: center; gap: 9px; margin-top: 8px; }
.event-heading { display: flex; align-items: center; gap: 6px; }
.event-list { display: flex; flex-direction: column; gap: 4px; max-height: 150px; overflow: auto; }
.event-item { display: grid; grid-template-columns: 48px minmax(0, 1fr); grid-template-rows: auto auto; gap: 0 7px; padding: 6px 7px; border: 1px solid var(--stroke-soft); border-radius: 5px; background: var(--input-bg); color: var(--text-secondary); text-align: left; }
.event-item span { grid-row: 1 / 3; align-self: center; color: var(--accent); font-size: 10.5px; }
.event-item b { font-size: 11.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.event-item small { font-size: 10px; color: var(--text-muted); }
.event-item.active { border-color: var(--accent); background: var(--accent-soft); color: var(--text); }
.event-empty { padding: 8px 4px; }
.event-track { position: relative; }
.timeline-event { position: absolute; top: 50%; transform: translate(-50%, -50%); z-index: 3; border: 0; padding: 0; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; touch-action: none; }
.timeline-event.frame-event { cursor: ew-resize; }
.timeline-event.dragging { filter: brightness(1.25); }
.sound-event { width: 19px; height: 19px; border-radius: 50%; background: var(--info); color: var(--on-info); }
.frame-event { width: 11px; height: 20px; background: transparent; }
.frame-event i { width: 2px; height: 100%; background: var(--warning); box-shadow: 0 0 0 1px rgba(0,0,0,.25); }
.frame-event.active i { width: 4px; background: var(--toggle-knob); }
.compact-banner { margin-top: 16px; padding: 9px 10px; font-size: 11.5px; }
.full-empty { grid-column: 1 / -1; height: 100%; }
.small-empty { min-height: 150px; }
.action-grade { color: var(--warning); font-size: 10px; }
.action-quality-note { margin: 8px 0 4px; line-height: 1.45; }
.action-quality-card { border: 1px solid var(--stroke-soft); border-radius: 6px; padding: 8px 9px; background: var(--input-bg); display: flex; flex-direction: column; gap: 4px; }
.action-quality-card .section-title { margin: 0; }
.in-place-note, .constraint-note { margin: -2px 0 10px; line-height: 1.45; }
@media (max-width: 1200px) { .animation-page { grid-template-columns: 235px minmax(0, 1fr) 270px; } }
@media (max-width: 960px) {
  .animation-page { grid-template-columns: minmax(0, 1fr); height: auto; min-height: 0; padding: 8px; overflow-x: hidden; }
  .animation-library, .animation-center, .animation-props { min-width: 0; }
  .animation-library { height: 430px; }
  .animation-viewer { min-height: 360px; }
  .animation-viewer-head { height: auto; min-height: 42px; flex-wrap: wrap; gap: 6px; padding: 6px 10px; }
  .animation-view-bones { order: 3; width: 100%; flex-wrap: wrap; margin-right: 0; }
  .animation-view-bones button { flex: 1 1 auto; justify-content: center; }
  .animation-props { display: flex; }
  .timeline { height: auto; min-height: 250px; }
  .timeline-head { height: auto; min-height: 42px; flex-wrap: wrap; padding: 6px 10px; gap: 6px; }
  .timeline-time { min-width: 0; margin-left: auto; }
  .timeline-content { grid-template-columns: 72px minmax(0, 1fr); padding: 0 6px 8px; }
  .track-label { font-size: 10px; gap: 4px; }
  .timeline-controls { flex-wrap: wrap; }
}
</style>
