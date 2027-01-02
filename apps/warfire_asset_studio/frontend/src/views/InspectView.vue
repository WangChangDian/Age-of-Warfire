<script setup lang="ts">
import TermHelp from '../components/TermHelp.vue'
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import ModelSubnav from '../components/ModelSubnav.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { apiRequest } from '../api'
import { initializeStore, loadAsset, openAssetTab, pushToast, runJob, saveSetting, setStatusLeft, store } from '../store'
import { useTabAsset } from '../tabAsset'
import type { AssetGovernanceStatus, BindingDiagnosisListResponse, BindingDiagnosisRecord, BindingDiagnosisStatus, BindingDiagnosisTriggerResponse, GovernanceLedger, InspectionCheck } from '../types'
import { latestVersion } from '../utils'
import { operationPrecondition, preconditionIssue, preconditionRecovery } from '../workflow'

const router = useRouter()
const tab = useTabAsset()
const viewerRef = ref<{ resetView: () => boolean } | null>(null)
const viewerReady = ref(false)
const activeCheckId = ref('')
const wireframe = ref(false)
const busy = ref(false)
const busyLabel = ref('')
const repairFillHoles = ref(false)
const repairRecalcNormals = ref(false)
const repairDecimate = ref(false)
const repairDecimateRatio = ref(0.5)
const repairPreviewVersionId = ref('')
const repairPreviewFingerprint = ref('')
const repairPreviewResult = ref<Record<string, any> | null>(null)
const governance = ref<AssetGovernanceStatus | null>(null)
const governanceLedger = ref<GovernanceLedger | null>(null)
const governanceBusy = ref(false)
const governanceLoadedKey = ref('')
let governanceRequestEpoch = 0
const governanceEditing = ref(false)
const governanceFormConfirmed = ref(false)
const bindingDiagnosis = ref<BindingDiagnosisStatus | null>(null)
const bindingDiagnoses = ref<BindingDiagnosisRecord[]>([])
const bindingDiagnosisBusy = ref(false)
const bindingDiagnosisJob = ref<Record<string, any> | null>(null)
const bindingDiagnosisError = ref('')
let bindingDiagnosisEpoch = 0
const governanceForm = reactive({
  sampleId: '',
  category: '',
  role: '',
  purpose: 'acceptance_coverage',
  sourceStatus: 'missing',
  sourceReference: '',
  sourceNote: '',
  authorizationStatus: 'missing',
  authorizationReference: '',
  authorizationNote: '',
  diagnosticPolicy: 'structural',
})

