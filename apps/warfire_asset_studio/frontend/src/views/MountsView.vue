<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { apiRequest } from '../api'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import ModelSubnav from '../components/ModelSubnav.vue'
import { loadAssets, pushToast, setStatusLeft, store, waitForJob } from '../store'
import { useTabGuard } from '../tabGuards'

interface SeatDefinition {
  id: string
  name?: string
  bone: string
  pose?: string
  offset?: number[]
}
interface WheelDefinition { bone: string; side?: string }
interface CatalogMount {
  asset_id: string
  name: string
  kind: string
  mount_type: string
  rig_template_id: string
  capacity: number
  seats: SeatDefinition[]
  wheels: WheelDefinition[]
  fixture: boolean
  limitations: string[]
  latest_version: string
  glb_url: string
  has_skin: boolean
  rig: Record<string, any>
  tags: string[]
}
interface CatalogRider {
  asset_id: string
  name: string
  kind: string
  latest_version: string
  glb_url: string
  actions: string[]
  rig: Record<string, any>
  tags: string[]
}
interface MountCatalog { mounts: CatalogMount[]; riders: CatalogRider[] }
interface RiderAssignment {
  seat_id: string
  asset_id: string
  version?: string
  action: string
  pose: string
}
interface MountCombination {
  id: string
  name: string
  mount_asset_id: string
  mount_version?: string
  mount_name?: string
  mount_type?: string
  capacity: number
  seats: SeatDefinition[]
  wheels: WheelDefinition[]
  riders: Array<RiderAssignment & { asset_name?: string; glb_url?: string }>
  rider_count: number
  options: Record<string, any>
  state: string
  job_id?: string | null
  preview_ready: boolean
  terminal_output?: boolean
  derivation_allowed?: boolean
  derivation_policy?: string
  rest_metadata_status?: string | null
  preview_url?: string | null
  report_url?: string | null
  error_message?: string | null
  updated_at?: string
}

const router = useRouter()
const catalog = ref<MountCatalog>({ mounts: [], riders: [] })
const combinations = ref<MountCombination[]>([])
const activeComboId = ref('')
const loading = ref(false)
const busy = ref(false)
const bootstrapping = ref(false)
const errorText = ref('')
const draftName = ref('新骑乘组合')
const draftMountId = ref('')
const draftRiders = ref<RiderAssignment[]>([])
const turnSync = ref(true)
const wheelSync = ref(true)
const previewUrl = ref('')
const savedMountFingerprint = ref('')
const mountBaselineReady = ref(false)
const activeCombo = computed(() => combinations.value.find((item) => item.id === activeComboId.value) || null)
const selectedMount = computed(() => catalog.value.mounts.find((mount) => mount.asset_id === draftMountId.value) || null)
const mountSeats = computed(() => selectedMount.value?.seats ?? [])
const maxCrew = computed(() => Math.min(2, selectedMount.value?.capacity ?? 0))
const capacityLabel = computed(() => `${draftRiders.value.length}/${maxCrew.value}`)
const mountTypeLabel: Record<string, string> = { horse: '战马', elephant: '战象', chariot: '战车', mount: '坐骑', vehicle: '载具' }

function seatName(seatId: string): string {
  return mountSeats.value.find((seat) => seat.id === seatId)?.name || seatId
}

function riderFor(seatId: string): RiderAssignment | undefined {
  return draftRiders.value.find((rider) => rider.seat_id === seatId)
}

function riderCatalog(assetId: string): CatalogRider | undefined {
  return catalog.value.riders.find((rider) => rider.asset_id === assetId)
}

function setPreviewFor(combo: MountCombination | null): void {
  if (combo?.preview_ready && combo.preview_url) {
    previewUrl.value = `${combo.preview_url}`
  } else {
    previewUrl.value = selectedMount.value?.glb_url || ''
  }
}

