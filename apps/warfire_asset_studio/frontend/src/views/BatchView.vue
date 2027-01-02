<script setup lang="ts">
import TermHelp from '../components/TermHelp.vue'
import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiRequest } from '../api'
import Icon from '../components/Icon.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import {
  loadAssets,
  loadLibrary,
  openAssetTab,
  pushToast,
  rememberBatch,
  selectAsset,
  setStatusLeft,
  store,
  subscribeJobEvents,
  waitForJob,
} from '../store'
import type { BatchRow, BatchSnapshot, EquipmentDefinition } from '../types'
import { useTabGuard } from '../tabGuards'
import { kindLabel } from '../utils'

const router = useRouter()
const route = useRoute()
const snapshot = ref<BatchSnapshot | null>(null)
const loading = ref(false)
const busy = ref(false)
const errorText = ref('')
const selectedRowId = ref('')
const runtimeAttached = ref(false)

const stepRig = ref(true)
const stepEquip = ref(false)
const stepAction = ref(false)
const keepValidRigs = ref(true)
const skipBlocked = ref(true)
const templateId = ref('standard_humanoid_18')
const rightDefault = ref('')
const leftDefault = ref('')
const requiredSlots = ref<string[]>([])
const selectedActions = ref<string[]>([])
const actionPolicy = ref('only_missing')

const rowRight = ref('')
const rowLeft = ref('')
const rowRig = ref('')
const rowActions = ref<string[]>([])
const savedOptionsFingerprint = ref('')
const savedRowFingerprint = ref('')

let unsubscribeEvents: (() => void) | null = null
let refreshTimer: number | null = null
let componentActive = false
let componentMounted = false
let visibilityAttached = false
let lifecycleEpoch = 0
let reloadOnActivate = false
let initializePromise: Promise<void> | null = null

function canCommit(epoch: number): boolean {
  return componentMounted && componentActive && epoch === lifecycleEpoch
}

const templates = computed(() => store.library?.rig_templates ?? [])
const actionsLibrary = computed(() => store.library?.actions ?? [])
const equipmentLibrary = computed<EquipmentDefinition[]>(() => store.library?.equipment ?? [])
const rows = computed(() => snapshot.value?.rows ?? [])
const selectedRow = computed(() => rows.value.find((row) => row.asset_id === selectedRowId.value) ?? null)
const selectedCount = computed(() => rows.value.filter((row) => row.selected).length)
const allSelected = computed(() => rows.value.length > 0 && rows.value.every((row) => row.selected))
const someSelected = computed(() => rows.value.some((row) => row.selected))
const counts = computed(() => snapshot.value?.preflight_counts ?? {
  total: 0, selected: 0, excluded: 0, ready: 0, pending: 0, not_applicable: 0,
})
const frozen = computed(() => rows.value.some((row) => ['passed', 'queued', 'running'].includes(row.state)))
const hasEnabledStep = computed(() => stepRig.value || stepEquip.value || stepAction.value)
const canExecute = computed(() =>
  Boolean(snapshot.value) && !busy.value && hasEnabledStep.value && counts.value.ready > 0
  && (skipBlocked.value || counts.value.pending === 0),
)
const canPreview = computed(() => Boolean(snapshot.value) && !busy.value && hasEnabledStep.value && counts.value.ready > 0)
const executeLabel = computed(() => `执行 ${counts.value.ready || 0} 项`)
const optionsDirty = computed(() => Boolean(snapshot.value) && JSON.stringify(buildOptions()) !== savedOptionsFingerprint.value)
const rowEditorDirty = computed(() => Boolean(selectedRow.value) && rowEditorFingerprint() !== savedRowFingerprint.value)
const batchDraftDirty = computed(() => Boolean(snapshot.value) && (optionsDirty.value || rowEditorDirty.value))

function equipmentName(id: string | null | undefined): string {
  if (!id) return '—'
  return equipmentLibrary.value.find((item) => item.id === id)?.name || id.split('.').pop() || id
}

function rowEquipment(row: BatchRow, slot: string): string | null {
  const value = row.precheck?.effective?.equipment?.[slot]
  if (!value) return null
  return typeof value === 'string' ? value : value.equipment_id || null
}

function rowRigLabel(row: BatchRow): string {
  const op = row.precheck?.operations?.find((item) => item.step === 'rig')
  if (!op) return row.precheck?.has_rig ? '已有骨架' : '—'
  const mapping: Record<string, string> = {
    create: '将自动绑定', replace: '将重绑', reuse: '复用骨架', skip: '跳过', blocked: '不可用',
  }
  return mapping[op.action] || op.action
}

function stateMeta(row: BatchRow): { label: string; tone: string; icon: string } {
  const mapping: Record<string, { label: string; tone: string; icon: string }> = {
    ready: { label: '就绪', tone: 'pass', icon: 'check' },
    blocked: { label: '待处理', tone: 'warn', icon: 'warning' },
    excluded: { label: '已排除', tone: 'muted', icon: 'minus' },
    skipped: { label: '跳过/无需变更', tone: 'info', icon: 'info' },
    queued: { label: '排队中', tone: 'info', icon: 'clock' },
    running: { label: '执行中', tone: 'info', icon: 'refresh' },
    passed: { label: '已通过', tone: 'pass', icon: 'check' },
    failed: { label: '失败', tone: 'fail', icon: 'x' },
    interrupted: { label: '已中断', tone: 'warn', icon: 'warning' },
    cancelled: { label: '已取消', tone: 'muted', icon: 'minus' },
  }
  return mapping[row.state] || { label: row.state, tone: 'muted', icon: 'info' }
}

