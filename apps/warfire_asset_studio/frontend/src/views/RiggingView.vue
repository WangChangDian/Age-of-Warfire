<script setup lang="ts">
import TermHelp from '../components/TermHelp.vue'
import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import BoneNumberField from '../components/BoneNumberField.vue'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import ModelSubnav from '../components/ModelSubnav.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { apiRequest } from '../api'
import { initializeStore, loadAsset, openAssetTab, pushToast, runJob, saveSetting, setStatusLeft, store } from '../store'
import { useTabAsset } from '../tabAsset'
import { useTabGuard } from '../tabGuards'
import { operationPrecondition, preconditionIssue, preconditionRecovery } from '../workflow'
import { ensureBoneRestTopology, mirrorBoneSubtree, setBoneEndpointCoordinate, setBoneLength as setBoneLengthTopology, transformBoneRestMapFrame } from '../boneTopology'
import { boneRestFingerprint, cloneBoneRestMap, type BonePickPart } from '../threeBoneOverlay'
import type { BoneEditEntry, BoneRestMap, BoneTopologyFrame, Vec3, VersionManifest, VersionRecord } from '../types'
import { BONE_HIERARCHY, boneLabel, formatNumber, latestVersion } from '../utils'

const router = useRouter()
const tab = useTabAsset()
const selectedBone = ref('forearm.R')
const boneSearch = ref('')
const showSkeleton = ref(true)
const wireframe = ref(false)
const playingTest = ref(false)
const busy = ref(false)
const busyText = ref('')
const viewerKey = ref(0)
const selectedTemplate = ref('standard_humanoid_18')
const brushEnabled = ref(false)
const brushMode = ref<'add' | 'subtract' | 'smooth'>('add')
const brushRadius = ref(0.20)
const brushStrength = ref(0.50)
const weightStrokes = ref<WeightStroke[]>([])
const redoStrokes = ref<WeightStroke[]>([])
const weightPreviewVersionId = ref('')
const weightPreviewFingerprint = ref('')
const weightSummary = ref<Record<string, any> | null>(null)
const selectedViewVersionId = ref('')
const boneEditEnabled = ref(false)
const boneRestDraft = ref<BoneRestMap | null>(null)
const boneRestBase = ref<BoneRestMap | null>(null)
const boneTopologyFrame = ref<BoneTopologyFrame | null>(null)
const boneRestReference = ref<BoneRestMap | null>(null)
const boneEditHistory = ref<BoneRestMap[]>([])
const boneEditHistoryIndex = ref(-1)
const snapEnabled = ref(true)
const snapStep = ref(0.01)
const meshSnapEnabled = ref(true)
const viewDirection = ref<'FRONT' | 'E' | 'S'>('FRONT')
const focusNonce = ref(0)
const boneSubtreeMove = ref(false)
const boneIsolate = ref(false)
const boneWeightPolicy = ref<'preserve' | 'local' | 'full'>('preserve')
const posePreviewEnabled = ref(false)
const poseMode = ref<'fk' | 'ik'>('ik')
const poseFkRotation = ref<Vec3>([0, 0, 0])
const poseIkTarget = ref<Vec3 | null>(null)
const poseState = ref<Record<string, any> | null>(null)
const boneLockRegions = ref<Array<{ center: [number, number, number]; radius: number; label: string }>>([])
const skeletonXray = ref(true)
const translucentModel = ref(false)
const showBoneLabels = ref(false)
const selectedBonePart = ref<BonePickPart>('joint')
const boneCandidateVersionId = ref('')
const boneSummary = ref<Record<string, any> | null>(null)
const boneConfirmBusy = ref(false)
const keydownActive = ref(false)
let componentActive = false
let componentMounted = false
let storeReady = false
let lifecycleEpoch = 0

function rigActive(epoch: number): boolean {
  return componentMounted && componentActive && epoch === lifecycleEpoch
}

interface WeightStroke {
  bone: string
  center: number[]
  radius: number
  strength: number
  mode: 'add' | 'subtract' | 'smooth'
  mesh: string
}

const asset = tab.asset
const version = computed(() => latestVersion(asset.value))
const weightPreviewVersion = computed(() => {
  if (!weightPreviewVersionId.value) return null
  return asset.value?.versions?.find((item) => item.version === weightPreviewVersionId.value) || null
})
const assetVersions = computed<VersionRecord[]>(() => {
  return [...(asset.value?.versions || [])].sort((a, b) => {
    const aNum = Number(String(a.version || '').replace(/^v/i, ''))
    const bNum = Number(String(b.version || '').replace(/^v/i, ''))
    if (Number.isFinite(aNum) && Number.isFinite(bNum) && aNum !== bNum) return bNum - aNum
    return String(b.version).localeCompare(String(a.version))
  })
})
const selectedViewVersion = computed(() => {
  if (!selectedViewVersionId.value) return null
  return asset.value?.versions?.find((item) => item.version === selectedViewVersionId.value) || null
})
const displayVersion = computed(() => weightPreviewVersion.value || selectedViewVersion.value || version.value)
const inspection = computed(() => displayVersion.value?.inspection ?? null)
const previewUrl = computed(() => displayVersion.value?.glb_url ?? null)
const isStatic = computed(() => ['building', 'static', 'environment'].includes(asset.value?.kind ?? ''))
const isHumanoid = computed(() => ['humanoid', 'unit', 'character'].includes(asset.value?.kind ?? ''))
const hasSkin = computed(() => Boolean(inspection.value?.rig?.has_skin))
const clips = computed(() => inspection.value?.animations?.names ?? [])
const testClip = computed(() => (clips.value.includes('elbow_test') ? 'elbow_test' : clips.value[0] ?? null))
const manifest = computed(() => version.value?.manifest as VersionManifest | undefined)
const displayManifest = computed(() => displayVersion.value?.manifest as (VersionManifest & { bone_edit?: any }) | undefined)
const reusedExisting = computed(() => Boolean(manifest.value?.rig?.reused_existing_rig))
const savedRig = computed(() => version.value?.operation === 'rig' && hasSkin.value)
const savedBoneRest = computed<BoneRestMap | null>(() => {
  const restored = displayManifest.value?.bone_edit?.rest_pose
  return restored && typeof restored === 'object' ? cloneBoneRestMap(restored as BoneRestMap) : null
})

const templateOptions = computed(() => store.library?.rig_templates ?? [{ id: 'standard_humanoid_18', name: '标准人形', version: '1.0.0' }])

interface BoneRow { name: string; depth: number; parent: string | null; present: boolean }
const boneRows = computed<BoneRow[]>(() => {
  const present = presentJoints.value
  const rest = boneRestReference.value ?? savedBoneRest.value
  const base: BoneRow[] = []
  if (!present.size) {
    if (!isStatic.value) base.push(...BONE_HIERARCHY.map(row => ({ ...row, present: true })))
  } else {
    // Show only the actual joints, including non-WAS rigs. Avoid cycles in imported files.
    const fallback = new Map(BONE_HIERARCHY.map(row => [row.name, row.parent]))
    for (const name of present) {
      const parentOf = (key: string) => rest?.[key] ? rest[key].parent : fallback.get(key) ?? null
      const parent = parentOf(name)
      let cursor = parent
      const seen = new Set([name])
      while (cursor && present.has(cursor) && !seen.has(cursor)) {
        seen.add(cursor)
        cursor = parentOf(cursor)
      }
      base.push({ name, depth: seen.size - 1, parent, present: true })
    }
  }
  const q = boneSearch.value.trim().toLowerCase()
  return base.filter((r) => !q || r.name.toLowerCase().includes(q) || boneLabel(r.name).toLowerCase().includes(q))
})

const bindingStatusLabel = computed(() => {
  if (isStatic.value) return '静态跳过'
  if (busy.value) return '绑定中…'
  if (savedRig.value) return hasSkin.value ? `已绑定 · ${inspection.value?.rig?.joint_count ?? 0} 骨` : '已保存'
  if (hasSkin.value) return `已有绑定 · ${inspection.value?.rig?.joint_count ?? 0} 骨`
  return '待绑定'
})
const bindingStatusTone = computed(() => {
  if (isStatic.value) return 'muted'
  if (busy.value) return 'info'
  if (hasSkin.value) return 'pass'
  return 'warn'
})
const selectedBoneLabel = computed(() => `${boneLabel(selectedBone.value)}（${selectedBone.value}）`)
const targetHeight = computed(() => Number(store.preprocessDefaults.targetHeight || 1.8))
const presentJoints = computed(() => new Set(inspection.value?.rig?.joint_names ?? []))
watch(presentJoints, joints => {
  if (joints.size && !joints.has(selectedBone.value)) selectedBone.value = joints.has('forearm.R') ? 'forearm.R' : [...joints][0]
}, { immediate: true })
watch(
  () => [
    asset.value?.id,
    asset.value?.preconditions?.operations?.rig?.details?.rig_template_id,
  ],
  () => {
    const suggested = String(asset.value?.preconditions?.operations?.rig?.details?.rig_template_id || '')
    if (suggested && templateOptions.value.some(item => String(item.id) === suggested)) {
      selectedTemplate.value = suggested
    }
  },
  { immediate: true },
)
const selectedBoneAvailable = computed(() => hasSkin.value && presentJoints.value.has(selectedBone.value))
const primaryOperation = computed(() => isStatic.value ? 'static_export' : 'rig')
const primaryPrecondition = computed(() => operationPrecondition(asset.value, primaryOperation.value, version.value?.version))
const primaryIssue = computed(() => preconditionIssue(primaryPrecondition.value))
const primaryRecovery = computed(() => preconditionRecovery(primaryPrecondition.value))
const boneEditPrecondition = computed(() => operationPrecondition(asset.value, 'bone_edit', version.value?.version))
const boneEditIssue = computed(() => preconditionIssue(boneEditPrecondition.value))
const weightEditPrecondition = computed(() => operationPrecondition(asset.value, 'weight_edit', version.value?.version))
const weightEditIssue = computed(() => preconditionIssue(weightEditPrecondition.value))
const versionEditIssue = computed(() => (
  displayVersion.value && version.value && displayVersion.value.version !== version.value.version
    ? '正在查看历史/候选版本，仅可预览；请切回当前版本后再编辑或发布'
    : ''
))
function openRecovery(route?: string): void {
  if (route) void router.push(route)
}
const boneEditActive = computed(() => Boolean(hasSkin.value && boneEditEnabled.value && !busy.value && !posePreviewEnabled.value))
const brushActive = computed(() => Boolean(hasSkin.value && selectedBoneAvailable.value && brushEnabled.value && !busy.value && !boneEditEnabled.value && !posePreviewEnabled.value && !weightEditIssue.value))
const poseActive = computed(() => Boolean(hasSkin.value && posePreviewEnabled.value && !busy.value && !boneEditEnabled.value))
const poseChain = computed<[string, string, string] | null>(() => {
  const name = selectedBone.value
  const side = name.endsWith('.L') ? '.L' : name.endsWith('.R') ? '.R' : ''
  if (!side) return null
  if (name.startsWith('upper_arm') || name.startsWith('forearm') || name.startsWith('hand')) {
    return [`upper_arm${side}`, `forearm${side}`, `hand${side}`]
  }
  if (name.startsWith('thigh') || name.startsWith('shin') || name.startsWith('foot')) {
    return [`thigh${side}`, `shin${side}`, `foot${side}`]
  }
  return null
})
const poseIkPole = computed<Vec3>(() => poseChain.value?.[0].startsWith('thigh') ? [0, 0, 1] : [0, 0, -1])
const poseTargetDefault = computed<Vec3 | null>(() => {
  const chain = poseChain.value
  if (!chain) return null
  const node = boneRestReference.value?.[chain[2]]
  if (!node) return null
  return [Number(node.head[0]), Number(node.head[1]), Number(node.head[2])]
})
const boneRestProp = computed<BoneRestMap | null>(() => boneEditActive.value ? (boneRestDraft.value || boneRestBase.value) : savedBoneRest.value)
const boneEditDirty = computed(() => Boolean(
  boneRestDraft.value
  && boneRestBase.value
  && boneRestFingerprint(boneRestDraft.value) !== boneRestFingerprint(boneRestBase.value)
))
const canUndoBoneEdit = computed(() => boneEditActive.value && boneEditHistoryIndex.value > 0)
const canRedoBoneEdit = computed(() => boneEditActive.value && boneEditHistoryIndex.value >= 0 && boneEditHistoryIndex.value < boneEditHistory.value.length - 1)
const selectedBoneRest = computed(() => boneRestDraft.value?.[selectedBone.value] || null)
const selectedBoneLength = computed(() => {
  const node = selectedBoneRest.value
  if (!node) return 0
  return Math.hypot(node.tail[0] - node.head[0], node.tail[1] - node.head[1], node.tail[2] - node.head[2])
})
const boneNumericStep = computed(() => {
  const value = Number(snapStep.value)
  return Number.isFinite(value) && value > 0 ? value : 0.01
})

