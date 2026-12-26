<script setup lang="ts">
import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError, apiBlob, apiRequest, isAbortError, uploadBinary } from '../api'
import Icon from '../components/Icon.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { loadAsset, loadAssets, openAssetTab, pushToast, selectAsset, setStatusLeft, store } from '../store'

interface LiveGate {
  gate_env?: string
  gate_open?: boolean
  stop_switch?: boolean
  credentials_present?: Record<string, boolean>
  missing_credentials?: string[]
  transport_enabled?: boolean
  supported_live_upload_modes?: string[]
  available?: boolean
  reason_code?: string
  reason?: string
}
interface CostSnapshot {
  billing_mode?: string
  billable?: boolean
  currency?: string | null
  estimated_amount?: number | null
  maximum?: number | null
  forbidden_options?: string[]
  note?: string
}
interface ProviderCapability {
  id: string
  label: string
  provider: string
  endpoint_id?: string
  api_base?: string
  min_images: number
  max_images: number
  prompt_limit: number
  prompt_required?: boolean
  supports_pose?: boolean
  fixed?: Record<string, any>
  result_path?: string
  live_env_keys?: string[]
  credential_presence?: Record<string, boolean>
  live_available: boolean
  live_gate?: LiveGate
  live_block_reason?: string
  live_supported?: boolean
  live_upload_mode?: string
  live_validation?: string
  modes?: string[]
  note?: string
}
interface ProvidersResponse {
  schema_version: number
  contract_sha256: string
  default_mode: string
  paid_operation: string
  auto_resubmit: boolean
  paid_cloud_enabled: boolean
  live_gate_env: string
  providers: ProviderCapability[]
  policy: Record<string, any>
}
interface ReferenceImage {
  id: string
  position: number
  view_label?: string
  mime: string
  bytes: number
  width?: number
  height?: number
  sha256: string
  url: string
  source_kind?: 'url' | 'upload'
  source_host?: string | null
}
interface GenerationGroup {
  id: string
  name: string
  model_id: string
  prompt: string
  pose_enabled: boolean
  selected: boolean
  target_kind: string
  revision: number
  references: ReferenceImage[]
}
interface PreviewBlock { code: string; message: string }
interface PreviewGroup {
  group_id: string
  group_name: string
  model_id: string
  provider?: string
  provider_label?: string
  ok: boolean
  blockers: PreviewBlock[]
  image_count: number
  prompt_chars: number
  pose_enabled: boolean
  images: Array<{ sha256: string; position: number; view_label?: string }>
  request_fingerprint?: string
  mode?: string
  gate?: LiveGate | null
  cost?: CostSnapshot | null
  snapshot?: Record<string, any> | null
  endpoint_id?: string | null
  api_base?: string | null
  endpoint_url?: string | null
  provider_contract_sha256?: string | null
}
interface ConfirmationSnapshot {
  schema_version?: number
  mode?: string
  complete?: boolean
  request_fingerprint?: string
  gate?: {
    required?: boolean
    available?: boolean
    groups?: LiveGate[]
  } | LiveGate
  snapshots?: Array<Record<string, any>>
}
interface PreviewResponse {
  contract_version: number
  contract_sha256: string
  default_mode: string
  preview_hash: string
  groups: PreviewGroup[]
  selected_group_count: number
  ready_group_count: number
  blocked_group_count: number
  total_images: number
  output_count: number
  can_submit: boolean
  blocked_groups: PreviewGroup[]
  mode?: string
  confirmation_ready?: boolean
  confirmation_snapshot?: ConfirmationSnapshot
  confirmation_fingerprint?: string
  live_gate_available?: boolean
  prompt_and_draft_preserved?: boolean
}
interface ConfirmationResponse {
  confirmation_nonce: string
  confirmation_fingerprint: string
  expires_at: string
  expires_in_seconds?: number
  mode: string
  idempotency_key: string
  manifest_hash: string
  preview_hash?: string
  group_ids?: string[]
  gate?: LiveGate
  snapshot?: ConfirmationSnapshot
}
interface GenerationItem {
  id: string
  batch_id: string
  group_name_snapshot: string
  model_id: string
  provider: string
  display_state: string
  submit_state: string
  remote_state: string
  download_state: string
  quality_state: string
  asset_id?: string | null
  version?: string | null
  error_code?: string | null
  safe_error_message?: string | null
  dispatch_attempt?: number
}
interface GenerationBatch {
  id: string
  mode: string
  state_counts: Record<string, number>
  items: GenerationItem[]
}
interface ImportFailure {
  fileName: string
  groupName: string
  message: string
}
interface ImportReport {
  kind: 'import' | 'split' | 'merge' | 'slice'
  title: string
  succeeded: number
  failed: number
  groupsCreated: number
  failures: ImportFailure[]
}
interface ImportPlannedFile {
  file: File
  viewLabel: string
  baseName: string
  directoryKey: string
  directoryLeaf: string
}
interface StemToken {
  text: string
  lower: string
  start: number
  end: number
}
interface ImportBucket {
  key: string
  name: string
  useActiveGroup: boolean
  items: ImportPlannedFile[]
}
interface SheetSlice {
  id: string
  row: number
  column: number
  label: string
  blob: Blob
  url: string
  width: number
  height: number
  uploaded: boolean
}
interface OperationProgress {
  active: boolean
  label: string
  current: number
  total: number
  name: string
}
interface TransferOutcome {
  moved: number
  copiedOnly: number
  failures: ImportFailure[]
}

const router = useRouter()
const loading = ref(false)
const busy = ref(false)
const uploading = ref(false)
const errorText = ref('')
const providersData = ref<ProvidersResponse | null>(null)
const providersLoading = ref(false)
const providersLoaded = ref(false)
const providersError = ref('')
const groups = ref<GenerationGroup[]>([])
const groupsLoaded = ref(false)
const groupsError = ref('')
const activeGroupId = ref('')
const preview = ref<PreviewResponse | null>(null)
const previewBusy = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const directoryInput = ref<HTMLInputElement | null>(null)
const sheetFileInput = ref<HTMLInputElement | null>(null)
const refUrls = reactive<Record<string, string>>({})
const confirmOpen = ref(false)
const confirmPreview = ref<PreviewResponse | null>(null)
const livePreview = ref<PreviewResponse | null>(null)
const modePreviewBusy = ref(false)
const modePreviewError = ref('')
const liveConfirmation = ref<ConfirmationResponse | null>(null)
const confirmationRemaining = ref<number | null>(null)
const confirmationError = ref('')
const livePreviewStale = ref(false)
const idempotencyKey = ref('')
const selectedMode = ref<'simulated' | 'live'>('simulated')
const liveAck = ref(false)
const submitting = ref(false)
const itemActionBusy = reactive<Record<string, boolean>>({})
const referenceUrlOpen = ref(false)
const referenceUrl = ref('')
const referenceUrlLabel = ref('')
const referenceUrlBusy = ref(false)
const referenceUrlError = ref('')
const lastBatch = ref<GenerationBatch | null>(null)
const batchMessage = ref('')
const importReport = ref<ImportReport | null>(null)
const operationProgress = ref<OperationProgress>({ active: false, label: '', current: 0, total: 0, name: '' })
const selectedRefIds = ref<string[]>([])
const splitGroupName = ref('')
const mergeTargetId = ref('')
const transferBusy = ref(false)
const sheetOpen = ref(false)
const sheetRows = ref<number | string>(2)
const sheetCols = ref<number | string>(2)
const sheetUseRefId = ref('')
const sheetRemoveOriginalRef = ref(true)
const sheetFileName = ref('')
const sheetImageWidth = ref(0)
const sheetImageHeight = ref(0)
const sheetSourceLoading = ref(false)
const sheetPreviewBusy = ref(false)
const sheetPreviewError = ref('')
const sheetUploading = ref(false)
const sheetUploadError = ref('')
const sheetSlices = ref<SheetSlice[]>([])
const sheetFailures = ref<ImportFailure[]>([])
const sheetPreviewSignature = ref('')
let pollTimer: number | null = null
let confirmationTimer: number | null = null
let pollSequence = 0
let providersRequestSequence = 0
let groupsRequestSequence = 0
let providersAbortController: AbortController | null = null
let groupsAbortController: AbortController | null = null
let sheetPreviewTimer: number | null = null
let sheetGenerationSeq = 0
let sheetSourceImage: HTMLImageElement | null = null
let componentActive = false
let componentMounted = false
let visibilityAttached = false
let refUrlEpoch = 0
let refUrlSerial = 0
let groupsRefreshPending = false
let providersRefreshPending = false
const pendingRefUrlTokens = new Map<string, number>()
const patchRequestSequences = new Map<string, number>()
const patchControllers = new Map<string, AbortController>()
const persistedGroups = new Map<string, GenerationGroup>()

const providers = computed(() => providersData.value?.providers ?? [])
const providersReady = computed(() => providersLoaded.value && !providersLoading.value && !providersError.value && providers.value.length > 0)
const groupsReady = computed(() => groupsLoaded.value && !loading.value && !groupsError.value)
const generationReady = computed(() => providersReady.value && groupsReady.value)
const activeGroup = computed(() => groups.value.find((group) => group.id === activeGroupId.value) || null)
const activeProvider = computed(() => providers.value.find((provider) => provider.id === activeGroup.value?.model_id) || providers.value[0] || null)
const selectedGroups = computed(() => groups.value.filter((group) => group.selected))
const totalSelectedImages = computed(() => selectedGroups.value.reduce((sum, group) => sum + group.references.length, 0))
const selectedGroupIds = computed(() => selectedGroups.value.map((group) => group.id))
const activePreviewGroup = computed(() => preview.value?.groups.find((group) => group.group_id === activeGroupId.value) || null)
const canLiveMode = computed(() => providers.value.some((provider) => provider.live_available))
const uploadBusy = computed(() => uploading.value || sheetUploading.value || referenceUrlBusy.value)
const actionBusy = computed(() => busy.value || uploading.value || transferBusy.value || sheetUploading.value || referenceUrlBusy.value || previewBusy.value || modePreviewBusy.value || submitting.value || loading.value || !generationReady.value)
const confirmDisplayPreview = computed<PreviewResponse | null>(() => selectedMode.value === 'live' ? livePreview.value : confirmPreview.value)
const confirmGate = computed<LiveGate | null>(() => {
  const preview = confirmDisplayPreview.value
  if (!preview || selectedMode.value !== 'live') return null
  const groups = preview.groups.map((group) => group.gate).filter((gate): gate is LiveGate => Boolean(gate))
  return groups.find((gate) => gate.available === false) || groups[0] || null
})
const confirmGateReasonCode = computed(() => {
  const gate = confirmGate.value
  if (gate?.reason_code) return gate.reason_code
  const preview = confirmDisplayPreview.value
  if (!preview) return ''
  return preview.live_gate_available === false ? 'blocked' : 'available'
})
const confirmCost = computed<CostSnapshot | null>(() => {
  const preview = confirmDisplayPreview.value
  if (!preview) return null
  return preview.groups.map((group) => group.cost).find((cost): cost is CostSnapshot => Boolean(cost)) || null
})
const canSubmitConfirmation = computed(() => {
  const preview = confirmDisplayPreview.value
  if (!preview || !preview.can_submit || modePreviewBusy.value || actionBusy.value) return false
  if (selectedMode.value !== 'live') return true
  if (!liveAck.value || livePreviewStale.value || Boolean(modePreviewError.value)) return false
  return preview.live_gate_available !== false && preview.confirmation_ready !== false
})
const selectedReferences = computed(() => {
  const selected = new Set(selectedRefIds.value)
  return activeGroup.value?.references.filter((ref) => selected.has(ref.id)) ?? []
})
const allReferencesSelected = computed(() => Boolean(activeGroup.value?.references.length) && selectedReferences.value.length === activeGroup.value?.references.length)
const mergeTargetGroups = computed(() => groups.value.filter((group) => group.id !== activeGroupId.value))
const operationProgressLabel = computed(() => {
  const progress = operationProgress.value
  if (!progress.active) return ''
  const count = progress.total > 0 ? ` ${progress.current}/${progress.total}` : ''
  const name = progress.name ? ` · ${progress.name}` : ''
  return `${progress.label}${count}${name}`
})
const generationOperationState = computed(() => {
  if (uploadBusy.value) return 'uploading'
  if (transferBusy.value) return 'transferring'
  if (busy.value) return 'saving'
  if (loading.value) return groupsLoaded.value ? 'refreshing' : 'initializing'
  if (!generationReady.value) return providersError.value || groupsError.value ? 'blocked' : 'initializing'
  return 'ready'
})
const generationBusy = computed(() => ['initializing', 'uploading', 'transferring', 'refreshing', 'saving'].includes(generationOperationState.value))
const generationStatusText = computed(() => {
  const state = generationOperationState.value
  if (state === 'uploading') {
    return operationProgress.value.active
      ? `${operationProgressLabel.value} · 上传与分组完成后自动同步`
      : '正在上传参考图、分组并刷新资产组…'
  }
  if (state === 'transferring') {
    return operationProgress.value.active
      ? `${operationProgressLabel.value} · 完成后同步资产组`
      : '正在拆分或合并参考图并刷新资产组…'
  }
  if (state === 'saving') return '正在保存资产组变更并刷新列表…'
  if (state === 'refreshing') return '正在刷新资产组与参考图引用…'
  if (state === 'initializing') {
    const pending: string[] = []
    if (providersLoading.value || !providersLoaded.value) pending.push('Provider')
    if (loading.value || !groupsLoaded.value) pending.push('资产组')
    return `正在初始化${pending.length ? ` ${pending.join(' 与 ')}` : '生成配置'}…`
  }
  if (state === 'blocked') {
    if (providersError.value) return `Provider 初始化失败：${providersError.value}`
    if (groupsError.value) return `资产组初始化失败：${groupsError.value}`
    return '生成配置尚未就绪，相关操作已禁用'
  }
  if (importReport.value) return `${importReport.value.title} · 已同步`
  return 'Provider 与资产组已同步，界面可操作'
})
const expectedSliceCount = computed(() => {
  const rows = parseGridNumber(sheetRows.value)
  const cols = parseGridNumber(sheetCols.value)
  return rows !== null && cols !== null && rows > 0 && cols > 0 ? rows * cols : null
})
const canConfirmSheet = computed(() => Boolean(
  sheetSlices.value.length
  && sheetSlices.value.some((slice) => !slice.uploaded)
  && sheetPreviewSignature.value === sheetSourceSignature()
  && !sheetPreviewBusy.value
  && !sheetSourceLoading.value
  && !sheetPreviewError.value
  && !actionBusy.value,
))
const sheetLocked = computed(() => sheetUploading.value || sheetSlices.value.some((slice) => slice.uploaded))
const displayReferenceSlots = computed(() => {
  const refs = activeGroup.value?.references ?? []
  return refs.length < 4 ? [...refs, ...Array.from({ length: 4 - refs.length }, () => null)] : refs
})

function providerById(id: string | undefined): ProviderCapability | null {
  return providers.value.find((provider) => provider.id === id) || null
}

const VIEW_MARKER_LABELS: Record<string, string> = {
  front: '正面',
  frontview: '正面',
  back: '背面',
  backview: '背面',
  rear: '背面',
  rearview: '背面',
  left: '左侧',
  leftview: '左侧',
  right: '右侧',
  rightview: '右侧',
  side: '侧面',
  sideview: '侧面',
  top: '顶部',
  topview: '顶部',
  bottom: '底部',
  bottomview: '底部',
}
const CHINESE_VIEW_MARKERS = ([
  ['左侧视图', '左侧'], ['右侧视图', '右侧'], ['正视图', '正面'], ['背视图', '背面'],
  ['侧视图', '侧面'], ['前视图', '正面'], ['后视图', '背面'], ['顶视图', '顶部'],
  ['底视图', '底部'], ['俯视图', '顶部'], ['仰视图', '底部'],
  ['左前视图', '左前'], ['右前视图', '右前'], ['左后视图', '左后'], ['右后视图', '右后'],
  ['正面', '正面'], ['背面', '背面'], ['侧面', '侧面'], ['左侧', '左侧'], ['右侧', '右侧'],
  ['顶部', '顶部'], ['底部', '底部'], ['左前', '左前'], ['右前', '右前'], ['左后', '左后'], ['右后', '右后'],
  ['正', '正面'], ['前', '正面'], ['侧', '侧面'], ['背', '背面'], ['后', '背面'],
  ['左', '左侧'], ['右', '右侧'], ['顶', '顶部'], ['底', '底部'],
] as Array<[string, string]>).sort((left, right) => right[0].length - left[0].length)

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

interface GenerationErrorInfo {
  code: string
  message: string
  details: Record<string, any> | null
}