const asset = tab.asset
const version = computed(() => latestVersion(asset.value))
const previewVersion = computed(() => {
  if (!repairPreviewVersionId.value) return null
  return asset.value?.versions?.find((item) => item.version === repairPreviewVersionId.value) || null
})
const displayVersion = computed(() => previewVersion.value || version.value)
const inspection = computed(() => displayVersion.value?.inspection ?? null)
const previewUrl = computed(() => displayVersion.value?.glb_url ?? null)
const checks = computed<InspectionCheck[]>(() => inspection.value?.checks ?? [])
const activeCheck = computed(() => checks.value.find((c) => c.id === activeCheckId.value) ?? checks.value[0] ?? null)
const isStaticRoute = computed(() => ['building', 'static', 'environment'].includes(asset.value?.kind ?? ''))
const isHumanoid = computed(() => ['humanoid', 'unit', 'character'].includes(asset.value?.kind ?? ''))
const bindingPreprocessApplies = computed(() => isHumanoid.value)
const preprocessScopeNote = computed(() => {
  if (isHumanoid.value) return '本页只读检测，不改原件。以下默认值仅供后续绑前校准/绑定使用；只有进入骨骼绑定、预览并人工确认后才生成新版本。'
  if (isStaticRoute.value) return '静态建筑/环境跳过绑骨，不应用统一尺寸或自动贴地；静态导出保持源 GLB 逐字节不变。'
  return '只有未绑定人形模型才会在绑前校准中应用这些默认值；当前资产类别不会在这里改写原件。'
})
const governanceKey = computed(() => asset.value ? `${asset.value.id}:${version.value?.version ?? ''}:${asset.value.latest_version ?? ''}` : '')
const governanceReady = computed(() => Boolean(asset.value && governanceLoadedKey.value === governanceKey.value && !governanceBusy.value))
const hasWarning = computed(() => checks.value.some((c) => c.status === 'warn' || c.status === 'fail'))
const governanceBlocked = computed(() => Boolean(governance.value?.tracked && governance.value.gate_applies !== false && !governance.value.ok))
const governanceBadge = computed(() => {
  if (!governance.value) return '检查中'
  if (governance.value.status === 'diagnostic_only') return '仅诊断登记'
  if (!governance.value.tracked) return '普通编辑资产'
  return governance.value.ok ? '验收样本通过' : '治理阻断'
})
const governanceBadgeTone = computed(() => {
  if (!governance.value) return ''
  if (!governance.value.tracked) return ''
  return governance.value.ok ? 'badge-accent' : 'badge-danger'
})
const governanceLeadBlocker = computed(() => governance.value?.blocker_details?.[0] ?? null)
const governanceRecoveryLabel = computed(() => governance.value?.recovery?.label || '刷新治理底账')
const governancePrimaryLabel = computed(() => {
  if (governance.value?.registration) return '编辑验收登记（补充来源/授权）'
  if (governanceBlocked.value) return '登记为验收样本（填写来源授权）'
  return '刷新治理底账'
})
const governanceCoverageTags = computed(() => (governance.value?.coverage_tags || []) as string[])
const governanceFormVersion = computed(() => String(governance.value?.version || asset.value?.latest_version || version.value?.version || '—'))
const governanceFormSha = computed(() => String(governance.value?.sample?.sha256 || '—'))
const governanceCategoryPolicy = computed(() => {
  const category = governanceForm.category.trim().toLowerCase()
  const mapping = governanceLedger.value?.diagnostic_policy_by_category || {}
  return mapping[category] || 'structural'
})
const bindingDiagnosisRequired = computed(() => {
  if (governanceCategoryPolicy.value === 'binding_required' || governanceForm.diagnosticPolicy === 'binding_required') return true
  const sample = (governance.value?.sample || {}) as Record<string, any>
  return String(sample.category || '').trim().toLowerCase() === governanceForm.category.trim().toLowerCase()
    && String(sample.diagnostic_policy || '') === 'binding_required'
})
const bindingDiagnosisPassed = computed(() => Boolean(bindingDiagnosis.value?.valid && bindingDiagnosis.value?.status === 'passed'))
const bindingDiagnosisBadge = computed(() => {
  if (bindingDiagnosisBusy.value) return '诊断运行中'
  if (!bindingDiagnosis.value) return '未运行'
  if (bindingDiagnosisPassed.value) return '已通过并签发'
  if (bindingDiagnosis.value.status === 'invalid') return '诊断无效'
  return '诊断缺失'
})
const bindingDiagnosisDetail = computed(() => {
  if (bindingDiagnosisJob.value) {
    return `服务端任务 ${bindingDiagnosisJob.value.id}：${bindingDiagnosisJob.value.state}（${bindingDiagnosisJob.value.step || '等待'}）`
  }
  if (!bindingDiagnosis.value) return '尚未运行服务端 Blender 5.3.1 真实绑定诊断，保存登记将保持阻断。'
  if (bindingDiagnosisPassed.value) {
    const record = (bindingDiagnosis.value.record || {}) as Record<string, any>
    return `已签发记录 ${record.id || '—'} · Blender ${record.blender_version || '5.3.1'} · 报告 SHA ${String(record.report_sha256 || '').slice(0, 16)}…`
  }
  return bindingDiagnosis.value.reason || '缺少服务端签发的绑定诊断记录，不能靠请求体/JSON 自证。'
})
const bindingDiagnosisSaveBlocked = computed(() => bindingDiagnosisRequired.value && !bindingDiagnosisPassed.value)
const governanceMissingCoverage = computed(() => (governanceLedger.value?.coverage_matrix || []).filter((row) => row.kind === 'acceptance' && row.status !== 'covered'))
const governanceSummaryLine = computed(() => {
  const summary = governanceLedger.value?.summary
  if (!summary) return ''
  return `底账：${summary.catalog_paths} 路径 / ${summary.unique_sha256} 唯一 SHA / ${summary.duplicate_groups} 重复组 / 可计入覆盖 ${summary.eligible_records} 条 / 类别覆盖 ${summary.coverage_requirements_covered}/${summary.coverage_requirements_total}`
})
const governanceDimensions = computed<Array<{ label: string; value: string }>>(() => {
  const status = governance.value
  if (!status) return []
  if (!status.tracked) {
    return [
      { label: '覆盖资格', value: '普通编辑资产（不计入交付覆盖）' },
      { label: '治理底账', value: governanceLedger.value?.summary ? `${governanceLedger.value.summary.coverage_requirements_covered}/${governanceLedger.value.summary.coverage_requirements_total} 类别覆盖` : '加载中' },
    ]
  }
  if (status.status === 'diagnostic_only') {
    const diagnosticSample = (status.sample || {}) as Record<string, any>
    return [
      { label: '覆盖资格', value: '仅诊断登记（不计入交付覆盖）' },
      { label: '用途', value: 'diagnostic_only' },
      { label: '来源/授权', value: `${diagnosticSample.source?.status || 'missing'} / ${diagnosticSample.authorization?.status || 'missing'}` },
      { label: '诊断', value: diagnosticSample.diagnostic_status === 'completed' ? '结构诊断完成' : String(diagnosticSample.diagnostic_status || '未完成') },
    ]
  }
  const sample = (status.sample || {}) as Record<string, any>
  const blockers = new Set(status.blockers || [])
  const unique = blockers.has('sample_duplicate_content')
    ? '重复内容（阻断）'
    : blockers.has('sample_category_conflict')
      ? '类别冲突（阻断）'
      : '唯一'
  const source = sample.source?.status || 'missing'
  const authorization = sample.authorization?.status || 'missing'
  const diagnostic = String(sample.diagnostic_status || sample.diagnostic?.status || 'missing')
  const serverBinding = Boolean(sample.binding_diagnostic?.server_verified && sample.binding_diagnostic?.status === 'passed')
  const diagnosticLabel = String(sample.diagnostic_policy || '') === 'binding_required'
    ? (serverBinding ? '服务端绑定诊断通过' : '需运行真实绑定诊断')
    : diagnostic === 'completed' ? '结构诊断完成' : diagnostic === 'failed' ? '诊断失败' : diagnostic === 'missing' ? '诊断缺失' : diagnostic
  return [
    { label: '唯一性', value: unique },
    { label: '来源/授权', value: `${source} / ${authorization}` },
    { label: '诊断', value: diagnosticLabel },
    { label: '类别覆盖', value: governanceMissingCoverage.value.length ? `缺 ${governanceMissingCoverage.value.length} 类` : '类别已覆盖' },
  ]
})
const preprocess = computed(() => store.preprocessDefaults)
const repairPrecondition = computed(() => operationPrecondition(asset.value, 'mesh_repair', version.value?.version))
const repairIssue = computed(() => preconditionIssue(repairPrecondition.value))
const repairRecovery = computed(() => preconditionRecovery(repairPrecondition.value))
const staticExportPrecondition = computed(() => operationPrecondition(asset.value, 'static_export', version.value?.version))
const staticExportIssue = computed(() => isStaticRoute.value ? preconditionIssue(staticExportPrecondition.value) : '')
const staticExportRecovery = computed(() => preconditionRecovery(staticExportPrecondition.value))
const canEnterRig = computed(() => Boolean(asset.value) && !busy.value && !staticExportIssue.value && governanceReady.value && !governanceBlocked.value)
const hasRepairSelection = computed(() => repairFillHoles.value || repairRecalcNormals.value || repairDecimate.value)
const boundaryEdges = computed(() => Number(version.value?.inspection?.topology?.boundary_edges ?? 0))
const canFillHoles = computed(() => boundaryEdges.value > 0)
const repairParams = computed<Record<string, unknown>>(() => ({
  source_version: version.value?.version,
  fill_holes: repairFillHoles.value,
  recalc_normals: repairRecalcNormals.value,
  decimate: repairDecimate.value,
  decimate_ratio: Number(repairDecimateRatio.value),
  max_hole_edges: 64,
}))
const repairFingerprint = computed(() => JSON.stringify(repairParams.value))
const repairPreviewMatches = computed(() => Boolean(repairPreviewVersionId.value && repairPreviewFingerprint.value === repairFingerprint.value))
const canPreviewRepair = computed(() => Boolean(asset.value && version.value && hasRepairSelection.value && !busy.value && !repairIssue.value && governanceReady.value && !governanceBlocked.value))
const canApplyRepair = computed(() => Boolean(repairPreviewMatches.value && previewVersion.value?.state === 'candidate' && !busy.value && !repairIssue.value && governanceReady.value && !governanceBlocked.value))
const nextMode = computed(() => {
  if (isStaticRoute.value) return 'static_export'
  if (isHumanoid.value) return 'rigging'
  const kind = String(asset.value?.kind || '').toLowerCase()
  if (kind === 'equipment') return 'equipment'
  if (['mount', 'vehicle', 'chariot'].includes(kind)) return 'mounts'
  return 'inspect'
})
const nextActionLabel = computed(() => {
  if (nextMode.value === 'static_export') return '执行静态导出并复检'
  if (nextMode.value === 'rigging') return '进入骨骼绑定'
  if (nextMode.value === 'equipment') return '进入装备挂点'
  if (nextMode.value === 'mounts') return '进入骑乘装配'
  return '继续模型处理'
})
const nextActionIcon = computed(() => nextMode.value === 'static_export' ? 'download' : nextMode.value === 'rigging' ? 'bone' : 'model')

function checkIcon(status: InspectionCheck['status']): string {
  if (status === 'pass') return 'check'
  if (status === 'warn') return 'warning'
  if (status === 'fail') return 'x'
  return 'minus'
}

function updatePreprocess(key: string, value: any): void {
  store.preprocessDefaults[key] = value
  saveSetting('preprocess_defaults', { ...store.preprocessDefaults }).catch((error) => {
    pushToast(error instanceof Error ? error.message : String(error), 'error')
  })
}

function updateTargetHeight(event: Event): void {
  const input = event.target as HTMLInputElement
  const value = Number(input.value)
  if (!Number.isFinite(value) || value < 0.3 || value > 4) {
    input.value = String(preprocess.value.targetHeight)
    pushToast('目标身高必须在 0.3–4.0 m 之间', 'warning', 4200)
    return
  }
  updatePreprocess('targetHeight', Number(value.toFixed(2)))
}