function loadDraft(combo: MountCombination | null): void {
  if (combo) {
    activeComboId.value = combo.id
    draftName.value = combo.name
    draftMountId.value = combo.mount_asset_id
    draftRiders.value = combo.riders.map((rider) => ({
      seat_id: rider.seat_id, asset_id: rider.asset_id, version: rider.version,
      action: rider.action || 'idle', pose: rider.pose || 'cross_saddle',
    }))
    turnSync.value = combo.options?.turn_sync !== false
    wheelSync.value = combo.options?.wheel_sync !== false
    previewUrl.value = combo.preview_ready && combo.preview_url ? combo.preview_url : (catalog.value.mounts.find((m) => m.asset_id === combo.mount_asset_id)?.glb_url || '')
  } else {
    activeComboId.value = ''
    draftName.value = '新骑乘组合'
    draftMountId.value = catalog.value.mounts[0]?.asset_id || ''
    draftRiders.value = []
    turnSync.value = true
    wheelSync.value = true
    previewUrl.value = catalog.value.mounts[0]?.glb_url || ''
  }
  savedMountFingerprint.value = mountDraftFingerprint()
  mountBaselineReady.value = true
}

async function loadCatalog(): Promise<void> {
  catalog.value = await apiRequest<MountCatalog>('/api/mounts/catalog')
}

async function loadCombinations(preferId?: string): Promise<void> {
  combinations.value = await apiRequest<MountCombination[]>('/api/mounts/combinations')
  if (preferId && combinations.value.some((item) => item.id === preferId)) {
    loadDraft(combinations.value.find((item) => item.id === preferId) || null)
  } else if (activeComboId.value) {
    const current = combinations.value.find((item) => item.id === activeComboId.value) || null
    if (current) loadDraft(current)
  } else if (combinations.value.length && !activeComboId.value) {
    loadDraft(combinations.value[0])
  } else if (!combinations.value.length) {
    loadDraft(null)
  }
}

async function refreshAll(preferId?: string): Promise<void> {
  loading.value = true
  errorText.value = ''
  try {
    await Promise.all([loadCatalog(), loadCombinations(preferId)])
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    loading.value = false
  }
}

async function bootstrapFixtures(): Promise<void> {
  bootstrapping.value = true
  errorText.value = ''
  try {
    await apiRequest('/api/mounts/bootstrap-fixtures', { method: 'POST' })
    await loadAssets()
    await refreshAll(activeComboId.value || undefined)
    pushToast('已注册四足/载具开发夹具与骑手测试人形（标记 development_fixture）', 'success', 4200)
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    bootstrapping.value = false
  }
}

function newCombination(): void {
  if (mountDraftDirty.value) {
    pushToast('当前骑乘组合有未保存修改，请先保存后再新建', 'warning')
    return
  }
  loadDraft(null)
  errorText.value = ''
}

function selectCombination(combo: MountCombination): void {
  if (mountDraftDirty.value && combo.id !== activeComboId.value) {
    pushToast('当前骑乘组合有未保存修改，请先保存后再切换', 'warning')
    return
  }
  loadDraft(combo)
  errorText.value = ''
}

function selectMountAsset(assetId: string): void {
  if (mountDraftDirty.value && assetId !== draftMountId.value) {
    pushToast('当前骑乘组合有未保存修改，请先保存后再切换载体', 'warning')
    return
  }
  draftMountId.value = assetId
  const validSeats = new Set(mountSeats.value.map((seat) => seat.id))
  const next = draftRiders.value.filter((rider) => validSeats.has(rider.seat_id)).slice(0, maxCrew.value)
  if (next.length !== draftRiders.value.length) pushToast('更换载体后已按新座位容量裁剪草稿，请检查座位', 'info', 3600)
  draftRiders.value = next
  activeComboId.value = ''
  previewUrl.value = selectedMount.value?.glb_url || ''
}

function addRiderToSeat(seatId: string): void {
  if (draftRiders.value.length >= maxCrew.value) {
    pushToast('已满员：每个组合最多 2 人，且不能超过载体座位数', 'warning')
    return
  }
  if (riderFor(seatId)) return
  const rider = catalog.value.riders[0]
  if (!rider) {
    pushToast('没有兼容人形骑手；请先导入并绑定人形资产或生成开发夹具', 'warning')
    return
  }
  const seat = mountSeats.value.find((item) => item.id === seatId)
  draftRiders.value.push({
    seat_id: seatId, asset_id: rider.asset_id, version: rider.latest_version,
    action: rider.actions[0] || 'elbow_test', pose: seat?.pose || 'cross_saddle',
  })
}