function generationErrorInfo(error: unknown): GenerationErrorInfo {
  if (error instanceof ApiError && error.payload && typeof error.payload === 'object') {
    const detail = (error.payload as Record<string, any>).detail
    if (detail && typeof detail === 'object') {
      const details = detail.details && typeof detail.details === 'object' ? detail.details as Record<string, any> : null
      return {
        code: typeof detail.code === 'string' ? detail.code : '',
        message: typeof detail.message === 'string' ? detail.message : error.message,
        details,
      }
    }
    if (typeof detail === 'string') return { code: '', message: detail, details: null }
  }
  return { code: error instanceof ApiError && error.status ? `http_${error.status}` : '', message: errorMessage(error), details: null }
}

function formatGenerationError(error: unknown): string {
  const info = generationErrorInfo(error)
  const changed = Array.isArray(info.details?.changed_fields)
    ? `（变更字段：${info.details?.changed_fields.join('、')}）`
    : ''
  const changedFields = Array.isArray(info.details?.fields) && info.details.fields.length
    ? `（绑定字段：${info.details.fields.join('、')}）`
    : ''
  const gateList = Array.isArray(info.details?.gate) ? info.details.gate : []
  const gateReason = gateList.find((gate: any) => gate && gate.available === false)?.reason || ''
  const gateText = gateReason ? `（${gateReason}）` : ''
  return `${info.code ? `[${info.code}] ` : ''}${info.message}${changed}${changedFields}${gateText}`
}

function formatAmount(value: number | null | undefined, currency?: string | null): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '未提供'
  return `${currency ? `${currency} ` : ''}${value.toFixed(2)}`
}

function formatExpiry(value?: string | null): string {
  if (!value) return '未提供'
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleTimeString()
}

function isSupportedImageFile(file: File): boolean {
  return file.type === 'image/png'
    || file.type === 'image/jpeg'
    || file.type === 'image/webp'
    || /\.(?:png|jpe?g|webp)$/i.test(file.name)
}

function extensionForMime(mime: string): string {
  if (mime === 'image/jpeg') return 'jpg'
  if (mime === 'image/webp') return 'webp'
  return 'png'
}