function resetGovernanceForm(status: AssetGovernanceStatus | null): void {
  const registration = (status?.registration || {}) as Record<string, any>
  const sample = (status?.sample || {}) as Record<string, any>
  const source = (registration.source || sample.source || {}) as Record<string, any>
  const authorization = (registration.authorization || sample.authorization || {}) as Record<string, any>
  governanceForm.sampleId = String(registration.sample_id || '')
  governanceForm.category = String(registration.category || sample.category || asset.value?.kind || '')
  governanceForm.role = String(registration.role || sample.role || asset.value?.unit_type || asset.value?.kind || '')
  governanceForm.purpose = String(registration.purpose || sample.purpose || 'acceptance_coverage')
  governanceForm.sourceStatus = String(source.status || 'missing')
  governanceForm.sourceReference = String(source.reference || '')
  governanceForm.sourceNote = String(source.note || '')
  governanceForm.authorizationStatus = String(authorization.status || 'missing')
  governanceForm.authorizationReference = String(authorization.reference || '')
  governanceForm.authorizationNote = String(authorization.note || '')
  governanceForm.diagnosticPolicy = String(
    registration.diagnostic_policy || sample.diagnostic_policy || 'structural',
  )
  governanceFormConfirmed.value = false
  if (status) {
    bindingDiagnosis.value = (status.binding_diagnosis as BindingDiagnosisStatus | null | undefined) || null
  }
}

async function loadGovernance(): Promise<AssetGovernanceStatus | null> {
  const current = asset.value
  if (!current) {
    governance.value = null
    governanceLedger.value = null
    governanceLoadedKey.value = ''
    return null
  }
  const requestKey = governanceKey.value
  const epoch = ++governanceRequestEpoch
  governanceBusy.value = true
  if (governanceLoadedKey.value && governanceLoadedKey.value !== requestKey) {
    governance.value = null
    governanceLoadedKey.value = ''
  }
  try {
    const [status, ledger] = await Promise.all([
      apiRequest<AssetGovernanceStatus>(`/api/assets/${encodeURIComponent(current.id)}/governance`),
      apiRequest<GovernanceLedger>('/api/governance/ledger'),
    ])
    if (epoch !== governanceRequestEpoch) return null
    governance.value = status
    governanceLedger.value = ledger
    governanceLoadedKey.value = requestKey
    if (!governanceEditing.value) resetGovernanceForm(status)
    return status
  } catch (error) {
    if (epoch === governanceRequestEpoch) {
      governanceLoadedKey.value = ''
      pushToast(error instanceof Error ? error.message : String(error), 'error', 5200)
    }
    return null
  } finally {
    if (epoch === governanceRequestEpoch) governanceBusy.value = false
  }
}

async function refreshGovernance(): Promise<void> {
  if (governanceBusy.value) return
  const status = await loadGovernance()
  if (!status) return
  pushToast(status.ok ? '治理底账已刷新：当前状态通过' : `治理底账已刷新：${status.message}`, status.ok ? 'success' : 'warning', 5200)
}

function updateBindingDiagnosisPayload(payload: BindingDiagnosisListResponse): void {
  bindingDiagnosis.value = payload.latest || null
  bindingDiagnoses.value = payload.diagnoses || []
}

async function loadBindingDiagnoses(): Promise<void> {
  if (!asset.value) return
  const epoch = ++bindingDiagnosisEpoch
  try {
    const versionName = governanceFormVersion.value
    const query = versionName && versionName !== '—' ? `?version_name=${encodeURIComponent(versionName)}` : ''
    const payload = await apiRequest<BindingDiagnosisListResponse>(
      `/api/assets/${encodeURIComponent(asset.value.id)}/governance/diagnoses${query}`,
    )
    if (epoch !== bindingDiagnosisEpoch) return
    updateBindingDiagnosisPayload(payload)
  } catch (error) {
    if (epoch === bindingDiagnosisEpoch) {
      bindingDiagnosisError.value = error instanceof Error ? error.message : String(error)
    }
  }
}

async function pollBindingDiagnosisJob(jobId: string, epoch: number): Promise<void> {
  while (epoch === bindingDiagnosisEpoch) {
    try {
      const job = await apiRequest<Record<string, any>>(`/api/jobs/${encodeURIComponent(jobId)}`)
      if (epoch !== bindingDiagnosisEpoch) return
      bindingDiagnosisJob.value = job
      const state = String(job.state || '')
      if (['passed', 'failed', 'interrupted', 'cancelled'].includes(state)) {
        if (state !== 'passed') {
          bindingDiagnosisError.value = String(job.error_message || `绑定诊断任务状态：${state}`)
        }
        await loadBindingDiagnoses()
        await loadGovernance()
        if (state === 'passed') pushToast('真实绑定诊断通过，服务端已签发记录', 'success', 5200)
        else pushToast(`真实绑定诊断未通过：${bindingDiagnosisError.value}`, 'error', 6000)
        bindingDiagnosisBusy.value = false
        bindingDiagnosisJob.value = null
        return
      }
    } catch (error) {
      if (epoch === bindingDiagnosisEpoch) {
        bindingDiagnosisBusy.value = false
        bindingDiagnosisJob.value = null
        bindingDiagnosisError.value = error instanceof Error ? error.message : String(error)
        pushToast(`读取绑定诊断任务失败：${bindingDiagnosisError.value}`, 'error', 6000)
      }
      return
    }
    await new Promise((resolve) => window.setTimeout(resolve, 700))
  }
}

async function runBindingDiagnosis(force = false): Promise<void> {
  if (!asset.value || bindingDiagnosisBusy.value) return
  bindingDiagnosisBusy.value = true
  bindingDiagnosisError.value = ''
  const epoch = ++bindingDiagnosisEpoch
  try {
    const versionName = governanceFormVersion.value
    const payload = await apiRequest<BindingDiagnosisTriggerResponse>(
      `/api/assets/${encodeURIComponent(asset.value.id)}/governance/diagnose`,
      {
        method: 'POST',
        body: {
          version_name: versionName && versionName !== '—' ? versionName : undefined,
          force,
        },
      },
    )
    if (epoch !== bindingDiagnosisEpoch) return
    updateBindingDiagnosisPayload(payload)
    if (payload.reused_existing_diagnosis) {
      bindingDiagnosisBusy.value = false
      pushToast('已有可用的服务端真实绑定诊断记录', 'info', 4200)
      return
    }
    const job = payload.job
    if (!job) {
      bindingDiagnosisBusy.value = false
      return
    }
    bindingDiagnosisJob.value = job
    if (['queued', 'running'].includes(String(job.state || ''))) {
      void pollBindingDiagnosisJob(String(job.id), epoch)
      return
    }
    if (String(job.state) !== 'passed') {
      bindingDiagnosisError.value = String(job.error_message || `绑定诊断任务状态：${job.state}`)
    }
    await loadBindingDiagnoses()
    await loadGovernance()
    bindingDiagnosisBusy.value = false
    bindingDiagnosisJob.value = null
  } catch (error) {
    if (epoch === bindingDiagnosisEpoch) {
      bindingDiagnosisBusy.value = false
      bindingDiagnosisError.value = error instanceof Error ? error.message : String(error)
      pushToast(`绑定诊断无法启动：${bindingDiagnosisError.value}`, 'error', 5600)
    }
  }
}

function openGovernanceEditor(): void {
  if (!asset.value) return
  resetGovernanceForm(governance.value)
  governanceEditing.value = true
  void loadBindingDiagnoses()
}

function cancelGovernanceEditor(): void {
  governanceEditing.value = false
  resetGovernanceForm(governance.value)
}