function changeRiderAsset(rider: RiderAssignment): void {
  const candidate = riderCatalog(rider.asset_id)
  if (!candidate) return
  if (!candidate.actions.includes(rider.action)) rider.action = candidate.actions[0] || 'elbow_test'
  rider.version = candidate.latest_version
}

function removeRider(seatId: string): void {
  draftRiders.value = draftRiders.value.filter((rider) => rider.seat_id !== seatId)
}

function buildRidersPayload(): RiderAssignment[] {
  return draftRiders.value.map((rider) => ({
    seat_id: rider.seat_id, asset_id: rider.asset_id, version: rider.version,
    action: rider.action, pose: rider.pose,
  }))
}

function buildOptions(): Record<string, any> {
  return {
    root_motion_suppressed: true,
    turn_sync: turnSync.value,
    wheel_sync: Boolean(selectedMount.value?.wheels?.length) && wheelSync.value,
  }
}

function mountDraftFingerprint(): string {
  return JSON.stringify({
    name: draftName.value,
    mount: draftMountId.value,
    riders: buildRidersPayload(),
    options: buildOptions(),
  })
}

const mountDraftDirty = computed(() => mountBaselineReady.value && mountDraftFingerprint() !== savedMountFingerprint.value)

async function saveCombination(showToast = true): Promise<MountCombination | null> {
  if (!draftMountId.value) {
    errorText.value = '请选择载体'
    return null
  }
  busy.value = true
  errorText.value = ''
  try {
    const body = { name: draftName.value, mount_asset_id: draftMountId.value, riders: buildRidersPayload(), options: buildOptions() }
    const saved = activeComboId.value
      ? await apiRequest<MountCombination>(`/api/mounts/combinations/${encodeURIComponent(activeComboId.value)}`, { method: 'PUT', body })
      : await apiRequest<MountCombination>('/api/mounts/combinations', { method: 'POST', body })
    await loadCombinations(saved.id)
    if (showToast) pushToast('骑乘组合已保存；未修改任何坐骑/乘员源资产', 'success')
    return saved
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : String(error)
    if (showToast) pushToast(errorText.value, 'error', 4800)
    return null
  } finally {
    busy.value = false
  }
}

async function saveMountDraftForGuard(): Promise<boolean> {
  return Boolean(await saveCombination(false))
}

function discardMountDraft(): void {
  loadDraft(activeCombo.value)
}

async function compose(): Promise<void> {
  const saved = await saveCombination(false)
  if (!saved) return
  busy.value = true
  errorText.value = ''
  try {
    const response = await apiRequest<{ combination: MountCombination; job: { id: string } }>(
      `/api/mounts/combinations/${encodeURIComponent(saved.id)}/compose`, { method: 'POST' },
    )
    pushToast('骑乘/载具合成任务已排队（Blender + Godot 验证）', 'info')
    const done = await waitForJob(response.job.id)
    if (done.state !== 'passed') throw new Error(done.error_message || '组合合成未通过')
    await refreshAll(saved.id)
    pushToast('组合已通过 GLB、座位、根运动与 Godot 验证', 'success', 4200)
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    busy.value = false
  }
}

async function removeCombination(): Promise<void> {
  if (!activeComboId.value) return
  if (!window.confirm(`删除骑乘组合「${draftName.value}」？（不会修改坐骑、战车或骑手资产）`)) return
  busy.value = true
  try {
    await apiRequest(`/api/mounts/combinations/${encodeURIComponent(activeComboId.value)}`, { method: 'DELETE' })
    activeComboId.value = ''
    await refreshAll()
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : String(error)
  } finally {
    busy.value = false
  }
}