function rowRecovery(row: BatchRow) {
  return row.recovery || row.precheck?.recovery || null
}

function rowIssue(row: BatchRow): string {
  return row.reason || row.precheck?.reason || rowRecovery(row)?.label || ''
}

function canRetryRow(row: BatchRow): boolean {
  return Boolean(
    row.job_id
    && ['failed', 'interrupted', 'cancelled'].includes(row.state)
    && (row.precheck?.state === 'ready' || !row.precheck?.state),
  )
}

async function openRecovery(row: BatchRow): Promise<void> {
  const recovery = rowRecovery(row)
  if (!recovery) return
  if (recovery.action === 'refresh_precheck' || recovery.route === '/batch') {
    void refreshPrecheck()
    return
  }
  if (recovery.route === '/model/inspect' || recovery.action === 'open_governance') {
    await selectAsset(row.asset_id)
    openAssetTab(row.asset_id)
  }
  await router.push(recovery.route)
}

const firstBlockedRow = computed(() => rows.value.find((row) => row.state === 'blocked') || null)
const firstBlockedRecovery = computed(() => firstBlockedRow.value ? rowRecovery(firstBlockedRow.value) : null)

function operationSummary(row: BatchRow): string {
  if (row.state === 'excluded') return '不在本次执行范围'
  if (row.reason) return row.reason
  const ops = row.precheck?.operations ?? []
  if (!ops.length) return '等待预检'
  return ops.filter((op) => op.action !== 'skip').map((op) => op.reason || op.reason_code || op.action).join('；')
}

function syncControls(source: BatchSnapshot): void {
  stepRig.value = Boolean(source.options.steps?.rig)
  stepEquip.value = Boolean(source.options.steps?.equip)
  stepAction.value = Boolean(source.options.steps?.action)
  keepValidRigs.value = Boolean(source.options.keep_valid_rigs)
  skipBlocked.value = Boolean(source.options.skip_blocked)
  templateId.value = source.options.rig_template_id || 'standard_humanoid_18'
  rightDefault.value = source.options.equipment_defaults?.['hand.R']?.equipment_id || source.options.equipment_defaults?.['hand.R'] || ''
  leftDefault.value = source.options.equipment_defaults?.['hand.L']?.equipment_id || source.options.equipment_defaults?.['hand.L'] || ''
  requiredSlots.value = [...(source.options.required_equipment_slots ?? [])]
  selectedActions.value = [...(source.options.actions ?? [])]
  actionPolicy.value = source.options.action_policy || 'only_missing'
  savedOptionsFingerprint.value = JSON.stringify(buildOptions())
}

function rowEditorFingerprint(): string {
  return JSON.stringify({
    right: rowRight.value,
    left: rowLeft.value,
    rig: rowRig.value,
    actions: [...rowActions.value].sort(),
  })
}

function syncRowEditor(row: BatchRow | null, updateBaseline = true): void {
  if (!row) {
    rowRight.value = ''
    rowLeft.value = ''
    rowRig.value = ''
    rowActions.value = []
    if (updateBaseline) savedRowFingerprint.value = rowEditorFingerprint()
    return
  }
  rowRight.value = rowEquipment(row, 'hand.R') || ''
  rowLeft.value = rowEquipment(row, 'hand.L') || ''
  rowRig.value = String(row.overrides?.rig_template_id || row.precheck?.effective?.rig_template_id || '')
  rowActions.value = [...(row.overrides?.actions || row.precheck?.effective?.actions || [])]
  if (updateBaseline) savedRowFingerprint.value = rowEditorFingerprint()
}

function buildOptions() {
  const equipment_defaults: Record<string, any> = {}
  if (rightDefault.value) equipment_defaults['hand.R'] = rightDefault.value
  if (leftDefault.value) equipment_defaults['hand.L'] = leftDefault.value
  return {
    steps: { rig: stepRig.value, equip: stepEquip.value, action: stepAction.value },
    rig_template_id: templateId.value,
    keep_valid_rigs: keepValidRigs.value,
    required_equipment_slots: [...requiredSlots.value],
    equipment_defaults,
    actions: [...selectedActions.value],
    action_policy: actionPolicy.value,
    skip_blocked: skipBlocked.value,
  }
}

async function loadSnapshot(id?: string): Promise<void> {
  const target = id || snapshot.value?.id || ''
  if (!target) return
  const epoch = lifecycleEpoch
  loading.value = true
  errorText.value = ''
  try {
    const data = await apiRequest<BatchSnapshot>(`/api/batches/${encodeURIComponent(target)}`)
    if (!canCommit(epoch)) return
    snapshot.value = data
    rememberBatch(data.id)
    syncControls(data)
    if (!selectedRowId.value || !data.rows.some((row) => row.asset_id === selectedRowId.value)) {
      selectedRowId.value = data.rows[0]?.asset_id || ''
    }
    syncRowEditor(selectedRow.value, !rowEditorDirty.value)
  } catch (error) {
    if (!canCommit(epoch)) return
    errorText.value = error instanceof Error ? error.message : String(error)
    snapshot.value = null
  } finally {
    if (componentMounted) loading.value = false
  }
}