function runGovernancePrimary(): void {
  if (governance.value?.registration || governanceBlocked.value) {
    openGovernanceEditor()
    return
  }
  void refreshGovernance()
}

async function saveGovernanceRegistration(): Promise<void> {
  if (!asset.value || governanceBusy.value) return
  if (!governanceFormConfirmed.value) {
    pushToast('请先勾选“这是负责人提供的真实来源/授权记录”，保存不会自动把自证当作已授权。', 'warning', 5200)
    return
  }
  if (!governanceForm.category.trim() || !governanceForm.role.trim()) {
    pushToast('登记必须填写类别与角色', 'warning', 4600)
    return
  }
  if (bindingDiagnosisSaveBlocked.value) {
    pushToast('该类别需要先在服务端运行并通过真实 Blender 5.3.1 绑定诊断，不能靠请求体/JSON 自证。', 'warning', 6000)
    return
  }
  governanceBusy.value = true
  try {
    const body = {
      sample_id: governanceForm.sampleId.trim() || undefined,
      category: governanceForm.category.trim(),
      role: governanceForm.role.trim(),
      purpose: governanceForm.purpose,
      source: {
        status: governanceForm.sourceStatus,
        reference: governanceForm.sourceReference.trim(),
        note: governanceForm.sourceNote.trim(),
      },
      authorization: {
        status: governanceForm.authorizationStatus,
        reference: governanceForm.authorizationReference.trim(),
        note: governanceForm.authorizationNote.trim(),
      },
      diagnostic_policy: governanceForm.diagnosticPolicy,
    }
    await apiRequest(`/api/assets/${encodeURIComponent(asset.value.id)}/governance`, { method: 'PUT', body })
    await loadAsset(asset.value.id)
    governanceEditing.value = false
    const status = await loadGovernance()
    if (status?.ok) pushToast('验收登记已保存，治理门禁通过', 'success', 5200)
    else if (status) pushToast(`登记已保存，但治理仍阻断：${status.message}`, 'warning', 5600)
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 5600)
  } finally {
    governanceBusy.value = false
  }
}

async function unregisterGovernance(): Promise<void> {
  if (!asset.value || governanceBusy.value) return
  governanceBusy.value = true
  try {
    await apiRequest(`/api/assets/${encodeURIComponent(asset.value.id)}/governance`, { method: 'DELETE' })
    await loadAsset(asset.value.id)
    const status = await loadGovernance()
    if (status?.status === 'ordinary') {
      pushToast('已取消验收登记，资产恢复为普通编辑资产', 'info', 5200)
    } else if (status) {
      pushToast(`已取消验收登记，但仍有覆盖标签或治理阻断：${status.message}`, 'warning', 5600)
    }
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 5200)
  } finally {
    governanceBusy.value = false
  }
}

async function removeGovernanceTags(): Promise<void> {
  if (!asset.value || governanceBusy.value) return
  governanceBusy.value = true
  try {
    await apiRequest(`/api/assets/${encodeURIComponent(asset.value.id)}/governance/tags`, { method: 'DELETE' })
    await loadAsset(asset.value.id)
    const status = await loadGovernance()
    if (status?.status === 'ordinary') {
      pushToast('已移除交付覆盖标签，资产恢复普通编辑资产', 'info', 5200)
    } else if (status) {
      pushToast(`已移除覆盖标签，但仍有验收登记或治理阻断：${status.message}`, 'warning', 5600)
    }
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 5200)
  } finally {
    governanceBusy.value = false
  }
}

watch(() => governanceForm.category, () => {
  const policy = governanceLedger.value?.diagnostic_policy_by_category?.[governanceForm.category.trim().toLowerCase()]
  if (policy === 'binding_required') governanceForm.diagnosticPolicy = 'binding_required'
})

onBeforeUnmount(() => {
  bindingDiagnosisEpoch += 1
})

async function refreshInspection(): Promise<void> {
  if (!asset.value || busy.value) return
  const targetAssetId = asset.value.id
  const targetVersion = version.value?.version
  busy.value = true
  busyLabel.value = '正在重新检查…'
  repairPreviewVersionId.value = ''
  repairPreviewFingerprint.value = ''
  try {
    const job = await runJob('inspect', targetAssetId, targetVersion ? { source_version: targetVersion } : {})
    if (job.state !== 'passed') throw new Error(job.error_message || '模型检查任务未通过')
    await loadAsset(targetAssetId)
    activeCheckId.value = ''
    pushToast(`模型结构检查已更新：${String(job.result?.version || targetVersion || '当前版本')}`, 'success')
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 4600, { label: '打开任务中心', to: '/tasks' })
  } finally {
    busy.value = false
    busyLabel.value = ''
  }
}

async function previewRepair(): Promise<void> {
  if (!asset.value || !version.value || !canPreviewRepair.value) return
  busy.value = true
  busyLabel.value = '正在生成网格修复候选…'
  try {
    const params = { ...repairParams.value, preview: true }
    const job = await runJob('mesh_repair', asset.value.id, params)
    if (job.state !== 'passed') throw new Error(job.error_message || '网格修复预览未通过')
    const result = (job.result || {}) as Record<string, any>
    if (result.candidate !== true) {
      repairPreviewVersionId.value = ''
      repairPreviewFingerprint.value = ''
      await loadAsset(asset.value.id)
      pushToast(`相同参数已发布为 ${String(result.version || '')}，无需重复预览或确认应用`, 'info', 5200)
      return
    }
    repairPreviewVersionId.value = String(result.version || '')
    repairPreviewFingerprint.value = repairFingerprint.value
    repairPreviewResult.value = (result.repair || {}) as Record<string, any>
    await loadAsset(asset.value.id)
    pushToast(`已生成修复候选 ${String(result.version || '')}，尚未发布；请检查后确认应用`, 'success')
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 5600, { label: '打开任务中心', to: '/tasks' })
  } finally {
    busy.value = false
    busyLabel.value = ''
  }
}

async function applyRepair(): Promise<void> {
  if (!asset.value || !version.value || !canApplyRepair.value) return
  busy.value = true
  busyLabel.value = '正在确认应用已复检候选…'
  try {
    const params = { ...repairParams.value, preview: false }
    const job = await runJob('mesh_repair', asset.value.id, params)
    if (job.state !== 'passed') throw new Error(job.error_message || '网格修复应用未通过')
    const result = (job.result || {}) as Record<string, any>
    repairPreviewResult.value = (result.repair || repairPreviewResult.value || {}) as Record<string, any>
    repairPreviewVersionId.value = ''
    repairPreviewFingerprint.value = ''
    await loadAsset(asset.value.id)
    activeCheckId.value = ''
    pushToast(`候选 ${String(result.version || '')} 已确认发布并设为当前版本；技术复检结果来自预览阶段`, 'success', 5600)
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 5600, { label: '打开任务中心', to: '/tasks' })
  } finally {
    busy.value = false
    busyLabel.value = ''
  }
}

function cancelRepairPreview(): void {
  const retained = repairPreviewVersionId.value
  repairPreviewVersionId.value = ''
  repairPreviewFingerprint.value = ''
  pushToast(`已退出修复预览；候选 ${retained || ''} 保留为未发布历史版本，原始文件未改动`, 'info', 5200)
}

function resetViewer(): void {
  viewerRef.value?.resetView()
}

function openRecovery(route?: string): void {
  if (route) void router.push(route)
}