watch(selectedMount, () => {
  if (!activeCombo.value) previewUrl.value = selectedMount.value?.glb_url || ''
})

watch(() => [catalog.value.mounts.length, catalog.value.riders.length, combinations.value.length, activeComboId.value, draftRiders.value.length], () => {
  setStatusLeft(`骑乘与载具装配 · ${combinations.value.length} 组合 · 载体 ${catalog.value.mounts.length} · 骑手 ${catalog.value.riders.length} · 当前 ${capacityLabel.value}`)
}, { immediate: true })

onMounted(async () => {
  await refreshAll()
})

onBeforeUnmount(() => {})

useTabGuard({
  key: `mounts:${store.selectedAssetId || 'none'}`,
  path: '/model/mounts',
  assetId: store.selectedAssetId,
  label: '骑乘/载具组合草稿',
  dirty: mountDraftDirty,
  save: saveMountDraftForGuard,
  discard: discardMountDraft,
})
</script>

<template>
  <div class="phase-shell">
    <ModelSubnav />
    <div class="page mounts-page">
      <aside class="mounts-left panel">
        <div class="panel-head">
          <span>骑乘与载具组合</span><span class="spacer" /><span class="badge">{{ combinations.length }}</span>
        </div>
        <div class="mount-panel-body">
          <button class="btn btn-primary btn-wide" type="button" :disabled="busy || loading || !catalog.mounts.length" @click="newCombination"><Icon name="plus" :size="14" /> 新建组合</button>
          <div v-if="!combinations.length" class="empty-state small-empty"><div class="empty-icon"><Icon name="bone" :size="22" /></div><p>组合会独立引用载体与最多两名骑手，不改写任何源资产。</p></div>
          <div v-else class="combo-list">
            <button v-for="combo in combinations" :key="combo.id" class="combo-row" :class="{ active: activeComboId === combo.id }" type="button" @click="selectCombination(combo)">
              <span class="combo-icon"><Icon :name="combo.mount_type === 'chariot' ? 'render' : 'bone'" :size="17" /></span>
              <span class="combo-copy"><b class="ellipsis">{{ combo.name }}</b><small>{{ mountTypeLabel[combo.mount_type || 'mount'] || combo.mount_type }} · {{ combo.rider_count }}/{{ Math.min(2, combo.capacity) }} 人</small></span>
              <span class="status-pill" :class="combo.state === 'passed' ? 'pass' : combo.state === 'failed' ? 'warn' : 'muted'">{{ combo.state === 'passed' ? '已合成' : combo.state === 'failed' ? '失败' : combo.state }}</span>
            </button>
          </div>

          <div class="divider" />
          <div class="section-title">载体资产</div>
          <div v-if="!catalog.mounts.length" class="fixture-empty">
            <p class="small muted">本机还没有四足/载具挂载档案。开发夹具使用独立四足 14 骨与战车 4 骨模板，标记为 development_fixture。</p>
            <button class="btn btn-wide" type="button" :disabled="bootstrapping" @click="bootstrapFixtures"><Icon name="plus" :size="14" /> {{ bootstrapping ? '注册中…' : '注册开发夹具' }}</button>
          </div>
          <div v-else class="mount-list">
            <button v-for="mount in catalog.mounts" :key="mount.asset_id" class="mount-row" :class="{ active: draftMountId === mount.asset_id }" type="button" @click="selectMountAsset(mount.asset_id)">
              <span class="mount-glyph"><Icon :name="mount.mount_type === 'chariot' ? 'render' : 'bone'" :size="18" /></span>
              <span class="mount-copy"><b class="ellipsis">{{ mount.name }}</b><small>{{ mountTypeLabel[mount.mount_type] || mount.mount_type }} · {{ mount.capacity }} 座{{ mount.wheels.length ? ` · ${mount.wheels.length} 轮` : '' }}</small></span>
              <span v-if="mount.fixture" class="mini-tag">夹具</span>
            </button>
          </div>
        </div>
      </aside>

      <section class="mounts-center panel">
        <div class="panel-head">
          <span>载体组合预览</span>
          <span class="badge" :class="activeCombo?.state === 'passed' ? 'badge-accent' : ''">{{ activeCombo?.preview_ready ? `${activeCombo.name} · 已合成` : selectedMount ? selectedMount.name : '未选择载体' }}</span>
          <span class="spacer" />
          <span class="small muted">{{ activeCombo?.preview_ready ? 'Godot 多骨架/座位/根运动已验证' : '当前显示载体原始版本' }}</span>
        </div>
        <div class="mount-stage">
          <GlbViewer
            v-if="previewUrl"
            :key="previewUrl"
            :glb-url="previewUrl"
            :interactive="true"
            :show-grid="true"
            :show-axes="true"
            :show-skeleton="true"
            view-direction="SE"
          />
          <div v-else class="empty-state">
            <div class="empty-icon"><Icon name="bone" :size="27" /></div>
            <h3>选择或注册一个载体</h3>
            <p>四足坐骑与战车拥有独立骨架，不会套用人形骨骼；骑手保留独立骨骼和上身动作。</p>
            <button v-if="!catalog.mounts.length" class="btn btn-primary" type="button" :disabled="bootstrapping" @click="bootstrapFixtures">注册开发夹具</button>
          </div>
          <div v-if="activeCombo?.preview_ready" class="preview-overlay"><Icon name="check" :size="14" /> 组合预览来自已通过的发布产物，不覆盖源坐骑/骑手</div>
          <div v-else-if="previewUrl" class="preview-overlay info"><Icon name="info" :size="14" /> 尚未合成该组合；点击右侧「合成并验证」</div>
        </div>
        <div class="mount-bottom-info">
          <span v-if="selectedMount">载体：<b>{{ selectedMount.name }}</b></span>
          <span v-if="selectedMount" class="sep">·</span>
          <span>模板：<b class="mono">{{ selectedMount?.rig_template_id || '—' }}</b></span>
          <span class="sep">·</span>
          <span>座位容量：<b>{{ capacityLabel }}</b></span>
          <span class="spacer" />
          <span v-if="selectedMount?.limitations?.length" class="warn-text"><Icon name="warning" :size="13" /> {{ selectedMount.limitations.join('；') }}</span>
        </div>
      </section>

      <aside class="mounts-right panel">
        <div class="panel-head">组合属性<span class="spacer" /><span class="badge">{{ capacityLabel }}</span></div>
        <div class="mount-panel-body">
          <div v-if="errorText" class="phase-banner error compact-banner" role="alert"><Icon name="warning" :size="14" /><span>{{ errorText }}</span></div>
          <div class="form-row"><label>组合名称</label><input v-model="draftName" type="text" :disabled="busy" /></div>
          <div class="form-row"><label>载体</label><select v-model="draftMountId" :disabled="busy || !catalog.mounts.length" @change="selectMountAsset(draftMountId)"><option v-if="!catalog.mounts.length" value="">暂无可选载体</option><option v-for="mount in catalog.mounts" :key="mount.asset_id" :value="mount.asset_id">{{ mount.name }} · {{ mount.capacity }} 座</option></select></div>
          <div class="form-row"><label>可用座位</label><span class="small">{{ selectedMount?.capacity ?? 0 }} 个 · 最多 2 名乘员 <b v-if="maxCrew > 0 && draftRiders.length >= maxCrew" class="warn-text">已满员，禁止第三乘员</b></span></div>
          <div class="divider" />
          <div class="section-title">座位与乘员</div>
          <div v-if="!mountSeats.length" class="small muted">该载体没有配置座位，无法放置乘员。</div>
          <div v-for="seat in mountSeats" :key="seat.id" class="seat-card">
            <div class="seat-head">
              <div><b>{{ seat.name || seat.id }}</b><small class="mono">{{ seat.id }} · 骨骼 {{ seat.bone }}</small></div>
              <span v-if="riderFor(seat.id)" class="badge badge-accent">已占座</span>
              <span v-else class="badge">空位</span>
            </div>
            <template v-if="riderFor(seat.id)">
              <div class="form-row tight"><label>骑手</label><select v-model="riderFor(seat.id)!.asset_id" :disabled="busy || !catalog.riders.length" @change="changeRiderAsset(riderFor(seat.id)!)"><option v-for="rider in catalog.riders" :key="rider.asset_id" :value="rider.asset_id">{{ rider.name }} · {{ rider.latest_version }}</option></select></div>
              <div class="form-row tight"><label>上身动作</label><select v-model="riderFor(seat.id)!.action" :disabled="busy"><option v-for="action in (riderCatalog(riderFor(seat.id)!.asset_id)?.actions || ['elbow_test'])" :key="action" :value="action">{{ action }}</option></select></div>
              <div class="form-row tight"><label>乘员姿态</label><select v-model="riderFor(seat.id)!.pose" :disabled="busy"><option value="cross_saddle">跨骑（cross_saddle）</option><option value="seated_elephant">象背乘坐（seated_elephant）</option><option value="standing_chariot">战车站立（standing_chariot）</option></select></div>
              <button class="btn btn-sm btn-wide" type="button" :disabled="busy" @click="removeRider(seat.id)">移除该乘员</button>
            </template>
            <button v-else class="btn btn-sm btn-wide" type="button" :disabled="busy || draftRiders.length >= maxCrew || !catalog.riders.length" @click="addRiderToSeat(seat.id)"><Icon name="plus" :size="13" /> {{ draftRiders.length >= maxCrew ? '已满员' : '放置骑手' }}</button>
          </div>
          <div class="phase-banner info compact-banner"><Icon name="info" :size="14" /><span>每个组合最多 2 人；第三名乘员和重复占座会被后端拒绝。牵引马不占乘员位，骑手切换载体不会改写骑手或坐骑源资产。</span></div>
          <div v-if="activeCombo?.preview_ready" class="phase-banner warning compact-banner" data-terminal-boundary="true"><Icon name="warning" :size="14" /><span>组合 GLB 是终态多骨架产物（rest_metadata=missing）：只能预览与验收，不能作为骨骼编辑、装备或动作派生的源；修改请回到组成前的单骨架资产后重新合成。</span></div>
          <div class="divider" />
          <div class="section-title">同步与轮轴</div>
          <div class="form-row"><label>根运动</label><span class="status-pill pass"><i class="dot" /> 已抑制（强制）</span></div>
          <div class="form-row"><label>整体转向同步</label><input v-model="turnSync" type="checkbox" :disabled="busy" /></div>
          <div class="form-row"><label>车轮同步</label><input v-model="wheelSync" type="checkbox" :disabled="busy || !selectedMount?.wheels?.length" /></div>
          <div class="small muted">车轮骨骼：{{ selectedMount?.wheels?.map((wheel) => wheel.bone).join('、') || '无' }}</div>
          <div v-if="selectedMount?.limitations?.length" class="phase-banner warning compact-banner"><Icon name="warning" :size="14" /><span>{{ selectedMount.limitations.join('；') }}；仅记录边界，不伪造已完成能力。</span></div>
        </div>
        <div class="mounts-footer">
          <div class="row"><button class="btn" type="button" :disabled="busy || !selectedMount" @click="saveCombination()"><Icon name="save" :size="14" /> 保存组合</button><button class="btn btn-danger" type="button" :disabled="busy || !activeComboId" @click="removeCombination">删除</button></div>
          <button class="btn btn-primary btn-lg btn-wide" type="button" :disabled="busy || !selectedMount" @click="compose"><Icon name="check" :size="15" /> {{ busy ? '合成验证中…' : '合成并验证' }}</button>
          <div class="small muted center-note">Blender 真实合成 + Godot 多骨架/座位/动作/轮轴验收</div>
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.phase-shell { min-height: 100%; display: flex; flex-direction: column; }
.mounts-page { flex: 1; display: grid; grid-template-columns: 260px minmax(0, 1fr) 322px; gap: 12px; height: calc(100vh - 148px); min-height: 570px; padding-top: 0; }
.mounts-left, .mounts-right { display: flex; flex-direction: column; min-height: 0; overflow: hidden; border-radius: 0 0 8px 8px; }
.mounts-center { display: flex; flex-direction: column; min-height: 0; overflow: hidden; border-radius: 0 0 8px 8px; }
.mount-panel-body { flex: 1; min-height: 0; overflow: auto; padding: 12px; display: flex; flex-direction: column; gap: 8px; }
.small-empty { min-height: 100px; }
.combo-list, .mount-list { display: flex; flex-direction: column; gap: 5px; }
.combo-row, .mount-row { display: flex; align-items: center; gap: 8px; padding: 7px 8px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); text-align: left; color: var(--text-secondary); }
.combo-row:hover, .mount-row:hover, .combo-row.active, .mount-row.active { border-color: var(--accent); color: var(--text); }
.combo-row.active { background: var(--accent-soft); }
.combo-icon, .mount-glyph { width: 28px; height: 28px; display: inline-flex; align-items: center; justify-content: center; border-radius: 5px; background: var(--raised); color: var(--accent); flex: none; }
.combo-copy, .mount-copy { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.combo-copy b, .mount-copy b { font-size: 12px; }
.combo-copy small, .mount-copy small { font-size: 10px; color: var(--text-muted); }
.fixture-empty { padding: 10px; border: 1px dashed var(--stroke-strong); border-radius: 6px; display: flex; flex-direction: column; gap: 9px; }
.fixture-empty p { margin: 0; line-height: 1.45; }
.mount-stage { flex: 1; min-height: 0; position: relative; overflow: hidden; }
.preview-overlay { position: absolute; left: 50%; bottom: 16px; transform: translateX(-50%); display: flex; align-items: center; gap: 6px; padding: 7px 10px; border-radius: 5px; background: var(--surface-info-overlay); color: var(--accent); font-size: 11.5px; white-space: nowrap; z-index: 3; }
.preview-overlay.info { color: var(--info); background: var(--surface-info-overlay); }
.mount-bottom-info { flex: none; display: flex; align-items: center; gap: 8px; padding: 8px 12px; border-top: 1px solid var(--stroke-soft); font-size: 11.5px; color: var(--text-secondary); flex-wrap: wrap; }
.sep { color: var(--text-muted); }
.mounts-right .form-row { grid-template-columns: 84px minmax(0, 1fr); }
.mounts-right .form-row.tight { grid-template-columns: 66px minmax(0, 1fr); }
.mounts-right .form-row select, .mounts-right .form-row input[type=text] { width: 100%; }
.seat-card { padding: 9px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); display: flex; flex-direction: column; gap: 6px; }
.seat-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.seat-head div { display: flex; flex-direction: column; gap: 2px; }
.seat-head b { font-size: 12px; }
.seat-head small { font-size: 10px; color: var(--text-muted); }
.compact-banner { margin-top: 2px; padding: 8px 9px; font-size: 11px; }
.mounts-footer { padding: 10px 12px 12px; border-top: 1px solid var(--stroke-soft); display: flex; flex-direction: column; gap: 8px; }
.mounts-footer .row { display: flex; gap: 7px; }
.mounts-footer .row .btn { flex: 1; }
.center-note { text-align: center; }
.warn-text { color: var(--warning); }
@media (max-width: 1100px) { .mounts-page { grid-template-columns: 220px minmax(0, 1fr) 280px; } }
@media (max-width: 900px) { .mounts-page { grid-template-columns: 1fr; } .mounts-left, .mounts-right { display: none; } }
@media (max-width: 720px) {
  .mounts-page { grid-template-columns: minmax(0, 1fr); height: auto; min-height: 0; padding: 8px 0 0; overflow-x: hidden; }
  .mounts-left, .mounts-center, .mounts-right { min-width: 0; }
  .mounts-left, .mounts-right { display: flex; }
  .mounts-left { max-height: 320px; }
  .mounts-center { min-height: 430px; }
  .mounts-footer .row { flex-wrap: wrap; }
  .preview-overlay { max-width: calc(100% - 20px); white-space: normal; }
}
</style>
