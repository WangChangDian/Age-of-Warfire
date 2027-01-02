<script setup lang="ts">
import TermHelp from '../components/TermHelp.vue'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { apiRequest } from '../api'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import ModelSubnav from '../components/ModelSubnav.vue'
import { initializeStore, loadAsset, loadLibrary, openAssetTab, pushToast, runJob, setStatusLeft, store, waitForJob } from '../store'
import { useTabAsset } from '../tabAsset'
import { useTabGuard } from '../tabGuards'
import type { EquipmentDefinition, SocketDefinition } from '../types'
import { actionPrecondition, operationPrecondition, preconditionIssue, preconditionRecovery } from '../workflow'
import { latestVersion } from '../utils'

interface AssemblyItem {
  slot: string
  equipment_id: string
  correction: {
    offset: number[]
    rotation_deg: number[]
    scale: number[]
  }
  locked?: boolean
  source_glb?: string
  source_glb_relpath?: string
  source_glb_sha256?: string
  [key: string]: any
}

const router = useRouter()
const tab = useTabAsset()
const asset = tab.asset
const version = computed(() => latestVersion(asset.value))
const equipmentPrecondition = computed(() => operationPrecondition(asset.value, 'equip', version.value?.version))
const bindingIssue = computed(() => preconditionIssue(equipmentPrecondition.value))
const recovery = computed(() => preconditionRecovery(equipmentPrecondition.value))
const transitionPrecondition = computed(() => actionPrecondition(asset.value, 'draw_weapon', version.value?.version))
const transitionIssue = computed(() => preconditionIssue(transitionPrecondition.value))
const hasRig = computed(() => Boolean(version.value?.inspection?.rig?.has_skin))
const equipmentLibrary = computed<EquipmentDefinition[]>(() => store.library?.equipment ?? [])
const socketLibrary = computed<SocketDefinition[]>(() => store.library?.sockets ?? [])
const targetSlots = computed(() => {
  const preferred = ['hand.R', 'hand.L', 'sheath.R', 'back', 'waist']
  const available = new Map(socketLibrary.value.map((socket) => [socket.slot, socket]))
  return preferred.map((slot) => available.get(slot) || { id: `socket.${slot}`, name: slot, slot, bone: slot, allowed_types: [] })
})
const equipmentSearch = ref('')
const selectedSlot = ref('hand.R')
const items = reactive<AssemblyItem[]>([])
const loading = ref(false)
const busy = ref(false)
const errorText = ref('')
const dragOverSlot = ref('')
const savedAssemblyFingerprint = ref('')
const assemblyBaselineReady = ref(false)
const transitionPreviewVersionId = ref('')
const transitionPlaying = ref(false)
const previewClip = ref<string | null>(null)

function extraAssemblyFields(item: AssemblyItem): Record<string, unknown> {
  const extras: Record<string, unknown> = {}
  for (const key of Object.keys(item).sort()) {
    if (key === 'slot' || key === 'equipment_id' || key === 'correction' || key === 'locked') continue
    if (item[key] !== undefined) extras[key] = item[key]
  }
  return extras
}

function canonicalAssemblyItem(item: AssemblyItem, includeLocked: boolean): Record<string, unknown> {
  return {
    ...extraAssemblyFields(item),
    slot: item.slot,
    equipment_id: item.equipment_id,
    correction: {
      offset: [...item.correction.offset],
      rotation_deg: [...item.correction.rotation_deg],
      scale: [...item.correction.scale],
    },
    ...(includeLocked ? { locked: Boolean(item.locked) } : {}),
  }
}

function serializeAssemblyItem(item: AssemblyItem): Record<string, unknown> {
  return {
    ...item,
    slot: item.slot,
    equipment_id: item.equipment_id,
    correction: {
      offset: [...item.correction.offset],
      rotation_deg: [...item.correction.rotation_deg],
      scale: [...item.correction.scale],
    },
    locked: Boolean(item.locked),
  }
}

function assemblyFingerprint(): string {
  return JSON.stringify(items
    .map((item) => canonicalAssemblyItem(item, true))
    .sort((a, b) => String(a.slot).localeCompare(String(b.slot))))
}