async function startStaticExport(): Promise<void> {
  if (!asset.value || busy.value) return
  if (staticExportIssue.value) {
    pushToast(staticExportIssue.value, 'warning', 5200)
    return
  }
  const targetAssetId = asset.value.id
  busy.value = true
  busyLabel.value = '静态导出并验证中…'
  try {
    const job = await runJob('static_export', targetAssetId, {})
    if (job.state !== 'passed') throw new Error(job.error_message || '静态导出任务未通过')
    await loadAsset(targetAssetId)
    activeCheckId.value = ''
    pushToast('静态导出已完成并通过 Godot 导入验证', 'success')
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error', 5200)
  } finally {
    busy.value = false
    busyLabel.value = ''
  }
}

async function enterNext(): Promise<void> {
  if (!asset.value) return
  if (!governanceReady.value) {
    pushToast('治理门禁仍在核对，请稍候或点击“刷新治理底账”', 'info', 4200)
    return
  }
  if (governanceBlocked.value) {
    pushToast(governance.value?.message || '验收/交付覆盖样本未通过治理门禁', 'warning', 5200)
    return
  }
  if (nextMode.value === 'static_export') {
    await startStaticExport()
    return
  }
  openAssetTab(asset.value.id)
  if (nextMode.value === 'equipment') await router.push('/model/equipment')
  else if (nextMode.value === 'mounts') await router.push('/model/mounts')
  else await router.push('/model/rigging')
}

watch(
  checks,
  (list) => {
    if (!activeCheckId.value || !list.some((c) => c.id === activeCheckId.value)) {
      activeCheckId.value = (list.find((c) => c.status === 'fail') ?? list.find((c) => c.status === 'warn') ?? list[0])?.id ?? ''
    }
  },
  { immediate: true },
)

watch(
  () => [asset.value?.name, version.value?.version, activeCheck.value?.label],
  () => setStatusLeft(`${asset.value?.name ?? '未选择资产'} · 模型检查 · ${version.value?.version ?? '—'} · ${activeCheck.value?.label ?? '等待检查'}`),
  { immediate: true },
)

watch(governanceKey, (key) => {
  if (!key) return
  void loadGovernance()
}, { immediate: true })

watch(boundaryEdges, (count) => {
  if (count <= 0) repairFillHoles.value = false
})

watch(previewUrl, () => { viewerReady.value = false })

watch(
  () => asset.value?.id,
  () => {
    repairPreviewVersionId.value = ''
    repairPreviewFingerprint.value = ''
    repairPreviewResult.value = null
  },
)

onMounted(async () => {
  await initializeStore()
  if (tab.assetId.value) openAssetTab(tab.assetId.value)
})
</script>