function safeFileStem(value: string, fallback = 'reference'): string {
  const cleaned = value.trim().replace(/[\\/:*?"<>|\s]+/g, '_').replace(/^_+|_+$/g, '')
  return (cleaned || fallback).slice(0, 48)
}

function normalizeGroupKey(value: string): string {
  return value.trim().toLowerCase().replace(/[_-]+/g, ' ').replace(/\s+/g, ' ')
}

function normalizeGroupName(value: string): string {
  return value.trim().replace(/\s+/g, ' ').slice(0, 120)
}

function parsePureSequence(token: string): number | null {
  if (!/^\d{1,4}$/.test(token)) return null
  const value = Number(token)
  return Number.isSafeInteger(value) && value > 0 ? value : null
}

function splitCamelParts(chunk: string): string[] {
  const parts: string[] = []
  let start = 0
  for (let index = 1; index < chunk.length; index += 1) {
    const previous = chunk[index - 1]
    const current = chunk[index]
    const next = chunk[index + 1]
    const lowerToUpper = /[a-z0-9]/.test(previous) && /[A-Z]/.test(current)
    const acronymBoundary = /[A-Z]/.test(previous) && /[A-Z]/.test(current) && Boolean(next && /[a-z]/.test(next))
    if (lowerToUpper || acronymBoundary) {
      parts.push(chunk.slice(start, index))
      start = index
    }
  }
  parts.push(chunk.slice(start))
  return parts.filter(Boolean)
}

function splitStemTokens(stem: string): StemToken[] {
  const tokens: StemToken[] = []
  const chunkPattern = /[^\s._\-()\[\]（）【】]+/g
  let match: RegExpExecArray | null
  while ((match = chunkPattern.exec(stem)) !== null) {
    const chunk = match[0]
    let offset = match.index
    for (const part of splitCamelParts(chunk)) {
      tokens.push({ text: part, lower: part.toLowerCase(), start: offset, end: offset + part.length })
      offset += part.length
    }
  }
  return tokens
}

function keepTokenRest(token: StemToken, rest: string): void {
  if (token.text.toLowerCase().startsWith(rest.toLowerCase())) {
    token.text = token.text.slice(0, rest.length)
    token.end = token.start + token.text.length
  } else {
    token.text = token.text.slice(token.text.length - rest.length)
    token.start = token.end - token.text.length
  }
  token.lower = token.text.toLowerCase()
}

function parseViewMarkerToken(rawToken: string): { label: string; rest: string; sequence?: number } | null {
  const token = rawToken.trim()
  if (!token) return null
  const lower = token.toLowerCase()
  const exact = VIEW_MARKER_LABELS[lower]
  if (exact) return { label: exact, rest: '' }
  const englishWithNumber = lower.match(/^(frontview|backview|rearview|leftview|rightview|sideview|topview|bottomview|front|back|rear|left|right|side|top|bottom)(\d+)$/)
  if (englishWithNumber) {
    const label = VIEW_MARKER_LABELS[englishWithNumber[1]]
    const sequence = parsePureSequence(englishWithNumber[2])
    return { label, rest: '', sequence: sequence ?? undefined }
  }
  const chineseWithNumber = token.match(/^(.+?)(\d+)$/)
  if (chineseWithNumber) {
    const inner = parseViewMarkerToken(chineseWithNumber[1])
    if (inner && inner.sequence === undefined) {
      const sequence = parsePureSequence(chineseWithNumber[2])
      return { ...inner, sequence: sequence ?? undefined }
    }
  }
  for (const [marker, label] of CHINESE_VIEW_MARKERS) {
    if (lower === marker) return { label, rest: '' }
    if (lower.endsWith(marker) && lower.length > marker.length) {
      return { label, rest: token.slice(0, token.length - marker.length) }
    }
    if (lower.startsWith(marker) && lower.length > marker.length) {
      return { label, rest: token.slice(marker.length) }
    }
  }
  return null
}

function parseAttachedSequenceToken(token: string): { rest: string; sequence: number } | null {
  const match = token.match(/^([A-Za-z\u3400-\u9fff]{2,})(\d{1,4})$/)
  if (!match) return null
  const rest = match[1]
  if (/(?:v|ver|rev)$/i.test(rest)) return null
  const sequence = parsePureSequence(match[2])
  if (sequence === null) return null
  return { rest, sequence }
}

function parseViewName(filename: string): { baseName: string; viewLabel: string } {
  const stem = filename.replace(/\.[^.]+$/, '').trim()
  const baseTokens = splitStemTokens(stem)
  if (!baseTokens.length) return { baseName: '', viewLabel: '' }
  const leftMarkers: string[] = []
  const rightMarkers: string[] = []
  let leftSequence: number | undefined
  let rightSequence: number | undefined

  while (baseTokens.length) {
    const token = baseTokens[baseTokens.length - 1]
    const pureSequence = parsePureSequence(token.text)
    if (pureSequence !== null) {
      if (rightSequence === undefined) rightSequence = pureSequence
      baseTokens.pop()
      continue
    }
    const marker = parseViewMarkerToken(token.text)
    if (marker) {
      if (rightSequence === undefined && marker.sequence !== undefined) rightSequence = marker.sequence
      rightMarkers.unshift(marker.label)
      if (marker.rest) {
        keepTokenRest(token, marker.rest)
        break
      }
      baseTokens.pop()
      continue
    }
    const attachedSequence = parseAttachedSequenceToken(token.text)
    if (attachedSequence) {
      if (rightSequence === undefined) rightSequence = attachedSequence.sequence
      keepTokenRest(token, attachedSequence.rest)
      break
    }
    break
  }

  while (baseTokens.length) {
    const token = baseTokens[0]
    const pureSequence = parsePureSequence(token.text)
    if (pureSequence !== null) {
      if (leftSequence === undefined) leftSequence = pureSequence
      baseTokens.shift()
      continue
    }
    const marker = parseViewMarkerToken(token.text)
    if (!marker) break
    if (leftSequence === undefined && marker.sequence !== undefined) leftSequence = marker.sequence
    leftMarkers.push(marker.label)
    if (marker.rest) {
      keepTokenRest(token, marker.rest)
      break
    }
    baseTokens.shift()
  }

  const labels = [...new Set([...leftMarkers, ...rightMarkers])]
  const sequence = rightSequence ?? leftSequence
  const baseName = baseTokens.length
    ? stem.slice(baseTokens[0].start, baseTokens[baseTokens.length - 1].end).trim()
    : ''
  let viewLabel = labels.join('·')
  if (sequence !== undefined) viewLabel = viewLabel ? `${viewLabel} ${sequence}` : `视图 ${sequence}`
  return { baseName, viewLabel }
}

function parseGridNumber(value: number | string): number | null {
  const raw = typeof value === 'string' ? value.trim() : value
  if (raw === '' || raw === null || raw === undefined) return null
  const parsed = typeof raw === 'number' ? raw : Number(raw)
  return Number.isFinite(parsed) && Number.isInteger(parsed) ? parsed : null
}

function validateSheetGrid(): { rows: number | null; cols: number | null; error: string } {
  const rowsError = gridDimensionError(sheetRows.value, '行数')
  if (rowsError) return { rows: null, cols: null, error: rowsError }
  const colsError = gridDimensionError(sheetCols.value, '列数')
  if (colsError) return { rows: null, cols: null, error: colsError }
  const rows = parseGridNumber(sheetRows.value) as number
  const cols = parseGridNumber(sheetCols.value) as number
  if (sheetImageHeight.value > 0 && rows > sheetImageHeight.value) {
    return { rows, cols, error: `行数超过拼版图高度（${sheetImageHeight.value} 像素），无法切分` }
  }
  if (sheetImageWidth.value > 0 && cols > sheetImageWidth.value) {
    return { rows, cols, error: `列数超过拼版图宽度（${sheetImageWidth.value} 像素），无法切分` }
  }
  if (rows * cols > 256) return { rows, cols, error: '切片总数不能超过 256 个，请减少行列数' }
  if (!sheetSourceImage) return { rows, cols, error: '请选择一张拼版图' }
  return { rows, cols, error: '' }
}

function gridDimensionError(value: number | string, label: string): string | null {
  const raw = typeof value === 'string' ? value.trim() : value
  if (raw === '' || raw === null || raw === undefined) return `请填写${label}`
  const parsed = typeof raw === 'number' ? raw : Number(raw)
  if (!Number.isFinite(parsed) || !Number.isInteger(parsed)) return `${label}必须为整数`
  if (parsed < 1) return `${label}必须大于等于 1`
  if (parsed > 256) return `${label}不能超过 256`
  return null
}

function sheetSourceSignature(): string {
  return `${sheetRows.value}|${sheetCols.value}|${sheetUseRefId.value}|${sheetFileName.value}|${sheetImageWidth.value}x${sheetImageHeight.value}`
}

function referenceFilename(ref: ReferenceImage): string {
  const label = ref.view_label?.trim() || `参考图_${ref.id.slice(-6)}`
  return `${safeFileStem(label)}.${extensionForMime(ref.mime)}`
}

function nextReferenceLabel(existingCount: number): string {
  return existingCount === 0 ? '主图' : `视图 ${existingCount + 1}`
}

function revokeRefUrl(id: string): void {
  if (refUrls[id]) {
    URL.revokeObjectURL(refUrls[id])
    delete refUrls[id]
  }
}

function referenceExists(id: string): boolean {
  return groups.value.some((group) => group.references.some((ref) => ref.id === id))
}

async function ensureRefUrl(ref: ReferenceImage): Promise<void> {
  if (!componentMounted || !componentActive || refUrls[ref.id] || pendingRefUrlTokens.has(ref.id)) return
  const epoch = refUrlEpoch
  const token = ++refUrlSerial
  pendingRefUrlTokens.set(ref.id, token)
  try {
    const blob = await apiBlob(ref.url)
    if (!componentMounted || !componentActive || epoch !== refUrlEpoch || refUrls[ref.id] || !referenceExists(ref.id)) return
    refUrls[ref.id] = URL.createObjectURL(blob)
  } catch {
    // Broken thumbnails still leave the reference row actionable/deletable.
  } finally {
    if (pendingRefUrlTokens.get(ref.id) === token) pendingRefUrlTokens.delete(ref.id)
  }
}

function hydrateReferenceUrls(): void {
  if (!componentMounted || !componentActive) return
  for (const group of groups.value) {
    for (const ref of group.references) void ensureRefUrl(ref)
  }
}

function revokeAllRefUrls(): void {
  refUrlEpoch += 1
  pendingRefUrlTokens.clear()
  for (const id of Object.keys(refUrls)) revokeRefUrl(id)
}

async function loadProviders(): Promise<void> {
  if (!componentMounted) return
  const requestSequence = ++providersRequestSequence
  providersAbortController?.abort()
  const controller = new AbortController()
  providersAbortController = controller
  providersLoading.value = true
  providersError.value = ''
  try {
    const response = await apiRequest<ProvidersResponse>('/api/generation/providers', { signal: controller.signal })
    if (!componentMounted || !componentActive || requestSequence !== providersRequestSequence || controller.signal.aborted) {
      if (!componentActive && componentMounted) providersRefreshPending = true
      return
    }
    providersData.value = response
    if (!response.providers?.length) {
      providersLoaded.value = false
      providersError.value = 'Provider 列表为空'
      return
    }
    providersLoaded.value = true
  } catch (error) {
    if (!componentMounted || requestSequence !== providersRequestSequence || controller.signal.aborted || isAbortError(error)) return
    if (!componentActive) {
      providersRefreshPending = true
      return
    }
    const message = errorMessage(error)
    providersLoaded.value = false
    providersError.value = message
    errorText.value = message
  } finally {
    if (requestSequence === providersRequestSequence) {
      providersLoading.value = false
      if (providersAbortController === controller) providersAbortController = null
    }
  }
}

async function loadGroups(preferId?: string): Promise<boolean> {
  if (!componentMounted) return false
  const requestSequence = ++groupsRequestSequence
  groupsAbortController?.abort()
  const controller = new AbortController()
  groupsAbortController = controller
  loading.value = true
  groupsError.value = ''
  errorText.value = ''
  try {
    const list = await apiRequest<GenerationGroup[]>('/api/generation/groups', { signal: controller.signal })
    if (!componentMounted || !componentActive || requestSequence !== groupsRequestSequence || controller.signal.aborted) {
      if (!componentActive && componentMounted) groupsRefreshPending = true
      return false
    }
    groups.value = list
    persistedGroups.clear()
    for (const group of list) persistedGroups.set(group.id, { ...group })
    groupsLoaded.value = true
    groupsError.value = ''
    const liveRefIds = new Set(list.flatMap((group) => group.references.map((ref) => ref.id)))
    for (const id of Object.keys(refUrls)) {
      if (!liveRefIds.has(id)) revokeRefUrl(id)
    }
    selectedRefIds.value = selectedRefIds.value.filter((id) => liveRefIds.has(id))
    if (preferId && list.some((group) => group.id === preferId)) activeGroupId.value = preferId
    else if (!activeGroupId.value || !list.some((group) => group.id === activeGroupId.value)) activeGroupId.value = list[0]?.id || ''
    preview.value = null
    hydrateReferenceUrls()
    return true
  } catch (error) {
    if (!componentMounted || requestSequence !== groupsRequestSequence || controller.signal.aborted || isAbortError(error)) return false
    if (!componentActive) {
      groupsRefreshPending = true
      return false
    }
    const message = errorMessage(error)
    groupsError.value = message
    errorText.value = message
    return false
  } finally {
    if (requestSequence === groupsRequestSequence) {
      loading.value = false
      if (groupsAbortController === controller) groupsAbortController = null
    }
  }
}

function resolveProviderModelId(preferred?: string): string | null {
  if (preferred && providers.value.some((provider) => provider.id === preferred)) return preferred
  return providers.value.find((provider) => provider.id === 'ark_hyper3d')?.id
    || providers.value[0]?.id
    || null
}

function selectActiveGroup(group: GenerationGroup): void {
  if (!generationReady.value || actionBusy.value) return
  activeGroupId.value = group.id
}

function openLibrary(): void {
  if (actionBusy.value) return
  void router.push('/library')
}

async function createGroup(): Promise<void> {
  if (!generationReady.value || actionBusy.value) return
  const modelId = resolveProviderModelId()
  if (!modelId) {
    errorText.value = 'Provider 尚未就绪，无法创建资产组'
    return
  }
  const nextName = `资产组 ${groups.value.length + 1}`
  busy.value = true
  try {
    const group = await apiRequest<GenerationGroup>('/api/generation/groups', {
      method: 'POST',
      body: { name: nextName, model_id: modelId, prompt: '', target_kind: 'static' },
    })
    const refreshed = await loadGroups(group.id)
    if (!componentMounted || !componentActive) return
    if (refreshed) pushToast('已创建参考图分组', 'success')
    else pushToast('分组已创建，但列表刷新失败，请手动刷新', 'warning', 5200)
  } catch (error) {
    if (componentMounted && componentActive) errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    busy.value = false
  }
}

async function deleteActiveGroup(): Promise<void> {
  if (!activeGroup.value || !generationReady.value || actionBusy.value) return
  if (!window.confirm(`删除资产组「${activeGroup.value.name}」及其参考图引用？（不会删除原始文件）`)) return
  busy.value = true
  try {
    await apiRequest(`/api/generation/groups/${encodeURIComponent(activeGroup.value.id)}`, { method: 'DELETE' })
    for (const ref of activeGroup.value.references) revokeRefUrl(ref.id)
    activeGroupId.value = ''
    const refreshed = await loadGroups()
    if (!componentMounted || !componentActive) return
    if (!refreshed) pushToast('分组已删除，但列表刷新失败', 'warning', 5200)
  } catch (error) {
    if (componentMounted && componentActive) errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    busy.value = false
  }
}

function restoreGroupFields(groupId: string, fields: Record<string, any>, baseline: GenerationGroup | undefined): void {
  if (!baseline) return
  const index = groups.value.findIndex((item) => item.id === groupId)
  if (index < 0) return
  const restored: Record<string, any> = { ...groups.value[index] }
  for (const key of Object.keys(fields)) {
    if (key in baseline) restored[key] = (baseline as Record<string, any>)[key]
  }
  groups.value[index] = restored as GenerationGroup
}

async function patchActive(fields: Record<string, any>, showError = true): Promise<boolean> {
  const group = activeGroup.value
  if (!group || !generationReady.value || actionBusy.value) return false
  const groupId = group.id
  const requestSequence = (patchRequestSequences.get(groupId) || 0) + 1
  patchRequestSequences.set(groupId, requestSequence)
  const baseline = persistedGroups.get(groupId)
  patchControllers.get(groupId)?.abort()
  const controller = new AbortController()
  patchControllers.set(groupId, controller)
  try {
    const updated = await apiRequest<GenerationGroup>(`/api/generation/groups/${encodeURIComponent(groupId)}`, {
      method: 'PUT', body: fields, signal: controller.signal,
    })
    if (!componentMounted || !componentActive || controller.signal.aborted || patchRequestSequences.get(groupId) !== requestSequence) return false
    persistedGroups.set(updated.id, { ...updated })
    const index = groups.value.findIndex((item) => item.id === updated.id)
    if (index >= 0) groups.value.splice(index, 1, updated)
    if (activeGroupId.value === groupId) preview.value = null
    return true
  } catch (error) {
    if (controller.signal.aborted || isAbortError(error)) return false
    if (patchRequestSequences.get(groupId) !== requestSequence) return false
    if (!componentMounted || !componentActive) return false
    restoreGroupFields(groupId, fields, baseline)
    if (showError) errorText.value = error instanceof Error ? error.message : String(error)
    return false
  } finally {
    if (patchControllers.get(groupId) === controller) patchControllers.delete(groupId)
  }
}

function onModelChange(): void {
  if (!activeGroup.value || !activeProvider.value || !generationReady.value || actionBusy.value) return
  patchActive({ model_id: activeGroup.value.model_id })
  if (selectedMode.value === 'live' && !activeProvider.value.live_available) selectedMode.value = 'simulated'
}

function savePrompt(): void {
  if (!activeGroup.value || !generationReady.value || actionBusy.value) return
  patchActive({ prompt: activeGroup.value.prompt })
}

function togglePose(value: boolean): void {
  if (!activeGroup.value || !generationReady.value || actionBusy.value) return
  if (!activeProvider.value?.supports_pose && value) {
    pushToast('当前 Provider 不支持姿势开关；如仍有旧姿势草稿，预览会阻止提交但不会删除草稿', 'info', 4200)
  }
  activeGroup.value.pose_enabled = value
  patchActive({ pose_enabled: value })
}

function toggleGroupSelection(group: GenerationGroup): void {
  if (!generationReady.value || actionBusy.value) return
  const next = !group.selected
  group.selected = next
  patchActiveForGroup(group.id, { selected: next })
}

async function patchActiveForGroup(groupId: string, fields: Record<string, any>): Promise<boolean> {
  if (!generationReady.value || actionBusy.value) return false
  const requestSequence = (patchRequestSequences.get(groupId) || 0) + 1
  patchRequestSequences.set(groupId, requestSequence)
  const baseline = persistedGroups.get(groupId)
  patchControllers.get(groupId)?.abort()
  const controller = new AbortController()
  patchControllers.set(groupId, controller)
  try {
    const updated = await apiRequest<GenerationGroup>(`/api/generation/groups/${encodeURIComponent(groupId)}`, { method: 'PUT', body: fields, signal: controller.signal })
    if (!componentMounted || !componentActive || controller.signal.aborted || patchRequestSequences.get(groupId) !== requestSequence) return false
    persistedGroups.set(updated.id, { ...updated })
    const index = groups.value.findIndex((group) => group.id === groupId)
    if (index >= 0) groups.value.splice(index, 1, updated)
    preview.value = null
    return true
  } catch (error) {
    if (controller.signal.aborted || isAbortError(error)) return false
    if (patchRequestSequences.get(groupId) !== requestSequence) return false
    if (!componentMounted || !componentActive) return false
    restoreGroupFields(groupId, fields, baseline)
    errorText.value = error instanceof Error ? error.message : String(error)
    return false
  } finally {
    if (patchControllers.get(groupId) === controller) patchControllers.delete(groupId)
  }
}

function pickReferences(): void {
  if (actionBusy.value) return
  fileInput.value?.click()
}

function pickDirectory(): void {
  if (actionBusy.value) return
  directoryInput.value?.click()
}

function relativePathOf(file: File): string {
  return (file.webkitRelativePath || '').replace(/\\/g, '/')
}

function buildImportBuckets(files: File[], mode: 'files' | 'directory', active: GenerationGroup, singleFileFastPath: boolean): ImportBucket[] {
  const planned: ImportPlannedFile[] = files.map((file) => {
    const relativePath = relativePathOf(file)
    const segments = relativePath.split('/').filter(Boolean)
    const dirSegments = segments.length > 1 ? segments.slice(0, -1) : []
    const parsed = parseViewName(file.name)
    return {
      file,
      viewLabel: parsed.viewLabel,
      baseName: parsed.baseName,
      directoryKey: mode === 'directory' ? dirSegments.join('/') : '',
      directoryLeaf: mode === 'directory' ? dirSegments[dirSegments.length - 1] || '' : '',
    }
  })
  const leafDirectories = new Map<string, Set<string>>()
  for (const item of planned) {
    if (!item.directoryKey) continue
    const key = normalizeGroupKey(item.directoryLeaf || item.directoryKey)
    const directories = leafDirectories.get(key) || new Set<string>()
    directories.add(item.directoryKey)
    leafDirectories.set(key, directories)
  }
  const buckets = new Map<string, ImportBucket>()
  for (const item of planned) {
    let key = `active:${active.id}`
    let name = active.name
    let useActiveGroup = true
    if (!singleFileFastPath && item.directoryKey) {
      const leaf = item.directoryLeaf || item.directoryKey
      const duplicateLeaf = (leafDirectories.get(normalizeGroupKey(leaf))?.size || 0) > 1
      name = normalizeGroupName(duplicateLeaf ? item.directoryKey.split('/').join(' · ') : leaf) || active.name
      key = `dir:${item.directoryKey.toLowerCase()}`
      useActiveGroup = normalizeGroupKey(name) === normalizeGroupKey(active.name)
    } else if (!singleFileFastPath && item.baseName) {
      name = normalizeGroupName(item.baseName) || active.name
      key = `name:${item.baseName.toLowerCase()}`
      useActiveGroup = normalizeGroupKey(name) === normalizeGroupKey(active.name)
    }
    let bucket = buckets.get(key)
    if (!bucket) {
      bucket = { key, name, useActiveGroup, items: [] }
      buckets.set(key, bucket)
    }
    bucket.items.push(item)
  }
  return [...buckets.values()]
}

async function resolveImportBucketGroup(
  bucket: ImportBucket,
  active: GenerationGroup,
  knownGroups: Map<string, GenerationGroup>,
): Promise<{ group: GenerationGroup; created: boolean }> {
  if (bucket.useActiveGroup) return { group: active, created: false }
  const normalizedName = normalizeGroupKey(bucket.name)
  const existing = knownGroups.get(normalizedName)
  if (existing) return { group: existing, created: false }
  const modelId = resolveProviderModelId(active.model_id)
  if (!modelId) throw new Error('Provider 尚未就绪，无法自动创建资产组')
  const created = await apiRequest<GenerationGroup>('/api/generation/groups', {
    method: 'POST',
    body: { name: bucket.name, model_id: modelId, prompt: '', target_kind: active.target_kind || 'static' },
  })
  knownGroups.set(normalizedName, created)
  return { group: created, created: true }
}

async function importReferenceFiles(files: File[], mode: 'files' | 'directory'): Promise<void> {
  const sourceGroup = activeGroup.value
  if (!files.length) return
  if (!sourceGroup) {
    pushToast('请先创建或选择资产组', 'warning')
    return
  }
  if (!generationReady.value || actionBusy.value) return
  uploading.value = true
  importReport.value = null
  errorText.value = ''
  const sourceGroupId = sourceGroup.id
  const failures: ImportFailure[] = []
  const supportedFiles: File[] = []
  for (const file of files) {
    if (isSupportedImageFile(file)) supportedFiles.push(file)
    else failures.push({ fileName: file.name, groupName: '未上传', message: '不是受支持的图片格式（仅 PNG / JPEG / WebP）' })
  }
  let succeeded = 0
  let groupsCreated = 0
  const touchedGroupIds = new Set<string>()
  const knownGroups = new Map<string, GenerationGroup>()
  const stagedReferencePositions = new Map<string, number>()
  for (const group of groups.value) {
    const normalizedName = normalizeGroupKey(group.name)
    if (!knownGroups.has(normalizedName)) knownGroups.set(normalizedName, group)
    stagedReferencePositions.set(group.id, group.references.length)
  }
  operationProgress.value = { active: true, label: '导入参考图', current: 0, total: files.length, name: '' }
  try {
    if (!supportedFiles.length) {
      importReport.value = {
        kind: 'import',
        title: '导入失败：没有可上传的图片',
        succeeded: 0,
        failed: failures.length,
        groupsCreated: 0,
        failures,
      }
      pushToast('所选文件不是支持的图片格式，未上传', 'warning', 5200)
      return
    }
    let processed = failures.length
    const buckets = buildImportBuckets(supportedFiles, mode, sourceGroup, mode === 'files' && files.length === 1)
    for (const bucket of buckets) {
      let targetGroup: GenerationGroup
      let createdBucketGroup = false
      try {
        const resolved = await resolveImportBucketGroup(bucket, sourceGroup, knownGroups)
        targetGroup = resolved.group
        if (resolved.created) {
          createdBucketGroup = true
          groupsCreated += 1
        }
      } catch (error) {
        const reason = errorMessage(error)
        for (const item of bucket.items) {
          failures.push({ fileName: item.file.name, groupName: bucket.name, message: `创建资产组失败：${reason}` })
          processed += 1
        }
        operationProgress.value = { ...operationProgress.value, current: processed }
        continue
      }
      let nextPosition = stagedReferencePositions.get(targetGroup.id) ?? targetGroup.references.length
      let bucketSucceeded = 0
      for (const item of bucket.items) {
        const label = item.viewLabel || nextReferenceLabel(nextPosition)
        operationProgress.value = { ...operationProgress.value, current: processed, name: item.file.name }
        try {
          await uploadBinary(
            `/api/generation/groups/${encodeURIComponent(targetGroup.id)}/references?filename=${encodeURIComponent(item.file.name)}&view_label=${encodeURIComponent(label)}`,
            item.file,
            item.file.name,
          )
          succeeded += 1
          bucketSucceeded += 1
          touchedGroupIds.add(targetGroup.id)
        } catch (error) {
          failures.push({ fileName: item.file.name, groupName: targetGroup.name, message: errorMessage(error) })
        }
        nextPosition += 1
        stagedReferencePositions.set(targetGroup.id, nextPosition)
        processed += 1
        operationProgress.value = { ...operationProgress.value, current: processed }
      }
      if (createdBucketGroup && bucketSucceeded === 0) {
        try {
          await apiRequest(`/api/generation/groups/${encodeURIComponent(targetGroup.id)}`, { method: 'DELETE' })
          stagedReferencePositions.delete(targetGroup.id)
          knownGroups.delete(normalizeGroupKey(targetGroup.name))
          groupsCreated = Math.max(0, groupsCreated - 1)
        } catch (error) {
          failures.push({ fileName: '空资产组清理', groupName: targetGroup.name, message: errorMessage(error) })
        }
      }
    }
    const touchedGroups = [...touchedGroupIds]
    const refreshed = await loadGroups(touchedGroups.length === 1 ? touchedGroups[0] : sourceGroupId)
    if (!componentMounted || !componentActive) return
    if (!refreshed) {
      failures.push({
        fileName: '分组列表刷新', groupName: sourceGroup.name,
        message: groupsError.value || '导入结果已保存，但分组列表刷新失败',
      })
    }
    const failed = failures.length
    importReport.value = {
      kind: 'import',
      title: !refreshed
        ? `已导入 ${succeeded} 张参考图，但分组列表刷新失败`
        : failed ? `批量导入完成，${failed} 项失败` : `已导入 ${succeeded} 张参考图`,
      succeeded,
      failed,
      groupsCreated,
      failures,
    }
    if (!refreshed) {
      pushToast('导入操作已完成，但分组列表刷新失败；请手动刷新后核对', 'warning', 5600)
    } else if (failed) {
      pushToast(`导入完成：成功 ${succeeded} 项，失败 ${failed} 项；详情见结果汇总`, succeeded > 0 ? 'warning' : 'error', 5600)
    } else {
      pushToast(`已导入 ${succeeded} 张参考图${groupsCreated ? `，新建 ${groupsCreated} 个资产组` : ''}`, 'success', 4200)
    }
  } catch (error) {
    failures.push({ fileName: '批量导入', groupName: sourceGroup.name, message: errorMessage(error) })
    importReport.value = {
      kind: 'import',
      title: '批量导入中断',
      succeeded,
      failed: failures.length,
      groupsCreated,
      failures,
    }
    pushToast(`导入中断：${errorMessage(error)}`, 'error', 5600)
  } finally {
    uploading.value = false
    operationProgress.value = { active: false, label: '', current: 0, total: 0, name: '' }
  }
}

async function onReferenceFiles(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const files = [...(input.files ?? [])]
  input.value = ''
  await importReferenceFiles(files, 'files')
}

async function onDirectoryFiles(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const files = [...(input.files ?? [])]
  input.value = ''
  await importReferenceFiles(files, 'directory')
}

function toggleReferenceSelection(id: string): void {
  if (!generationReady.value || actionBusy.value) return
  selectedRefIds.value = selectedRefIds.value.includes(id)
    ? selectedRefIds.value.filter((item) => item !== id)
    : [...selectedRefIds.value, id]
}

function toggleSelectAllReferences(): void {
  if (!activeGroup.value || !generationReady.value || actionBusy.value) return
  selectedRefIds.value = allReferencesSelected.value ? [] : activeGroup.value.references.map((ref) => ref.id)
}

function openReferenceUrl(): void {
  if (!generationReady.value || actionBusy.value) return
  referenceUrl.value = ''
  referenceUrlLabel.value = ''
  referenceUrlError.value = ''
  referenceUrlOpen.value = true
}

async function submitReferenceUrl(): Promise<void> {
  const group = activeGroup.value
  const url = referenceUrl.value.trim()
  if (!group || !generationReady.value || actionBusy.value) return
  if (!url.startsWith('https://')) {
    referenceUrlError.value = '仅支持公网 HTTPS 图片地址'
    return
  }
  referenceUrlBusy.value = true
  referenceUrlError.value = ''
  try {
    await apiRequest<GenerationGroup>(`/api/generation/groups/${encodeURIComponent(group.id)}/references/url`, {
      method: 'POST',
      body: { url, view_label: referenceUrlLabel.value.trim() || undefined },
    })
    const refreshed = await loadGroups(group.id)
    if (!componentMounted || !componentActive) return
    if (!refreshed) {
      referenceUrlError.value = '参考图已保存，但分组列表刷新失败；请关闭后手动刷新再核对'
      return
    }
    pushToast('已安全下载参考图并保存本地副本；真实 Ark 请求会优先使用该 HTTPS 源地址', 'success')
    referenceUrlOpen.value = false
  } catch (error) {
    referenceUrlError.value = error instanceof Error ? error.message : String(error)
  } finally {
    referenceUrlBusy.value = false
  }
}

async function moveReference(ref: ReferenceImage, delta: -1 | 1): Promise<void> {
  if (!activeGroup.value || !generationReady.value || actionBusy.value) return
  const refs = [...activeGroup.value.references]
  const index = refs.findIndex((item) => item.id === ref.id)
  const target = index + delta
  if (index < 0 || target < 0 || target >= refs.length) return
  ;[refs[index], refs[target]] = [refs[target], refs[index]]
  try {
    const updated = await apiRequest<GenerationGroup>(`/api/generation/groups/${encodeURIComponent(activeGroup.value.id)}/references/order`, {
      method: 'PUT', body: { ids: refs.map((item) => item.id) },
    })
    const groupIndex = groups.value.findIndex((group) => group.id === updated.id)
    if (groupIndex >= 0) groups.value.splice(groupIndex, 1, updated)
    preview.value = null
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : String(error)
  }
}

async function removeReference(ref: ReferenceImage): Promise<void> {
  if (!activeGroup.value || !generationReady.value || actionBusy.value) return
  try {
    const updated = await apiRequest<GenerationGroup>(`/api/generation/references/${encodeURIComponent(ref.id)}`, { method: 'DELETE' })
    revokeRefUrl(ref.id)
    const index = groups.value.findIndex((group) => group.id === updated.id)
    if (index >= 0) groups.value.splice(index, 1, updated)
    preview.value = null
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : String(error)
  }
}

async function transferReferences(source: GenerationGroup, target: GenerationGroup, refs: ReferenceImage[]): Promise<TransferOutcome> {
  const outcome: TransferOutcome = { moved: 0, copiedOnly: 0, failures: [] }
  let processed = 0
  for (const ref of refs) {
    operationProgress.value = {
      active: true,
      label: `迁移参考图到「${target.name}」`,
      current: processed,
      total: refs.length,
      name: ref.view_label || ref.id,
    }
    const label = ref.view_label?.trim() || '参考图'
    const filename = referenceFilename(ref)
    let copied = false
    try {
      const rawBlob = await apiBlob(ref.url)
      const uploadBlob = rawBlob.type ? rawBlob : new Blob([rawBlob], { type: ref.mime || 'application/octet-stream' })
      await uploadBinary(
        `/api/generation/groups/${encodeURIComponent(target.id)}/references?filename=${encodeURIComponent(filename)}&view_label=${encodeURIComponent(label)}`,
        uploadBlob,
        filename,
      )
      copied = true
    } catch (error) {
      outcome.failures.push({ fileName: label, groupName: target.name, message: `复制失败：${errorMessage(error)}` })
    }
    if (copied) {
      try {
        await apiRequest(`/api/generation/references/${encodeURIComponent(ref.id)}`, { method: 'DELETE' })
        outcome.moved += 1
        revokeRefUrl(ref.id)
      } catch (error) {
        outcome.copiedOnly += 1
        outcome.failures.push({
          fileName: label,
          groupName: source.name,
          message: `已复制到「${target.name}」，但清理原引用失败：${errorMessage(error)}（原图仍保留）`,
        })
      }
    }
    processed += 1
    operationProgress.value = { ...operationProgress.value, current: processed, name: '' }
  }
  return outcome
}

async function splitSelectedReferences(): Promise<void> {
  const source = activeGroup.value
  const refs = [...selectedReferences.value]
  const name = normalizeGroupName(splitGroupName.value)
  if (!source || !generationReady.value || actionBusy.value) return
  if (!refs.length) {
    pushToast('请先勾选要拆出的参考图', 'warning')
    return
  }
  if (!name) {
    pushToast('请填写新资产组名称', 'warning')
    return
  }
  if (groups.value.some((group) => normalizeGroupKey(group.name) === normalizeGroupKey(name))) {
    pushToast('已存在同名资产组，请换一个名称；或改用合并到目标组', 'warning', 4600)
    return
  }
  transferBusy.value = true
  errorText.value = ''
  importReport.value = null
  operationProgress.value = { active: true, label: '拆出新资产组', current: 0, total: refs.length, name }
  let createdGroup: GenerationGroup | null = null
  let transferStarted = false
  try {
    createdGroup = await apiRequest<GenerationGroup>('/api/generation/groups', {
      method: 'POST',
      body: { name, model_id: source.model_id, prompt: '', target_kind: source.target_kind || 'static' },
    })
    transferStarted = true
    const outcome = await transferReferences(source, createdGroup, refs)
    if (outcome.moved === 0 && outcome.copiedOnly === 0) {
      try {
        await apiRequest(`/api/generation/groups/${encodeURIComponent(createdGroup.id)}`, { method: 'DELETE' })
      } catch {
        // Empty split ghost cleanup is best effort; the visible report still records the failure.
      }
      await loadGroups(source.id)
      importReport.value = {
        kind: 'split',
        title: '拆出失败，原参考图未移动',
        succeeded: 0,
        failed: outcome.failures.length || refs.length,
        groupsCreated: 0,
        failures: outcome.failures.length
          ? outcome.failures
          : [{ fileName: `${refs.length} 张参考图`, groupName: name, message: '复制失败，原组内容保持不变' }],
      }
      pushToast('拆分失败，原参考图保持不变', 'error', 5200)
      return
    }
    const refreshed = await loadGroups(createdGroup.id)
    if (!componentMounted || !componentActive) return
    const splitFailures = [...outcome.failures]
    if (!refreshed) {
      splitFailures.push({
        fileName: '分组列表刷新', groupName: createdGroup.name,
        message: groupsError.value || '拆分结果已保存，但分组列表刷新失败',
      })
    }
    const failed = splitFailures.length
    importReport.value = {
      kind: 'split',
      title: !refreshed
        ? `已拆出 ${outcome.moved} 张到「${createdGroup.name}」，但列表刷新失败`
        : failed
          ? `已拆出 ${outcome.moved} 张到「${createdGroup.name}」，${failed} 项需检查`
          : `已拆出 ${outcome.moved} 张参考图到「${createdGroup.name}」`,
      succeeded: outcome.moved,
      failed,
      groupsCreated: 1,
      failures: splitFailures,
    }
    selectedRefIds.value = []
    splitGroupName.value = `${createdGroup.name} 拆分`
    if (!refreshed) pushToast('拆分操作已完成，但分组列表刷新失败；请手动刷新核对', 'warning', 5600)
    else if (failed) pushToast(`拆分完成：成功 ${outcome.moved} 张，${failed} 项需检查；详情见结果汇总`, 'warning', 5600)
    else pushToast(`已拆出 ${outcome.moved} 张参考图到新资产组`, 'success', 4200)
  } catch (error) {
    const reason = errorMessage(error)
    if (createdGroup && !transferStarted) {
      try {
        await apiRequest(`/api/generation/groups/${encodeURIComponent(createdGroup.id)}`, { method: 'DELETE' })
      } catch {
        // Keep original group untouched; report the primary split error.
      }
    }
    await loadGroups(source.id)
    if (!componentMounted || !componentActive) return
    importReport.value = {
      kind: 'split',
      title: '拆分未完成',
      succeeded: 0,
      failed: refs.length,
      groupsCreated: 0,
      failures: [{ fileName: `${refs.length} 张参考图`, groupName: name, message: reason }],
    }
    pushToast(`拆分失败：${reason}`, 'error', 5200)
  } finally {
    transferBusy.value = false
    operationProgress.value = { active: false, label: '', current: 0, total: 0, name: '' }
  }
}

async function mergeSelectedReferences(): Promise<void> {
  const source = activeGroup.value
  const target = groups.value.find((group) => group.id === mergeTargetId.value)
  const refs = [...selectedReferences.value]
  if (!source || !generationReady.value || actionBusy.value) return
  if (!refs.length) {
    pushToast('请先勾选要合并的参考图', 'warning')
    return
  }
  if (!target || target.id === source.id) {
    pushToast('请选择一个不同的目标资产组', 'warning')
    return
  }
  transferBusy.value = true
  errorText.value = ''
  importReport.value = null
  operationProgress.value = { active: true, label: '合并参考图', current: 0, total: refs.length, name: target.name }
  try {
    const outcome = await transferReferences(source, target, refs)
    const anyTransferred = outcome.moved + outcome.copiedOnly > 0
    const refreshed = await loadGroups(anyTransferred ? target.id : source.id)
    if (!componentMounted || !componentActive) return
    const mergeFailures = [...outcome.failures]
    if (!refreshed) {
      mergeFailures.push({
        fileName: '分组列表刷新', groupName: target.name,
        message: groupsError.value || '合并结果已保存，但分组列表刷新失败',
      })
    }
    const failed = mergeFailures.length
    importReport.value = {
      kind: 'merge',
      title: !refreshed && anyTransferred
        ? `已移入 ${outcome.moved} 张到「${target.name}」，但列表刷新失败`
        : anyTransferred
          ? (failed ? `已移入 ${outcome.moved} 张到「${target.name}」，${failed} 项需检查` : `已将 ${outcome.moved} 张参考图合并到「${target.name}」`)
          : `合并失败，未移动任何参考图到「${target.name}」`,
      succeeded: outcome.moved,
      failed,
      groupsCreated: 0,
      failures: mergeFailures,
    }
    selectedRefIds.value = []
    if (!anyTransferred) pushToast('合并失败，原参考图保持不变', 'error', 5200)
    else if (!refreshed) pushToast('合并操作已完成，但分组列表刷新失败；请手动刷新核对', 'warning', 5600)
    else if (failed) pushToast(`合并完成：成功 ${outcome.moved} 张，${failed} 项需检查；详情见结果汇总`, 'warning', 5600)
    else pushToast(`已将 ${outcome.moved} 张参考图合并到目标组`, 'success', 4200)
  } catch (error) {
    const reason = errorMessage(error)
    await loadGroups(source.id)
    if (!componentMounted || !componentActive) return
    importReport.value = {
      kind: 'merge',
      title: '合并未完成',
      succeeded: 0,
      failed: refs.length,
      groupsCreated: 0,
      failures: [{ fileName: `${refs.length} 张参考图`, groupName: target.name, message: reason }],
    }
    pushToast(`合并失败：${reason}`, 'error', 5200)
  } finally {
    transferBusy.value = false
    operationProgress.value = { active: false, label: '', current: 0, total: 0, name: '' }
  }
}

function clearSheetPreviewTimer(): void {
  if (sheetPreviewTimer !== null) {
    window.clearTimeout(sheetPreviewTimer)
    sheetPreviewTimer = null
  }
}

function releaseSheetSlices(): void {
  for (const slice of sheetSlices.value) URL.revokeObjectURL(slice.url)
  sheetSlices.value = []
  sheetPreviewSignature.value = ''
}

function resetSheetState(): void {
  clearSheetPreviewTimer()
  sheetGenerationSeq += 1
  releaseSheetSlices()
  sheetSourceImage = null
  sheetRows.value = 2
  sheetCols.value = 2
  sheetUseRefId.value = ''
  sheetRemoveOriginalRef.value = true
  sheetFileName.value = ''
  sheetImageWidth.value = 0
  sheetImageHeight.value = 0
  sheetSourceLoading.value = false
  sheetPreviewBusy.value = false
  sheetPreviewError.value = ''
  sheetUploading.value = false
  sheetUploadError.value = ''
  sheetFailures.value = []
}

function openSheetSlicer(): void {
  if (!activeGroup.value || actionBusy.value) return
  resetSheetState()
  sheetOpen.value = true
}

function closeSheetSlicer(force = false): void {
  if (sheetUploading.value && !force) return
  sheetOpen.value = false
  resetSheetState()
}

function pickSheetFile(): void {
  if (sheetUploading.value || sheetSlices.value.some((slice) => slice.uploaded)) return
  sheetFileInput.value?.click()
}

function decodeImageBlob(blob: Blob): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(blob)
    const image = new Image()
    image.decoding = 'async'
    image.onload = () => {
      URL.revokeObjectURL(url)
      if (image.naturalWidth > 0 && image.naturalHeight > 0) resolve(image)
      else reject(new Error('图片尺寸为空'))
    }
    image.onerror = () => {
      URL.revokeObjectURL(url)
      reject(new Error('浏览器无法解码该图片'))
    }
    image.src = url
  })
}