async function createDraftSnapshot(): Promise<void> {
  if (!store.assets.length) return
  const epoch = lifecycleEpoch
  const chosen = store.batchSelectionIds.filter((id) => store.assets.some((asset) => asset.id === id))
  const assetIds = store.assets.map((asset) => asset.id)
  const selectedIds = chosen.length ? chosen : []
  loading.value = true
  errorText.value = ''
  try {
    const data = await apiRequest<BatchSnapshot>('/api/batches', {
      method: 'POST',
      body: {
        name: `批量制作 · ${new Date().toLocaleDateString('zh-CN')}`,
        asset_ids: assetIds,
        selected_asset_ids: selectedIds,
        options: {
          steps: { rig: true, equip: false, action: false },
          rig_template_id: 'standard_humanoid_18',
          keep_valid_rigs: true,
          required_equipment_slots: [],
          equipment_defaults: {},
          actions: [],
          action_policy: 'only_missing',
          skip_blocked: true,
        },
      },
    })
    if (!canCommit(epoch)) return
    snapshot.value = data
    rememberBatch(data.id)
    syncControls(data)
    selectedRowId.value = data.rows[0]?.asset_id || ''
    syncRowEditor(selectedRow.value, true)
  } catch (error) {
    if (!canCommit(epoch)) return
    errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    if (componentMounted) loading.value = false
  }
}

async function applyOptions(): Promise<boolean> {
  if (!snapshot.value || busy.value) return false
  const epoch = lifecycleEpoch
  busy.value = true
  errorText.value = ''
  try {
    const data = await apiRequest<BatchSnapshot>(`/api/batches/${encodeURIComponent(snapshot.value.id)}`, {
      method: 'PUT',
      body: { revision: snapshot.value.revision, options: buildOptions() },
    })
    if (!canCommit(epoch)) return false
    snapshot.value = data
    syncControls(snapshot.value)
    syncRowEditor(selectedRow.value, !rowEditorDirty.value)
    return true
  } catch (error) {
    if (!canCommit(epoch)) return false
    errorText.value = error instanceof Error ? error.message : String(error)
    await loadSnapshot()
    return false
  } finally {
    if (componentMounted) busy.value = false
  }
}

function toggleRequiredSlot(slot: string): void {
  if (requiredSlots.value.includes(slot)) requiredSlots.value = requiredSlots.value.filter((item) => item !== slot)
  else requiredSlots.value = [...requiredSlots.value, slot]
  applyOptions()
}

function toggleAction(actionId: string): void {
  if (selectedActions.value.includes(actionId)) selectedActions.value = selectedActions.value.filter((item) => item !== actionId)
  else selectedActions.value = [...selectedActions.value, actionId]
  applyOptions()
}

async function updateRowSelection(assetId: string, value: boolean): Promise<void> {
  if (!snapshot.value) return
  const epoch = lifecycleEpoch
  const selectedIds = snapshot.value.rows
    .map((row) => row.asset_id === assetId ? (value ? row.asset_id : '') : (row.selected ? row.asset_id : ''))
    .filter(Boolean)
  busy.value = true
  errorText.value = ''
  try {
    const data = await apiRequest<BatchSnapshot>(`/api/batches/${encodeURIComponent(snapshot.value.id)}`, {
      method: 'PUT',
      body: { revision: snapshot.value.revision, selected_asset_ids: selectedIds },
    })
    if (!canCommit(epoch)) return
    snapshot.value = data
  } catch (error) {
    if (!canCommit(epoch)) return
    errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    if (componentMounted) busy.value = false
  }
}

async function toggleAllRows(): Promise<void> {
  if (!snapshot.value) return
  const epoch = lifecycleEpoch
  const next = !allSelected.value
  busy.value = true
  errorText.value = ''
  try {
    const data = await apiRequest<BatchSnapshot>(`/api/batches/${encodeURIComponent(snapshot.value.id)}`, {
      method: 'PUT',
      body: {
        revision: snapshot.value.revision,
        selected_asset_ids: next ? snapshot.value.rows.map((row) => row.asset_id) : [],
      },
    })
    if (!canCommit(epoch)) return
    snapshot.value = data
  } catch (error) {
    if (!canCommit(epoch)) return
    errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    if (componentMounted) busy.value = false
  }
}

async function saveRowOverride(deriveRound = false): Promise<boolean> {
  if (!snapshot.value || !selectedRow.value) return false
  const epoch = lifecycleEpoch
  const equipment: Record<string, any> = {
    'hand.R': rowRight.value || null,
    'hand.L': rowLeft.value || null,
  }
  const patch: Record<string, any> = {
    equipment,
    locked: { ...(selectedRow.value.overrides?.locked || {}), equip: true },
    rig_template_id: rowRig.value || null,
    actions: [...rowActions.value],
  }
  busy.value = true
  errorText.value = ''
  try {
    if (deriveRound || frozen.value) {
      const data = await apiRequest<BatchSnapshot>(
        `/api/batches/${encodeURIComponent(snapshot.value.id)}/row-rounds`,
        { method: 'POST', body: { asset_id: selectedRow.value.asset_id, patch } },
      )
      if (!canCommit(epoch)) return false
      snapshot.value = data
      pushToast('已创建单行复检快照，原批次保持不变', 'success')
    } else {
      const data = await apiRequest<BatchSnapshot>(`/api/batches/${encodeURIComponent(snapshot.value.id)}`, {
        method: 'PUT',
        body: { revision: snapshot.value.revision, row_overrides: { [selectedRow.value.asset_id]: patch } },
      })
      if (!canCommit(epoch)) return false
      snapshot.value = data
    }
    rememberBatch(snapshot.value.id)
    syncControls(snapshot.value)
    selectedRowId.value = snapshot.value.rows[0]?.asset_id || selectedRowId.value
    syncRowEditor(selectedRow.value, true)
    return true
  } catch (error) {
    if (!canCommit(epoch)) return false
    errorText.value = error instanceof Error ? error.message : String(error)
    return false
  } finally {
    if (componentMounted) busy.value = false
  }
}