function setSnapStepValue(value: number): void {
  if (!Number.isFinite(value)) return
  snapStep.value = Math.round(Math.min(0.5, Math.max(0.001, value)) * 1000000) / 1000000
}

function stepSnapStep(direction: 1 | -1): void {
  setSnapStepValue(boneNumericStep.value + direction * 0.005)
}
const selectedVersionIsBoneCandidate = computed(() => Boolean(
  displayVersion.value?.state === 'candidate'
  && (
    displayVersion.value?.operation === 'bone_edit'
    || (
      displayVersion.value?.operation === 'rig'
      && displayManifest.value?.rest_estimated === true
      && displayManifest.value?.rest_confirmation_status === 'pending'
    )
  )
))
const activeBoneSummary = computed<Record<string, any> | null>(() => {
  if (boneSummary.value) return boneSummary.value
  const summary = displayManifest.value?.bone_edit
  return summary && typeof summary === 'object' ? summary as Record<string, any> : null
})
const weightStrokesFingerprint = computed(() => JSON.stringify(weightStrokes.value))
const weightPreviewMatches = computed(() => Boolean(weightPreviewVersionId.value && weightPreviewFingerprint.value === weightStrokesFingerprint.value))
const weightDirty = computed(() => weightStrokes.value.length > 0)
const weightPreviewBusy = computed(() => busy.value && busyText.value.includes('权重预览'))
const weightApplyBusy = computed(() => busy.value && busyText.value.includes('应用权重'))

function handleBrushStroke(stroke: { center: number[]; radius: number; strength: number; mode: string; mesh: string }): void {
  if (!brushActive.value || busy.value) return
  if (weightStrokes.value.length >= 500) {
    pushToast('单次权重修正最多 500 笔，请先应用或清空笔迹', 'error')
    return
  }
  const mode = ['add', 'subtract', 'smooth'].includes(stroke.mode) ? stroke.mode as WeightStroke['mode'] : 'add'
  weightStrokes.value.push({
    bone: selectedBone.value,
    center: [...stroke.center],
    radius: stroke.radius,
    strength: stroke.strength,
    mode,
    mesh: stroke.mesh,
  })
  redoStrokes.value = []
  weightPreviewVersionId.value = ''
  weightPreviewFingerprint.value = ''
}

function invalidateWeightPreview(): void {
  weightPreviewVersionId.value = ''
  weightPreviewFingerprint.value = ''
}

function undoWeightStroke(): void {
  if (!weightStrokes.value.length || busy.value) return
  const stroke = weightStrokes.value.pop()
  if (stroke) redoStrokes.value.push(stroke)
  invalidateWeightPreview()
}

function redoWeightStroke(): void {
  if (!redoStrokes.value.length || busy.value) return
  const stroke = redoStrokes.value.pop()
  if (stroke) weightStrokes.value.push(stroke)
  invalidateWeightPreview()
}

function clearWeightStrokes(): void {
  if (busy.value) return
  weightStrokes.value = []
  redoStrokes.value = []
  invalidateWeightPreview()
  weightSummary.value = null
  pushToast('已清空未保存的权重笔迹，模型保持当前版本权重', 'info')
}

function distance3(a: number[], b: number[]): number {
  return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2])
}

function setBoneHistoryFromBase(base: BoneRestMap | null): void {
  if (!base) {
    boneRestBase.value = null
    boneRestDraft.value = null
    boneEditHistory.value = []
    boneEditHistoryIndex.value = -1
    return
  }
  const snapshot = cloneBoneRestMap(base)
  boneRestBase.value = snapshot
  boneRestDraft.value = cloneBoneRestMap(snapshot)
  boneEditHistory.value = [cloneBoneRestMap(snapshot)]
  boneEditHistoryIndex.value = 0
}

function resetBoneEditPolicyState(): void {
  boneWeightPolicy.value = 'preserve'
  boneLockRegions.value = []
  boneIsolate.value = false
  boneSubtreeMove.value = false
}

function clearBoneEditDraftState(): void {
  boneRestBase.value = null
  boneRestDraft.value = null
  boneEditHistory.value = []
  boneEditHistoryIndex.value = -1
}

function resetBoneEditSession(): void {
  resetBoneEditPolicyState()
  clearBoneEditDraftState()
}

function setBoneEditEnabled(enabled: boolean): void {
  if (enabled) {
    if (!hasSkin.value || isStatic.value || busy.value || posePreviewEnabled.value || weightDirty.value) return
    if (boneEditIssue.value) {
      pushToast(boneEditIssue.value, 'warning', 5200)
      return
    }
    if (versionEditIssue.value) {
      pushToast(versionEditIssue.value, 'warning', 5200)
      return
    }
    const freshBase = savedBoneRest.value
      ? ensureBoneRestTopology(savedBoneRest.value)
      : boneRestReference.value
        ? ensureBoneRestTopology(boneRestReference.value)
        : boneRestBase.value ? ensureBoneRestTopology(boneRestBase.value) : null
    // A closed/confirmed session must never retain undo history or stale drafts.
    resetBoneEditSession()
    if (freshBase) setBoneHistoryFromBase(freshBase)
    boneEditEnabled.value = true
    return
  }
  if (boneEditDirty.value) {
    pushToast('存在未保存的骨骼草稿；请先保存候选或重置后再退出骨骼编辑', 'warning', 5200)
    return
  }
  boneEditEnabled.value = false
  resetBoneEditSession()
  poseState.value = null
}

function handleBonesReady(payload: { base: BoneRestMap; current: BoneRestMap; frame?: BoneTopologyFrame }): void {
  if (payload.frame) boneTopologyFrame.value = payload.frame
  // Keep an immutable display/pose reference separate from the disposable edit
  // session; closing an edit clears draft/history/base without blanking FK/IK.
  boneRestReference.value = ensureBoneRestTopology(payload.base)
  if (boneEditEnabled.value && boneRestBase.value && boneRestDraft.value) return
  // Use the effective rest pose (including embedded leaf-tail metadata) as
  // the edit baseline so a second edit preserves the prior length exactly.
  setBoneHistoryFromBase(ensureBoneRestTopology(payload.current || payload.base))
  if (poseActive.value && poseMode.value === 'ik' && !poseIkTarget.value) ensurePoseTarget()
}

function ensurePoseTarget(): void {
  if (poseMode.value !== 'ik') {
    poseIkTarget.value = null
    return
  }
  const target = poseTargetDefault.value
  poseIkTarget.value = target ? [target[0], target[1], target[2]] : null
}

function setPosePreviewEnabled(value: boolean): void {
  if (!hasSkin.value || isStatic.value || busy.value) return
  posePreviewEnabled.value = Boolean(value)
  if (value) {
    boneEditEnabled.value = false
    brushEnabled.value = false
    playingTest.value = false
    showSkeleton.value = true
    ensurePoseTarget()
  } else {
    // Never leave a hidden brush state that can re-enable when preview exits.
    brushEnabled.value = false
  }
  poseState.value = null
}

function setPoseMode(mode: 'fk' | 'ik'): void {
  poseMode.value = mode
  poseState.value = null
  if (mode === 'ik') ensurePoseTarget()
  else poseIkTarget.value = null
}

function resetPoseFk(): void {
  poseFkRotation.value = [0, 0, 0]
  poseState.value = null
}

function setPoseFkAngle(axis: number, value: number): void {
  if (!Number.isFinite(value)) return
  const next = [...poseFkRotation.value] as Vec3
  next[axis] = Math.round(Math.max(-180, Math.min(180, value)) * 100) / 100
  poseFkRotation.value = next
  poseState.value = null
}

function setPoseTargetAxis(axis: number, value: number): void {
  if (!Number.isFinite(value)) return
  const base = poseIkTarget.value || poseTargetDefault.value || [0, 0, 0]
  const next = [...base] as Vec3
  next[axis] = Math.round(value * 1000000) / 1000000
  poseIkTarget.value = next
  poseState.value = null
}

function resetPoseTarget(): void {
  ensurePoseTarget()
  poseState.value = null
}

function handlePoseTarget(payload: { target: Vec3 }): void {
  if (!poseActive.value || poseMode.value !== 'ik') return
  const target = payload.target
  if (!Array.isArray(target) || target.length !== 3 || !target.every((item) => Number.isFinite(Number(item)))) return
  poseIkTarget.value = [Number(target[0]), Number(target[1]), Number(target[2])]
  poseState.value = null
}