function canvasToPngBlob(canvas: HTMLCanvasElement): Promise<Blob> {
  return new Promise((resolve, reject) => {
    try {
      canvas.toBlob((blob) => {
        if (blob) resolve(blob)
        else reject(new Error('浏览器无法生成切片图像'))
      }, 'image/png')
    } catch (error) {
      reject(error instanceof Error ? error : new Error(String(error)))
    }
  })
}

async function loadSheetSource(blob: Blob, displayName: string): Promise<void> {
  clearSheetPreviewTimer()
  const seq = ++sheetGenerationSeq
  releaseSheetSlices()
  sheetSourceImage = null
  sheetImageWidth.value = 0
  sheetImageHeight.value = 0
  sheetFileName.value = displayName
  sheetPreviewError.value = ''
  sheetUploadError.value = ''
  sheetFailures.value = []
  sheetPreviewBusy.value = false
  sheetSourceLoading.value = true
  try {
    const image = await decodeImageBlob(blob)
    if (seq !== sheetGenerationSeq || !sheetOpen.value) return
    sheetSourceImage = image
    sheetImageWidth.value = image.naturalWidth
    sheetImageHeight.value = image.naturalHeight
    sheetSourceLoading.value = false
    await regenerateSheetSlices()
  } catch (error) {
    if (seq !== sheetGenerationSeq) return
    sheetSourceLoading.value = false
    sheetPreviewError.value = `无法读取拼版图：${errorMessage(error)}`
  } finally {
    if (seq === sheetGenerationSeq) sheetSourceLoading.value = false
  }
}

function scheduleSheetPreview(): void {
  clearSheetPreviewTimer()
  if (!sheetOpen.value || !sheetSourceImage || sheetUploading.value) return
  if (sheetSlices.value.some((slice) => slice.uploaded)) return
  sheetPreviewSignature.value = ''
  sheetPreviewTimer = window.setTimeout(() => {
    sheetPreviewTimer = null
    if (!sheetOpen.value) return
    void regenerateSheetSlices()
  }, 140)
}

async function regenerateSheetSlices(): Promise<boolean> {
  if (!sheetOpen.value) return false
  if (sheetSlices.value.some((slice) => slice.uploaded)) return false
  clearSheetPreviewTimer()
  const seq = ++sheetGenerationSeq
  const validation = validateSheetGrid()
  if (validation.error || validation.rows === null || validation.cols === null) {
    sheetPreviewBusy.value = false
    sheetPreviewError.value = validation.error
    releaseSheetSlices()
    return false
  }
  const image = sheetSourceImage
  if (!image) {
    sheetPreviewError.value = '请选择一张拼版图'
    releaseSheetSlices()
    return false
  }
  const rows = validation.rows
  const cols = validation.cols
  const signature = sheetSourceSignature()
  const localSlices: SheetSlice[] = []
  sheetPreviewBusy.value = true
  sheetPreviewError.value = ''
  try {
    for (let row = 0; row < rows; row += 1) {
      for (let col = 0; col < cols; col += 1) {
        if (seq !== sheetGenerationSeq || !sheetOpen.value) {
          localSlices.forEach((slice) => URL.revokeObjectURL(slice.url))
          return false
        }
        const x0 = Math.floor((col * image.naturalWidth) / cols)
        const x1 = Math.floor(((col + 1) * image.naturalWidth) / cols)
        const y0 = Math.floor((row * image.naturalHeight) / rows)
        const y1 = Math.floor(((row + 1) * image.naturalHeight) / rows)
        const width = x1 - x0
        const height = y1 - y0
        if (width < 1 || height < 1) {
          throw new Error('切片尺寸小于 1 像素，请减少行列数')
        }
        const canvas = document.createElement('canvas')
        canvas.width = width
        canvas.height = height
        const context = canvas.getContext('2d')
        if (!context) throw new Error('浏览器 Canvas 不可用')
        context.clearRect(0, 0, width, height)
        context.drawImage(image, x0, y0, width, height, 0, 0, width, height)
        const blob = await canvasToPngBlob(canvas)
        if (seq !== sheetGenerationSeq || !sheetOpen.value) {
          localSlices.forEach((slice) => URL.revokeObjectURL(slice.url))
          return false
        }
        const url = URL.createObjectURL(blob)
        localSlices.push({
          id: `${rows}-${cols}-${row + 1}-${col + 1}`,
          row: row + 1,
          column: col + 1,
          label: `切片 ${row + 1}-${col + 1}`,
          blob,
          url,
          width,
          height,
          uploaded: false,
        })
      }
    }
    if (seq !== sheetGenerationSeq || !sheetOpen.value || sheetSourceSignature() !== signature) {
      localSlices.forEach((slice) => URL.revokeObjectURL(slice.url))
      if (sheetOpen.value && seq === sheetGenerationSeq) scheduleSheetPreview()
      return false
    }
    releaseSheetSlices()
    sheetSlices.value = localSlices
    sheetPreviewSignature.value = signature
    sheetPreviewError.value = ''
    return true
  } catch (error) {
    localSlices.forEach((slice) => URL.revokeObjectURL(slice.url))
    if (seq === sheetGenerationSeq) {
      releaseSheetSlices()
      sheetPreviewError.value = `切片生成失败：${errorMessage(error)}`
    }
    return false
  } finally {
    if (seq === sheetGenerationSeq) sheetPreviewBusy.value = false
  }
}