async function refreshPrecheck(): Promise<void> {
  if (!snapshot.value) return
  const epoch = lifecycleEpoch
  busy.value = true
  try {
    const data = await apiRequest<BatchSnapshot>(`/api/batches/${encodeURIComponent(snapshot.value.id)}/precheck`, { method: 'POST' })
    if (!canCommit(epoch)) return
    snapshot.value = data
    syncControls(snapshot.value)
    syncRowEditor(selectedRow.value, !rowEditorDirty.value)
    pushToast('预检已刷新', 'info')
  } catch (error) {
    if (!canCommit(epoch)) return
    errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    if (componentMounted) busy.value = false
  }
}

async function runBatch(previewOnly: boolean): Promise<void> {
  if (!snapshot.value) return
  const epoch = lifecycleEpoch
  busy.value = true
  errorText.value = ''
  try {
    const endpoint = previewOnly ? 'preview' : 'execute'
    const result = await apiRequest<{ batch: BatchSnapshot; jobs: Array<{ id: string }> }>(
      `/api/batches/${encodeURIComponent(snapshot.value.id)}/${endpoint}`,
      { method: 'POST', body: { revision: snapshot.value.revision } },
    )
    if (!canCommit(epoch)) return
    snapshot.value = result.batch
    rememberBatch(result.batch.id)
    pushToast(previewOnly ? '首件预览任务已排队' : `已派发 ${result.jobs.length} 个模型任务`, 'info')
    selectedRowId.value = result.batch.preview_row_id || selectedRowId.value
    await Promise.all(result.jobs.map((job) => waitForJob(job.id)))
    if (!canCommit(epoch)) return
    await loadSnapshot(result.batch.id)
  } catch (error) {
    if (!canCommit(epoch)) return
    errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    if (componentMounted) busy.value = false
  }
}

async function retryFailedRow(row: BatchRow): Promise<void> {
  if (!snapshot.value || !row.job_id) return
  if (!canRetryRow(row)) {
    errorText.value = rowIssue(row) || '当前行前置条件未满足，请先处理恢复项'
    return
  }
  const epoch = lifecycleEpoch
  busy.value = true
  try {
    const result = await apiRequest<{ batch: BatchSnapshot; job: { id: string } }>(
      `/api/batches/${encodeURIComponent(snapshot.value.id)}/rows/${encodeURIComponent(row.asset_id)}/retry`,
      { method: 'POST' },
    )
    if (!canCommit(epoch)) return
    snapshot.value = result.batch
    await waitForJob(result.job.id)
    if (!canCommit(epoch)) return
    await loadSnapshot(result.batch.id)
  } catch (error) {
    if (!canCommit(epoch)) return
    errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    if (componentMounted) busy.value = false
  }
}

async function forkNewRound(): Promise<void> {
  if (!snapshot.value) return
  const epoch = lifecycleEpoch
  busy.value = true
  try {
    const data = await apiRequest<BatchSnapshot>('/api/batches', {
      method: 'POST',
      body: {
        name: `${snapshot.value.name} · 新一轮`,
        asset_ids: snapshot.value.rows.map((row) => row.asset_id),
        selected_asset_ids: snapshot.value.rows.filter((row) => row.selected).map((row) => row.asset_id),
        options: snapshot.value.options,
        row_overrides: Object.fromEntries(snapshot.value.rows.map((row) => [row.asset_id, row.overrides || {}])),
        parent_snapshot_id: snapshot.value.id,
      },
    })
    if (!canCommit(epoch)) return
    snapshot.value = data
    rememberBatch(data.id)
    syncControls(data)
    selectedRowId.value = data.rows[0]?.asset_id || ''
    syncRowEditor(selectedRow.value, true)
    pushToast('已创建新快照，可调整配置后重新预检', 'success')
  } catch (error) {
    if (!canCommit(epoch)) return
    errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    if (componentMounted) busy.value = false
  }
}

function rowClick(row: BatchRow): void {
  if (row.asset_id !== selectedRowId.value && rowEditorDirty.value) {
    pushToast('当前行覆盖有未保存修改，请先保存本行覆盖后再切换', 'warning')
    return
  }
  selectedRowId.value = row.asset_id
  syncRowEditor(row, true)
}

async function saveBatchDraftForGuard(): Promise<boolean> {
  if (!snapshot.value) return false
  if (optionsDirty.value && !(await applyOptions())) return false
  if (rowEditorDirty.value && !(await saveRowOverride(frozen.value))) return false
  return true
}

function discardBatchDraft(): void {
  if (!snapshot.value) return
  syncControls(snapshot.value)
  syncRowEditor(selectedRow.value, true)
}

function clearRefreshTimer(): void {
  if (refreshTimer !== null) {
    window.clearTimeout(refreshTimer)
    refreshTimer = null
  }
}