function handlePoseState(payload: Record<string, any>): void {
  poseState.value = payload
}

function pushBoneHistory(map: BoneRestMap): void {
  const snapshot = cloneBoneRestMap(map)
  boneRestDraft.value = cloneBoneRestMap(snapshot)
  const current = boneEditHistory.value[boneEditHistoryIndex.value]
  if (current && boneRestFingerprint(current) === boneRestFingerprint(snapshot)) return
  const next = boneEditHistory.value.slice(0, boneEditHistoryIndex.value + 1)
  next.push(snapshot)
  boneEditHistory.value = next
  boneEditHistoryIndex.value = next.length - 1
}

function handleBoneSelect(payload: { bone: string; part: BonePickPart }): void {
  if (!presentJoints.value.has(payload.bone)) return
  selectedBone.value = payload.bone
  selectedBonePart.value = payload.part
}

function handleBoneChange(payload: { bones: BoneRestMap; commit: boolean }): void {
  if (!boneEditEnabled.value) return
  if (payload.commit) pushBoneHistory(payload.bones)
  else boneRestDraft.value = cloneBoneRestMap(payload.bones)
}

function undoBoneEdit(): void {
  if (!canUndoBoneEdit.value) return
  boneEditHistoryIndex.value -= 1
  boneRestDraft.value = cloneBoneRestMap(boneEditHistory.value[boneEditHistoryIndex.value])
}

function redoBoneEdit(): void {
  if (!canRedoBoneEdit.value) return
  boneEditHistoryIndex.value += 1
  boneRestDraft.value = cloneBoneRestMap(boneEditHistory.value[boneEditHistoryIndex.value])
}

function resetBoneEdit(): void {
  if (!boneEditActive.value || !boneRestBase.value) return
  pushBoneHistory(boneRestBase.value)
}


function setBoneCoordinate(part: 'head' | 'tail', axis: number, value: number): void {
  if (!boneEditActive.value || !boneRestDraft.value || !selectedBoneRest.value) return
  if (!Number.isFinite(value)) return
  const map = setBoneEndpointCoordinate(boneRestDraft.value, selectedBone.value, part, axis, Math.round(value * 1000000) / 1000000)
  pushBoneHistory(map)
}

function stepBoneCoordinate(part: 'head' | 'tail', axis: number, direction: 1 | -1): void {
  if (!boneEditActive.value || !selectedBoneRest.value) return
  const current = Number(selectedBoneRest.value[part][axis])
  setBoneCoordinate(part, axis, current + direction * boneNumericStep.value)
}

function setBoneLength(nextLength: number): void {
  if (!boneEditActive.value || !boneRestDraft.value || !selectedBoneRest.value) return
  if (!Number.isFinite(nextLength) || nextLength <= 0.001) {
    pushToast('骨骼长度必须大于 0.001 m', 'warning')
    return
  }
  const map = setBoneLengthTopology(boneRestDraft.value, selectedBone.value, nextLength)
  pushBoneHistory(map)
}

function stepBoneLength(direction: 1 | -1): void {
  if (!boneEditActive.value) return
  setBoneLength(Math.max(0.001, selectedBoneLength.value + direction * boneNumericStep.value))
}

function mirrorPartnerName(name: string): string {
  if (name.endsWith('.L')) return `${name.slice(0, -2)}.R`
  if (name.endsWith('.R')) return `${name.slice(0, -2)}.L`
  if (name.endsWith('_L')) return `${name.slice(0, -2)}_R`
  if (name.endsWith('_R')) return `${name.slice(0, -2)}_L`
  return name
}

function mirrorBoneEdit(): void {
  if (!boneEditActive.value || !boneRestDraft.value) return
  const axisSource = boneRestBase.value || boneRestDraft.value
  const frame = boneTopologyFrame.value
  const localDraft = frame
    ? transformBoneRestMapFrame(boneRestDraft.value, frame.world_to_local)
    : boneRestDraft.value
  const localBase = frame
    ? transformBoneRestMapFrame(axisSource, frame.world_to_local)
    : axisSource
  const result = mirrorBoneSubtree(localDraft, selectedBone.value, undefined, localBase)
  if (!result.changed) {
    const reason = result.reason === 'mirror_no_partner' ? '当前为中线骨骼，没有可镜像的对侧子树' : '左右子树结构不一致，拒绝镜像'
    pushToast(reason, 'warning')
    return
  }
  const worldMap = frame
    ? transformBoneRestMapFrame(result.map, frame.local_to_world)
    : result.map
  pushBoneHistory(ensureBoneRestTopology(worldMap))
}

function addBoneLockRegion(): void {
  if (!boneEditActive.value || !selectedBoneRest.value || busy.value) return
  const node = selectedBoneRest.value
  const center: [number, number, number] = [
    Math.round(((node.head[0] + node.tail[0]) * 0.5) * 1000000) / 1000000,
    Math.round(((node.head[1] + node.tail[1]) * 0.5) * 1000000) / 1000000,
    Math.round(((node.head[2] + node.tail[2]) * 0.5) * 1000000) / 1000000,
  ]
  const radius = Math.max(0.02, Math.min(1.0, Number(brushRadius.value) || 0.12))
  if (boneLockRegions.value.some((item) => Math.hypot(item.center[0] - center[0], item.center[1] - center[1], item.center[2] - center[2]) < 0.005 && Math.abs(item.radius - radius) < 0.005)) {
    pushToast('该锁定区域已存在', 'info')
    return
  }
  boneLockRegions.value.push({ center, radius, label: `${selectedBoneLabel.value} · r=${radius.toFixed(2)}m` })
}

function clearBoneLockRegions(): void {
  boneLockRegions.value = []
}

function buildBoneEdits(): BoneEditEntry[] {
  const base = boneRestBase.value
  const draft = boneRestDraft.value
  if (!base || !draft) return []
  const edits: BoneEditEntry[] = []
  for (const name of Object.keys(draft).sort()) {
    const before = base[name]
    const after = draft[name]
    if (!after) continue
    const entry: BoneEditEntry = { bone: name }
    if (!before || distance3(before.head, after.head) > 1e-5) entry.head = [...after.head] as [number, number, number]
    if (!before || distance3(before.tail, after.tail) > 1e-5) entry.tail = [...after.tail] as [number, number, number]
    if (entry.head || entry.tail) edits.push(entry)
  }
  return edits
}