const assemblyDirty = computed(() => assemblyBaselineReady.value && assemblyFingerprint() !== savedAssemblyFingerprint.value)
const transitionPreviewVersion = computed(() => {
  if (!transitionPreviewVersionId.value) return null
  return asset.value?.versions?.find((item) => item.version === transitionPreviewVersionId.value) || null
})
const displayVersion = computed(() => transitionPreviewVersion.value || version.value)

const filteredEquipment = computed(() => {
  const term = equipmentSearch.value.trim().toLowerCase()
  return equipmentLibrary.value.filter((item) => !term || [item.name, item.id, item.equipment_type, item.origin].join(' ').toLowerCase().includes(term))
})
const selectedItem = computed(() => items.find((item) => item.slot === selectedSlot.value) || null)
const selectedSocket = computed(() => targetSlots.value.find((socket) => socket.slot === selectedSlot.value) || targetSlots.value[0])
const selectedDefinition = computed(() => equipmentLibrary.value.find((item) => item.id === selectedItem.value?.equipment_id) || null)

function openRecovery(): void {
  const target = recovery.value?.route
  if (target) void router.push(target)
}
const selectedEquipmentName = computed(() => selectedDefinition.value?.name || selectedItem.value?.equipment_id || '未装配')
const previewUrl = computed(() => displayVersion.value?.glb_url || null)
const hasHandWeapon = computed(() => items.some((item) => item.slot === 'hand.R' && Boolean(item.equipment_id)))
const assemblyApplied = computed(() => {
  const applied = (version.value?.manifest as any)?.assembly?.items
  if (!Array.isArray(applied)) return false
  const comparable = (item: AssemblyItem) => ({
    slot: item.slot,
    equipment_id: item.equipment_id,
    correction: {
      offset: [...item.correction.offset],
      rotation_deg: [...item.correction.rotation_deg],
      scale: [...item.correction.scale],
    },
  })
  const current = JSON.stringify(items
    .map(comparable)
    .sort((a, b) => a.slot.localeCompare(b.slot)))
  const saved = JSON.stringify(applied
    .map((item: any) => comparable(normalizeItem(item)))
    .sort((a: any, b: any) => a.slot.localeCompare(b.slot)))
  return current === saved
})
const canPreviewTransition = computed(() => Boolean(asset.value && version.value && !bindingIssue.value && !transitionIssue.value && hasHandWeapon.value && assemblyApplied.value && !assemblyDirty.value && !busy.value && !loading.value))
const transitionBakeSummary = computed(() => {
  const entries = (transitionPreviewVersion.value?.manifest as any)?.socket_bake
  return Array.isArray(entries) ? entries : []
})

function emptyCorrection(): AssemblyItem['correction'] {
  return { offset: [0, 0, 0], rotation_deg: [0, 0, 0], scale: [1, 1, 1] }
}

function normalizeItem(raw: any): AssemblyItem {
  const source = raw && typeof raw === 'object' ? raw : {}
  const correction = source.correction || {}
  const extras: Record<string, any> = {}
  for (const [key, value] of Object.entries(source)) {
    if (key === 'slot' || key === 'equipment_id' || key === 'correction' || key === 'locked') continue
    if (value !== undefined) extras[key] = value
  }
  return {
    ...extras,
    slot: String(source.slot ?? ''),
    equipment_id: String(source.equipment_id ?? ''),
    correction: {
      offset: Array.isArray(correction.offset) ? [...correction.offset].slice(0, 3) : [0, 0, 0],
      rotation_deg: Array.isArray(correction.rotation_deg) ? [...correction.rotation_deg].slice(0, 3) : [0, 0, 0],
      scale: Array.isArray(correction.scale) ? [...correction.scale].slice(0, 3) : [1, 1, 1],
    },
    locked: Boolean(source.locked),
  }
}

let draftLoadSequence = 0

async function loadDraft(force = false): Promise<void> {
  const targetAssetId = asset.value?.id
  const requestSequence = ++draftLoadSequence
  if (!targetAssetId) {
    items.splice(0, items.length)
    assemblyBaselineReady.value = false
    return
  }
  const fingerprintBefore = assemblyFingerprint()
  const wasDirty = assemblyDirty.value
  transitionPreviewVersionId.value = ''
  transitionPlaying.value = false
  previewClip.value = null
  loading.value = true
  errorText.value = ''
  try {
    const draft = await apiRequest<{ items: any[] }>(`/api/assets/${encodeURIComponent(targetAssetId)}/assembly`)
    if (requestSequence !== draftLoadSequence || asset.value?.id !== targetAssetId) return
    const editedDuringLoad = assemblyFingerprint() !== fingerprintBefore
    if (!force && editedDuringLoad) return
    items.splice(0, items.length, ...(draft.items || []).map(normalizeItem))
    savedAssemblyFingerprint.value = assemblyFingerprint()
    assemblyBaselineReady.value = true
  } catch (error) {
    if (requestSequence === draftLoadSequence) errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    if (requestSequence === draftLoadSequence) loading.value = false
  }
}