<template>
  <div class="inspect-shell">
    <ModelSubnav />
    <div class="page inspect-page">
      <template v-if="asset">
        <section class="governance-banner panel">
          <div class="governance-card" :class="{ blocked: governanceBlocked }">
            <div class="governance-card-head">
              <b>测试/验收治理</b>
              <span class="badge" :class="governanceBadgeTone">{{ governanceBadge }}</span>
            </div>
            <p class="governance-message">{{ governance?.message || '正在读取治理底账…' }}</p>
            <div v-if="governanceLeadBlocker" class="governance-blocker">
              <Icon name="warning" :size="13" />
              <span>{{ governanceLeadBlocker.label }}：{{ governanceLeadBlocker.message }}</span>
            </div>
            <div v-if="governanceDimensions.length" class="governance-dimensions">
              <div v-for="item in governanceDimensions" :key="item.label"><span>{{ item.label }}</span><b>{{ item.value }}</b></div>
            </div>
            <div v-if="governanceMissingCoverage.length" class="small muted governance-coverage">
              缺项：{{ governanceMissingCoverage.slice(0, 3).map((row) => row.label).join('、') }}<span v-if="governanceMissingCoverage.length > 3"> 等 {{ governanceMissingCoverage.length }} 项</span>
            </div>
            <div class="small muted governance-summary">{{ governanceSummaryLine }}</div>
            <div class="row governance-actions">
              <button class="btn btn-sm btn-primary" type="button" :disabled="governanceBusy" @click="runGovernancePrimary">{{ governanceBusy ? '检查中…' : governancePrimaryLabel }}</button>
              <button v-if="governanceCoverageTags.length" class="btn btn-sm" type="button" :disabled="governanceBusy" @click="removeGovernanceTags">移除交付覆盖标签</button>
              <button v-if="governance?.registration" class="btn btn-sm" type="button" :disabled="governanceBusy" @click="unregisterGovernance">取消验收登记</button>
            </div>
            <div v-if="governanceEditing" class="governance-form">
              <div class="governance-identity">
                <span>资产 ID：<b class="mono">{{ asset.id }}</b></span>
                <span>版本：<b class="mono">{{ governanceFormVersion }}</b></span>
                <span>SHA-256：<b class="mono">{{ governanceFormSha }}</b></span>
              </div>
              <label><span>类别 category</span><input v-model="governanceForm.category" name="governance-category" type="text" /></label>
              <label><span>角色 role</span><input v-model="governanceForm.role" name="governance-role" type="text" /></label>
              <label><span>用途 purpose</span><select v-model="governanceForm.purpose" name="governance-purpose"><option value="acceptance_coverage">acceptance_coverage</option><option value="delivery_coverage">delivery_coverage</option><option value="diagnostic_only">diagnostic_only</option></select></label>
              <label><span>诊断策略</span><select v-model="governanceForm.diagnosticPolicy" name="governance-diagnostic-policy"><option value="structural">structural（结构检查）</option><option value="binding_required">binding_required（真实 Blender 绑定诊断）</option></select></label>
              <div v-if="bindingDiagnosisRequired" class="governance-diagnosis">
                <div class="governance-diagnosis-head">
                  <b>真实绑定诊断（Blender 5.3.1）</b>
                  <span class="badge" :class="bindingDiagnosisPassed ? 'badge-accent' : (bindingDiagnosisBusy ? '' : 'badge-danger')">{{ bindingDiagnosisBadge }}</span>
                </div>
                <p class="small muted">{{ bindingDiagnosisDetail }}</p>
                <p v-if="bindingDiagnosisError" class="small warn-text">{{ bindingDiagnosisError }}</p>
                <p class="small muted">服务端会对当前版本临时副本实际运行 Blender 并保存报告；客户端提交的 diagnostic JSON 不会被信任，诊断缺失/无效时登记保持阻断。</p>
                <button class="btn btn-sm" type="button" :disabled="bindingDiagnosisBusy" @click="runBindingDiagnosis(bindingDiagnosisPassed)">{{ bindingDiagnosisBusy ? '正在运行真实绑定诊断…' : (bindingDiagnosisPassed ? '重新运行真实绑定诊断' : '运行真实绑定诊断') }}</button>
              </div>
              <label><span>来源状态</span><select v-model="governanceForm.sourceStatus" name="governance-source-status"><option value="missing">missing</option><option value="unknown">unknown</option><option value="verified">verified</option></select></label>
              <label><span>来源引用</span><input v-model="governanceForm.sourceReference" name="governance-source-reference" type="text" placeholder="来源记录 / 授权文件引用" /></label>
              <label><span>来源说明</span><input v-model="governanceForm.sourceNote" name="governance-source-note" type="text" /></label>
              <label><span>授权状态</span><select v-model="governanceForm.authorizationStatus" name="governance-authorization-status"><option value="missing">missing</option><option value="unknown">unknown</option><option value="pending">pending</option><option value="internal_only">internal_only</option><option value="cleared">cleared</option><option value="approved">approved</option></select></label>
              <label><span>授权引用</span><input v-model="governanceForm.authorizationReference" name="governance-authorization-reference" type="text" placeholder="授权/许可记录引用" /></label>
              <label><span>授权说明</span><input v-model="governanceForm.authorizationNote" name="governance-authorization-note" type="text" /></label>
              <label class="governance-confirm"><input v-model="governanceFormConfirmed" name="governance-confirm" type="checkbox" /> 这是负责人提供的真实来源/授权记录，我确认保存后按服务端门禁重新计算</label>
              <div class="row governance-actions">
                <button class="btn btn-sm btn-primary" type="button" :disabled="governanceBusy || bindingDiagnosisSaveBlocked" :title="bindingDiagnosisSaveBlocked ? '请先运行并通过服务端真实绑定诊断' : ''" @click="saveGovernanceRegistration">保存验收登记并重新检查</button>
                <button class="btn btn-sm" type="button" :disabled="governanceBusy" @click="cancelGovernanceEditor">取消</button>
              </div>
            </div>
          </div>
        </section>
        <aside class="inspect-checks panel">
          <div class="panel-head">检查结果<span class="spacer" /><span class="badge" :class="inspection?.ok ? 'badge-accent' : 'badge-danger'">{{ inspection?.ok ? '技术通过' : '需处理' }}</span></div>
          <div class="inspect-check-body">
            <div v-if="!checks.length" class="empty-state small-empty"><div class="empty-icon"><Icon name="search" :size="22" /></div><p>尚未生成检查结果</p><button class="btn btn-sm" :disabled="busy" @click="refreshInspection">运行检查</button></div>
            <div v-else class="check-list">
              <button v-for="item in checks" :key="item.id" class="check-item" :class="{ selected: activeCheckId === item.id }" type="button" @click="activeCheckId = item.id">
                <span class="check-icon" :class="item.status"><Icon :name="checkIcon(item.status)" :size="16" /></span>
                <span class="check-copy"><span class="check-name">{{ item.label }}</span><span class="check-detail ellipsis">{{ item.detail }}</span></span>
              </button>
            </div>
          </div>
          <div v-if="activeCheck" class="check-summary">
            <div class="small muted"><TermHelp :term="activeCheck.label" /></div>
            <div class="check-summary-title">{{ activeCheck.status === 'pass' ? '检查通过' : activeCheck.status === 'warn' ? '需要留意' : activeCheck.status === 'fail' ? '检查未通过' : '未检查' }}</div>
            <p>{{ activeCheck.detail }}</p>
            <button class="btn btn-sm btn-wide" type="button" disabled title="当前检查器没有逐项 3D 定位接口；请按检查项文字人工复核"><Icon name="focus" :size="14" /> 3D 定位（未开放）</button>
            <p class="small muted check-locator-note">当前检查报告不含逐项 3D 坐标，不能自动定位；请结合中央预览人工复核。</p>
          </div>
          <div class="warnings-box" v-if="inspection?.warnings?.length">
            <div class="small muted">提示</div>
            <div v-for="w in inspection.warnings.slice(0, 3)" :key="w" class="warning-line"><Icon name="info" :size="13" /> {{ w }}</div>
          </div>
        </aside>

        <section class="inspect-center panel">
          <div class="panel-head">
            <span>{{ previewVersion ? '修复候选预览' : '当前版本检查' }}</span>
            <span class="badge" :class="{ 'badge-accent': Boolean(previewVersion) }">{{ displayVersion?.version }} · {{ displayVersion?.operation === 'import' ? '原始导入' : previewVersion ? '候选未发布' : '已生成版本' }}</span>
            <span class="spacer" />
            <span class="small muted">{{ previewVersion ? '候选已通过技术门禁，等待确认发布' : '原始文件只读 · 修复先生成候选' }}</span>
          </div>
          <div class="inspect-viewer">
            <div class="viewer-frame">
              <span class="viewer-label">{{ previewVersion ? `修复候选 ${previewVersion.version} 预览` : '当前版本预览' }}</span>
              <GlbViewer ref="viewerRef" :glb-url="previewUrl" :interactive="true" :show-grid="true" :show-axes="true" :wireframe="wireframe" view-direction="SE" @ready="viewerReady = true" />
            </div>
          </div>
          <div class="inspect-toolbar">
            <div class="viewer-toolbar static-toolbar">
              <button type="button" :class="{ active: wireframe }" @click="wireframe = !wireframe"><Icon name="cube" :size="15" /> 线框</button>
              <button type="button" :disabled="!viewerReady" :title="viewerReady ? '复位到初始居中视角；只改变预览相机，不改模型' : '模型加载完成后可居中复位'" @click="resetViewer"><Icon name="focus" :size="15" /> 居中复位</button>
              <span class="toolbar-note"><Icon name="info" :size="13" /> 只读预览 · 相机不写回</span>
            </div>
            <span class="inspect-file" :title="`${asset.source_filename || asset.name} · ${asset.id}`"><Icon name="cube" :size="14" /> {{ asset.source_filename || asset.name }} · {{ asset.id }}</span>
          </div>
        </section>

        <aside class="inspect-settings inspector-panel panel">
          <div class="panel-head">预处理设置 · 当前页只读</div>
          <div class="panel-body">
            <div class="preprocess-boundary small muted" data-preprocess-scope="inspect-read-only"><Icon name="info" :size="13" /><span>{{ preprocessScopeNote }}</span></div>
            <div class="setting-line"><span class="grow"><TermHelp term="统一尺寸" /></span><ToggleSwitch :model-value="Boolean(preprocess.normalizeSize)" :disabled="!bindingPreprocessApplies || busy" :title="bindingPreprocessApplies ? '仅保存到后续绑前校准/绑定，本页不缩放模型' : '当前资产类别不执行人形绑前归一化'" @update:model-value="updatePreprocess('normalizeSize', $event)" /></div>
            <div class="setting-line compact"><label class="small muted" for="inspect-target-height">目标身高（后续绑定）</label><input id="inspect-target-height" class="preprocess-height-input" type="number" min="0.3" max="4" step="0.01" :value="preprocess.targetHeight" :disabled="!bindingPreprocessApplies || busy" @change="updateTargetHeight" /><span class="mono small">m</span></div>
            <div class="setting-line"><span class="grow"><TermHelp term="自动贴地" /></span><ToggleSwitch :model-value="Boolean(preprocess.autoGround)" :disabled="!bindingPreprocessApplies || busy" :title="bindingPreprocessApplies ? '仅在后续绑前校准/绑定中应用，本页不改原件' : '当前资产类别不执行人形绑前贴地'" @update:model-value="updatePreprocess('autoGround', $event)" /></div>
            <div class="setting-line"><span class="grow">校正朝向 <span class="muted small">未开放</span></span><ToggleSwitch :model-value="Boolean(preprocess.correctOrientation)" disabled title="当前仅展示 Y-up 检查结果，自动朝向修正尚未实现" /></div>
            <div class="preprocess-unavailable"><Icon name="warning" :size="13" /><span>校正朝向未实现：当前只检查 Y-up 与尺寸，不会旋转原件。请先在 Blender 中转正并重新导入独立副本。</span><button class="link-button" type="button" @click="router.push('/library')">返回资产库重新导入</button></div>
            <div class="divider" />
            <div class="setting-block-title">网格修复 <span class="help-dot" title="在隔离副本中执行；先预览，确认后才发布新版本，原始文件不可覆盖">?</span></div>
            <label class="check-line" :class="{ disabled: busy || !version || !canFillHoles }" :title="canFillHoles ? '仅修复闭合小孔洞；先预览再确认' : '当前模型边界边为 0，没有可填补的孔洞'">
              <input v-model="repairFillHoles" type="checkbox" :disabled="busy || !version || !canFillHoles" />
              填补闭合小孔洞
              <span class="muted small">边界 {{ version?.inspection?.topology?.boundary_edges ?? '—' }} 条</span>
            </label>
            <label class="check-line" :class="{ disabled: busy || !version }">
              <input v-model="repairRecalcNormals" type="checkbox" :disabled="busy || !version" />
              重算面法线方向
            </label>
            <label class="check-line" :class="{ disabled: busy || !version }">
              <input v-model="repairDecimate" type="checkbox" :disabled="busy || !version" />
              安全减面预览（默认关闭）
            </label>
            <div v-if="repairDecimate" class="decimate-row">
              <label><TermHelp term="保留比例" /></label>
              <input v-model.number="repairDecimateRatio" type="range" min="0.1" max="0.9" step="0.05" :disabled="busy" />
              <span class="mono">{{ Math.round(repairDecimateRatio * 100) }}%</span>
            </div>
            <div v-if="previewVersion && !repairPreviewMatches" class="phase-banner warning compact-banner"><Icon name="warning" :size="15" /><span>修复参数已变更，当前候选 {{ previewVersion.version }} 已过期；请重新预览后再应用。</span></div>
            <div v-else-if="previewVersion" class="phase-banner info compact-banner"><Icon name="info" :size="15" /><span>候选 {{ previewVersion.version }} 已在预览阶段通过 GLB 与 Godot 技术复检，尚未发布；确认应用只激活该不可变候选，不重复运行 Blender，退出预览也不会删除候选或改动源文件。</span></div>
            <div v-else class="phase-banner warning compact-banner"><Icon name="warning" :size="15" /><span>原始 GLB 保持只读。请选择操作并先“预览修复”，不会直接覆盖源文件。{{ hasWarning ? '当前有提示项，需人工复核贴图与轮廓。' : '当前未发现阻断性结构问题。' }}</span></div>
            <div v-if="repairPreviewResult" class="repair-result-box">
              <b>最近一次修复结果</b>
              <span>三角面 {{ repairPreviewResult.before_topology?.triangles ?? '—' }} → {{ repairPreviewResult.after_topology?.triangles ?? '—' }}</span>
              <span>边界边 {{ repairPreviewResult.before_topology?.boundary_edges ?? '—' }} → {{ repairPreviewResult.after_topology?.boundary_edges ?? '—' }}</span>
              <span v-if="repairPreviewResult.texture_recheck_required" class="warn-text">贴图/UV 映射发生变化：技术复检通过不等于美术验收，请人工复核纹理与轮廓。</span>
              <span v-for="warning in (repairPreviewResult.warnings || [])" :key="warning" class="warn-text">{{ warning }}</span>
            </div>
            <div class="inspect-stats" v-if="inspection?.bounds">
              <div><span>高度</span><b class="mono">{{ inspection.bounds.height.toFixed(3) }} m</b></div>
              <div><span>贴地</span><b class="mono">{{ inspection.bounds.ground_y.toFixed(3) }} m</b></div>
              <div><span>三角面</span><b class="mono">{{ inspection.summary?.triangle_count ?? '—' }}</b></div>
              <div><span>骨骼</span><b class="mono">{{ inspection.rig?.has_skin ? `${inspection.rig.joint_count} 骨` : '未绑定' }}</b></div>
            </div>
          </div>
          <div class="inspector-footer primary-stack">
            <button class="btn btn-wide" type="button" :disabled="busy" @click="refreshInspection"><Icon name="refresh" :size="15" /> {{ busy && busyLabel === '正在重新检查…' ? busyLabel : '重新检测当前版本' }}</button>
            <button class="btn btn-primary btn-wide btn-lg" type="button" :disabled="!canEnterRig" :title="staticExportIssue || (governanceBlocked ? governance?.message : (!governanceReady ? '正在核对治理门禁' : ''))" @click="enterNext">
              <Icon :name="nextActionIcon" :size="17" />
              {{ busy ? busyLabel : nextActionLabel }}
            </button>
            <div v-if="!governanceReady && !governanceBlocked" class="small muted governance-footer-note">治理底账核对中；完成后启用下一步。</div>
            <div v-if="governanceBlocked" class="small warn-text governance-footer-note">{{ governance?.message }} <button class="link-button" type="button" :disabled="governanceBusy" @click="runGovernancePrimary">{{ governancePrimaryLabel }}</button></div>
            <div v-if="isStaticRoute && staticExportIssue" class="small warn-text">{{ staticExportIssue }} <button v-if="staticExportRecovery" class="link-button" type="button" @click="openRecovery(staticExportRecovery.route)">{{ staticExportRecovery.label }}</button></div>
            <div v-else-if="isStaticRoute" class="small muted center-note">静态建筑/环境会跳过绑骨与动作，直接进入 Godot 静态验证。</div>
            <button class="btn btn-wide btn-sm" type="button" :disabled="!canPreviewRepair" :title="repairIssue || (governanceBlocked ? governance?.message : (!governanceReady ? '治理门禁核对中' : (!hasRepairSelection ? '请先选择至少一项网格修复操作' : '')))" @click="previewRepair"><Icon name="search" :size="14" /> {{ busy && busyLabel.includes('修复候选') ? busyLabel : '预览修复（不发布）' }}</button>
            <button v-if="previewVersion && previewVersion.state === 'candidate'" class="btn btn-primary btn-wide btn-sm" type="button" :disabled="!canApplyRepair" :title="repairIssue || (governanceBlocked ? governance?.message : (!governanceReady ? '治理门禁核对中' : ''))" @click="applyRepair"><Icon name="check" :size="14" /> {{ busy && busyLabel.includes('确认应用') ? busyLabel : '确认应用已复检候选' }}</button>
            <div v-if="repairIssue" class="small warn-text">{{ repairIssue }} <button v-if="repairRecovery && repairRecovery.route !== '/model/inspect'" class="link-button" type="button" @click="openRecovery(repairRecovery.route)">{{ repairRecovery.label }}</button></div>
            <button v-if="previewVersion && previewVersion.state === 'candidate'" class="btn btn-wide btn-sm" type="button" :disabled="busy" @click="cancelRepairPreview">退出预览（候选保留）</button>
          </div>
        </aside>
      </template>

      <div v-else class="empty-state panel full-empty">
        <div class="empty-icon"><Icon name="model" :size="28" /></div>
        <h3>先从资产库选择一个 GLB</h3>
        <p>模型检查页只展示真实的 GLB 结构、材质、拓扑和骨骼摘要，不会在缺少资产时伪造结果。</p>
        <button class="btn btn-primary" type="button" @click="router.push('/library')">返回资产库</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.inspect-shell { min-height: 100%; display: flex; flex-direction: column; }