async function onSheetFile(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (!isSupportedImageFile(file)) {
    resetSheetSourceOnly()
    sheetPreviewError.value = '仅支持 PNG / JPEG / WebP 拼版图'
    return
  }
  sheetUseRefId.value = ''
  await loadSheetSource(file, file.name)
}

async function onSheetReferenceChange(): Promise<void> {
  const refId = sheetUseRefId.value
  if (!refId) {
    resetSheetSourceOnly()
    return
  }
  const ref = activeGroup.value?.references.find((item) => item.id === refId)
  if (!ref) return
  resetSheetSourceOnly()
  sheetSourceLoading.value = true
  try {
    const blob = await apiBlob(ref.url)
    if (sheetUseRefId.value !== refId || !sheetOpen.value) return
    const name = `参考图_${safeFileStem(ref.view_label || ref.id.slice(-6))}.${extensionForMime(ref.mime)}`
    await loadSheetSource(blob, name)
  } catch (error) {
    if (sheetUseRefId.value === refId) sheetPreviewError.value = `读取参考图失败：${errorMessage(error)}`
  } finally {
    if (sheetUseRefId.value === refId) sheetSourceLoading.value = false
  }
}

function resetSheetSourceOnly(): void {
  clearSheetPreviewTimer()
  sheetGenerationSeq += 1
  releaseSheetSlices()
  sheetSourceImage = null
  sheetFileName.value = ''
  sheetImageWidth.value = 0
  sheetImageHeight.value = 0
  sheetSourceLoading.value = false
  sheetPreviewBusy.value = false
  sheetPreviewError.value = ''
  sheetUploadError.value = ''
  sheetFailures.value = []
}

async function confirmSheetSlice(): Promise<void> {
  const group = activeGroup.value
  if (!group || !generationReady.value || actionBusy.value) return
  clearSheetPreviewTimer()
  if (sheetPreviewBusy.value || sheetPreviewSignature.value !== sheetSourceSignature() || !sheetSlices.value.length) {
    const ready = await regenerateSheetSlices()
    if (!ready) return
  }
  const pending = sheetSlices.value.filter((slice) => !slice.uploaded)
  if (!pending.length) {
    closeSheetSlicer(true)
    return
  }
  const groupId = group.id
  const groupName = group.name
  const sourceRefId = sheetUseRefId.value
  const shouldRemoveOriginal = Boolean(sourceRefId && sheetRemoveOriginalRef.value)
  const sourceStem = safeFileStem(sheetFileName.value.replace(/\.[^.]+$/, ''), 'sheet')
  const uploadFailures: ImportFailure[] = []
  const cleanupFailures: ImportFailure[] = []
  let uploadedNow = 0
  let processed = 0
  let cleanupRemoved = false
  let listRefreshFailed = false
  sheetUploading.value = true
  sheetUploadError.value = ''
  sheetFailures.value = []
  sheetPreviewError.value = ''
  operationProgress.value = { active: true, label: '上传拼版切片', current: 0, total: pending.length, name: groupName }
  try {
    for (const slice of pending) {
      operationProgress.value = { ...operationProgress.value, current: processed, name: slice.label }
      const filename = `${sourceStem}_${slice.row}-${slice.column}.png`
      try {
        await uploadBinary(
          `/api/generation/groups/${encodeURIComponent(groupId)}/references?filename=${encodeURIComponent(filename)}&view_label=${encodeURIComponent(slice.label)}`,
          slice.blob,
          filename,
        )
        slice.uploaded = true
        uploadedNow += 1
      } catch (error) {
        uploadFailures.push({ fileName: `${slice.label}（${filename}）`, groupName, message: errorMessage(error) })
      }
      processed += 1
      operationProgress.value = { ...operationProgress.value, current: processed, name: '' }
    }
    if (uploadFailures.length === 0 && shouldRemoveOriginal && sourceRefId) {
      try {
        await apiRequest(`/api/generation/references/${encodeURIComponent(sourceRefId)}`, { method: 'DELETE' })
        revokeRefUrl(sourceRefId)
        cleanupRemoved = true
      } catch (error) {
        cleanupFailures.push({
          fileName: '原拼版引用',
          groupName,
          message: `切片已加入，但移除原整图失败：${errorMessage(error)}`,
        })
      }
    }
    if (uploadedNow > 0 || cleanupRemoved) {
      const refreshed = await loadGroups(groupId)
      if (!componentMounted || !componentActive) return
      if (!refreshed) listRefreshFailed = true
    }
  } catch (error) {
    cleanupFailures.push({ fileName: '拼版切分', groupName, message: errorMessage(error) })
  } finally {
    sheetUploading.value = false
    operationProgress.value = { active: false, label: '', current: 0, total: 0, name: '' }
  }
  if (!componentMounted || !componentActive) return
  const totalUploaded = sheetSlices.value.filter((slice) => slice.uploaded).length
  if (uploadFailures.length) {
    sheetFailures.value = uploadFailures
    sheetUploadError.value = `本次成功 ${uploadedNow} 个，失败 ${uploadFailures.length} 个。已成功的切片不会重复上传；可修正后重试剩余切片。`
    importReport.value = {
      kind: 'slice',
      title: `拼版切分部分完成：已加入 ${totalUploaded} 个，失败 ${uploadFailures.length} 个`,
      succeeded: totalUploaded,
      failed: uploadFailures.length,
      groupsCreated: 0,
      failures: uploadFailures,
    }
    pushToast('部分切片上传失败，整张拼版引用暂未移除；详情见弹窗', 'warning', 5600)
    return
  }
  if (listRefreshFailed) {
    importReport.value = {
      kind: 'slice',
      title: `已加入 ${totalUploaded} 个切片，但分组列表刷新失败`,
      succeeded: totalUploaded,
      failed: 1,
      groupsCreated: 0,
      failures: [{
        fileName: '分组列表刷新', groupName,
        message: groupsError.value || '切片结果已保存，但分组列表刷新失败',
      }],
    }
    pushToast('切片已加入，但分组列表刷新失败；请手动刷新核对', 'warning', 5600)
    return
  }
  if (cleanupFailures.length) {
    importReport.value = {
      kind: 'slice',
      title: `已加入 ${totalUploaded} 个切片，但移除原拼版失败`,
      succeeded: totalUploaded,
      failed: cleanupFailures.length,
      groupsCreated: 0,
      failures: cleanupFailures,
    }
    pushToast('切片已加入当前组，但原拼版引用未能移除', 'warning', 5200)
    closeSheetSlicer(true)
    return
  }
  importReport.value = {
    kind: 'slice',
    title: `拼版切分完成，已加入 ${totalUploaded} 个切片${cleanupRemoved ? '，并移除整张拼版引用' : ''}`,
    succeeded: totalUploaded,
    failed: 0,
    groupsCreated: 0,
    failures: [],
  }
  const successMessage = sourceRefId
    ? (cleanupRemoved
      ? `已用 Canvas 切分并上传 ${totalUploaded} 个切片，并移除原整张拼版引用`
      : `已用 Canvas 切分并上传 ${totalUploaded} 个切片，原拼版引用按要求保留`)
    : `已用 Canvas 切分并上传 ${totalUploaded} 个切片；整张拼版未作为单图加入`
  pushToast(successMessage, 'success', 4800)
  closeSheetSlicer(true)
}

const CONFIRMATION_STALE_ERROR_CODES = new Set([
  'confirmation_drift',
  'manifest_changed',
  'confirmation_mismatch',
  'confirmation_binding_mismatch',
  'confirmation_used',
  'confirmation_revoked',
  'confirmation_expired',
  'confirmation_missing',
  'live_confirmation_required',
  'pricing_boundary_exceeded',
  'live_blocked',
  'live_gate_closed',
  'stop_switch',
  'credential_missing',
  'transport_disabled',
  'transport_config_invalid',
  'live_upload_unsupported',
])

function clearConfirmationTimer(): void {
  if (confirmationTimer !== null) {
    window.clearInterval(confirmationTimer)
    confirmationTimer = null
  }
  confirmationRemaining.value = null
}

function clearLiveConfirmation(): void {
  clearConfirmationTimer()
  liveConfirmation.value = null
  confirmationError.value = ''
  livePreviewStale.value = false
}

function expireLiveConfirmation(message = '确认已过期，请重新 live 预览并确认'): void {
  clearConfirmationTimer()
  liveConfirmation.value = null
  livePreviewStale.value = true
  confirmationError.value = message
}

function startConfirmationTimer(confirmation: ConfirmationResponse): void {
  clearConfirmationTimer()
  const seconds = Math.max(0, Math.floor(Number(confirmation.expires_in_seconds ?? 300)))
  confirmationRemaining.value = seconds
  if (seconds <= 0) {
    expireLiveConfirmation('确认已过期，请重新 live 预览并确认')
    return
  }
  confirmationTimer = window.setInterval(() => {
    const current = confirmationRemaining.value ?? 0
    const next = Math.max(0, current - 1)
    confirmationRemaining.value = next
    if (next <= 0) {
      expireLiveConfirmation('确认已过期，请重新 live 预览并确认')
    }
  }, 1000)
}

function closeConfirmModal(): void {
  if (submitting.value) return
  confirmOpen.value = false
  clearLiveConfirmation()
  livePreview.value = null
  modePreviewError.value = ''
  liveAck.value = false
}

async function runPreview(openConfirm: boolean): Promise<PreviewResponse | null> {
  if (!generationReady.value || actionBusy.value || previewBusy.value) {
    if (openConfirm) pushToast('Provider 与资产组尚未就绪，请稍后重试', 'warning')
    return null
  }
  if (!selectedGroupIds.value.length) {
    preview.value = null
    if (openConfirm) pushToast('请至少勾选一个资产组', 'info')
    return null
  }
  previewBusy.value = true
  errorText.value = ''
  try {
    const result = await apiRequest<PreviewResponse>('/api/generation/preview', {
      method: 'POST', body: { group_ids: selectedGroupIds.value, mode: 'simulated' },
    })
    preview.value = result
    if (openConfirm) {
      if (!result.can_submit) {
        pushToast('存在不兼容或待补齐的资产组；草稿未修改，请按右侧原因修正或取消勾选', 'error', 5200)
        return result
      }
      confirmPreview.value = result
      livePreview.value = null
      clearLiveConfirmation()
      modePreviewError.value = ''
      selectedMode.value = 'simulated'
      idempotencyKey.value = crypto.randomUUID()
      liveAck.value = false
      confirmOpen.value = true
    }
    return result
  } catch (error) {
    errorText.value = formatGenerationError(error)
    return null
  } finally {
    previewBusy.value = false
  }
}

async function refreshLivePreview(): Promise<PreviewResponse | null> {
  if (!confirmPreview.value || !generationReady.value || actionBusy.value || modePreviewBusy.value) return null
  clearLiveConfirmation()
  modePreviewError.value = ''
  livePreviewStale.value = false
  liveAck.value = false
  idempotencyKey.value = crypto.randomUUID()
  modePreviewBusy.value = true
  try {
    const result = await apiRequest<PreviewResponse>('/api/generation/preview', {
      method: 'POST',
      body: { group_ids: confirmPreview.value.groups.map((group) => group.group_id), mode: 'live' },
    })
    if (selectedMode.value !== 'live' || !confirmOpen.value) return result
    livePreview.value = result
    return result
  } catch (error) {
    if (selectedMode.value === 'live') {
      livePreview.value = null
      livePreviewStale.value = true
      modePreviewError.value = formatGenerationError(error)
    }
    return null
  } finally {
    modePreviewBusy.value = false
  }
}

async function onModeChange(): Promise<void> {
  clearLiveConfirmation()
  modePreviewError.value = ''
  liveAck.value = false
  if (selectedMode.value === 'live') {
    await refreshLivePreview()
  } else {
    livePreview.value = null
    livePreviewStale.value = false
    idempotencyKey.value = crypto.randomUUID()
  }
}

async function confirmBatch(): Promise<void> {
  if (!confirmPreview.value || submitting.value || !generationReady.value) return
  const preview = confirmDisplayPreview.value
  if (!preview || !canSubmitConfirmation.value) {
    if (selectedMode.value === 'live' && !liveAck.value) pushToast('真实计费调用必须勾选本次确认', 'warning')
    return
  }
  submitting.value = true
  errorText.value = ''
  confirmationError.value = ''
  try {
    let confirmation: ConfirmationResponse | null = null
    if (selectedMode.value === 'live') {
      if (!liveAck.value) throw new Error('真实计费调用必须勾选本次确认')
      confirmation = await apiRequest<ConfirmationResponse>('/api/generation/confirmations', {
        method: 'POST',
        body: {
          group_ids: preview.groups.map((group) => group.group_id),
          mode: 'live',
          idempotency_key: idempotencyKey.value,
          manifest_hash: preview.preview_hash,
          live_confirmed: true,
          ttl_seconds: 300,
        },
      })
      liveConfirmation.value = confirmation
      startConfirmationTimer(confirmation)
    }
    const payload: Record<string, any> = {
      idempotency_key: idempotencyKey.value,
      manifest_hash: preview.preview_hash,
      mode: selectedMode.value,
      group_ids: preview.groups.map((group) => group.group_id),
      live_confirmed: selectedMode.value === 'live',
    }
    if (confirmation) {
      payload.confirmation_nonce = confirmation.confirmation_nonce
      payload.confirmation_fingerprint = confirmation.confirmation_fingerprint
    }
    const batch = await apiRequest<GenerationBatch>('/api/generation/batches', {
      method: 'POST', body: payload,
    })
    confirmOpen.value = false
    clearLiveConfirmation()
    livePreview.value = null
    modePreviewError.value = ''
    lastBatch.value = batch
    batchMessage.value = selectedMode.value === 'simulated' ? '已记录本次本地模拟提交；不会发网或收费' : '已使用服务端一次性确认提交真实调用意图；不会自动重发 unknown 任务'
    pushToast(batchMessage.value, 'info', 4200)
    await pollBatch(batch.id)
  } catch (error) {
    const formatted = formatGenerationError(error)
    errorText.value = formatted
    if (selectedMode.value === 'live') {
      const info = generationErrorInfo(error)
      confirmationError.value = formatted
      if (CONFIRMATION_STALE_ERROR_CODES.has(info.code)) {
        clearConfirmationTimer()
        liveConfirmation.value = null
        livePreviewStale.value = true
      }
    }
  } finally {
    submitting.value = false
  }
}

async function retryUnsubmitted(item: GenerationItem): Promise<void> {
  if (itemActionBusy[item.id]) return
  itemActionBusy[item.id] = true
  errorText.value = ''
  try {
    await apiRequest(`/api/generation/items/${encodeURIComponent(item.id)}/retry`, { method: 'POST' })
    pushToast('已请求重试未提交项；将使用原确认快照重新校验，不会自动重发 unknown 任务', 'info', 4600)
    await pollBatch(item.batch_id)
  } catch (error) {
    errorText.value = formatGenerationError(error)
  } finally {
    delete itemActionBusy[item.id]
  }
}

async function cancelUnsubmitted(item: GenerationItem): Promise<void> {
  if (itemActionBusy[item.id]) return
  itemActionBusy[item.id] = true
  errorText.value = ''
  try {
    await apiRequest(`/api/generation/items/${encodeURIComponent(item.id)}/cancel`, { method: 'POST' })
    pushToast('未提交项已取消，没有发出任何网络请求', 'info', 4200)
    await pollBatch(item.batch_id)
  } catch (error) {
    errorText.value = formatGenerationError(error)
  } finally {
    delete itemActionBusy[item.id]
  }
}

function clearPollTimer(): void {
  pollSequence += 1
  if (pollTimer !== null) {
    window.clearTimeout(pollTimer)
    pollTimer = null
  }
}

function batchHasPending(batch: GenerationBatch): boolean {
  return batch.items.some((item) => !['可进入检查', '质检未通过', '远端失败', '已取消', '提交被拒绝', '提交结果未知', '结果已过期', '下载失败', '未提交（可重试）'].includes(item.display_state))
}