function definitionFor(item: AssemblyItem | null): EquipmentDefinition | undefined {
  return equipmentLibrary.value.find((entry) => entry.id === item?.equipment_id)
}

function compatibility(item: EquipmentDefinition, slot: string): { ok: boolean; reason: string } {
  const socket = socketLibrary.value.find((entry) => entry.slot === slot)
  if (!item.allowed_slots?.includes(slot)) {
    return { ok: false, reason: `${item.name} 不能装配到 ${slot}` }
  }
  if (socket && socket.allowed_types?.length && !socket.allowed_types.includes(item.equipment_type)) {
    return { ok: false, reason: `挂点 ${slot} 不接受 ${item.equipment_type}` }
  }
  if (!item.grip_calibrated) {
    return { ok: false, reason: `${item.name} 握持点尚未校准` }
  }
  return { ok: true, reason: '' }
}

function assignEquipment(equipmentId: string, slot: string): void {
  if (busy.value || loading.value) return
  const definition = equipmentLibrary.value.find((item) => item.id === equipmentId)
  if (!definition) return
  const check = compatibility(definition, slot)
  if (!check.ok) {
    pushToast(check.reason, 'error')
    return
  }
  const existingIndex = items.findIndex((item) => item.slot === slot)
  const legacy = existingIndex >= 0 ? definitionFor(items[existingIndex])?.name || items[existingIndex].equipment_id : null
  if (existingIndex >= 0) {
    const existing = items[existingIndex]
    const preserveExtras = existing.equipment_id === equipmentId ? extraAssemblyFields(existing) : {}
    items.splice(existingIndex, 1, {
      ...preserveExtras,
      slot,
      equipment_id: equipmentId,
      correction: existing.correction || emptyCorrection(),
      locked: true,
    })
    pushToast(legacy && legacy !== definition.name ? `已替换 ${slot} 的「${legacy}」为「${definition.name}」` : `已更新 ${slot}`, 'info')
  } else {
    items.push({ slot, equipment_id: equipmentId, correction: emptyCorrection(), locked: true })
    pushToast(`已装配 ${definition.name} 到 ${slot}`, 'success')
  }
  selectedSlot.value = slot
}

function onEquipmentClick(item: EquipmentDefinition): void {
  if (busy.value || loading.value) return
  const preferred = ['hand.L', 'hand.R', 'back', 'waist', 'sheath.R'].find((slot) => item.allowed_slots?.includes(slot)) || item.allowed_slots?.[0]
  if (!preferred) {
    pushToast('该装备没有可兼容挂点', 'error')
    return
  }
  assignEquipment(item.id, preferred)
}

function onDragStart(event: DragEvent, item: EquipmentDefinition): void {
  if (busy.value || loading.value) {
    event.preventDefault()
    return
  }
  event.dataTransfer?.setData('application/x-was-equipment', item.id)
  event.dataTransfer?.setData('text/plain', item.id)
  if (event.dataTransfer) event.dataTransfer.effectAllowed = 'copy'
}

function onDrop(event: DragEvent, slot: string): void {
  event.preventDefault()
  dragOverSlot.value = ''
  if (busy.value || loading.value) return
  const id = event.dataTransfer?.getData('application/x-was-equipment') || event.dataTransfer?.getData('text/plain')
  if (id) assignEquipment(id, slot)
}

function removeItem(slot: string): void {
  if (busy.value || loading.value) return
  const index = items.findIndex((item) => item.slot === slot)
  if (index >= 0) items.splice(index, 1)
}

function resetCorrection(): void {
  if (busy.value || loading.value || !selectedItem.value) return
  selectedItem.value.correction = emptyCorrection()
}