.inspect-page { flex: 1; min-height: 0; display: grid; grid-template-columns: 286px minmax(0, 1fr) 292px; grid-template-rows: auto minmax(0, 1fr); gap: 12px; height: calc(100vh - 148px); min-height: 540px; padding-top: 12px; }
.inspect-checks { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.inspect-check-body { flex: 1; min-height: 0; overflow: auto; padding: 8px; }
.inspect-check-body .check-item { padding: 9px 10px; }
.inspect-check-body .check-detail { max-width: 220px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.check-summary { padding: 12px 13px; border-top: 1px solid var(--stroke-soft); background: var(--surface-subtle); }
.check-summary-title { margin: 4px 0 5px; font-size: 14px; font-weight: 650; }
.check-summary p { margin: 0 0 10px; font-size: 12px; color: var(--text-secondary); line-height: 1.45; }
.check-locator-note { margin: 7px 0 0 !important; font-size: 10.5px !important; line-height: 1.4; }
.warnings-box { padding: 10px 13px; border-top: 1px solid var(--stroke-soft); }
.warning-line { display: flex; align-items: flex-start; gap: 5px; margin-top: 5px; color: var(--warning); font-size: 11.5px; line-height: 1.35; }
.inspect-center { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.inspect-viewer { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; padding: 10px; }
.inspect-viewer .viewer-frame { min-height: 0; }
.inspect-toolbar { height: 46px; display: flex; align-items: center; padding: 0 12px; border-top: 1px solid var(--stroke-soft); position: relative; }
.static-toolbar { position: static; transform: none; margin: 0 auto; background: var(--input-bg); }
.toolbar-note { display: inline-flex; align-items: center; gap: 4px; padding: 0 8px; color: var(--text-muted); font-size: 11px; }
.inspect-file { margin-left: auto; min-width: 0; max-width: 58%; display: inline-flex; align-items: center; gap: 6px; color: var(--text-muted); font-size: 11px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.inspect-settings .panel-body { padding: 13px 14px; }
.preprocess-boundary { display: flex; align-items: flex-start; gap: 6px; margin-bottom: 7px; padding: 8px 9px; border: 1px solid var(--info-border); border-radius: 6px; background: var(--info-soft); color: var(--info); line-height: 1.4; }
.preprocess-boundary svg, .preprocess-unavailable svg { flex: none; margin-top: 2px; }
.preprocess-unavailable { display: flex; align-items: flex-start; flex-wrap: wrap; gap: 5px 6px; margin: 2px 0 7px; padding: 7px 9px; border: 1px solid var(--warning-border); border-radius: 6px; background: var(--warning-soft); color: var(--warning); font-size: 10.5px; line-height: 1.4; }
.preprocess-unavailable span { flex: 1 1 190px; }
.preprocess-height-input { width: 76px; height: 27px !important; padding: 0 6px !important; text-align: right; }
.setting-line { display: flex; align-items: center; gap: 8px; min-height: 38px; color: var(--text); font-size: 13px; }
.setting-line.compact { min-height: 30px; padding-left: 3px; gap: 6px; }
.setting-block-title { display: flex; align-items: center; gap: 5px; margin: 4px 0 9px; font-size: 13px; font-weight: 600; }
.check-line { display: flex; align-items: center; gap: 8px; height: 32px; font-size: 12.5px; color: var(--text-secondary); }
.check-line.disabled { opacity: 0.64; }
.check-line .muted { margin-left: auto; }
.decimate-row { display: grid; grid-template-columns: 58px minmax(0, 1fr) 40px; align-items: center; gap: 6px; height: 30px; color: var(--text-secondary); font-size: 11.5px; }
.decimate-row input { width: 100%; }
.repair-result-box { display: flex; flex-direction: column; gap: 4px; margin: 9px 0; padding: 9px 10px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); font-size: 11px; color: var(--text-secondary); }
.repair-result-box b { color: var(--text); font-size: 11.5px; }
.compact-banner { padding: 9px 10px; font-size: 11.5px; margin: 9px 0 13px; }
.inspect-stats { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; }
.inspect-stats > div { display: flex; flex-direction: column; gap: 3px; padding: 8px 9px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); }
.inspect-stats span { color: var(--text-muted); font-size: 10.5px; }
.inspect-stats b { font-size: 12px; font-weight: 600; }
.governance-banner { grid-column: 1 / -1; min-height: 0; padding: 10px 12px; }
.governance-banner .governance-card { margin-top: 0; }
.governance-banner .governance-dimensions { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.governance-card { margin-top: 10px; padding: 9px 10px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); display: flex; flex-direction: column; gap: 6px; }
.governance-card.blocked { border-color: rgba(255, 137, 139, 0.42); background: rgba(255, 137, 139, 0.06); }
.governance-card-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 12px; }
.governance-message { margin: 0; font-size: 11px; line-height: 1.4; color: var(--text-secondary); }
.governance-blocker { display: flex; align-items: flex-start; gap: 5px; font-size: 10.5px; line-height: 1.35; color: var(--warning); }
.governance-dimensions { display: grid; grid-template-columns: 1fr 1fr; gap: 4px 6px; }
.governance-dimensions > div { display: flex; flex-direction: column; gap: 1px; min-width: 0; padding: 4px 5px; border: 1px solid var(--stroke-soft); border-radius: 4px; }
.governance-dimensions span { color: var(--text-muted); font-size: 9.5px; }
.governance-dimensions b { color: var(--text-secondary); font-size: 10px; font-weight: 500; line-height: 1.25; overflow-wrap: anywhere; }
.governance-coverage, .governance-summary { line-height: 1.35; font-size: 10.5px; }
.governance-actions { gap: 6px; flex-wrap: wrap; margin-top: 1px; }
.governance-form { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px 8px; padding-top: 7px; border-top: 1px solid var(--stroke-soft); }
.governance-identity { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: 4px 14px; color: var(--text-muted); font-size: 10px; }
.governance-identity b { color: var(--text-secondary); font-weight: 500; overflow-wrap: anywhere; }
.governance-form label { display: flex; flex-direction: column; gap: 2px; min-width: 0; color: var(--text-muted); font-size: 10px; }
.governance-form input[type="text"], .governance-form select { width: 100%; min-height: 25px; padding: 3px 5px; border: 1px solid var(--stroke); border-radius: 4px; background: var(--input-bg); color: var(--text); font-size: 10.5px; }
.governance-form .governance-confirm { grid-column: 1 / -1; flex-direction: row; align-items: flex-start; gap: 5px; color: var(--text-secondary); line-height: 1.35; }
.governance-form > .governance-actions { grid-column: 1 / -1; }
.governance-footer-note { margin-top: 2px; }
.center-note { text-align: center; margin-top: 7px; line-height: 1.35; }
.full-empty { height: 100%; }
.small-empty { min-height: 180px; }
@media (max-width: 1180px) { .inspect-page { grid-template-columns: 240px minmax(0, 1fr) 255px; } }
@media (max-width: 960px) {
  .inspect-page { grid-template-columns: minmax(0, 1fr); grid-template-rows: none; height: auto; min-height: 0; padding: 8px 0 0; overflow-x: hidden; }
  .governance-banner .governance-dimensions { grid-template-columns: 1fr 1fr; }
  .governance-form { grid-template-columns: 1fr; }
  .inspect-checks, .inspect-center, .inspect-settings { min-width: 0; }
  .inspect-checks { max-height: 330px; }
  .inspect-settings { display: flex; }
  .inspect-viewer { min-height: 360px; }
  .inspect-toolbar { height: auto; min-height: 46px; flex-wrap: wrap; gap: 6px; padding: 6px 10px; }
  .static-toolbar { margin: 0; max-width: 100%; }
  .inspect-file { margin-left: 0; max-width: 100%; white-space: normal; word-break: break-all; }
}

.governance-diagnosis { grid-column: 1 / -1; border: 1px solid var(--stroke-soft); border-radius: 6px; padding: 8px 10px; background: rgba(15, 23, 42, 0.24); display: grid; gap: 5px; }
.governance-diagnosis-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.governance-diagnosis p { margin: 0; }
</style>