async function pollBatch(batchId: string): Promise<void> {
  clearPollTimer()
  const requestSequence = pollSequence
  try {
    const batch = await apiRequest<GenerationBatch>(`/api/generation/batches/${encodeURIComponent(batchId)}`)
    if (!componentMounted || requestSequence !== pollSequence) return
    lastBatch.value = batch
    if (componentActive && !document.hidden && batchHasPending(batch)) {
      pollTimer = window.setTimeout(() => {
        pollTimer = null
        void pollBatch(batchId)
      }, 600)
    }
  } catch (error) {
    if (componentMounted && componentActive && requestSequence === pollSequence) errorText.value = error instanceof Error ? error.message : String(error)
  }
}

function resumePendingPoll(): void {
  if (!componentActive || document.hidden || pollTimer !== null || !lastBatch.value) return
  if (batchHasPending(lastBatch.value)) pollBatch(lastBatch.value.id).catch(() => undefined)
}

function onVisibilityChange(): void {
  if (document.hidden) clearPollTimer()
  else resumePendingPoll()
}

function attachVisibilityListener(): void {
  componentActive = true
  if (!visibilityAttached) {
    document.addEventListener('visibilitychange', onVisibilityChange)
    visibilityAttached = true
  }
  hydrateReferenceUrls()
  resumePendingPoll()
}

function detachVisibilityListener(): void {
  componentActive = false
  refUrlEpoch += 1
  pendingRefUrlTokens.clear()
  clearPollTimer()
  if (componentMounted) {
    groupsRefreshPending = true
    providersRefreshPending = true
    groupsAbortController?.abort()
    providersAbortController?.abort()
  }
  if (visibilityAttached) {
    document.removeEventListener('visibilitychange', onVisibilityChange)
    visibilityAttached = false
  }
}

async function redownloadItem(item: GenerationItem): Promise<void> {
  try {
    await apiRequest(`/api/generation/items/${encodeURIComponent(item.id)}/redownload`, { method: 'POST' })
    pushToast('仅重新下载原任务结果，不重新提交生成', 'info')
    await pollBatch(item.batch_id)
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : String(error)
  }
}

async function openGenerated(item: GenerationItem): Promise<void> {
  if (!item.asset_id) return
  await loadAssets()
  await selectAsset(item.asset_id)
  openAssetTab(item.asset_id)
  await router.push('/model/inspect')
}

watch(activeGroupId, () => {
  preview.value = null
  selectedRefIds.value = []
  const group = groups.value.find((item) => item.id === activeGroupId.value)
  splitGroupName.value = group ? `${group.name} 拆分` : ''
  if (sheetOpen.value) {
    sheetOpen.value = false
    resetSheetState()
  }
}, { immediate: true })
watch(() => [activeGroupId.value, groups.value.map((group) => group.id).join('|')], () => {
  if (!mergeTargetGroups.value.some((group) => group.id === mergeTargetId.value)) {
    mergeTargetId.value = mergeTargetGroups.value[0]?.id || ''
  }
}, { immediate: true })
watch([sheetRows, sheetCols], () => {
  if (!sheetOpen.value || sheetLocked.value) return
  scheduleSheetPreview()
})
watch(() => [groups.value.length, selectedGroups.value.length, preview.value?.can_submit], () => {
  setStatusLeft(`AI 建模 · ${groups.value.length} 组 · 已选 ${selectedGroups.value.length} 组 · ${totalSelectedImages.value} 张参考图 · 真实调用默认关闭`)
}, { immediate: true })

onActivated(() => {
  attachVisibilityListener()
  if (!componentMounted) return
  if (providersRefreshPending) {
    providersRefreshPending = false
    void loadProviders()
  }
  if (groupsRefreshPending) {
    groupsRefreshPending = false
    void loadGroups()
  }
})

onDeactivated(() => detachVisibilityListener())

onMounted(async () => {
  componentMounted = true
  componentActive = true
  attachVisibilityListener()
  try {
    await Promise.all([loadProviders(), loadGroups()])
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : String(error)
  }
})

onBeforeUnmount(() => {
  componentMounted = false
  providersRequestSequence += 1
  groupsRequestSequence += 1
  providersAbortController?.abort()
  groupsAbortController?.abort()
  for (const controller of patchControllers.values()) controller.abort()
  providersAbortController = null
  groupsAbortController = null
  patchRequestSequences.clear()
  patchControllers.clear()
  persistedGroups.clear()
  detachVisibilityListener()
  clearConfirmationTimer()
  clearSheetPreviewTimer()
  releaseSheetSlices()
  revokeAllRefUrls()
})
</script>