function validateLocal(): string {
  for (const item of items) {
    const def = definitionFor(item)
    if (!def) return `未知装备：${item.equipment_id}`
    const check = compatibility(def, item.slot)
    if (!check.ok) return check.reason
    for (const value of [...item.correction.offset, ...item.correction.rotation_deg, ...item.correction.scale]) {
      if (!Number.isFinite(Number(value))) return '局部变换包含非法数值'
    }
  }
  return ''
}

async function persistDraft(showToast = true): Promise<boolean> {
  if (!asset.value) return false
  const invalid = validateLocal()
  if (invalid) {
    errorText.value = invalid
    return false
  }
  const targetAssetId = asset.value.id
  errorText.value = ''
  await apiRequest(`/api/assets/${encodeURIComponent(targetAssetId)}/assembly`, {
    method: 'PUT',
    body: { items: items.map(serializeAssemblyItem) },
  })
  if (asset.value?.id !== targetAssetId) return false
  savedAssemblyFingerprint.value = assemblyFingerprint()
  assemblyBaselineReady.value = true
  if (showToast) pushToast('装配草稿已保存（源资产不变）', 'success')
  return true
}

async function saveDraft(showToast = true): Promise<boolean> {
  if (!asset.value || busy.value) return false
  busy.value = true
  try {
    return await persistDraft(showToast)
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : String(error)
    return false
  } finally {
    busy.value = false
  }
}

async function applyAssembly(): Promise<void> {
  if (!asset.value || busy.value) return
  if (bindingIssue.value) {
    errorText.value = bindingIssue.value
    return
  }
  if (!items.length) {
    errorText.value = '请至少装配一件装备'
    return
  }
  const invalid = validateLocal()
  if (invalid) {
    errorText.value = invalid
    return
  }
  const targetAssetId = asset.value.id
  busy.value = true
  errorText.value = ''
  try {
    try {
      if (!(await persistDraft(false))) return
    } catch (error) {
      errorText.value = error instanceof Error ? error.message : String(error)
      return
    }
    const job = await apiRequest<{ id: string; asset_id: string }>(`/api/assets/${encodeURIComponent(targetAssetId)}/assembly/apply`, {
      method: 'POST',
      body: { items: items.map(serializeAssemblyItem) },
    })
    pushToast('装备装配任务已排队，完成后会生成新版本', 'info')
    const done = await waitForJob(job.id)
    if (done.state !== 'passed') throw new Error(done.error_message || '装备装配任务未通过')
    if (asset.value?.id === targetAssetId) {
      await loadAsset(targetAssetId)
      await loadDraft(true)
      pushToast(`装配版本 ${done.result?.version || ''} 已完成并复验`, 'success')
    }
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    busy.value = false
  }
}

function clearTransitionPreview(): void {
  transitionPreviewVersionId.value = ''
  transitionPlaying.value = false
  previewClip.value = null
}

async function previewSheathTransition(): Promise<void> {
  if (!asset.value || !version.value || !canPreviewTransition.value) return
  busy.value = true
  errorText.value = ''
  try {
    const job = await runJob('actions', asset.value.id, {
      source_version: version.value.version,
      template_id: 'standard_humanoid_18',
      actions: ['draw_weapon'],
      action_policy: 'replace',
      allow_replace_manual: false,
      preview: true,
    })
    if (job.state !== 'passed') throw new Error(job.error_message || '收剑动作烘焙预览未通过')
    const result = (job.result || {}) as Record<string, any>
    transitionPreviewVersionId.value = String(result.version || '')
    previewClip.value = 'draw_weapon'
    transitionPlaying.value = true
    await loadAsset(asset.value.id)
    pushToast(`已生成收剑烘焙候选 ${result.version || ''}，正在播放验证；尚未发布`, 'success')
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : String(error)
    pushToast(errorText.value, 'error', 5200)
  } finally {
    busy.value = false
  }
}

async function applySheathTransition(): Promise<void> {
  if (!asset.value || !version.value || !transitionPreviewVersion.value || busy.value) return
  busy.value = true
  errorText.value = ''
  try {
    const job = await runJob('actions', asset.value.id, {
      source_version: version.value.version,
      template_id: 'standard_humanoid_18',
      actions: ['draw_weapon'],
      action_policy: 'replace',
      allow_replace_manual: false,
      preview: false,
    })
    if (job.state !== 'passed') throw new Error(job.error_message || '收剑动作发布失败')
    const result = (job.result || {}) as Record<string, any>
    clearTransitionPreview()
    await loadAsset(asset.value.id)
    pushToast(`收剑动作已烘焙到固定辅助骨并发布 ${result.version || ''}`, 'success')
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : String(error)
    pushToast(errorText.value, 'error', 5200)
  } finally {
    busy.value = false
  }
}