function scheduleReload(): void {
  if (!componentActive || document.hidden || refreshTimer !== null) return
  refreshTimer = window.setTimeout(async () => {
    refreshTimer = null
    if (componentActive && !document.hidden && snapshot.value) await loadSnapshot(snapshot.value.id)
  }, 350)
}

function stopEventSubscription(): void {
  unsubscribeEvents?.()
  unsubscribeEvents = null
}

function startEventSubscription(): void {
  if (!componentActive || document.hidden || unsubscribeEvents) return
  unsubscribeEvents = subscribeJobEvents((event) => {
    if (!componentActive || document.hidden || !snapshot.value) return
    const params = event.data || {}
    if (params.snapshot_id === snapshot.value.id || snapshot.value.rows.some((row) => row.job_id === event.job_id)) {
      scheduleReload()
    }
  })
}

function onVisibilityChange(): void {
  if (document.hidden) {
    stopEventSubscription()
    clearRefreshTimer()
  } else {
    startEventSubscription()
    if (snapshot.value) scheduleReload()
  }
}

function attachBatchRuntime(): void {
  componentActive = true
  runtimeAttached.value = true
  if (!visibilityAttached) {
    document.addEventListener('visibilitychange', onVisibilityChange)
    visibilityAttached = true
  }
  startEventSubscription()
}

function detachBatchRuntime(): void {
  componentActive = false
  runtimeAttached.value = false
  lifecycleEpoch += 1
  if (componentMounted) reloadOnActivate = true
  stopEventSubscription()
  clearRefreshTimer()
  if (visibilityAttached) {
    document.removeEventListener('visibilitychange', onVisibilityChange)
    visibilityAttached = false
  }
}

async function initialize(): Promise<void> {
  if (snapshot.value) return
  if (initializePromise) return initializePromise
  const epoch = lifecycleEpoch
  const task = (async () => {
    if (!store.library) await loadLibrary().catch(() => undefined)
    if (!canCommit(epoch)) return
    if (!store.assets.length) await loadAssets().catch(() => undefined)
    if (!canCommit(epoch)) return
    const queryId = typeof route.query.snapshot === 'string' ? route.query.snapshot : ''
    const target = queryId || store.activeBatchId
    if (target) {
      await loadSnapshot(target)
      if (snapshot.value) return
    }
    if (!canCommit(epoch)) return
    if (store.batchSelectionIds.length) await createDraftSnapshot()
  })()
  initializePromise = task
  try {
    await task
  } finally {
    if (initializePromise === task) initializePromise = null
  }
}

watch(selectedRow, (row) => syncRowEditor(row, !rowEditorDirty.value))
watch(
  () => [snapshot.value?.name, counts.value.selected, counts.value.ready, counts.value.pending, counts.value.excluded],
  () => {
    if (!snapshot.value) {
      setStatusLeft('批量制作 · 等待选择资产')
      return
    }
    setStatusLeft(`批量制作 · 已选 ${counts.value.selected} · 就绪 ${counts.value.ready} · 待处理 ${counts.value.pending} · 排除 ${counts.value.excluded}`)
  },
  { immediate: true },
)

onActivated(() => {
  attachBatchRuntime()
  if (!componentMounted) return
  if (reloadOnActivate) {
    reloadOnActivate = false
    if (snapshot.value) {
      scheduleReload()
    } else {
      void initialize().then(() => {
        if (componentMounted && componentActive && snapshot.value) scheduleReload()
      })
    }
  }
})

onDeactivated(() => detachBatchRuntime())

onMounted(async () => {
  componentMounted = true
  componentActive = true
  await initialize()
  if (!componentMounted || !componentActive) return
  attachBatchRuntime()
  if (snapshot.value) scheduleReload()
})

onBeforeUnmount(() => {
  componentMounted = false
  detachBatchRuntime()
})

useTabGuard({
  key: 'batch',
  path: '/batch',
  label: '批量参数/单行覆盖草稿',
  dirty: batchDraftDirty,
  save: saveBatchDraftForGuard,
  discard: discardBatchDraft,
})
</script>