async function saveBoneEditCandidate(): Promise<boolean> {
  if (!asset.value || !displayVersion.value || busy.value || !boneEditDirty.value) return false
  const edits = buildBoneEdits()
  if (!edits.length) {
    pushToast('没有可保存的骨骼 rest 改动', 'info')
    return false
  }
  const epoch = lifecycleEpoch
  const sourceVersion = displayVersion.value.version
  busy.value = true
  const weightModeText = boneWeightPolicy.value === 'preserve' ? '保留现有权重' : boneWeightPolicy.value === 'local' ? '局部重算权重' : '全量重绑权重'
  busyText.value = `正在${weightModeText}、复检全部动作并生成骨骼候选…`
  playingTest.value = false
  try {
    const job = await runJob('bone_edit', asset.value.id, {
      source_version: sourceVersion,
      coordinate_space: 'gltf_yup_world',
      edits,
      weight_policy: boneWeightPolicy.value,
      locked_regions: boneLockRegions.value.map((item) => ({ ...item })),
    })
    if (!rigActive(epoch)) return false
    if (job.state !== 'passed') throw new Error(job.error_message || '骨骼编辑候选任务未通过')
    const result = (job.result || {}) as Record<string, any>
    boneCandidateVersionId.value = String(result.version || '')
    boneSummary.value = (result.bone_edit || {}) as Record<string, any>
    boneEditEnabled.value = false
    resetBoneEditSession()
    weightPreviewVersionId.value = ''
    weightPreviewFingerprint.value = ''
    selectedViewVersionId.value = String(result.version || '')
    await loadAsset(asset.value.id)
    if (!rigActive(epoch)) return false
    viewerKey.value += 1
    pushToast(`骨骼编辑候选 ${result.version || ''} 已生成，尚待人工确认；当前正式版本未改变`, 'success', 5600)
    return true
  } catch (error) {
    if (rigActive(epoch)) pushToast(error instanceof Error ? error.message : String(error), 'error', 5600)
    return false
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

async function confirmBoneCandidate(): Promise<void> {
  if (boneEditDirty.value) {
    pushToast('存在未保存的骨骼草稿；请先保存或重置后再确认候选', 'warning', 5200)
    return
  }
  if (!asset.value || !displayVersion.value || !selectedVersionIsBoneCandidate.value || boneConfirmBusy.value) return
  const epoch = lifecycleEpoch
  boneConfirmBusy.value = true
  try {
    await apiRequest(`/api/assets/${encodeURIComponent(asset.value.id)}/versions/${encodeURIComponent(displayVersion.value.version)}/confirm`, {
      method: 'POST',
      body: { actor: 'local-user', reason: `人工确认${displayVersion.value?.operation === 'rig' ? '估算 rest 绑定' : '骨骼编辑'}候选并通过完整门禁后设为当前版本` },
    })
    if (!rigActive(epoch)) return
    const confirmedVersion = displayVersion.value.version
    await loadAsset(asset.value.id)
    if (!rigActive(epoch)) return
    selectedViewVersionId.value = ''
    boneCandidateVersionId.value = ''
    boneSummary.value = null
    boneEditEnabled.value = false
    resetBoneEditSession()
    viewerKey.value += 1
    pushToast(`已人工确认 ${confirmedVersion} 并设为当前版本；原历史版本保持不变`, 'success')
  } catch (error) {
    if (rigActive(epoch)) pushToast(error instanceof Error ? error.message : String(error), 'error', 5600)
  } finally {
    boneConfirmBusy.value = false
  }
}

function versionOptionLabel(item: VersionRecord): string {
  const state = item.state === 'candidate'
    ? (item.operation === 'bone_edit' ? '候选·待确认' : item.operation === 'rig' && item.manifest?.rest_estimated ? '候选·rest 待确认' : '候选·未发布')
    : item.version === version.value?.version ? '当前'
      : item.state === 'published' ? '已发布'
        : item.state === 'imported' ? '原始导入'
          : item.state
  return `${item.version} · ${item.operation} · ${state}`
}

function onViewVersionChange(event: Event): void {
  if (boneEditDirty.value) {
    pushToast('存在未保存的骨骼草稿；请先保存候选或重置后再切换版本', 'warning', 5200)
    return
  }
  const next = String((event.target as HTMLSelectElement).value || '')
  selectedViewVersionId.value = next
  boneEditEnabled.value = false
  posePreviewEnabled.value = false
  resetBoneEditSession()
  boneTopologyFrame.value = null
  boneRestReference.value = null
  weightPreviewVersionId.value = ''
  weightPreviewFingerprint.value = ''
  boneSummary.value = null
  viewerKey.value += 1
}

function onWeightKeydown(event: KeyboardEvent): void {
  if (!componentActive || !componentMounted) return
  const target = event.target as HTMLElement | null
  if (target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)) return
  if (!(event.metaKey || event.ctrlKey) || event.key.toLowerCase() !== 'z') return
  event.preventDefault()
  if (boneEditEnabled.value) {
    if (event.shiftKey) redoBoneEdit()
    else undoBoneEdit()
  } else if (event.shiftKey) redoWeightStroke()
  else undoWeightStroke()
}

async function previewWeights(): Promise<void> {
  const sourceVersion = version.value
  if (!asset.value || !sourceVersion || !weightStrokes.value.length || busy.value || boneEditActive.value) return
  if (weightEditIssue.value) {
    pushToast(weightEditIssue.value, 'warning', 5200)
    return
  }
  if (versionEditIssue.value) {
    pushToast(versionEditIssue.value, 'warning', 5200)
    return
  }
  const epoch = lifecycleEpoch
  busy.value = true
  busyText.value = '正在生成权重预览并复检…'
  playingTest.value = false
  try {
    const job = await runJob('weight_edit', asset.value.id, {
      source_version: sourceVersion.version,
      strokes: weightStrokes.value,
      preview: true,
    })
    if (!rigActive(epoch)) return
    if (job.state !== 'passed') throw new Error(job.error_message || '权重预览任务未通过')
    const result = (job.result || {}) as Record<string, any>
    selectedViewVersionId.value = ''
    weightPreviewVersionId.value = String(result.version || '')
    weightPreviewFingerprint.value = weightStrokesFingerprint.value
    weightSummary.value = (result.weight_edit || {}) as Record<string, any>
    await loadAsset(asset.value.id)
    if (!rigActive(epoch)) return
    pushToast(`权重候选 ${result.version || ''} 已通过归一化与变形复检，尚未发布`, 'success')
  } catch (error) {
    if (rigActive(epoch)) pushToast(error instanceof Error ? error.message : String(error), 'error', 5600)
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

async function applyWeights(showSuccess = true): Promise<boolean> {
  const sourceVersion = version.value
  if (!asset.value || !sourceVersion || !weightStrokes.value.length || busy.value || boneEditActive.value) return false
  if (weightEditIssue.value) {
    pushToast(weightEditIssue.value, 'warning', 5200)
    return false
  }
  const epoch = lifecycleEpoch
  busy.value = true
  busyText.value = '正在应用权重并复检…'
  playingTest.value = false
  try {
    const job = await runJob('weight_edit', asset.value.id, {
      source_version: sourceVersion.version,
      strokes: weightStrokes.value,
      preview: false,
    })
    if (!rigActive(epoch)) return false
    if (job.state !== 'passed') throw new Error(job.error_message || '权重修正未通过')
    const result = (job.result || {}) as Record<string, any>
    weightSummary.value = (result.weight_edit || {}) as Record<string, any>
    weightStrokes.value = []
    redoStrokes.value = []
    invalidateWeightPreview()
    selectedViewVersionId.value = ''
    resetBoneEditSession()
    await loadAsset(asset.value.id)
    if (!rigActive(epoch)) return false
    viewerKey.value += 1
    if (showSuccess) pushToast(`权重修正版本 ${result.version || ''} 已通过复检并发布`, 'success')
    return true
  } catch (error) {
    if (rigActive(epoch)) pushToast(error instanceof Error ? error.message : String(error), 'error', 5600)
    return false
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

async function performBind(): Promise<void> {
  if (!asset.value || busy.value || isStatic.value) return
  const epoch = lifecycleEpoch
  busy.value = true
  busyText.value = '正在模板绑定、自动权重、导出与 Godot 验证…'
  playingTest.value = false
  try {
    const params: Record<string, unknown> = {
      template_id: selectedTemplate.value,
      auto_ground: Boolean(store.preprocessDefaults.autoGround),
    }
    if (store.preprocessDefaults.normalizeSize) params.target_height = targetHeight.value
    const job = await runJob('rig', asset.value.id, params)
    if (!rigActive(epoch)) return
    if (job.state !== 'passed') throw new Error(job.error_message || '绑定任务未通过')
    const result = (job.result || {}) as Record<string, any>
    const candidateOnly = Boolean(result.candidate)
    const reused = Boolean(result.reused_existing_rig)
    await loadAsset(asset.value.id)
    if (!rigActive(epoch)) return
    showSkeleton.value = true
    selectedViewVersionId.value = candidateOnly ? String(result.version || '') : ''
    resetBoneEditSession()
    boneTopologyFrame.value = null
    viewerKey.value += 1
    if (presentJoints.value.has('forearm.R')) selectedBone.value = 'forearm.R'
    if (candidateOnly) {
      pushToast(`已生成 ${result.version || ''} 的骨架预览，请核对后确认。当前正式版本未改变`, 'warning', 6200)
    } else {
      pushToast(reused ? '已复用原骨架与动作，并发布新版本' : '绑定已完成，动态 GLB 通过 Godot 验证', 'success')
    }
  } catch (error) {
    if (rigActive(epoch)) pushToast(error instanceof Error ? error.message : String(error), 'error', 5200)
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

async function exportStatic(): Promise<void> {
  if (!asset.value || busy.value) return
  const epoch = lifecycleEpoch
  busy.value = true
  busyText.value = '正在执行静态导出与 Godot 导入验证…'
  try {
    const job = await runJob('static_export', asset.value.id, {})
    if (!rigActive(epoch)) return
    if (job.state !== 'passed') throw new Error(job.error_message || '静态导出未通过')
    await loadAsset(asset.value.id)
    if (!rigActive(epoch)) return
    viewerKey.value += 1
    pushToast('静态资产已跳过绑骨并导出，Godot 验证通过', 'success')
  } catch (error) {
    if (rigActive(epoch)) pushToast(error instanceof Error ? error.message : String(error), 'error', 5200)
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

function updateNormalizeSize(value: boolean): void {
  store.preprocessDefaults.normalizeSize = value
  saveSetting('preprocess_defaults', { ...store.preprocessDefaults }).catch(() => undefined)
}

watch(
  () => [asset.value?.name, version.value?.version, bindingStatusLabel.value, selectedBone.value],
  () => setStatusLeft(`${asset.value?.name ?? '未选择资产'} / ${isStatic.value ? '静态跳过绑骨' : bindingStatusLabel.value} / ${selectedBoneLabel.value}`),
  { immediate: true },
)

watch(
  () => asset.value?.id,
  () => {
    weightStrokes.value = []
    redoStrokes.value = []
    brushEnabled.value = false
    boneEditEnabled.value = false
    posePreviewEnabled.value = false
    poseState.value = null
    resetBoneEditSession()
    boneTopologyFrame.value = null
    boneRestReference.value = null
    selectedViewVersionId.value = ''
    boneCandidateVersionId.value = ''
    boneSummary.value = null
    invalidateWeightPreview()
    weightSummary.value = null
  },
)

watch(
  () => selectedBone.value,
  () => {
    if (!selectedBoneAvailable.value) brushEnabled.value = false
  },
)

watch(
  () => boneEditEnabled.value,
  (enabled) => {
    if (!enabled) return
    showSkeleton.value = true
    brushEnabled.value = false
    posePreviewEnabled.value = false
    poseState.value = null
    playingTest.value = false
    selectedBonePart.value = 'joint'
  },
)

watch(
  () => [posePreviewEnabled.value, selectedBone.value, poseMode.value] as const,
  ([active, _bone, mode]) => {
    if (!active) {
      poseState.value = null
      return
    }
    if (mode === 'ik') ensurePoseTarget()
    poseState.value = null
  },
)

useTabGuard({
  key: tab.guardKey('model-rigging-weight-edit'),
  path: '/model/rigging',
  tabKey: tab.tabKey,
  assetId: tab.assetId,
  label: '蒙皮权重笔刷',
  dirty: weightDirty,
  save: () => applyWeights(false),
  discard: () => {
    weightStrokes.value = []
    redoStrokes.value = []
    invalidateWeightPreview()
  },
})

useTabGuard({
  key: tab.guardKey('model-rigging-bone-edit'),
  path: '/model/rigging',
  tabKey: tab.tabKey,
  assetId: tab.assetId,
  label: '骨骼 rest 编辑',
  dirty: boneEditDirty,
  save: () => saveBoneEditCandidate(),
  discard: () => {
    boneEditEnabled.value = false
    resetBoneEditSession()
  },
})

function attachWeightKeydown(): void {
  if (!componentMounted) return
  componentActive = true
  keydownActive.value = true
  window.addEventListener('keydown', onWeightKeydown)
}

function detachWeightKeydown(): void {
  componentActive = false
  keydownActive.value = false
  lifecycleEpoch += 1
  window.removeEventListener('keydown', onWeightKeydown)
}

function syncRigActivation(): void {
  if (!componentMounted || !componentActive || !storeReady) return
  if (tab.assetId.value) openAssetTab(tab.assetId.value)
  const templates = templateOptions.value
  if (templates.length && !templates.some((t) => t.id === selectedTemplate.value)) selectedTemplate.value = String(templates[0].id)
}

onMounted(async () => {
  componentMounted = true
  attachWeightKeydown()
  await initializeStore()
  storeReady = true
  syncRigActivation()
})

onActivated(() => {
  attachWeightKeydown()
  syncRigActivation()
})
onDeactivated(() => detachWeightKeydown())
onBeforeUnmount(() => {
  componentMounted = false
  detachWeightKeydown()
})
</script>

<template>
  <div class="rig-shell" :data-keydown-active="keydownActive ? 'true' : 'false'" :data-weight-strokes="weightStrokes.length" :data-bone-edit="boneEditActive ? 'true' : 'false'" :data-bone-dirty="boneEditDirty ? 'true' : 'false'" :data-bone-draft-count="Object.keys(boneRestDraft || {}).length" :data-bone-selected="selectedBone" :data-bone-selected-ready="selectedBoneRest ? 'true' : 'false'" :data-pose-preview="poseActive ? 'true' : 'false'" :data-pose-mode="poseMode" :data-pose-ik-reachable="poseState?.reachable === undefined ? '' : String(Boolean(poseState.reachable))" :data-pose-ik-reason="String(poseState?.reason || '')" :data-pose-ik-bend="poseState?.bendAngleDeg === undefined ? '' : Number(poseState.bendAngleDeg).toFixed(3)" :data-pose-rest-dirty="String(Boolean(poseState?.restDirty))">
    <ModelSubnav />
    <div class="page rig-page">
      <template v-if="asset">
        <aside class="rig-tree panel">
          <div class="panel-head">骨骼层级</div>
          <div class="tree-search search-field"><Icon name="search" :size="15" /><input v-model="boneSearch" type="search" placeholder="搜索骨骼" /></div>
          <div class="bone-list">
            <button
              v-for="row in boneRows"
              :key="row.name"
              class="bone-row"
              :class="{ selected: selectedBone === row.name, missing: !row.present }"
              :style="{ paddingLeft: `${12 + row.depth * 15}px` }"
              type="button"
              @click="selectedBone = row.name"
            >
              <span class="bone-caret" :style="{ opacity: row.depth === 0 || row.present ? 1 : 0.2 }"><Icon name="arrowDown" :size="11" /></span>
              <Icon name="bone" :size="15" />
              <span class="bone-label ellipsis">{{ boneLabel(row.name) }}</span>
              <span class="bone-id mono ellipsis">{{ row.name }}</span>
            </button>
          </div>
          <div class="bone-legend">
            <span class="small muted">模板：{{ hasSkin ? (reusedExisting ? '已复用现有骨架' : 'standard_humanoid_18') : isStatic ? '静态资产跳过' : '待执行绑定' }}</span>
          </div>
        </aside>

        <section class="rig-center panel">
          <div class="rig-viewer-wrap">
            <GlbViewer
              :key="viewerKey"
              :glb-url="previewUrl"
              :interactive="true"
              :show-grid="true"
              :show-axes="true"
              :show-skeleton="showSkeleton && hasSkin"
              :bone-edit="boneEditActive"
              :bone-rest="boneRestProp"
              :bone-subtree-move="boneSubtreeMove"
              :bone-isolate="boneEditActive && boneIsolate"
              :pose-preview="poseActive"
              :pose-mode="poseMode"
              :pose-bone="selectedBone"
              :pose-fk-rotation="poseFkRotation"
              :pose-ik-chain="poseChain"
              :pose-ik-target="poseIkTarget"
              :pose-ik-pole="poseIkPole"
              :selected-bone="selectedBone"
              :focus-bone="selectedBone"
              :focus-nonce="focusNonce"
              :snap-step="snapEnabled ? snapStep : 0"
              :snap-to-mesh="meshSnapEnabled"
              :skeleton-xray="skeletonXray"
              :skeleton-opacity="0.86"
              :show-bone-labels="showBoneLabels"
              :model-opacity="translucentModel ? 0.36 : 1"
              :wireframe="wireframe"
              :clip-name="testClip"
              :playing="playingTest"
              :loop="true"
              :weight-brush="brushActive"
              :brush-radius="brushRadius"
              :brush-strength="brushStrength"
              :brush-mode="brushMode"
              :view-direction="viewDirection"
              @brush="handleBrushStroke"
              @bones-ready="handleBonesReady"
              @bone-select="handleBoneSelect"
              @bone-change="handleBoneChange"
              @pose-state="handlePoseState"
              @pose-target="handlePoseTarget"
              @ended="playingTest = false"
            />
            <div class="viewer-label">{{ isStatic ? '静态资产预览' : hasSkin ? '三维预览 · 骨架叠加' : '三维预览 · 等待绑定' }}</div>
            <div class="viewer-meta-right" v-if="inspection?.bounds">{{ formatNumber(inspection.summary?.triangle_count) }} 三角面 · 高 {{ inspection.bounds.height.toFixed(3) }} m</div>
            <div class="rig-bottom-stack">
              <div class="rig-toolbar viewer-toolbar">
                <button type="button" :class="{ active: wireframe }" @click="wireframe = !wireframe"><Icon name="cube" :size="14" /> 线框</button>
                <button type="button" :class="{ active: showSkeleton && hasSkin }" :disabled="!hasSkin" @click="showSkeleton = !showSkeleton"><Icon name="bone" :size="14" /> 骨骼</button>
                <button type="button" :class="{ active: skeletonXray }" :disabled="!showSkeleton || !hasSkin" title="骨骼与关节始终穿透模型显示" @click="skeletonXray = !skeletonXray"><Icon name="eye" :size="14" /> X-ray</button>
                <button type="button" :class="{ active: translucentModel }" :disabled="!hasSkin" title="降低模型材质不透明度，便于查看骨骼" @click="translucentModel = !translucentModel"><Icon name="layers" :size="14" /> 半透明</button>
                <button type="button" @click="viewerKey += 1"><Icon name="focus" :size="14" /> 重置视角</button>
              </div>
              <div class="weight-legend" :class="{ active: brushActive || boneEditActive }">
                <span v-if="boneEditActive">骨骼编辑 · 拖关节或骨段两端改位置/方向/长度 · 空白处拖动旋转视角 · 滚轮缩放 · {{ meshSnapEnabled ? '贴合模型' : snapEnabled ? `步长 ${snapStep.toFixed(3)}m` : '自由拖动' }}</span>
                <span v-else>{{ brushActive ? `权重笔刷 · ${selectedBone} · 已记录 ${weightStrokes.length} 笔（半径 ${brushRadius.toFixed(2)} m）` : '权重笔刷已关闭；开启后在模型表面左键拖动' }}</span>
              </div>
            </div>
            <div v-if="isStatic" class="rig-bypass-banner"><Icon name="info" :size="15" /> 静态建筑 / 环境资产自动跳过绑骨与动作，直接进入静态导出。</div>
            <div v-else-if="!hasSkin" class="rig-bypass-banner"><Icon name="info" :size="15" /> 尚未绑定：点击右侧「保存绑定」将由 Blender 后台执行模板绑定与自动权重。</div>
          </div>
          <div class="rig-footer-line">
            <span class="ellipsis"><Icon name="cube" :size="14" /> {{ asset.source_filename || asset.name }} <span class="muted">/ {{ asset.id }}</span></span>
            <span class="spacer" />
            <label class="version-picker small muted">查看版本
              <select :value="displayVersion?.version || ''" :disabled="busy || boneEditDirty" @change="onViewVersionChange">
                <option v-for="item in assetVersions" :key="item.version" :value="item.version">{{ versionOptionLabel(item) }}</option>
              </select>
            </label>
          </div>
        </section>

        <aside class="rig-inspector inspector-panel panel">
          <div class="panel-head">骨骼与蒙皮</div>
          <div class="panel-body">
            <div class="form-row"><label><TermHelp term="姿态预览" /></label><ToggleSwitch :model-value="posePreviewEnabled" :disabled="!hasSkin || isStatic || busy || boneEditEnabled || weightDirty" title="临时预览 FK 或手脚双骨 IK；只改变运行时骨架姿态，不写回 rest 或资产版本" @update:model-value="setPosePreviewEnabled" /></div>
            <div v-if="poseActive" class="pose-preview-panel" data-pose-panel>
              <div class="bone-control-row pose-mode-row">
                <label class="small muted" for="pose-preview-mode"><TermHelp term="预览方式" /></label>
                <select id="pose-preview-mode" :value="poseMode" @change="setPoseMode(($event.target as HTMLSelectElement).value === 'fk' ? 'fk' : 'ik')">
                  <option value="fk">FK 单骨旋转</option>
                  <option value="ik">手脚双骨 IK</option>
                </select>
              </div>
              <template v-if="poseMode === 'fk'">
                <div class="pose-grid">
                  <label>X<input type="number" :value="poseFkRotation[0]" step="5" min="-180" max="180" aria-label="FK 旋转 X" @input="setPoseFkAngle(0, Number(($event.target as HTMLInputElement).value))" /></label>
                  <label>Y<input type="number" :value="poseFkRotation[1]" step="5" min="-180" max="180" aria-label="FK 旋转 Y" @input="setPoseFkAngle(1, Number(($event.target as HTMLInputElement).value))" /></label>
                  <label>Z<input type="number" :value="poseFkRotation[2]" step="5" min="-180" max="180" aria-label="FK 旋转 Z" @input="setPoseFkAngle(2, Number(($event.target as HTMLInputElement).value))" /></label>
                </div>
                <div class="small muted">对当前骨骼 {{ selectedBone }} 临时施加局部旋转；切换骨骼或重置即恢复，不修改 rest。</div>
                <button class="btn btn-sm" type="button" @click="resetPoseFk">重置 FK 姿态</button>
              </template>
              <template v-else>
                <div v-if="!poseChain || !poseIkTarget" class="phase-banner warning compact-banner"><Icon name="warning" :size="14" /><span>请选择上臂/前臂/手或大腿/小腿/脚，以绑定对应的双骨 IK 链。</span></div>
                <template v-else>
                  <div class="small muted">IK 链：{{ poseChain[0] }} → {{ poseChain[1] }} → {{ poseChain[2] }}（目标为腕/踝关节）</div>
                  <div class="pose-grid">
                    <label>X<input type="number" :value="poseIkTarget[0]" step="0.01" aria-label="IK 目标 X" @input="setPoseTargetAxis(0, Number(($event.target as HTMLInputElement).value))" /></label>
                    <label>Y<input type="number" :value="poseIkTarget[1]" step="0.01" aria-label="IK 目标 Y" @input="setPoseTargetAxis(1, Number(($event.target as HTMLInputElement).value))" /></label>
                    <label>Z<input type="number" :value="poseIkTarget[2]" step="0.01" aria-label="IK 目标 Z" @input="setPoseTargetAxis(2, Number(($event.target as HTMLInputElement).value))" /></label>
                  </div>
                  <div class="bone-control-row pose-actions-row">
                    <button class="btn btn-sm" type="button" @click="resetPoseTarget"><Icon name="refresh" :size="13" /> 目标归位</button>
                    <span class="small muted">也可直接拖动画布中的手/脚末端关节</span>
                  </div>
                  <div v-if="poseState && poseState.ok" class="pose-status small" :class="{ warning: !poseState.reachable }">
                    {{ poseState.reachable ? '目标可达' : `不可达，已夹紧（${poseState.reason}）` }} · 弯曲 {{ Number(poseState.bendAngleDeg || 0).toFixed(1) }}° · 骨长误差 {{ Number(poseState.boneLengthError || 0).toExponential(1) }} m · 末端误差 {{ Number(poseState.targetError || 0).toExponential(1) }} m
                  </div>
                  <div v-else-if="poseState && !poseState.ok" class="pose-status small warning">IK 预览不可用：{{ poseState.error || poseState.reason || '链约束失败' }}</div>
                </template>
              </template>
              <div class="small muted">姿态预览仅作用于当前查看器，不回写静止骨架、权重、动作或版本。</div>
            </div>
            <div class="form-row"><label><TermHelp term="骨架模板" /></label><select v-model="selectedTemplate" :disabled="isStatic || busy"><option v-for="tpl in templateOptions" :key="String(tpl.id)" :value="String(tpl.id)">{{ tpl.name }}（{{ String(tpl.id) }}）</option></select></div>
            <div class="form-row"><label><TermHelp term="绑定状态" /></label><span class="status-pill" :class="bindingStatusTone"><i class="dot" /> {{ bindingStatusLabel }}</span></div>
            <div class="form-row"><label>显示骨骼</label><ToggleSwitch :model-value="showSkeleton && hasSkin" :disabled="!hasSkin || isStatic" @update:model-value="showSkeleton = $event" /></div>
            <div class="form-row"><label><TermHelp term="骨骼 X-ray" /></label><ToggleSwitch :model-value="skeletonXray" :disabled="!hasSkin || !showSkeleton" title="半透明穿透显示，便于查看被模型遮挡的骨骼" @update:model-value="skeletonXray = $event" /></div>
            <div class="form-row"><label>模型半透明</label><ToggleSwitch :model-value="translucentModel" :disabled="!hasSkin" title="临时降低模型材质不透明度；不写回资产" @update:model-value="translucentModel = $event" /></div>
            <div class="form-row"><label>骨骼名称</label><ToggleSwitch :model-value="showBoneLabels" :disabled="!hasSkin || !showSkeleton" @update:model-value="showBoneLabels = $event" /></div>
            <div class="form-row"><label><TermHelp term="权重笔刷" /></label><ToggleSwitch :model-value="brushActive" :disabled="!hasSkin || !selectedBoneAvailable || busy || boneEditEnabled || posePreviewEnabled" :title="boneEditEnabled ? '骨骼编辑时请先退出权重笔刷' : posePreviewEnabled ? '姿态预览期间请先关闭姿态预览' : '开启后在模型表面左键拖动落笔；关闭后可旋转查看'" @update:model-value="brushEnabled = $event" /></div>
            <div class="form-row"><label><TermHelp term="骨骼编辑" /></label><ToggleSwitch :model-value="boneEditEnabled" :disabled="!hasSkin || isStatic || busy || weightDirty || posePreviewEnabled || !!boneEditIssue || !!versionEditIssue" :title="boneEditIssue || versionEditIssue || '进入后拖关节或骨段两端编辑；空白处拖动旋转视角、滚轮缩放；权重笔刷自动禁用'" @update:model-value="setBoneEditEnabled" /></div>
            <div v-if="selectedVersionIsBoneCandidate" class="bone-candidate-box">
              <div class="bone-candidate-head"><Icon name="warning" :size="14" /><b>{{ displayVersion?.operation === 'rig' ? '估算 rest 绑定候选' : '骨骼候选' }} {{ displayVersion?.version }} · 待人工确认</b></div>
              <span v-if="displayVersion?.operation === 'rig'">源文件缺少可恢复的版本化骨架记录，当前 rest 尾端为显式估算值；确认前不会激活为当前版本。</span>
              <span v-else>权重迁移与全部动作 Godot 门禁已通过，尚未发布到当前版本。</span>
              <button class="btn btn-primary btn-sm" type="button" :disabled="boneConfirmBusy || busy || boneEditDirty" :title="boneEditDirty ? '存在未保存的骨骼草稿；请先保存或重置' : '人工确认并设为当前版本'" @click="confirmBoneCandidate"><Icon name="check" :size="13" /> {{ boneConfirmBusy ? '确认中…' : '人工确认并设为当前' }}</button>
            </div>
            <div class="divider" />
            <div class="form-row"><label>当前骨骼</label><select v-model="selectedBone" :disabled="isStatic"><option v-for="row in boneRows" :key="row.name" :value="row.name">{{ boneLabel(row.name) }} · {{ row.name }}</option></select></div>
            <div v-if="boneEditActive" class="bone-edit-panel" data-bone-edit-panel>
              <div class="bone-edit-head"><b>{{ selectedBoneLabel }}</b><span class="badge">{{ selectedBonePart === 'joint' ? '关节拾取' : selectedBonePart === 'tail' ? '骨末端/长度' : '骨段/长度' }}</span></div>
              <div class="bone-control-row view-row">
                <button class="btn btn-sm" :class="{ active: viewDirection === 'FRONT' }" type="button" @click="viewDirection = 'FRONT'">正视</button>
                <button class="btn btn-sm" :class="{ active: viewDirection === 'E' }" type="button" @click="viewDirection = 'E'">右侧</button>
                <button class="btn btn-sm" :class="{ active: viewDirection === 'S' }" type="button" @click="viewDirection = 'S'">背视</button>
                <button class="btn btn-sm" type="button" :disabled="!selectedBoneRest" title="将相机聚焦到当前骨骼" @click="focusNonce += 1">聚焦当前骨</button>
              </div>
              <div class="bone-control-row snap-row">
                <label class="inline-check" title="拖动关节或骨末端到模型上时，自动吸附到当前视线上模型前后表面的中间，保持在肢体内部；关闭后可在屏幕平面自由拖动"><input v-model="meshSnapEnabled" type="checkbox" /> 贴合模型</label>
                <span class="small muted">{{ meshSnapEnabled ? '自动进入肢体内部' : '自由拖动 · 可转视角调深度' }}</span>
              </div>
              <div class="bone-control-row snap-row">
                <label class="inline-check" title="只显示当前骨及其后代，便于处理重叠手臂和局部关节"><input v-model="boneIsolate" type="checkbox" /> 局部隔离</label>
                <span class="small muted">{{ boneIsolate ? '仅显示当前子树并可拾取' : '显示完整骨架' }}</span>
              </div>
              <div class="bone-control-row snap-row">
                <label class="inline-check" title="开启后拖动会平移所选骨骼及全部子骨骼，保持子树内部偏移"><input v-model="boneSubtreeMove" type="checkbox" /> 移动子树</label>
                <span class="small muted">{{ boneSubtreeMove ? '骨骼 + 全部后代整体平移' : '仅移动当前关节/骨段并联动邻接' }}</span>
              </div>
              <div class="bone-control-row snap-row">
                <label class="inline-check" :class="{ disabled: meshSnapEnabled || busy }" title="关闭“贴合模型”后，自由拖动按此步长在屏幕平面吸附"><input v-model="snapEnabled" type="checkbox" :disabled="busy || meshSnapEnabled" /> 步长吸附</label>
                <BoneNumberField class="snap-step-field" :model-value="snapStep" :min="0.001" :max="0.5" :step="0.005" :disabled="busy || meshSnapEnabled || !snapEnabled" aria-label="骨骼吸附步长" @commit="setSnapStepValue" @step="stepSnapStep" />
                <span class="small muted">m</span>
              </div>
              <template v-if="selectedBoneRest">
                <div class="bone-coord-block">
                  <span class="small muted">关节点 · 位置</span>
                  <div class="bone-coordinate-grid">
                    <label>X<BoneNumberField :model-value="selectedBoneRest.head[0]" :step="boneNumericStep" :disabled="busy" aria-label="关节点 X" @commit="setBoneCoordinate('head', 0, $event)" @step="stepBoneCoordinate('head', 0, $event)" /></label>
                    <label>Y<BoneNumberField :model-value="selectedBoneRest.head[1]" :step="boneNumericStep" :disabled="busy" aria-label="关节点 Y" @commit="setBoneCoordinate('head', 1, $event)" @step="stepBoneCoordinate('head', 1, $event)" /></label>
                    <label>Z<BoneNumberField :model-value="selectedBoneRest.head[2]" :step="boneNumericStep" :disabled="busy" aria-label="关节点 Z" @commit="setBoneCoordinate('head', 2, $event)" @step="stepBoneCoordinate('head', 2, $event)" /></label>
                  </div>
                </div>
                <div class="bone-coord-block">
                  <span class="small muted">骨末端 · 长度</span>
                  <div class="bone-coordinate-grid">
                    <label>X<BoneNumberField :model-value="selectedBoneRest.tail[0]" :step="boneNumericStep" :disabled="busy" aria-label="骨末端 X" @commit="setBoneCoordinate('tail', 0, $event)" @step="stepBoneCoordinate('tail', 0, $event)" /></label>
                    <label>Y<BoneNumberField :model-value="selectedBoneRest.tail[1]" :step="boneNumericStep" :disabled="busy" aria-label="骨末端 Y" @commit="setBoneCoordinate('tail', 1, $event)" @step="stepBoneCoordinate('tail', 1, $event)" /></label>
                    <label>Z<BoneNumberField :model-value="selectedBoneRest.tail[2]" :step="boneNumericStep" :disabled="busy" aria-label="骨末端 Z" @commit="setBoneCoordinate('tail', 2, $event)" @step="stepBoneCoordinate('tail', 2, $event)" /></label>
                  </div>
                </div>
                <div class="bone-length-row"><label><TermHelp term="骨段长度" /></label><BoneNumberField :model-value="selectedBoneLength" :min="0.001" :step="boneNumericStep" :disabled="busy" aria-label="骨段长度" @commit="setBoneLength" @step="stepBoneLength" /><span class="mono">m</span></div>
              </template>
              <div class="bone-control-row weight-policy-row">
                <label class="small muted" for="bone-weight-policy"><TermHelp term="权重处理" /></label>
                <select id="bone-weight-policy" v-model="boneWeightPolicy" :disabled="busy">
                  <option value="preserve">保留现有权重（推荐）</option>
                  <option value="local">局部重算受影响区域</option>
                  <option value="full">全量重绑（会覆盖未锁定笔刷）</option>
                </select>
              </div>
              <div class="bone-control-row weight-lock-row">
                <button class="btn btn-sm" type="button" :disabled="busy || !selectedBoneRest" title="锁定当前骨中心、笔刷半径范围内的顶点；局部/全量重算时保持这些顶点权重不变" @click="addBoneLockRegion">锁定当前骨附近</button>
                <button class="btn btn-sm" type="button" :disabled="busy || !boneLockRegions.length" @click="clearBoneLockRegions">清空</button>
                <span class="small muted">已锁定 {{ boneLockRegions.length }} 处</span>
              </div>
              <div class="bone-edit-actions">
                <button class="btn btn-sm" type="button" :disabled="!canUndoBoneEdit || busy" @click="undoBoneEdit"><Icon name="undo" :size="13" /> 撤销</button>
                <button class="btn btn-sm" type="button" :disabled="!canRedoBoneEdit || busy" @click="redoBoneEdit"><Icon name="redo" :size="13" /> 重做</button>
                <button class="btn btn-sm" type="button" :disabled="busy" @click="resetBoneEdit"><Icon name="refresh" :size="13" /> 重置</button>
                <button class="btn btn-sm" type="button" :disabled="busy || !selectedBoneRest" title="将当前骨骼沿模型中线镜像到对侧骨骼" @click="mirrorBoneEdit"><Icon name="compare" :size="13" /> 镜像</button>
              </div>
              <button class="btn btn-primary btn-sm btn-wide" type="button" :disabled="busy || !boneEditDirty" @click="saveBoneEditCandidate"><Icon name="save" :size="13" /> {{ busy ? '候选生成中…' : '保存为待确认候选' }}</button>
              <div class="bone-edit-hint"><Icon name="info" :size="13" /><span>拖关节改共享关节；拖骨段平移两端并联动相邻段；开启“移动子树”后整体平移后代。默认保留已有权重，局部/全量重算必须显式选择且锁定区域保持不变；当前改动只用于预览，保存后生成候选版本，不覆盖原 GLB 或当前正式版本。</span></div>
            </div>
            <div v-else-if="activeBoneSummary" class="weight-summary small muted">
              骨骼编辑状态：{{ activeBoneSummary.status === 'confirmed' ? '已人工确认' : activeBoneSummary.status === 'pending_manual_confirmation' ? '待人工确认' : activeBoneSummary.status }} · 权重策略 {{ activeBoneSummary.weight_policy || 'legacy' }} · 改动 {{ activeBoneSummary.changed_bones?.length ?? 0 }} 骨 · 权重变化 {{ activeBoneSummary.weight_migration?.changed_vertices ?? 0 }} 顶点 · 锁定 {{ activeBoneSummary.weight_migration?.locked_vertices ?? 0 }} · 未绑定 {{ activeBoneSummary.weight_migration?.weight_validation?.unweighted_vertices ?? 0 }}
            </div>
            <div class="form-row"><label><TermHelp term="统一尺寸" /></label><ToggleSwitch :model-value="Boolean(store.preprocessDefaults.normalizeSize)" :disabled="isStatic || busy" title="绑定时按目标身高等比归一化" @update:model-value="updateNormalizeSize" /></div>
            <div class="form-row" v-if="store.preprocessDefaults.normalizeSize"><label>目标身高</label><input v-model.number="store.preprocessDefaults.targetHeight" type="number" step="0.01" min="0.3" max="4" :disabled="isStatic || busy" /></div>
            <div class="divider" />
            <div class="subhead-row"><span class="section-title">权重修正</span><span class="help-dot" title="真实修改目标骨骼权重；应用前先归一化并限制最多 4 个影响；先预览后发布新版本">?</span></div>
            <div class="segmented weight-modes">
              <button type="button" :class="{ active: brushMode === 'add' }" :disabled="!hasSkin || busy || boneEditActive" @click="brushMode = 'add'">增加</button>
              <button type="button" :class="{ active: brushMode === 'subtract' }" :disabled="!hasSkin || busy || boneEditActive" @click="brushMode = 'subtract'">减少</button>
              <button type="button" :class="{ active: brushMode === 'smooth' }" :disabled="!hasSkin || busy || boneEditActive" @click="brushMode = 'smooth'">平滑</button>
            </div>
            <div class="slider-row" :class="{ disabled: !hasSkin || busy || boneEditActive }"><label>笔刷半径</label><input v-model.number="brushRadius" type="range" min="0.03" max="0.6" step="0.01" :disabled="!hasSkin || busy || boneEditActive" /><span class="mono">{{ brushRadius.toFixed(2) }}m</span></div>
            <div class="slider-row" :class="{ disabled: !hasSkin || busy || boneEditActive }"><label>笔刷强度</label><input v-model.number="brushStrength" type="range" min="0.05" max="1" step="0.05" :disabled="!hasSkin || busy || boneEditActive" /><span class="mono">{{ brushStrength.toFixed(2) }}</span></div>
            <div v-if="hasSkin && !selectedBoneAvailable" class="phase-banner warning compact-banner"><Icon name="warning" :size="14" /><span>当前骨骼 {{ selectedBone }} 不在此模型骨架中，不能作为笔刷目标。</span></div>
            <div class="weight-history-row">
              <button class="btn btn-sm" type="button" :disabled="!weightStrokes.length || busy" @click="undoWeightStroke"><Icon name="undo" :size="13" /> 撤销</button>
              <button class="btn btn-sm" type="button" :disabled="!redoStrokes.length || busy" @click="redoWeightStroke"><Icon name="redo" :size="13" /> 重做</button>
              <button class="btn btn-sm" type="button" :disabled="!weightStrokes.length || busy" @click="clearWeightStrokes">清空</button>
              <span class="small muted">{{ weightStrokes.length }} 笔待应用</span>
            </div>
            <div v-if="weightStrokes.length" class="weight-edit-box">
              <div class="small muted">{{ weightPreviewMatches ? `候选 ${weightPreviewVersionId} 已通过复检，尚未发布` : '先预览检查变形；预览只生成候选版本，不改变当前正式版本' }}</div>
              <div class="weight-action-row">
                <button class="btn btn-sm" type="button" :disabled="busy || !!weightEditIssue || !!versionEditIssue" :title="weightEditIssue || versionEditIssue || '先预览权重修改'" @click="previewWeights"><Icon name="search" :size="13" /> {{ weightPreviewBusy ? '预览中…' : '预览权重' }}</button>
                <button class="btn btn-primary btn-sm" type="button" :disabled="busy || !weightPreviewMatches || !!weightEditIssue" :title="weightEditIssue || '先预览权重修改'" @click="applyWeights(true)"><Icon name="check" :size="13" /> {{ weightApplyBusy ? '应用中…' : '应用并发布' }}</button>
              </div>
            </div>
            <div v-if="weightSummary" class="weight-summary small muted">
              最近结果：修改 {{ weightSummary.changed_vertices ?? 0 }} 顶点；未绑定 {{ weightSummary.weight_validation?.unweighted_vertices ?? 0 }}；最大影响 {{ weightSummary.weight_validation?.max_influences ?? 0 }}；变形位移 {{ weightSummary.deformation_check?.max_displacement ?? 0 }} m
            </div>
            <div class="divider" />
            <div class="subhead-row"><span class="section-title">测试动作</span></div>
            <div class="test-action-row">
              <select :value="testClip ?? ''" disabled><option :value="testClip ?? ''">{{ testClip === 'elbow_test' ? '肘部测试（elbow_test）' : testClip || '尚无动作' }}</option></select>
              <button class="btn btn-icon" type="button" :disabled="!hasSkin || !testClip || busy || boneEditActive" :title="playingTest ? '暂停测试动作' : '播放测试动作'" @click="playingTest = !playingTest"><Icon :name="playingTest ? 'pause' : 'play'" :size="16" /></button>
            </div>
            <div class="rig-note"><Icon name="info" :size="14" /><span>{{ reusedExisting ? '检测到有效蒙皮：默认复用原骨架与动作，不重复重建。' : '当前使用标准模板 + Blender 自动权重；UniRig/Kimodo 保持可选探测。' }}</span></div>
            <div v-if="hasSkin && inspection?.rig" class="rig-stats">
              <div><span>骨骼</span><b class="mono">{{ inspection.rig.joint_count }}</b></div>
              <div><span><TermHelp term="未绑定顶点" /></span><b class="mono">{{ inspection.rig.unweighted_vertices }}</b></div>
              <div><span><TermHelp term="最大影响" /></span><b class="mono">{{ inspection.rig.max_influences }}</b></div>
              <div><span><TermHelp term="权重误差" /></span><b class="mono">{{ inspection.rig.max_weight_error.toExponential(1) }}</b></div>
            </div>
          </div>
          <div class="inspector-footer primary-stack">
            <button v-if="isStatic" class="btn btn-primary btn-lg btn-wide" type="button" :disabled="busy || !!primaryIssue" :title="primaryIssue" @click="exportStatic"><Icon name="download" :size="17" /> {{ busy ? busyText : '静态导出并验证' }}</button>
            <button v-else class="btn btn-primary btn-lg btn-wide" type="button" :disabled="busy || weightDirty || boneEditDirty || !!primaryIssue" :title="primaryIssue || (weightDirty || boneEditDirty ? '请先保存或放弃当前编辑' : '')" @click="performBind"><Icon name="save" :size="17" /> {{ busy ? busyText : savedRig ? '用当前设置生成新绑定版本' : '保存绑定' }}</button>
            <button v-if="savedRig" class="btn btn-wide" type="button" @click="router.push('/animation')"><Icon name="animation" :size="16" /> 进入动画制作</button>
            <div v-if="primaryIssue" class="small warn-text">{{ primaryIssue }} <button v-if="primaryRecovery && primaryRecovery.route !== '/model/rigging'" class="link-button" type="button" @click="openRecovery(primaryRecovery.route)">{{ primaryRecovery.label }}</button></div>
            <div v-else-if="boneEditIssue" class="small muted">{{ boneEditIssue }}</div>
            <div v-else-if="weightEditIssue" class="small muted">{{ weightEditIssue }}</div>
            <div class="small muted center-note">{{ isStatic ? '跳过绑骨 / 动作，生成 1 方向静态交付。' : '输出动态 GLB 并通过 Godot 4.8 实例化播放验证。' }}</div>
          </div>
        </aside>
      </template>

      <div v-else class="empty-state panel full-empty">
        <div class="empty-icon"><Icon name="bone" :size="27" /></div>
        <h3>先从资产库选择一个模型</h3>
        <p>骨架绑定需要明确的资产类别与源 GLB，不能在空上下文里凭空创建绑定。</p>
        <button class="btn btn-primary" type="button" @click="router.push('/library')">返回资产库</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.rig-shell { height: 100%; min-height: 0; display: flex; flex-direction: column; overflow: hidden; }
.rig-page { flex: 1; min-height: 0; display: grid; grid-template-columns: 232px minmax(0, 1fr) 316px; grid-template-rows: minmax(0, 1fr); gap: 12px; height: calc(100vh - 148px); min-height: 540px; padding-top: 0; overflow: hidden; }
.rig-tree { display: flex; flex-direction: column; min-height: 0; overflow: hidden; border-top-left-radius: 0; border-top-right-radius: 0; }
.tree-search { margin: 10px 10px 8px; }
.tree-search input { width: 100%; }
.bone-list { flex: 1; min-height: 0; overflow: auto; padding: 0 7px 6px; }
.bone-row { display: flex; align-items: center; gap: 6px; width: 100%; height: 34px; padding-right: 8px; border: 1px solid transparent; border-radius: 6px; background: transparent; color: var(--text-secondary); text-align: left; font-size: 12.5px; }
.bone-row:hover { background: var(--raised); color: var(--text); }
.bone-row.selected { background: var(--accent); color: var(--on-accent); font-weight: 700; }
.bone-row.selected .bone-id { color: var(--on-accent-muted); }
.bone-row.missing { opacity: 0.58; }
.bone-row :deep(svg) { flex: none; }
.bone-caret { width: 12px; display: inline-flex; align-items: center; }
.bone-label { min-width: 0; flex: 1; }
.bone-id { max-width: 86px; font-size: 10px; color: var(--text-muted); }
.bone-legend { padding: 10px 12px; border-top: 1px solid var(--stroke-soft); font-size: 11px; }
.rig-center { display: flex; flex-direction: column; min-height: 0; overflow: hidden; border-top-left-radius: 0; border-top-right-radius: 0; }
.rig-viewer-wrap { position: relative; flex: 1; min-height: 0; overflow: hidden; }
.rig-viewer-wrap :deep(.glb-viewer) { border-radius: 0; }
.rig-bottom-stack { position: absolute; left: 50%; bottom: 8px; transform: translateX(-50%); z-index: 4; width: min(calc(100% - 20px), 760px); display: flex; flex-direction: column; align-items: center; gap: 5px; pointer-events: none; }
.rig-toolbar { position: static; left: auto; bottom: auto; transform: none; width: max-content; max-width: 100%; white-space: nowrap; background: var(--viewer-toolbar-bg); pointer-events: auto; }
.rig-toolbar button { flex: none; white-space: nowrap; }
.weight-legend { position: static; width: auto; max-width: 100%; display: inline-flex; align-items: center; justify-content: center; padding: 2px 8px; border-radius: 4px; background: var(--viewer-toolbar-bg); backdrop-filter: blur(6px); font-size: 11px; line-height: 1.35; text-align: center; white-space: normal; overflow-wrap: anywhere; color: var(--text-secondary); opacity: 0.86; }
.weight-legend.active { color: var(--accent); opacity: 1; }
.weight-gradient { width: 74px; height: 7px; display: block; border-radius: 3px; background: linear-gradient(90deg, #225adf 0%, #25d9d0 28%, #f8d23c 55%, #ff8d3a 78%, #d81e45 100%); }
.rig-bypass-banner { position: absolute; left: 50%; bottom: 82px; transform: translateX(-50%); z-index: 5; display: flex; align-items: center; gap: 8px; padding: 8px 12px; border: 1px solid rgba(109, 184, 255, 0.3); background: var(--surface-info-overlay); color: var(--info); border-radius: 6px; font-size: 12px; white-space: nowrap; max-width: calc(100% - 28px); overflow: hidden; text-overflow: ellipsis; }
.rig-footer-line { height: 34px; display: flex; align-items: center; gap: 8px; padding: 0 13px; border-top: 1px solid var(--stroke-soft); color: var(--text-secondary); font-size: 11.5px; }
.rig-footer-line > span:first-child { display: inline-flex; align-items: center; gap: 5px; min-width: 0; }
.version-picker { display: inline-flex; align-items: center; gap: 6px; min-width: 0; }
.version-picker select { height: 26px; max-width: 210px; min-width: 0; font-size: 11px; padding: 0 22px 0 8px; }
.rig-inspector { border-top-left-radius: 0; border-top-right-radius: 0; }
.rig-inspector .panel-body { padding: 10px 14px 12px; }
.rig-inspector .form-row { grid-template-columns: 90px minmax(0, 1fr); }
.rig-inspector .form-row > select, .rig-inspector .form-row > input { width: 100%; }
.dot { width: 7px; height: 7px; border-radius: 50%; background: currentColor; display: inline-block; }
.subhead-row { display: flex; align-items: center; gap: 5px; }
.subhead-row .section-title { margin: 0; }
.weight-modes { width: 100%; display: flex; margin: 8px 0 9px; }
.weight-modes button { flex: 1; }
.slider-row { display: grid; grid-template-columns: 80px 1fr 38px; align-items: center; gap: 8px; height: 30px; font-size: 12px; color: var(--text-secondary); }
.slider-row label { color: var(--text-secondary); }
.slider-row input { width: 100%; }
.slider-row.disabled { opacity: 0.62; }
.weight-history-row { display: flex; align-items: center; gap: 6px; margin: 7px 0 5px; flex-wrap: wrap; }
.weight-history-row .small { margin-left: auto; }
.weight-edit-box { display: flex; flex-direction: column; gap: 7px; margin: 6px 0 8px; padding: 8px 9px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); }
.weight-action-row { display: flex; gap: 6px; }
.weight-action-row .btn { flex: 1; }
.weight-summary { margin: 4px 0 8px; line-height: 1.4; }
.bone-candidate-box { display: flex; flex-direction: column; gap: 7px; margin: 8px 0 2px; padding: 9px 10px; border: 1px solid rgba(246, 199, 92, 0.42); border-radius: 6px; background: var(--surface-warning-overlay, var(--raised)); color: var(--text-secondary); font-size: 11.5px; line-height: 1.45; }
.bone-candidate-head { display: flex; align-items: center; gap: 6px; color: var(--warning); }
.bone-candidate-head b { color: var(--text); font-size: 12px; }
.bone-edit-panel { display: flex; flex-direction: column; gap: 8px; margin: 9px 0 4px; padding: 9px 10px; border: 1px solid rgba(97, 234, 195, 0.34); border-radius: 6px; background: var(--input-bg); }
.bone-edit-head { display: flex; align-items: center; justify-content: space-between; gap: 7px; min-width: 0; }
.bone-edit-head b { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; }
.bone-control-row { display: flex; align-items: center; gap: 8px; min-width: 0; font-size: 11.5px; }
.view-row { flex-wrap: wrap; gap: 4px; }
.view-row .btn { flex: 1 1 auto; padding: 4px 7px; }
.view-row .btn.active { border-color: var(--accent-border); background: var(--accent-soft); color: var(--accent); }
.weight-policy-row label { flex: none; }
.weight-policy-row select { flex: 1; min-width: 0; height: 28px; font-size: 11px; }
.weight-lock-row { flex-wrap: wrap; gap: 5px; }
.weight-lock-row .small { margin-left: auto; }
.snap-row { justify-content: flex-start; }
.snap-row > .small:last-child { margin-left: auto; white-space: nowrap; }
.inline-check { display: inline-flex; align-items: center; gap: 5px; color: var(--text-secondary); white-space: nowrap; }
.inline-check.disabled { opacity: 0.52; }
.snap-step-field { width: 78px; flex: 0 0 78px; }
.snap-step-field :deep(input) { padding: 4px 19px 4px 5px; text-align: right; font-size: 11px; }
.bone-coord-block { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.bone-coordinate-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 5px; }
.bone-coordinate-grid label { display: flex; flex-direction: column; gap: 2px; min-width: 0; color: var(--text-muted); font-size: 10px; }
.bone-coordinate-grid :deep(.bone-number-field input) { width: 100%; min-width: 0; padding: 4px 19px 4px 5px; font-size: 11px; }
.bone-length-row { display: grid; grid-template-columns: 64px minmax(0, 1fr) 18px; align-items: center; gap: 6px; color: var(--text-secondary); font-size: 11.5px; }
.bone-length-row :deep(.bone-number-field input) { width: 100%; min-width: 0; padding: 4px 19px 4px 5px; font-size: 11px; }
.bone-edit-actions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
.bone-edit-actions .btn { justify-content: center; min-width: 0; }
.pose-preview-panel { display: flex; flex-direction: column; gap: 7px; margin: 7px 0; padding: 9px 10px; border: 1px solid rgba(109, 184, 255, 0.35); border-radius: 6px; background: var(--input-bg); }
.pose-mode-row { justify-content: flex-start; gap: 8px; }
.pose-mode-row select { min-width: 150px; }
.pose-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
.pose-grid label { display: flex; flex-direction: column; gap: 3px; font-size: 11px; color: var(--text-secondary); }
.pose-grid input { width: 100%; min-width: 0; padding: 4px 5px; font-size: 11px; }
.pose-actions-row { justify-content: flex-start; gap: 7px; flex-wrap: wrap; }
.pose-status { padding: 5px 7px; border-radius: 4px; background: var(--surface-info-overlay); color: var(--info); line-height: 1.4; }
.pose-status.warning { background: var(--surface-warning-overlay, var(--raised)); color: var(--warning); }
.bone-edit-hint { display: flex; align-items: flex-start; gap: 5px; color: var(--text-muted); font-size: 10.5px; line-height: 1.4; }
.bone-edit-hint :deep(svg) { flex: none; margin-top: 1px; color: var(--info); }
.test-action-row { display: flex; gap: 7px; margin-top: 7px; }
.test-action-row select { flex: 1; min-width: 0; }
.test-action-row .btn-icon { flex: none; height: 34px; width: 42px; border-color: rgba(97, 234, 195, 0.35); color: var(--accent); }
.rig-note { display: flex; align-items: flex-start; gap: 7px; margin-top: 12px; color: var(--text-muted); font-size: 11.5px; line-height: 1.4; }
.rig-note :deep(svg) { flex: none; margin-top: 1px; color: var(--info); }
.rig-stats { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-top: 12px; }
.rig-stats div { padding: 7px 8px; border: 1px solid var(--stroke-soft); border-radius: 5px; background: var(--input-bg); display: flex; flex-direction: column; gap: 2px; }
.rig-stats span { color: var(--text-muted); font-size: 10px; }
.rig-stats b { font-size: 11.5px; }
.rig-inspector .inspector-footer { padding-top: 11px; }
.full-empty { grid-column: 1 / -1; height: 100%; }
@media (max-width: 1200px) { .rig-page { grid-template-columns: 205px minmax(0, 1fr) 285px; } }
@media (max-width: 980px) {
  .rig-shell { height: auto; min-height: 100%; overflow: visible; }
  .rig-page { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto; height: auto; min-height: 0; padding: 8px 0 0; overflow-x: hidden; overflow-y: visible; }
  .rig-tree, .rig-viewer-wrap, .rig-inspector { min-width: 0; }
  .rig-tree { max-height: 300px; }
  .rig-viewer-wrap { min-height: 360px; }
  .rig-inspector { display: flex; }
  .rig-bottom-stack { bottom: 6px; width: calc(100% - 16px); }
  .rig-toolbar { width: 100%; flex-wrap: wrap; justify-content: center; gap: 5px; white-space: normal; }
  .rig-toolbar button { padding: 5px 7px; font-size: 11px; }
  .weight-legend { max-width: calc(100% - 12px); }
  .rig-bypass-banner { bottom: 124px; }
  .rig-footer-line { height: auto; min-height: 38px; flex-wrap: wrap; gap: 6px; padding: 5px 10px; }
  .version-picker { width: 100%; justify-content: flex-end; }
  .version-picker select { max-width: 170px; }
  .bone-coordinate-grid { gap: 4px; }
  .bone-edit-actions { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