<template>
  <div
    class="page generation-page"
    :data-providers-ready="providersReady ? 'true' : 'false'"
    :data-groups-ready="groupsReady ? 'true' : 'false'"
    :data-generation-ready="generationReady ? 'true' : 'false'"
    :data-upload-busy="uploadBusy ? 'true' : 'false'"
    :data-transfer-busy="transferBusy ? 'true' : 'false'"
    :data-groups-loading="loading ? 'true' : 'false'"
    :data-operation-state="generationOperationState"
    :aria-busy="generationBusy ? 'true' : 'false'"
  >
    <input ref="fileInput" class="hidden-input" type="file" accept="image/png,image/jpeg,image/webp" multiple @change="onReferenceFiles" />
    <input ref="directoryInput" class="hidden-input" type="file" accept="image/png,image/jpeg,image/webp" multiple webkitdirectory @change="onDirectoryFiles" />
    <aside class="gen-groups panel">
      <div class="panel-head">资产组 <span class="spacer" /><span class="badge">{{ groups.length }}</span></div>
      <div class="gen-group-body">
        <button class="btn btn-primary btn-wide" type="button" :disabled="actionBusy" @click="createGroup"><Icon name="plus" :size="15" /> 新建资产组</button>
        <div v-if="!groups.length && !generationBusy" class="empty-state small-empty">
          <div class="empty-icon"><Icon name="ai" :size="23" /></div>
          <p>先创建一个独立资产组，再导入同一对象的不同视角。</p>
        </div>
        <div v-else class="gen-group-list">
          <div v-for="group in groups" :key="group.id" class="gen-group-row" :class="{ active: activeGroupId === group.id, locked: actionBusy }" @click="selectActiveGroup(group)">
            <input type="checkbox" :checked="group.selected" :disabled="actionBusy" :aria-label="`选择 ${group.name}`" @click.stop="toggleGroupSelection(group)" />
            <button class="gen-group-select" type="button" :disabled="actionBusy" :aria-pressed="activeGroupId === group.id" :title="`切换到资产组 ${group.name}`" @click.stop="selectActiveGroup(group)" @keydown.enter.prevent="selectActiveGroup(group)" @keydown.space.prevent="selectActiveGroup(group)">
              <span class="gen-group-copy"><b class="ellipsis">{{ group.name }}</b><small>{{ group.references.length }} 图 · {{ providerById(group.model_id)?.label || group.model_id }}</small></span>
              <span v-if="group.pose_enabled" class="mini-tag">姿势</span>
            </button>
          </div>
        </div>
        <div v-if="activeGroup" class="gen-group-actions">
          <button class="btn btn-sm" type="button" :disabled="actionBusy" @click="deleteActiveGroup">删除当前组</button>
        </div>
        <div class="phase-banner info compact-banner">
          <Icon name="info" :size="14" />
          <span>默认固定为<strong>本地模拟</strong>：不联网、不上传图片、不产生费用。真实调用仅在环境闸门开启且用户当次确认后才可能发生。</span>
        </div>
      </div>
    </aside>

    <section class="gen-center panel">
      <div
        class="gen-operation-status"
        :class="{ busy: generationBusy, blocked: generationOperationState === 'blocked' }"
        role="status"
        aria-live="polite"
        :data-operation-state="generationOperationState"
      >
        <span v-if="generationBusy" class="spinner" />
        <Icon v-else-if="generationOperationState === 'blocked'" name="warning" :size="13" />
        <Icon v-else name="check" :size="13" />
        <span class="gen-operation-copy">{{ generationStatusText }}</span>
      </div>
      <template v-if="activeGroup">
        <div class="panel-head gen-center-head">
          <input v-model="activeGroup.name" class="gen-name-input" type="text" aria-label="资产组名称" :disabled="actionBusy" @change="patchActive({ name: activeGroup.name })" />
          <span class="badge">{{ activeGroup.references.length }} 张参考图</span>
          <span class="spacer" />
          <button class="btn btn-sm" type="button" :disabled="actionBusy" @click="openReferenceUrl">添加 HTTPS 图片 URL</button>
          <button class="btn btn-sm" type="button" :disabled="actionBusy" @click="pickReferences"><Icon name="upload" :size="14" /> {{ uploading ? '导入中…' : '添加图片/多选' }}</button>
        </div>
        <div class="gen-batch-tools">
          <div class="gen-tool-row">
            <button class="btn btn-sm" type="button" :disabled="actionBusy" title="选择整个文件夹，按子目录自动分组" @click="pickDirectory"><Icon name="folder" :size="14" /> 导入文件夹</button>
            <button class="btn btn-sm" type="button" :disabled="actionBusy" title="使用 Canvas 将拼版切成多个参考图" @click="openSheetSlicer"><Icon name="grid" :size="14" /> 拼版切分</button>
            <span class="small muted gen-tool-hint">多选图片按文件名归并；目录导入按文件夹分组</span>
            <span class="spacer" />
            <span class="small muted">已勾选 {{ selectedReferences.length }} 张</span>
            <button class="btn btn-ghost btn-sm" type="button" :disabled="actionBusy || !activeGroup.references.length" @click="toggleSelectAllReferences">{{ allReferencesSelected ? '取消全选' : '全选' }}</button>
          </div>
          <div class="gen-tool-row gen-transfer-row">
            <span class="small muted">手动拆并：</span>
            <input v-model="splitGroupName" class="gen-split-input" type="text" maxlength="120" placeholder="新资产组名称" aria-label="拆出新资产组名称" :disabled="actionBusy" @keyup.enter="splitSelectedReferences" />
            <button class="btn btn-sm" type="button" :disabled="actionBusy || !selectedReferences.length || !splitGroupName.trim()" title="复制所选参考图到新组成功后清理当前组引用" @click="splitSelectedReferences">拆出到新组</button>
            <span class="sep">|</span>
            <select v-model="mergeTargetId" class="gen-merge-select" aria-label="合并目标资产组" :disabled="actionBusy || !mergeTargetGroups.length">
              <option value="">{{ mergeTargetGroups.length ? '选择目标资产组…' : '暂无其他资产组' }}</option>
              <option v-for="group in mergeTargetGroups" :key="group.id" :value="group.id">{{ group.name }} · {{ group.references.length }} 图</option>
            </select>
            <button class="btn btn-sm" type="button" :disabled="actionBusy || !selectedReferences.length || !mergeTargetId" title="复制所选参考图到目标组成功后清理当前组引用" @click="mergeSelectedReferences">合并到目标组</button>
          </div>
          <div v-if="operationProgress.active" class="gen-progress-line"><span class="spinner" /><span class="ellipsis">{{ operationProgressLabel }}</span></div>
          <div v-if="importReport" class="phase-banner gen-report" :class="{ success: importReport.failed === 0, error: importReport.failed > 0 && importReport.succeeded === 0 }" role="status">
            <Icon :name="importReport.failed === 0 ? 'check' : 'warning'" :size="15" />
            <div class="gen-report-copy">
              <b>{{ importReport.title }}</b>
              <span>成功 {{ importReport.succeeded }} 项 · 失败 {{ importReport.failed }} 项<template v-if="importReport.groupsCreated"> · 新建 {{ importReport.groupsCreated }} 个资产组</template></span>
              <ul v-if="importReport.failures.length" class="gen-report-failures">
                <li v-for="(failure, index) in importReport.failures" :key="`${failure.fileName}-${failure.groupName}-${index}`"><b>{{ failure.groupName }}</b> / {{ failure.fileName }}：{{ failure.message }}</li>
              </ul>
            </div>
            <button class="btn btn-ghost btn-icon btn-sm" type="button" aria-label="关闭操作结果" @click="importReport = null"><Icon name="close" :size="13" /></button>
          </div>
        </div>
        <div class="gen-reference-grid" :class="{ many: displayReferenceSlots.length > 4 }">
          <div v-for="(refItem, index) in displayReferenceSlots" :key="refItem?.id || `empty-${index}`" class="reference-slot" :class="{ empty: !refItem, selected: refItem && selectedRefIds.includes(refItem.id) }">
            <template v-if="refItem">
              <span class="reference-tag">{{ index === 0 ? '主图' : refItem.view_label || `视图 ${index + 1}` }}</span>
              <img v-if="refUrls[refItem.id]" :src="refUrls[refItem.id]" :alt="refItem.view_label || '参考图'" />
              <div v-else class="reference-empty"><span class="spinner" /><span>加载缩略图…</span></div>
              <div class="reference-meta">
                <span class="reference-meta-main">
                  <input type="checkbox" class="reference-select-check" :checked="selectedRefIds.includes(refItem.id)" :disabled="actionBusy" :aria-label="`选择参考图 ${refItem.view_label || index + 1}`" title="勾选后可拆分或合并到其他资产组" @change="toggleReferenceSelection(refItem.id)" />
                  <span class="mono ellipsis" :title="refItem.source_kind === 'url' ? '使用公网 HTTPS URL 源（已保存本地副本）' : '本地文件上传'">{{ refItem.source_kind === 'url' ? `HTTPS · ${refItem.source_host || 'remote'}` : `${refItem.sha256.slice(0, 10)}…` }}</span>
                </span>
                <span class="reference-size">{{ refItem.width }}×{{ refItem.height }}</span>
              </div>
              <div class="reference-actions">
                <button class="icon-button" type="button" :disabled="actionBusy || index === 0" title="前移" @click="moveReference(refItem, -1)"><Icon name="arrowLeft" :size="13" /></button>
                <button class="icon-button" type="button" :disabled="actionBusy || index === activeGroup.references.length - 1" title="后移" @click="moveReference(refItem, 1)"><Icon name="arrowRight" :size="13" /></button>
                <button class="icon-button danger" type="button" :disabled="actionBusy" title="移除引用" @click="removeReference(refItem)"><Icon name="close" :size="13" /></button>
              </div>
            </template>
            <button v-else class="reference-empty" type="button" :disabled="actionBusy" @click="pickReferences" @keydown.enter.prevent="pickReferences" @keydown.space.prevent="pickReferences">
              <Icon name="ai" :size="28" />
              <span>{{ index === 0 ? '点击添加主参考图' : '添加另一视角（可选）' }}</span>
              <small>PNG / JPEG / WebP · ≤20MB</small>
            </button>
          </div>
        </div>
        <div class="gen-bottom-info">
          <span>已选 <b>{{ selectedGroups.length }}</b> 组</span><span class="sep">·</span>
          <span>使用 <b>{{ totalSelectedImages }}</b> 张参考图</span><span class="sep">·</span>
          <span>预计生成 <b class="ok-text">{{ selectedGroups.length }}</b> 个静态模型</span>
          <span class="spacer" />
          <button class="btn btn-sm" type="button" :disabled="actionBusy" @click="openLibrary">导入已有 GLB</button>
        </div>
      </template>
      <div v-else class="empty-state gen-empty">
        <div class="empty-icon"><Icon name="ai" :size="28" /></div>
        <h3>创建一个资产组开始</h3>
        <p>每个组只放同一对象的视图，避免把多个物体误认为同一模型。已有 GLB 可直接进入资产库，不必经过 AI 建模。</p>
        <button class="btn btn-primary" type="button" :disabled="actionBusy" @click="createGroup"><Icon name="plus" :size="15" /> 新建资产组</button>
      </div>
      <div v-if="errorText" class="phase-banner error gen-error" role="alert"><Icon name="warning" :size="15" /><span>{{ errorText }}</span></div>
    </section>

    <aside class="gen-params panel inspector-panel">
      <div class="panel-head">建模参数<span class="spacer" /><span class="badge badge-accent">本地模拟</span></div>
      <div class="panel-body">
        <template v-if="activeGroup && activeProvider">
          <div class="form-row"><label>Provider / 模型</label><select v-model="activeGroup.model_id" :disabled="actionBusy" @change="onModelChange"><option v-for="provider in providers" :key="provider.id" :value="provider.id">{{ provider.label }}</option></select></div>
          <div class="form-row"><label>输入方式</label><span class="small muted">{{ activeProvider.min_images }}–{{ activeProvider.max_images }} 张参考图{{ activeProvider.prompt_limit > 0 ? ' + 提示词' : ' · 不含提示词' }}</span></div>
          <div class="form-row"><label>付费边界</label><span class="small muted">仅“参考图 → 静态 GLB”可提交；纯文字生成与后续绑骨/动画/渲染不会进入付费请求。</span></div>
          <div class="form-field"><label class="field-label">提示词 <span class="muted small">{{ activeGroup.prompt.length }}/{{ activeProvider.prompt_limit || 0 }}</span></label><textarea v-model="activeGroup.prompt" :disabled="actionBusy" :maxlength="activeProvider.prompt_limit || 0" :placeholder="activeProvider.prompt_limit > 0 ? '描述造型、材质与风格；不要在测试环境提交真实调用' : '当前 Provider 不支持提示词；草稿仍会保留供切换后恢复'" @blur="savePrompt" /></div>
          <div class="form-row"><label>姿势选项</label><ToggleSwitch :model-value="activeGroup.pose_enabled" :disabled="actionBusy || !activeProvider.supports_pose" @update:model-value="togglePose($event)" /></div>
          <div v-if="!activeProvider.supports_pose && activeGroup.pose_enabled" class="phase-banner warning compact-banner"><Icon name="warning" :size="14" /><span>当前 Provider 不支持姿势，但草稿姿势开关被保留；预检会阻止提交，不会静默删除。</span></div>
          <div class="divider" />
          <div class="section-title">当前 Provider 能力与许可证边界</div>
          <div class="capability-grid">
            <span>标识</span><b class="mono">{{ activeProvider.id }}</b>
            <span>通道</span><b>{{ activeProvider.provider === 'volcengine-ark' ? '火山引擎 Ark Hyper3D Gen2' : 'fal 队列（模拟/受限）' }}</b>
            <span>图片上限</span><b>{{ activeProvider.min_images }}–{{ activeProvider.max_images }} 张</b>
            <span>提示词</span><b>{{ activeProvider.prompt_limit > 0 ? `${activeProvider.prompt_limit} 字符` : '不使用' }}</b>
            <span>真实调用</span><b :class="activeProvider.live_available ? 'warn-text' : 'muted'">{{ activeProvider.live_available ? (activeProvider.live_validation === 'unverified_upload' ? '门槛满足 · 上传格式待实测' : '环境已就绪（仍需确认）') : '关闭' }}</b>
            <span>凭据状态</span><b>{{ Object.entries(activeProvider.credential_presence || {}).map(([k, v]) => `${k}: ${v ? '已配置（不显示值）' : '未配置'}`).join(' · ') }}</b>
          </div>
          <div class="phase-banner warning compact-banner"><Icon name="warning" :size="14" /><span>{{ activeProvider.live_block_reason || activeProvider.note || '真实调用默认关闭，仅静态建模可能产生费用。' }}</span></div>
          <div class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>一次付费只包含当前明确勾选的参考图与静态 GLB 生成。重拓扑、修贴图、绑骨、动作、渲染、助手与存储等后续处理全部禁止在付费流程中自动调用。</span></div>

          <div v-if="preview" class="preview-panel">
            <div class="section-title">本次输入预检</div>
            <div class="preview-summary">
              <span>就绪 <b class="ok-text">{{ preview.ready_group_count }}</b></span>
              <span>待修正 <b class="warn-text">{{ preview.blocked_group_count }}</b></span>
              <span>输出 <b>{{ preview.output_count }}</b></span>
            </div>
            <div v-for="pg in preview.groups" :key="pg.group_id" class="preview-group" :class="{ blocked: !pg.ok }">
              <b>{{ pg.group_name }}</b><small>{{ pg.image_count }} 图 · {{ pg.provider_label || pg.model_id }}</small>
              <span v-for="blocker in pg.blockers" :key="blocker.code" class="blocker">{{ blocker.message }}</span>
            </div>
          </div>

          <div v-if="lastBatch" class="batch-result">
            <div class="section-title">最近提交 · {{ lastBatch.mode === 'simulated' ? '本地模拟' : '真实调用' }}</div>
            <div class="small muted">{{ batchMessage }}</div>
            <div v-for="item in lastBatch.items" :key="item.id" class="batch-item">
              <div><b>{{ item.group_name_snapshot }}</b><small>{{ item.model_id }} · {{ item.provider }}</small></div>
              <span class="status-pill" :class="item.quality_state === 'passed' ? 'pass' : item.display_state.includes('未知') || item.display_state.includes('失败') || item.display_state.includes('拒绝') ? 'warn' : 'info'">{{ item.display_state }}</span>
              <span v-if="item.safe_error_message" class="blocker">{{ item.safe_error_message }}</span>
              <div class="batch-actions">
                <button v-if="item.remote_state === 'completed' && item.download_state === 'failed'" class="btn btn-sm" type="button" @click="redownloadItem(item)">仅重新下载</button>
                <button v-if="item.submit_state === 'not_submitted'" class="btn btn-sm" type="button" :disabled="Boolean(itemActionBusy[item.id])" @click="retryUnsubmitted(item)">重试未提交项</button>
                <button v-if="item.submit_state === 'not_submitted'" class="btn btn-sm btn-danger" type="button" :disabled="Boolean(itemActionBusy[item.id])" @click="cancelUnsubmitted(item)">取消未提交项</button>
                <button v-if="item.quality_state === 'passed' && item.asset_id" class="btn btn-sm btn-primary" type="button" @click="openGenerated(item)">打开模型检查</button>
                <span v-if="item.submit_state === 'not_submitted'" class="small muted">未提交：尚未发出网络请求，可安全重试或取消</span>
                <span v-if="item.submit_state === 'unknown'" class="small muted">提交结果未知：禁止自动重发</span>
              </div>
            </div>
          </div>
        </template>
        <div v-else class="empty-state small-empty"><p>选择或创建资产组后显示模型参数。</p></div>
      </div>
      <div class="inspector-footer">
        <button class="btn btn-wide" type="button" :disabled="!activeGroup || actionBusy || !selectedGroups.length" @click="runPreview(false)">{{ previewBusy ? '预检中…' : '检查当前所选' }}</button>
        <button class="btn btn-primary btn-lg btn-wide" type="button" :disabled="!selectedGroups.length || actionBusy || !activeGroup" @click="runPreview(true)"><Icon name="ai" :size="16" /> 生成 {{ selectedGroups.length }} 个模型</button>
        <div class="small muted center-note">默认本地模拟，不发网、不收费</div>
      </div>
    </aside>

    <div v-if="confirmOpen && (confirmPreview || livePreview || modePreviewBusy || modePreviewError)" class="modal-backdrop" role="presentation" @click.self="closeConfirmModal">
      <section class="modal gen-confirm-modal" role="dialog" aria-modal="true" aria-label="确认生成清单">
        <div class="modal-head"><span>确认本次生成清单</span><button class="btn btn-ghost btn-icon btn-sm" type="button" aria-label="关闭生成确认" :disabled="submitting" @click="closeConfirmModal"><Icon name="close" :size="15" /></button></div>
        <div class="modal-body">
          <div v-if="modePreviewBusy" class="phase-banner info compact-banner"><span class="spinner" /><span>正在读取 live 模式服务端预览、闸门与成本快照…</span></div>
          <div v-if="modePreviewError" class="phase-banner error compact-banner" role="alert"><Icon name="warning" :size="14" /><span>{{ modePreviewError }}</span></div>
          <template v-if="confirmDisplayPreview">
            <div class="confirm-summary">
              <span>模式</span><b>{{ selectedMode === 'live' ? '真实付费调用' : '本地模拟（不发网、不收费）' }}</b>
              <span>服务端预览</span><b>{{ confirmDisplayPreview.mode || selectedMode }} · {{ confirmDisplayPreview.preview_hash.slice(0, 16) }}…</b>
              <span>资产组</span><b>{{ confirmDisplayPreview.selected_group_count }} 组</b>
              <span>参考图</span><b>{{ confirmDisplayPreview.total_images }} 张</b>
              <span>输出</span><b>{{ confirmDisplayPreview.output_count }} 个静态 GLB</b>
            </div>
            <div v-if="canLiveMode" class="form-row"><label>执行模式</label><select v-model="selectedMode" :disabled="submitting || modePreviewBusy" aria-label="生成执行模式" @change="onModeChange"><option value="simulated">本地模拟（不发网、不收费）</option><option value="live">真实调用（需环境闸门与服务端确认）</option></select></div>
            <div v-else class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>真实调用环境闸门未开启{{ activeProvider?.live_gate?.reason_code ? `（${activeProvider.live_gate.reason_code}）` : '' }}：{{ activeProvider?.live_gate?.reason || activeProvider?.live_block_reason || '当前只能走本地模拟' }}；不会发出网络请求或产生费用。</span></div>
            <div v-if="selectedMode === 'live'" class="confirm-live-panel">
              <div class="confirm-summary">
                <span>闸门状态</span><b :class="confirmGate?.available ? 'ok-text' : 'warn-text'">{{ confirmGate ? (confirmGate.available ? '已满足（仍需本次确认）' : (confirmGate.reason_code || 'blocked')) : (confirmDisplayPreview.live_gate_available === false ? 'blocked' : '等待 live 预览') }}</b>
                <span>原因码</span><span class="mono">{{ confirmGateReasonCode || 'unknown' }}</span>
                <span>闸门说明</span><span>{{ confirmGate?.reason || confirmDisplayPreview.groups.flatMap((group) => group.blockers).find((blocker) => blocker.code === 'live_blocked')?.message || '无' }}</span>
                <template v-if="confirmCost">
                  <span>计费方式</span><b>{{ confirmCost.billing_mode || 'provider_account_billed' }}</b>
                  <span>费用预估</span><b>{{ formatAmount(confirmCost.estimated_amount, confirmCost.currency) }}</b>
                  <span>成本上限</span><b>{{ formatAmount(confirmCost.maximum, confirmCost.currency) }}</b>
                  <template v-if="confirmCost.note"><span>成本说明</span><span>{{ confirmCost.note }}</span></template>
                </template>
                <template v-else><span>成本快照</span><span>Provider 未提供；不得据此宣称费用封顶</span></template>
                <span>服务端确认</span><span v-if="liveConfirmation">已签发一次性 nonce · 剩余 {{ confirmationRemaining ?? 0 }} 秒 · 过期时间 {{ formatExpiry(liveConfirmation.expires_at) }} · 指纹 <span class="mono">{{ liveConfirmation.confirmation_fingerprint.slice(0, 16) }}…</span></span><span v-else>尚未申请；点击确认按钮后由服务端绑定本次快照</span>
              </div>
              <div v-if="confirmationError" class="phase-banner error compact-banner" role="alert"><Icon name="warning" :size="14" /><span>{{ confirmationError }}</span></div>
              <div class="row two-actions">
                <button class="btn btn-sm" type="button" :disabled="modePreviewBusy || submitting" @click="refreshLivePreview">{{ modePreviewBusy ? '读取 live 预览…' : '重新 live 预览' }}</button>
                <span class="small muted">任何配置或请求指纹变化都会触发服务端 confirmation drift 阻断，不会沿用旧 nonce。</span>
              </div>
            </div>
            <div v-if="selectedMode === 'live'" class="phase-banner warning compact-banner"><Icon name="warning" :size="14" /><span>真实调用可能产生费用，且首版每次仅允许 1 组。请确认下方模型、参考图、文字与范围；服务端一次性 nonce 只有一次提交机会。</span></div>
            <div class="confirm-groups">
              <div v-for="group in confirmDisplayPreview.groups" :key="group.group_id" class="confirm-group">
                <div><b>{{ group.group_name }}</b><span class="badge">{{ group.provider_label || group.model_id }}</span></div>
                <div class="small muted">参考图 {{ group.image_count }} 张 · 提示词 {{ group.prompt_chars }} 字 · 姿势 {{ group.pose_enabled ? '开' : '关' }}</div>
                <ol v-if="group.images.length"><li v-for="image in group.images" :key="image.sha256">{{ image.position + 1 }}. {{ image.view_label || '视图' }} <span class="mono muted">{{ image.sha256.slice(0, 12) }}…</span></li></ol>
                <div v-for="blocker in group.blockers" :key="blocker.code" class="blocker">{{ blocker.code }}：{{ blocker.message }}</div>
              </div>
            </div>
            <details class="confirm-details"><summary>查看本次实际 Provider、固定参数与请求指纹</summary><pre>{{ JSON.stringify(confirmDisplayPreview.groups.map((g) => ({ group: g.group_name, provider: g.provider, model: g.model_id, endpoint_id: g.endpoint_id, api_base: g.api_base, fingerprint: g.request_fingerprint, gate: g.gate?.reason_code, cost: g.cost })), null, 2) }}</pre></details>
            <label v-if="selectedMode === 'live'" class="live-confirm"><input v-model="liveAck" type="checkbox" :disabled="submitting || modePreviewBusy || livePreviewStale || !livePreview" /> 我确认本次为真实计费调用，已核对模型、参考图、提示词、成本上限与服务端确认有效期</label>
          </template>
          <div v-else-if="modePreviewBusy" class="empty-state small-empty"><span class="spinner" /><p>等待 live 预览…</p></div>
        </div>
        <div class="modal-actions">
          <button class="btn" type="button" :disabled="submitting" @click="closeConfirmModal">取消</button>
          <button class="btn btn-primary" type="button" :disabled="submitting || !canSubmitConfirmation" @click="confirmBatch">{{ submitting ? '提交中…' : (selectedMode === 'live' ? `申请确认并生成 ${confirmDisplayPreview?.output_count ?? 0} 个模型` : `确认生成 ${confirmDisplayPreview?.output_count ?? 0} 个模型`) }}</button>
        </div>
      </section>
    </div>

    <div v-if="referenceUrlOpen" class="modal-backdrop" role="presentation" @click.self="!referenceUrlBusy && (referenceUrlOpen = false)">
      <section class="modal reference-url-modal" role="dialog" aria-modal="true" aria-labelledby="reference-url-title">
        <div class="modal-head">
          <span id="reference-url-title">从公网 HTTPS 添加参考图</span>
          <button class="btn btn-ghost btn-icon btn-sm" type="button" aria-label="关闭参考图 URL 输入" :disabled="referenceUrlBusy" @click="referenceUrlOpen = false"><Icon name="close" :size="15" /></button>
        </div>
        <div class="modal-body">
          <div class="phase-banner info compact-banner">
            <Icon name="info" :size="14" /><span>后端只从公网 HTTPS 地址下载（拒绝回环/私网、限制 20MB、无凭据转发），并保存本地副本用于预览与质检。真实 Ark 请求优先直接使用该 HTTPS URL；不会把 API Key 发给图片站点。</span>
          </div>
          <div class="form-field">
            <label class="field-label" for="reference-url">图片 URL</label>
            <input id="reference-url" v-model="referenceUrl" type="url" placeholder="https://example.com/front.png" :disabled="referenceUrlBusy" @keyup.enter="submitReferenceUrl" />
          </div>
          <div class="form-field">
            <label class="field-label" for="reference-url-label">视角标签（可选）</label>
            <input id="reference-url-label" v-model="referenceUrlLabel" type="text" placeholder="正面 / 侧面 / 背面" maxlength="120" :disabled="referenceUrlBusy" />
          </div>
          <div v-if="referenceUrlError" class="phase-banner error compact-banner"><Icon name="warning" :size="14" /><span>{{ referenceUrlError }}</span></div>
        </div>
        <div class="modal-actions">
          <button class="btn" type="button" :disabled="referenceUrlBusy" @click="referenceUrlOpen = false">取消</button>
          <button class="btn btn-primary" type="button" :disabled="referenceUrlBusy || !referenceUrl.trim()" @click="submitReferenceUrl">{{ referenceUrlBusy ? '下载并校验中…' : '下载并添加' }}</button>
        </div>
      </section>
    </div>

    <div v-if="sheetOpen" class="modal-backdrop" role="presentation" @click.self="closeSheetSlicer()">
      <section class="modal sheet-slicer-modal" role="dialog" aria-modal="true" aria-labelledby="sheet-slicer-title">
        <div class="modal-head">
          <span id="sheet-slicer-title">拼版切分</span>
          <button class="btn btn-ghost btn-icon btn-sm" type="button" aria-label="关闭拼版切分" :disabled="sheetUploading" @click="closeSheetSlicer()"><Icon name="close" :size="15" /></button>
        </div>
        <div class="modal-body">
          <div class="phase-banner info compact-banner">
            <Icon name="info" :size="14" /><span>整张拼版不会作为单图上传；浏览器 Canvas 会按行列真实切分并预览，只有点击“确认切分并加入当前组”后才上传每个切片 Blob。</span>
          </div>
          <div class="sheet-source-row">
            <button class="btn btn-sm" type="button" :disabled="sheetLocked" @click="pickSheetFile"><Icon name="image" :size="14" /> {{ sheetFileName ? '更换本地拼版图' : '选择本地拼版图' }}</button>
            <input ref="sheetFileInput" class="hidden-input" type="file" accept="image/png,image/jpeg,image/webp" :disabled="sheetLocked" @change="onSheetFile" />
            <select v-model="sheetUseRefId" aria-label="从当前组选择拼版参考图" :disabled="sheetLocked" @change="onSheetReferenceChange">
              <option value="">或从当前组选择参考图（可选）</option>
              <option v-for="ref in activeGroup?.references ?? []" :key="ref.id" :value="ref.id">{{ ref.view_label || '参考图' }} · {{ ref.width }}×{{ ref.height }}</option>
            </select>
          </div>
          <div v-if="sheetFileName" class="sheet-source-meta">
            <span>当前拼版：<b>{{ sheetFileName }}</b></span>
            <span v-if="sheetImageWidth && sheetImageHeight">{{ sheetImageWidth }}×{{ sheetImageHeight }} px</span>
            <span v-if="sheetUseRefId">来源：当前组参考图</span>
            <span v-else>来源：本地文件（尚未上传整图）</span>
          </div>
          <div class="sheet-grid-fields">
            <label for="sheet-rows">行数<input id="sheet-rows" v-model.number="sheetRows" type="number" min="1" max="256" step="1" inputmode="numeric" :disabled="sheetLocked" /></label>
            <label for="sheet-cols">列数<input id="sheet-cols" v-model.number="sheetCols" type="number" min="1" max="256" step="1" inputmode="numeric" :disabled="sheetLocked" /></label>
            <span class="sheet-count-note">预计 {{ expectedSliceCount ?? '—' }} 张切片</span>
          </div>
          <label v-if="sheetUseRefId" class="sheet-remove-original"><input v-model="sheetRemoveOriginalRef" type="checkbox" :disabled="sheetLocked" /> 全部切片上传成功后，移除当前组里的整张拼版引用（仅保留切片）</label>
          <div v-if="sheetSourceLoading || sheetPreviewBusy" class="phase-banner info compact-banner">
            <span class="spinner" /><span>{{ sheetSourceLoading ? '正在读取拼版图…' : '正在用 Canvas 生成切片预览…' }}</span>
          </div>
          <div v-if="sheetPreviewError" class="phase-banner error compact-banner" role="alert"><Icon name="warning" :size="14" /><span>{{ sheetPreviewError }}</span></div>
          <div v-if="sheetSlices.length" class="sheet-preview-grid">
            <figure v-for="slice in sheetSlices" :key="slice.id" class="sheet-slice-card" :class="{ uploaded: slice.uploaded }">
              <img :src="slice.url" :alt="`${slice.label} 预览`" />
              <figcaption><b>{{ slice.label }}</b><span>{{ slice.width }}×{{ slice.height }}<template v-if="slice.uploaded"> · 已加入</template></span></figcaption>
            </figure>
          </div>
          <div v-else-if="!sheetSourceLoading && !sheetPreviewBusy" class="empty-state sheet-empty">
            <Icon name="grid" :size="24" />
            <p>选择拼版图并填写行列后，将在此显示每个 Canvas 切片的真实预览。</p>
          </div>
          <div v-if="sheetUploadError" class="phase-banner error compact-banner" role="alert"><Icon name="warning" :size="14" /><span>{{ sheetUploadError }}</span></div>
          <ul v-if="sheetFailures.length" class="sheet-failure-list">
            <li v-for="(failure, index) in sheetFailures" :key="`${failure.fileName}-${index}`"><b>{{ failure.fileName }}</b>：{{ failure.message }}</li>
          </ul>
        </div>
        <div class="modal-actions">
          <button class="btn" type="button" :disabled="sheetUploading" @click="closeSheetSlicer()">取消</button>
          <button class="btn btn-primary" type="button" :disabled="sheetUploading || !canConfirmSheet" @click="confirmSheetSlice">{{ sheetUploading ? '正在切分上传…' : '确认切分并加入当前组' }}</button>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.generation-page { display: grid; grid-template-columns: 242px minmax(0, 1fr) 326px; gap: 12px; height: calc(100vh - 108px); min-height: 590px; }