<template>
  <div class="page batch-page" :data-runtime-active="runtimeAttached ? 'true' : 'false'">
    <div class="batch-title-row">
      <h1>批量制作</h1>
      <span class="badge" :class="snapshot?.state === 'passed' ? 'badge-accent' : snapshot?.state === 'partial' ? 'badge-warning' : ''">{{ snapshot ? snapshot.state : '未创建' }}</span>
      <span v-if="snapshot" class="small muted mono" :title="snapshot.id">{{ snapshot.id }} · r{{ snapshot.revision }}</span>
      <span class="spacer" />
      <button v-if="snapshot && frozen" class="btn btn-sm" type="button" :disabled="busy" @click="forkNewRound"><Icon name="plus" :size="14" /> 新一轮</button>
      <button class="btn btn-sm" type="button" :disabled="busy || !snapshot" @click="refreshPrecheck"><Icon name="refresh" :size="14" /> 刷新预检</button>
      <button class="btn" type="button" @click="router.push('/library')"><Icon name="library" :size="15" /> 资产库</button>
    </div>

    <div v-if="errorText" class="phase-banner error batch-error" role="alert"><Icon name="warning" :size="15" /><span>{{ errorText }}</span><button class="btn btn-ghost btn-sm" type="button" @click="errorText = ''">关闭</button></div>

    <div v-if="!snapshot && !loading" class="empty-state batch-empty panel">
      <div class="empty-icon"><Icon name="batch" :size="28" /></div>
      <h3>还没有选中批量资产</h3>
      <p>请到资产库勾选要处理的模型，再点击「批量制作」。筛选切换不会丢失已有勾选。</p>
      <button class="btn btn-primary" type="button" @click="router.push('/library')">返回资产库选择</button>
    </div>

    <div v-else class="batch-layout">
      <section class="batch-center">
        <div class="batch-toolbar">
          <button class="btn btn-sm" type="button" :disabled="busy || frozen || !rows.length" @click="toggleAllRows">
            <Icon :name="allSelected ? 'minus' : 'check'" :size="14" /> {{ allSelected ? '取消全选' : '全选全部资产' }}
          </button>
          <span class="small muted">选中 {{ selectedCount }} / {{ rows.length }} · 预检就绪 {{ counts.ready }} · 待处理 {{ counts.pending }} · 旁路 {{ counts.not_applicable }}</span>
          <span class="spacer" />
          <span v-if="loading" class="small muted">读取批次…</span>
          <span v-if="snapshot?.preview_job_id" class="badge">首件已预览</span>
        </div>

        <div class="batch-table-wrap panel">
          <table class="table batch-table">
            <thead>
              <tr>
                <th style="width: 42px">
                  <input type="checkbox" :checked="allSelected" :indeterminate.prop="someSelected && !allSelected" :disabled="busy || frozen" aria-label="全选" @change="toggleAllRows" />
                </th>
                <th>资产</th><th>骨架</th><th>右手</th><th>左手</th><th>预检 / 执行状态</th><th style="width: 82px">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="!rows.length"><td colspan="7"><div class="empty-state mini-empty"><p>批次内没有资产。</p></div></td></tr>
              <tr
                v-for="row in rows"
                :key="row.asset_id"
                :class="{ selected: selectedRowId === row.asset_id, excluded: !row.selected }"
                @click="rowClick(row)"
              >
                <td><input type="checkbox" :checked="row.selected" :disabled="busy || frozen" :aria-label="`选择 ${row.asset?.name || row.asset_id}`" @click.stop @change="updateRowSelection(row.asset_id, ($event.target as HTMLInputElement).checked)" /></td>
                <td>
                  <div class="batch-asset">
                    <span class="batch-thumb"><Icon :name="row.asset?.kind === 'building' ? 'cube' : row.asset?.kind === 'equipment' ? 'sword' : 'model'" :size="18" /></span>
                    <div><b>{{ row.asset?.name || row.asset_id }}</b><small class="mono">{{ kindLabel(row.asset?.kind) }} · {{ row.asset_version || '无版本' }}</small></div>
                  </div>
                </td>
                <td><span class="small">{{ rowRigLabel(row) }}</span></td>
                <td>{{ equipmentName(rowEquipment(row, 'hand.R')) }}</td>
                <td>{{ equipmentName(rowEquipment(row, 'hand.L')) }}</td>
                <td>
                  <span class="status-pill" :class="stateMeta(row).tone"><Icon :name="stateMeta(row).icon" :size="14" /> {{ stateMeta(row).label }}</span>
                  <div v-if="operationSummary(row)" class="row-reason small muted" :title="operationSummary(row)">{{ operationSummary(row) }}</div>
                  <div v-if="rowRecovery(row) && !canRetryRow(row)" class="row-reason small warn-text" :title="rowIssue(row)">{{ rowRecovery(row)?.label }}</div>
                </td>
                <td>
                  <button v-if="canRetryRow(row)" class="btn btn-sm" type="button" :disabled="busy" :title="rowIssue(row)" @click.stop="retryFailedRow(row)">重试</button>
                  <button v-else-if="rowRecovery(row)" class="btn btn-sm" type="button" :disabled="busy" :title="rowIssue(row)" @click.stop="openRecovery(row)">{{ rowRecovery(row)?.label }}</button>
                  <span v-else-if="row.result?.version" class="small mono">{{ row.result.version }}</span>
                  <span v-else class="small muted">—</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-if="selectedRow" class="row-override panel">
          <div class="override-head">
            <div><b><TermHelp term="单行覆盖" /> · {{ selectedRow.asset?.name }}</b><small class="muted">仅影响此行；模板切换不会清空覆盖，也不会恢复已排除项。</small></div>
            <span v-if="selectedRow.precheck?.effective?.config_hash" class="mono small muted" :title="selectedRow.precheck.effective.config_hash">#{{ String(selectedRow.precheck.effective.config_hash).slice(0, 10) }}</span>
          </div>
          <div class="override-grid">
            <label><span><TermHelp term="骨架模板" /></span><select v-model="rowRig" :disabled="busy"><option value="">跟随批次模板</option><option v-for="item in templates" :key="String(item.id)" :value="String(item.id)">{{ item.name }}</option></select></label>
            <label><span>右手装备</span><select v-model="rowRight" :disabled="busy"><option value="">无</option><option v-for="item in equipmentLibrary.filter((x) => x.allowed_slots?.includes('hand.R'))" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
            <label><span>左手装备</span><select v-model="rowLeft" :disabled="busy"><option value="">无</option><option v-for="item in equipmentLibrary.filter((x) => x.allowed_slots?.includes('hand.L'))" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
            <button class="btn btn-primary" type="button" :disabled="busy" @click="saveRowOverride(frozen)">
              <Icon name="lock" :size="14" /> {{ frozen ? '创建单行复检快照' : '锁定并保存本行覆盖' }}
            </button>
          </div>
          <div v-if="actionsLibrary.length" class="override-actions">
            <span class="small muted">本行动作：</span>
            <label v-for="action in actionsLibrary" :key="String(action.id)" class="chip-check">
              <input type="checkbox" :value="String(action.id)" v-model="rowActions" :disabled="busy" /> {{ action.name }}
            </label>
          </div>
        </div>

        <div class="batch-bottom panel">
          <div class="batch-exception">
            <div><b>异常处理</b><small>{{ skipBlocked ? '仅派发就绪行，待处理项保留在表中' : '存在待处理项时阻止派发整个批次' }}</small></div>
            <ToggleSwitch v-model="skipBlocked" :disabled="busy || frozen" @update:model-value="applyOptions" />
          </div>
          <div class="batch-counts">
            <span>已选 <b>{{ counts.selected }}</b></span>
            <span>就绪 <b class="ok-text">{{ counts.ready }}</b></span>
            <span>待处理 <b class="warn-text">{{ counts.pending }}</b></span>
            <span>旁路/无需变更 <b>{{ counts.not_applicable }}</b></span>
            <span>已排除 <b>{{ counts.excluded }}</b></span>
          </div>
        </div>
      </section>

      <aside class="batch-steps panel">
        <div class="step-card">
          <div class="step-head"><input v-model="stepRig" type="checkbox" :disabled="busy || frozen" @change="applyOptions" /><b><span class="mono">01</span> 批量绑骨</b><span class="spacer" /><Icon name="bone" :size="15" /></div>
          <select v-model="templateId" :disabled="busy || frozen || !stepRig" @change="applyOptions">
            <option v-for="item in templates" :key="String(item.id)" :value="String(item.id)">{{ item.name }} · {{ item.version }}</option>
          </select>
          <label class="small muted check-line"><input v-model="keepValidRigs" type="checkbox" :disabled="busy || frozen || !stepRig" @change="applyOptions" /> 保留已有合格骨架</label>
        </div>

        <div class="step-card">
          <div class="step-head"><input v-model="stepEquip" type="checkbox" :disabled="busy || frozen" @change="applyOptions" /><b><span class="mono">02</span> 批量装配</b><span class="spacer" /><Icon name="shield" :size="15" /></div>
          <label class="step-select"><span>右手默认</span><select v-model="rightDefault" :disabled="busy || frozen || !stepEquip" @change="applyOptions"><option value="">无</option><option v-for="item in equipmentLibrary.filter((x) => x.allowed_slots?.includes('hand.R'))" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
          <label class="step-select"><span>左手默认</span><select v-model="leftDefault" :disabled="busy || frozen || !stepEquip" @change="applyOptions"><option value="">无</option><option v-for="item in equipmentLibrary.filter((x) => x.allowed_slots?.includes('hand.L'))" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
          <div class="required-slot-row">
            <span class="small muted">必需挂点</span>
            <label v-for="slot in ['hand.R', 'hand.L']" :key="slot" class="chip-check"><input type="checkbox" :checked="requiredSlots.includes(slot)" :disabled="busy || frozen || !stepEquip" @change="toggleRequiredSlot(slot)" /> {{ slot === 'hand.R' ? '右手' : '左手' }}</label>
          </div>
        </div>

        <div class="step-card action-card">
          <div class="step-head"><input v-model="stepAction" type="checkbox" :disabled="busy || frozen" @change="applyOptions" /><b><span class="mono">03</span> 批量动作</b><span class="spacer" /><Icon name="animation" :size="15" /></div>
          <div class="action-chip-grid">
            <button v-for="action in actionsLibrary" :key="String(action.id)" type="button" class="action-chip" :class="{ active: selectedActions.includes(String(action.id)) }" :disabled="busy || frozen || !stepAction" @click="toggleAction(String(action.id))">{{ action.name }}</button>
          </div>
          <select v-model="actionPolicy" :disabled="busy || frozen || !stepAction" @change="applyOptions">
            <option value="only_missing">仅补缺少片段（保护手工片段）</option>
            <option value="keep">保留同名片段</option>
            <option value="replace">明确替换所选片段</option>
          </select>
          <div v-if="stepAction && !selectedActions.length" class="small warn-text">未选择动作时，该行会标记为待处理。</div>
        </div>

        <div class="batch-step-footer">
          <button class="btn btn-wide" type="button" :disabled="busy || !canPreview" @click="runBatch(true)"><Icon name="play" :size="14" /> 预览首个角色</button>
          <button class="btn btn-primary btn-lg btn-wide" type="button" :disabled="busy || !canExecute" :title="counts.ready === 0 && firstBlockedRow ? rowIssue(firstBlockedRow) : ''" @click="runBatch(false)"><Icon name="batch" :size="15" /> {{ executeLabel }}</button>
          <div v-if="firstBlockedRow" class="small warn-text" :title="rowIssue(firstBlockedRow)">待处理：{{ rowIssue(firstBlockedRow) }} <button v-if="firstBlockedRecovery" class="link-button" type="button" @click="openRecovery(firstBlockedRow)">{{ firstBlockedRecovery.label }}</button></div>
          <div class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>{{ frozen ? '执行已开始，快照冻结；修改请创建新一轮或单行复检。' : '只有勾选步骤会执行；依赖只会检查，不会偷偷补跑。' }}</span></div>
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.batch-page { height: calc(100vh - 108px); min-height: 610px; display: flex; flex-direction: column; gap: 10px; padding: 12px 16px 14px; }
.batch-title-row { display: flex; align-items: center; gap: 10px; min-height: 32px; }
.batch-title-row h1 { margin: 0; font-size: 24px; line-height: 1.2; }
.batch-error { flex: none; justify-content: space-between; }
.batch-empty { flex: 1; }
.batch-layout { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(0, 1fr) 326px; gap: 12px; }
.batch-center { min-width: 0; min-height: 0; display: flex; flex-direction: column; gap: 9px; }
.batch-toolbar { display: flex; align-items: center; gap: 7px; min-height: 30px; }
.batch-table-wrap { flex: 1; min-height: 170px; overflow: auto; }
.batch-table { min-width: 850px; }
.batch-table tbody tr { cursor: pointer; }
.batch-table tbody tr.excluded { opacity: .58; }
.batch-asset { display: flex; align-items: center; gap: 8px; min-width: 180px; max-width: 100%; }
.batch-asset > div { min-width: 0; display: flex; flex-direction: column; gap: 1px; }
.batch-asset b { max-width: 260px; font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.batch-asset small { font-size: 10px; color: var(--text-muted); }
.batch-thumb { width: 35px; height: 32px; display: inline-flex; align-items: center; justify-content: center; border-radius: 5px; background: var(--raised); color: var(--accent); flex: none; }
.link-button { border: 0; background: transparent; color: var(--accent); cursor: pointer; font: inherit; text-decoration: underline; }
.row-reason { max-width: 290px; margin-top: 3px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.row-override { flex: none; padding: 10px 12px; display: flex; flex-direction: column; gap: 8px; }
.override-head { display: flex; justify-content: space-between; align-items: center; gap: 9px; }
.override-head > div { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.override-head b { max-width: 100%; font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.override-head small { font-size: 11px; }
.override-grid { display: grid; grid-template-columns: repeat(3, minmax(120px, 1fr)) auto; gap: 8px; align-items: end; }
.override-grid label, .step-select { display: flex; flex-direction: column; gap: 4px; font-size: 11px; color: var(--text-muted); }
.override-grid select, .step-select select { width: 100%; height: 30px; }
.override-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.chip-check { display: inline-flex; align-items: center; gap: 4px; font-size: 11.5px; color: var(--text-secondary); white-space: nowrap; }
.check-line { display: flex; align-items: center; gap: 6px; }
.required-slot-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.batch-bottom { flex: none; padding: 10px 14px; display: flex; flex-direction: column; gap: 8px; }
.batch-exception { display: flex; align-items: center; gap: 10px; }
.batch-exception > div { flex: 1; display: flex; flex-direction: column; gap: 2px; }
.batch-exception b { font-size: 13px; }
.batch-exception small { color: var(--text-muted); font-size: 11px; }
.batch-counts { display: flex; align-items: center; justify-content: space-around; gap: 8px; padding: 7px 4px 2px; border-top: 1px solid var(--stroke-soft); font-size: 12px; color: var(--text-secondary); flex-wrap: wrap; }
.batch-counts b { font-size: 16px; margin: 0 2px; color: var(--text); }
.ok-text { color: var(--accent) !important; }
.warn-text { color: var(--warning) !important; }
.batch-steps { min-height: 0; display: flex; flex-direction: column; gap: 8px; overflow: auto; }
.step-card { padding: 10px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--panel); display: flex; flex-direction: column; gap: 8px; flex: none; }
.step-head { display: flex; align-items: center; gap: 7px; font-size: 13px; }
.step-head b { flex: 1; }
.step-head .mono { color: var(--accent); margin-right: 4px; }
.step-card select { width: 100%; }
.action-card { min-height: 150px; }
.action-chip-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.action-chip { padding: 6px 8px; border-radius: 4px; background: var(--input-bg); border: 1px solid var(--stroke-soft); color: var(--text-muted); font-size: 11.5px; text-align: center; }
.action-chip.active { border-color: var(--accent); color: var(--accent); background: rgba(97, 234, 195, .08); }
.action-chip:disabled { opacity: .55; }
.batch-step-footer { margin-top: auto; padding: 10px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--panel); display: flex; flex-direction: column; gap: 8px; flex: none; }
.compact-banner { padding: 8px 9px; font-size: 11px; }
.mini-empty { min-height: 160px; }
@media (max-width: 1100px) { .batch-layout { grid-template-columns: minmax(0, 1fr) 285px; } .override-grid { grid-template-columns: repeat(2, 1fr); } }
@media (max-width: 900px) {
  .override-grid { grid-template-columns: 1fr; }
  .batch-page { height: auto; min-height: 0; padding: 8px; overflow-x: hidden; }
  .batch-title-row { flex-wrap: wrap; }
  .batch-layout { grid-template-columns: minmax(0, 1fr); }
  .batch-center, .batch-steps { min-width: 0; }
  .batch-table-wrap { max-height: 360px; }
  .batch-steps { display: flex; }
  .batch-bottom { flex-wrap: wrap; }
  .batch-counts { flex-wrap: wrap; gap: 6px 12px; }
  .batch-exception { flex-wrap: wrap; }
}
</style>