watch(selectedSlot, () => {
  const item = selectedItem.value
  if (item && !item.correction) item.correction = emptyCorrection()
})
watch(assemblyDirty, (dirty) => {
  if (dirty && transitionPreviewVersionId.value) clearTransitionPreview()
})

onMounted(async () => {
  await initializeStore()
  if (!store.library) await loadLibrary().catch(() => undefined)
  if (tab.assetId.value) {
    openAssetTab(tab.assetId.value)
    await loadDraft()
  }
  setStatusLeft('装备挂点 · 读取真实装备资源库与当前资产版本')
})

useTabGuard({
  key: tab.guardKey('equipment'),
  path: '/model/equipment',
  tabKey: tab.tabKey,
  assetId: tab.assetId,
  label: '装备装配草稿',
  dirty: assemblyDirty,
  save: () => saveDraft(false),
  discard: () => { void loadDraft(true) },
})
</script>

<template>
  <div class="phase-shell">
    <ModelSubnav />
    <div class="page phase-model-page">
      <aside class="phase-side panel">
        <div class="panel-head">
          <span>装备库</span><span class="badge">{{ equipmentLibrary.length }}</span>
        </div>
        <div class="phase-panel-body">
          <div class="search-field"><Icon name="search" :size="14" /><input v-model="equipmentSearch" type="search" placeholder="搜索装备 / 类型" /></div>
          <div class="small muted">点击或拖拽装备到中央兼容挂点；替换时会显示旧件。内置夹具资产标记为项目自有 procedural fixture。</div>
          <div v-if="!filteredEquipment.length" class="empty-state mini-empty"><p>当前没有匹配装备</p></div>
          <div v-else class="equipment-grid">
            <button
              v-for="item in filteredEquipment"
              :key="item.id"
              class="equipment-tile"
              :class="{ active: selectedItem?.equipment_id === item.id }"
              type="button"
              :disabled="busy || loading"
              :draggable="!busy && !loading"
              :title="`${item.id} · ${item.allowed_slots?.join(', ')}`"
              @click="onEquipmentClick(item)"
              @dragstart="onDragStart($event, item)"
            >
              <Icon :name="item.equipment_type === 'shield' ? 'shield' : item.equipment_type === 'weapon' ? 'sword' : 'cube'" :size="28" />
              <span>{{ item.name }}</span>
              <small>{{ item.equipment_type === 'shield' ? '盾牌' : item.equipment_type === 'weapon' ? '武器' : item.equipment_type }} · {{ item.grip_calibrated ? '已校准' : '待校准' }}</small>
            </button>
          </div>
        </div>
      </aside>

      <section class="phase-center panel">
        <div class="panel-head">
          <span class="phase-title">装配预览</span>
          <span class="badge phase-asset-badge" :title="`${asset?.name || '未选择资产'} · ${displayVersion?.version || '—'}${transitionPreviewVersion ? ' · 候选' : ''}`" :class="{ 'badge-accent': Boolean(transitionPreviewVersion) }">{{ asset?.name || '未选择资产' }} · {{ displayVersion?.version || '—' }}{{ transitionPreviewVersion ? ' · 候选' : '' }}</span>
          <span class="spacer" />
          <button class="btn btn-sm" type="button" @click="router.push('/library')"><Icon name="library" :size="14" /> 选择资产</button>
        </div>
        <div class="socket-strip">
          <div
            v-for="socket in targetSlots"
            :key="socket.slot"
            class="socket-drop"
            role="button"
            tabindex="0"
            :aria-pressed="selectedSlot === socket.slot"
            :class="{ active: selectedSlot === socket.slot, occupied: items.some((item) => item.slot === socket.slot), over: dragOverSlot === socket.slot }"
            @click="selectedSlot = socket.slot"
            @keydown.enter.prevent="selectedSlot = socket.slot"
            @keydown.space.prevent="selectedSlot = socket.slot"
            @dragover.prevent="dragOverSlot = socket.slot"
            @dragleave="dragOverSlot = ''"
            @drop="onDrop($event, socket.slot)"
          >
            <Icon :name="socket.slot.includes('hand') ? 'sword' : 'bone'" :size="15" />
            <div><b>{{ socket.name || socket.slot }}</b><small>{{ items.find((item) => item.slot === socket.slot)?.equipment_id ? (definitionFor(items.find((item) => item.slot === socket.slot) || null)?.name || '已装配') : '拖入装备' }}</small></div>
          </div>
        </div>
        <div class="phase-viewer">
          <GlbViewer
            v-if="previewUrl"
            :glb-url="previewUrl"
            :interactive="true"
            :show-grid="true"
            :show-axes="true"
            :show-skeleton="hasRig"
            :clip-name="previewClip"
            :playing="transitionPlaying"
            :loop="false"
            view-direction="SE"
            @ended="transitionPlaying = false"
          />
          <div v-else class="empty-state">
            <div class="empty-icon"><Icon name="sword" :size="25" /></div>
            <h3>先选择一个人形资产</h3>
            <p>装配需要已有骨架版本；没有骨架请先去 03 绑定。</p>
            <button class="btn" type="button" @click="router.push('/library')">返回资产库</button>
          </div>
          <div v-if="previewUrl && bindingIssue" class="phase-overlay warning"><Icon name="warning" :size="15" /> {{ bindingIssue }}</div>
          <div v-else-if="previewUrl && !items.length" class="phase-overlay"><Icon name="info" :size="15" /> 尚未装配装备；当前显示版本 {{ version?.version }}</div>
          <div v-else-if="transitionPreviewVersion" class="phase-overlay warning"><Icon name="info" :size="15" /> 收剑候选 {{ transitionPreviewVersion.version }}（未发布）· 正在播放 draw_weapon 父级切换烘焙</div>
          <div v-else-if="previewUrl" class="phase-overlay success"><Icon name="check" :size="15" /> 当前显示已发布版本 {{ version?.version }}；应用草稿后生成新版本</div>
        </div>
      </section>

      <aside class="phase-inspector panel">
        <div class="panel-head">挂点属性<span class="spacer" /><span class="small muted">{{ selectedSocket?.bone }}</span></div>
        <div class="phase-panel-body">
          <div v-if="errorText" class="phase-banner error" role="alert"><Icon name="warning" :size="14" /><span>{{ errorText }}</span></div>
          <div class="form-row"><label><TermHelp term="当前挂点" /></label><select v-model="selectedSlot"><option v-for="socket in targetSlots" :key="socket.slot" :value="socket.slot">{{ socket.name || socket.slot }} · {{ socket.bone }}</option></select></div>
          <div class="form-row"><label>当前装备</label><div class="readonly-value">{{ selectedEquipmentName }}</div></div>
          <div v-if="selectedItem" class="item-tools"><span class="small muted mono">{{ selectedItem.equipment_id }}</span><button class="btn btn-ghost btn-sm danger-text" type="button" :disabled="busy" @click="removeItem(selectedItem.slot)">移除</button></div>
          <div v-else class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>从左侧点击或拖拽装备到该挂点；武器/盾牌挂点类型会强制校验。</span></div>

          <template v-if="selectedItem">
            <div class="section-title">局部变换修正（装配修正 × 握持逆矩阵）</div>
            <div class="vec-grid">
              <span>位置(m)</span><input v-model.number="selectedItem.correction.offset[0]" type="number" step="0.01" :disabled="busy" /><input v-model.number="selectedItem.correction.offset[1]" type="number" step="0.01" :disabled="busy" /><input v-model.number="selectedItem.correction.offset[2]" type="number" step="0.01" :disabled="busy" />
              <span>旋转°</span><input v-model.number="selectedItem.correction.rotation_deg[0]" type="number" step="5" :disabled="busy" /><input v-model.number="selectedItem.correction.rotation_deg[1]" type="number" step="5" :disabled="busy" /><input v-model.number="selectedItem.correction.rotation_deg[2]" type="number" step="5" :disabled="busy" />
              <span>缩放</span><input v-model.number="selectedItem.correction.scale[0]" type="number" step="0.1" :disabled="busy" /><input v-model.number="selectedItem.correction.scale[1]" type="number" step="0.1" :disabled="busy" /><input v-model.number="selectedItem.correction.scale[2]" type="number" step="0.1" :disabled="busy" />
            </div>
            <button class="btn btn-wide" type="button" :disabled="busy" @click="resetCorrection"><Icon name="rotate" :size="14" /> 重置当前挂点变换</button>
            <div class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>保存只修改装配组合，不覆盖装备源版本；应用后创建新版本并执行真实 follow-check 与 Godot 导入。</span></div>
          </template>

          <div class="section-title">当前组合（{{ items.length }}）</div>
          <div v-if="!items.length" class="small muted">暂无装配项</div>
          <div v-for="item in items" :key="item.slot" class="assembly-item" role="button" tabindex="0" :aria-pressed="selectedSlot === item.slot" :class="{ active: selectedSlot === item.slot }" @click="selectedSlot = item.slot" @keydown.enter.prevent="selectedSlot = item.slot" @keydown.space.prevent="selectedSlot = item.slot">
            <div><b>{{ definitionFor(item)?.name || item.equipment_id }}</b><small>{{ item.slot }} · {{ definitionFor(item)?.equipment_type }}</small></div>
            <Icon name="arrowRight" :size="14" />
          </div>

          <div class="section-title">收剑父级切换烘焙</div>
          <div v-if="!hasHandWeapon" class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>先在 hand.R 放置武器，才能预览从手部到 sheath.R 的收剑轨迹。</span></div>
          <div v-else-if="!assemblyApplied || assemblyDirty" class="phase-banner warning compact-banner"><Icon name="warning" :size="14" /><span>当前草稿尚未应用为已发布版本；先点击“应用并复验装配”，再进行收剑烘焙预览。</span></div>
          <div v-else class="transition-box">
            <div class="small muted">切换事件将烘焙到固定辅助骨：其他动作继续跟手，draw_weapon 先保持世界姿态，再逐帧对齐 sheath.R。候选预览不会自动发布。</div>
            <div v-if="transitionPreviewVersion" class="small transition-result">
              候选 {{ transitionPreviewVersion.version }} · 已烘焙 {{ transitionBakeSummary.length }} 个切换
              <template v-if="transitionBakeSummary[0]"> · 切换帧 {{ transitionBakeSummary[0].switch_frame }} · 最大矩阵误差 {{ Number(transitionBakeSummary[0].max_matrix_error).toExponential(1) }}</template>
            </div>
            <div class="transition-actions">
              <button class="btn btn-sm" type="button" :disabled="!canPreviewTransition" @click="previewSheathTransition"><Icon name="play" :size="13" /> 预览收剑烘焙</button>
              <button v-if="transitionPreviewVersion" class="btn btn-primary btn-sm" type="button" :disabled="busy" @click="applySheathTransition"><Icon name="check" :size="13" /> 发布此动作</button>
            </div>
          </div>
        </div>
        <div class="phase-footer">
          <button class="btn btn-wide" type="button" :disabled="busy || loading || !asset" @click="saveDraft()"><Icon name="save" :size="14" /> 保存草稿</button>
          <button class="btn btn-primary btn-wide btn-lg" type="button" :disabled="busy || loading || !items.length || !!bindingIssue" @click="applyAssembly"><Icon name="check" :size="15" /> {{ busy ? '处理中…' : '应用并复验装配' }}</button>
          <div v-if="bindingIssue" class="small warn-text">{{ bindingIssue }} <button v-if="recovery" class="link-button" type="button" @click="openRecovery">{{ recovery.label }}</button></div>
          <div v-else-if="transitionIssue" class="small warn-text">{{ transitionIssue }}</div>
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.phase-shell { min-height: 100%; display: flex; flex-direction: column; }
.phase-model-page { flex: 1; display: grid; grid-template-columns: 250px minmax(0, 1fr) 310px; gap: 12px; height: calc(100vh - 148px); min-height: 560px; padding-top: 0; }
.phase-side, .phase-inspector { display: flex; flex-direction: column; min-height: 0; overflow: hidden; border-radius: 0 0 8px 8px; }
.phase-center { display: flex; flex-direction: column; min-height: 0; overflow: hidden; border-radius: 0 0 8px 8px; }
.phase-center .panel-head { min-width: 0; gap: 8px; }
.phase-title { flex: none; white-space: nowrap; }
.phase-asset-badge { display: block; flex: 0 1 auto; min-width: 0; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; line-height: 21px; }
.phase-center .panel-head .btn { flex: none; }
.phase-panel-body { flex: 1; min-height: 0; overflow: auto; padding: 12px; display: flex; flex-direction: column; gap: 9px; }
.equipment-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; }
.equipment-tile { display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 12px 4px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); color: var(--text-secondary); font-size: 11.5px; cursor: grab; }
.equipment-tile:hover, .equipment-tile.active { border-color: var(--accent); color: var(--accent); }
.equipment-tile small { font-size: 10px; color: var(--text-muted); text-align: center; }
.socket-strip { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 6px; padding: 8px 10px; border-bottom: 1px solid var(--stroke-soft); flex: none; }
.socket-drop { min-width: 0; display: flex; align-items: center; gap: 7px; padding: 7px 8px; border: 1px dashed var(--stroke-strong); border-radius: 6px; background: var(--input-bg); cursor: pointer; color: var(--text-muted); }
.socket-drop div { min-width: 0; display: flex; flex-direction: column; }
.socket-drop b { font-size: 11.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.socket-drop small { font-size: 10px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.socket-drop.active, .socket-drop.occupied { color: var(--text); border-color: var(--accent); }
.socket-drop.over { background: rgba(97, 234, 195, .12); }
.socket-drop:focus-visible, .assembly-item:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.phase-viewer { flex: 1; min-height: 0; position: relative; overflow: hidden; }
.phase-overlay { position: absolute; left: 50%; bottom: 16px; transform: translateX(-50%); display: flex; align-items: center; gap: 7px; padding: 7px 11px; border-radius: 6px; border: 1px solid rgba(109, 184, 255, 0.3); background: var(--surface-info-overlay); color: var(--info); font-size: 12px; max-width: calc(100% - 20px); white-space: normal; z-index: 3; }
.phase-overlay.warning { color: var(--warning); border-color: rgba(255, 193, 7, .35); }
.phase-overlay.success { color: var(--accent); border-color: rgba(97, 234, 195, .35); }
.link-button { border: 0; background: transparent; color: var(--accent); cursor: pointer; font: inherit; text-decoration: underline; }
.vec-grid { display: grid; grid-template-columns: 52px repeat(3, 1fr); gap: 5px; align-items: center; font-size: 11px; color: var(--text-muted); }
.vec-grid input { width: 100%; height: 29px; padding: 0 4px; font-size: 11px; text-align: center; }
.compact-banner { margin-top: 2px; padding: 9px 10px; font-size: 11.5px; }
.phase-footer { padding: 12px; border-top: 1px solid var(--stroke-soft); display: flex; flex-direction: column; gap: 8px; }
.readonly-value { padding: 6px 8px; border-radius: 4px; background: var(--input-bg); font-size: 12px; min-height: 30px; }
.item-tools { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.danger-text { color: var(--danger); }
.assembly-item { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 8px 9px; border: 1px solid var(--stroke-soft); border-radius: 5px; background: var(--input-bg); cursor: pointer; }
.assembly-item.active { border-color: var(--accent); }
.assembly-item div { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.assembly-item b { font-size: 12px; }
.assembly-item small { font-size: 10px; color: var(--text-muted); }
.transition-box { display: flex; flex-direction: column; gap: 7px; padding: 9px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); }
.transition-result { color: var(--accent); line-height: 1.4; }
.transition-actions { display: flex; gap: 6px; }
.transition-actions .btn { flex: 1; }
.mini-empty { min-height: 100px; }
@media (max-width: 1100px) { .phase-model-page { grid-template-columns: 210px minmax(0, 1fr) 270px; } .socket-strip { grid-template-columns: repeat(3, 1fr); } }
@media (max-width: 900px) {
  .phase-model-page { grid-template-columns: minmax(0, 1fr); height: auto; min-height: 0; padding: 8px 0 0; overflow-x: hidden; }
  .phase-side, .phase-center, .phase-inspector { min-width: 0; }
  .phase-side, .phase-inspector { display: flex; }
  .phase-center { min-height: 420px; }
  .socket-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .equipment-grid { grid-template-columns: minmax(0, 1fr); }
  .phase-overlay { max-width: calc(100% - 20px); white-space: normal; }
}
</style>