.hidden-input { display: none; }
.reference-url-modal { width: min(560px, calc(100vw - 24px)); }
.sheet-slicer-modal { width: min(860px, calc(100vw - 24px)); max-height: 90vh; display: flex; flex-direction: column; }
.sheet-slicer-modal .modal-body { overflow: auto; display: flex; flex-direction: column; gap: 10px; }
.phase-banner.error { border-color: rgba(255, 137, 139, 0.32); background: rgba(255, 137, 139, 0.08); color: var(--danger); }
.gen-groups, .gen-params { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.gen-group-body { flex: 1; min-height: 0; overflow: auto; padding: 12px; display: flex; flex-direction: column; gap: 9px; }
.small-empty { min-height: 130px; }
.gen-group-list { display: flex; flex-direction: column; gap: 5px; }
.gen-group-row { display: flex; align-items: center; gap: 8px; padding: 8px 7px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); cursor: pointer; }
.gen-group-row.active { border-color: var(--accent); background: var(--accent-soft); }
.gen-group-row.locked { opacity: .72; cursor: not-allowed; }
.gen-group-select { flex: 1; min-width: 0; display: flex; align-items: center; gap: 8px; padding: 0; border: 0; background: transparent; color: inherit; text-align: left; cursor: pointer; }
.gen-group-select:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.gen-group-copy { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.gen-group-copy b { font-size: 12px; }
.gen-group-copy small { font-size: 10px; color: var(--text-muted); }
.mini-tag { padding: 1px 5px; border-radius: 3px; background: var(--warning-soft, rgba(255,193,7,.15)); color: var(--warning); font-size: 9.5px; }
.gen-group-actions { display: flex; justify-content: flex-end; }
.compact-banner { margin-top: 4px; padding: 8px 9px; font-size: 11px; }
.gen-center { display: flex; flex-direction: column; min-width: 0; min-height: 0; overflow: hidden; position: relative; }
.gen-operation-status { display: flex; align-items: center; gap: 7px; min-height: 34px; padding: 7px 12px; border-bottom: 1px solid var(--stroke-soft); background: var(--input-bg); color: var(--text-secondary); font-size: 11.5px; flex: none; }
.gen-operation-status.busy { color: var(--accent); }
.gen-operation-status.blocked { color: var(--danger); background: rgba(255, 137, 139, 0.08); }
.gen-operation-copy { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gen-center-head { gap: 8px; flex-wrap: wrap; height: auto; min-height: 46px; padding-top: 6px; padding-bottom: 6px; }
.gen-name-input { flex: 0 1 260px; min-width: 120px; height: 30px; font-weight: 650; }
.gen-batch-tools { display: flex; flex-direction: column; gap: 6px; padding: 8px 12px; border-bottom: 1px solid var(--stroke-soft); background: var(--input-bg); }
.gen-tool-row { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; min-width: 0; }
.gen-tool-row .spacer { flex: 1 1 8px; }
.gen-tool-hint { min-width: 130px; flex: 1 1 180px; }
.gen-split-input { width: 150px; height: 28px; font-size: 12px; }
.gen-merge-select { height: 28px; min-width: 130px; max-width: 210px; font-size: 12px; }
.gen-progress-line { display: flex; align-items: center; gap: 7px; min-width: 0; font-size: 11.5px; color: var(--text-secondary); }
.gen-report { margin: 0; align-items: flex-start; }
.gen-report-copy { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.gen-report-copy b { font-size: 12px; }
.gen-report-failures { margin: 2px 0 0; padding-left: 18px; max-height: 96px; overflow: auto; color: var(--text-secondary); font-size: 11px; }
.gen-report-failures b { color: var(--text); font-weight: 600; }
.gen-reference-grid { flex: 1; min-height: 0; display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: 1fr 1fr; gap: 10px; padding: 12px 16px 10px; overflow: auto; }
.gen-reference-grid.many { grid-template-columns: repeat(3, 1fr); grid-auto-rows: minmax(170px, 1fr); }
.reference-slot { position: relative; min-height: 150px; border: 1px solid var(--stroke); border-radius: 7px; background: var(--surface-reference); overflow: hidden; display: flex; align-items: center; justify-content: center; }
.reference-slot.empty { border-style: dashed; background: var(--surface-reference-empty); }
.reference-slot.selected { border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent); }
.reference-slot img { width: 100%; height: 100%; object-fit: contain; background: repeating-conic-gradient(var(--surface-checker-a) 0% 25%, var(--surface-checker-b) 0% 50%) 50% / 14px 14px; }
.reference-tag { position: absolute; top: 9px; left: 9px; z-index: 2; padding: 3px 8px; border-radius: 4px; background: var(--accent); color: var(--on-accent); font-size: 11px; font-weight: 700; max-width: 55%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.reference-empty { width: 100%; height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 7px; padding: 0; border: 0; background: transparent; color: var(--text-muted); font: inherit; font-size: 12px; cursor: pointer; }
.reference-empty:focus-visible { outline: 2px solid var(--accent); outline-offset: -3px; }
.reference-empty small { font-size: 10px; color: var(--text-muted); }
.reference-meta { position: absolute; left: 0; right: 0; bottom: 0; display: flex; justify-content: space-between; gap: 7px; padding: 21px 8px 6px; background: var(--surface-reference-meta); color: var(--text-secondary); font-size: 10px; }
.reference-meta-main { display: flex; align-items: center; gap: 5px; min-width: 0; flex: 1; }
.reference-size { flex: none; }
.reference-select-check { width: 14px !important; height: 14px !important; flex: none; margin: 0; }
.reference-actions { position: absolute; top: 7px; right: 7px; display: flex; gap: 4px; z-index: 3; }
.icon-button { width: 25px; height: 25px; display: inline-flex; align-items: center; justify-content: center; border: 1px solid var(--stroke-soft); border-radius: 4px; background: var(--viewer-label-bg); color: var(--text-secondary); }
.icon-button:hover:not(:disabled) { color: var(--accent); border-color: var(--accent); }
.icon-button.danger:hover { color: var(--danger); border-color: var(--danger); }
.icon-button:disabled { opacity: .3; }
.gen-bottom-info { display: flex; align-items: center; gap: 9px; padding: 8px 14px 11px; color: var(--text-secondary); font-size: 12px; border-top: 1px solid var(--stroke-soft); flex-wrap: wrap; }
.gen-bottom-info b { color: var(--text); }
.gen-bottom-info .ok-text { color: var(--accent) !important; }
.sep { color: var(--text-muted); }
.gen-empty { flex: 1; }
.gen-error { position: absolute; left: 12px; right: 12px; bottom: 58px; z-index: 4; }
.gen-params .panel-body { padding: 12px 13px; overflow: auto; }
.capability-grid { display: grid; grid-template-columns: 76px minmax(0, 1fr); gap: 5px 8px; font-size: 11px; color: var(--text-muted); }
.capability-grid b { color: var(--text-secondary); font-weight: 500; word-break: break-word; }
.preview-panel, .batch-result { margin-top: 10px; padding-top: 9px; border-top: 1px solid var(--stroke-soft); display: flex; flex-direction: column; gap: 6px; }
.preview-summary { display: flex; gap: 12px; font-size: 11.5px; color: var(--text-muted); }
.preview-group, .batch-item { display: flex; flex-direction: column; gap: 3px; padding: 7px 8px; border: 1px solid var(--stroke-soft); border-radius: 5px; background: var(--input-bg); font-size: 11px; }
.preview-group.blocked { border-color: rgba(255,193,7,.45); }
.preview-group small, .batch-item small { color: var(--text-muted); }
.blocker { color: var(--warning); font-size: 10.5px; line-height: 1.35; }
.batch-item { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 5px 7px; align-items: center; }
.batch-item .blocker, .batch-actions { grid-column: 1 / -1; }
.batch-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.inspector-footer { padding: 10px 12px 12px; border-top: 1px solid var(--stroke-soft); display: flex; flex-direction: column; gap: 7px; }
.center-note { text-align: center; }
.warn-text { color: var(--warning) !important; }
.gen-confirm-modal { width: min(720px, 92vw); max-height: 86vh; }
.gen-confirm-modal .modal-body { overflow: auto; display: flex; flex-direction: column; gap: 10px; }
.confirm-summary { display: grid; grid-template-columns: 90px 1fr; gap: 6px 9px; padding: 10px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); font-size: 12px; }
.confirm-live-panel { display: flex; flex-direction: column; gap: 8px; padding: 9px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--surface-subtle); }
.confirm-live-panel .row { align-items: center; gap: 8px; }
.confirm-summary span { color: var(--text-muted); }
.confirm-groups { display: flex; flex-direction: column; gap: 7px; }
.confirm-group { padding: 9px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); }
.confirm-group > div:first-child { display: flex; justify-content: space-between; gap: 8px; align-items: center; }
.confirm-group ol { margin: 6px 0 0; padding-left: 18px; font-size: 11px; color: var(--text-secondary); }
.confirm-details summary { cursor: pointer; color: var(--text-secondary); font-size: 11.5px; }
.confirm-details pre { max-height: 150px; overflow: auto; padding: 8px; border-radius: 5px; background: var(--surface-code); color: var(--text-code); font-size: 10.5px; }
.live-confirm { display: flex; align-items: flex-start; gap: 7px; font-size: 12px; color: var(--warning); }
.sheet-source-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.sheet-source-row select { flex: 1 1 220px; min-width: 160px; }
.sheet-source-meta { display: flex; flex-wrap: wrap; gap: 8px; color: var(--text-secondary); font-size: 12px; }
.sheet-grid-fields { display: flex; align-items: flex-end; gap: 12px; flex-wrap: wrap; }
.sheet-grid-fields label { display: flex; flex-direction: column; gap: 4px; color: var(--text-secondary); font-size: 12px; }
.sheet-grid-fields input { width: 104px; }
.sheet-count-note { padding-bottom: 8px; color: var(--text-muted); font-size: 12px; }
.sheet-remove-original { display: flex; align-items: center; gap: 6px; color: var(--text-secondary); font-size: 12px; }
.sheet-preview-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(116px, 1fr)); gap: 10px; }
.sheet-slice-card { margin: 0; border: 1px solid var(--stroke-soft); border-radius: 7px; overflow: hidden; background: var(--input-bg); }
.sheet-slice-card img { display: block; width: 100%; aspect-ratio: 1; object-fit: contain; background: repeating-conic-gradient(var(--surface-checker-a) 0% 25%, var(--surface-checker-b) 0% 50%) 50% / 12px 12px; }
.sheet-slice-card figcaption { display: flex; justify-content: space-between; gap: 5px; flex-wrap: wrap; padding: 5px 7px; color: var(--text-muted); font-size: 10.5px; }
.sheet-slice-card figcaption b { color: var(--text); }
.sheet-slice-card.uploaded { opacity: .62; }
.sheet-empty { min-height: 120px; padding: 18px; border: 1px dashed var(--stroke); border-radius: 7px; }
.sheet-empty p { max-width: 420px; font-size: 12px; }
.sheet-failure-list { margin: 0; padding: 8px 8px 8px 26px; max-height: 120px; overflow: auto; border: 1px solid rgba(255, 137, 139, 0.3); border-radius: 6px; background: rgba(255, 137, 139, 0.06); color: var(--danger); font-size: 11.5px; }
.sheet-failure-list b { color: var(--text); }
@media (max-width: 1150px) { .generation-page { grid-template-columns: 205px minmax(0, 1fr) 285px; } }
@media (max-width: 900px) { .generation-page { grid-template-columns: 1fr; } .gen-groups, .gen-params { display: none; } }
@media (max-width: 720px) {
  .generation-page { grid-template-columns: minmax(0, 1fr); height: auto; min-height: 0; padding: 8px; overflow-x: hidden; }
  .gen-groups, .gen-center, .gen-params { min-width: 0; }
  .gen-groups { display: flex; max-height: 300px; }
  .gen-center { min-height: 430px; }
  .gen-params { display: flex; }
  .gen-center-head { height: auto; min-height: 46px; flex-wrap: wrap; padding: 6px 10px; }
  .gen-name-input { flex: 1 1 160px; min-width: 0; }
  .gen-reference-grid, .gen-reference-grid.many { grid-template-columns: repeat(2, minmax(0, 1fr)); grid-template-rows: none; grid-auto-rows: minmax(150px, auto); padding: 10px; }
  .gen-split-input, .gen-merge-select { flex: 1 1 140px; max-width: none; }
  .sheet-preview-grid { grid-template-columns: repeat(auto-fill, minmax(96px, 1fr)); }
  .gen-bottom-info { padding: 8px 10px; }
  .gen-params .panel-body { max-height: none; }
  .preview-summary { flex-wrap: wrap; }
}
</style>
