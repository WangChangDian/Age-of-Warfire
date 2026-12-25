<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError, uploadGlb } from '../api'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import { loadAssets, openAssetTab, pushToast, selectAsset, setStatusLeft, store } from '../store'
import type { AssetRecord } from '../types'
import { CIVILIZATIONS, formatBytes, formatNumber, kindLabel, latestVersion } from '../utils'

const router = useRouter()
const search = ref('')
const civilization = ref('全部文明')
const typeFilter = ref('全部类型')
const navMode = ref<'all' | 'recent' | 'favorites'>('all')
const viewMode = ref<'grid' | 'list'>('grid')
const batchSelected = reactive(new Set<string>())
const filteredAssets = computed(() => {
  const term = search.value.trim().toLowerCase()
  let rows = [...store.assets]
  if (navMode.value === 'favorites') rows = rows.filter((a) => a.tags?.some((tag) => tag === '收藏' || tag.toLowerCase() === 'favorite'))
  if (navMode.value === 'recent') rows = rows.sort((a, b) => (b.updated_at ?? '').localeCompare(a.updated_at ?? '')).slice(0, 6)
  if (civilization.value !== '全部文明') rows = rows.filter((a) => (a.civilization || '未分类') === civilization.value)
  if (typeFilter.value !== '全部类型') {
    const groups: Record<string, string[]> = {
      人物: ['humanoid', 'unit', 'character'],
      建筑: ['building'],
      静态: ['static', 'environment'],
      坐骑: ['mount', 'vehicle', 'chariot'],
      装备: ['equipment'],
    }
    const allowed = groups[typeFilter.value] ?? []
    rows = rows.filter((a) => allowed.includes(a.kind))
  }
  if (term) {
    rows = rows.filter((a) => [a.name, a.id, a.kind, a.civilization, a.unit_type, a.source_filename, ...(a.tags ?? [])].filter(Boolean).join(' ').toLowerCase().includes(term))
  }
  return rows
})

const selectedAsset = computed(() => store.selectedAsset)
const previewVersion = computed(() => latestVersion(selectedAsset.value))
const previewUrl = computed(() => previewVersion.value?.glb_url ?? null)
const selectedInspection = computed(() => previewVersion.value?.inspection)
const selectedStats = computed(() => selectedInspection.value?.summary ?? {})
const selectedGlbBytes = computed(() => previewVersion.value?.manifest?.glb?.bytes ?? selectedInspection.value?.bytes ?? null)
const selectedStatusLabel = computed(() => {
  const asset = selectedAsset.value
  if (!asset) return '未选择'
  if (asset.kind === 'building' || asset.kind === 'static' || asset.kind === 'environment') return '静态跳过骨骼'
  if (selectedInspection.value?.rig?.has_skin) return `已绑定 · ${selectedInspection.value.rig.joint_count} 骨`
  return '待绑定'
})
const selectedStatusClass = computed(() => {
  if (selectedAsset.value?.kind === 'building' || selectedAsset.value?.kind === 'static') return 'muted'
  return selectedInspection.value?.rig?.has_skin ? 'pass' : 'warn'
})
const activeCivLabel = computed(() => (civilization.value === '全部文明' ? '全部' : civilization.value))
const selectedCount = computed(() => batchSelected.size)

const importOpen = ref(false)
const importBusy = ref(false)
const importError = ref('')
const pendingFile = ref<File | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const importForm = reactive({
  name: '',
  kind: 'humanoid',
  civilization: '未分类',
  unit_type: '',
  tags: '',
})

const kindOptions = [
  { value: 'humanoid', label: '人形单位（模板绑定）' },
  { value: 'building', label: '静态建筑（跳过绑骨）' },
  { value: 'static', label: '静态资产（跳过绑骨）' },
  { value: 'environment', label: '环境资源（跳过绑骨）' },
  { value: 'mount', label: '坐骑（P5 路线）' },
  { value: 'chariot', label: '战车 / 载具（P5 路线）' },
  { value: 'equipment', label: '装备（P2 挂点）' },
]

function assetPreviewUrl(asset: AssetRecord): string | null {
  const v = latestVersion(asset)
  return v?.glb_url ?? asset.versions?.[0]?.glb_url ?? null
}

function assetBoneText(asset: AssetRecord): string {
  const v = latestVersion(asset)
  if (v?.inspection?.rig?.has_skin) return `已绑定 ${v.inspection.rig.joint_count} 骨`
  if (['building', 'static', 'environment'].includes(asset.kind)) return '静态跳过'
  return '待绑定'
}

function assetStatusTone(asset: AssetRecord): string {
  const v = latestVersion(asset)
  if (v?.inspection?.rig?.has_skin) return 'pass'
  if (['building', 'static', 'environment'].includes(asset.kind)) return 'muted'
  return 'warn'
}

function shortHash(hash?: string | null): string {
  if (!hash) return '—'
  return `${hash.slice(0, 10)}…${hash.slice(-6)}`
}

function toggleBatch(asset: AssetRecord, event: Event): void {
  event.stopPropagation()
  if (batchSelected.has(asset.id)) batchSelected.delete(asset.id)
  else batchSelected.add(asset.id)
}

async function chooseAsset(asset: AssetRecord): Promise<void> {
  await selectAsset(asset.id)
}

async function openAsset(asset: AssetRecord): Promise<void> {
  await selectAsset(asset.id)
  openAssetTab(asset.id)
  await router.push('/model/inspect')
}

async function enterModel(): Promise<void> {
  if (!selectedAsset.value) return
  await openAsset(selectedAsset.value)
}

function pickFile(): void {
  fileInput.value?.click()
}

function acceptFile(file: File | null | undefined): void {
  if (!file) return
  if (!file.name.toLowerCase().endsWith('.glb')) {
    pushToast('仅支持导入 .glb 文件', 'error')
    return
  }
  pendingFile.value = file
  importError.value = ''
  importForm.name = file.name.replace(/\.glb$/i, '')
  importForm.kind = 'humanoid'
  importForm.civilization = '未分类'
  importForm.unit_type = ''
  importForm.tags = ''
  importOpen.value = true
}

function onFileChange(event: Event): void {
  const target = event.target as HTMLInputElement
  acceptFile(target.files?.[0])
  target.value = ''
}

function onDrop(event: DragEvent): void {
  acceptFile(event.dataTransfer?.files?.[0])
}

async function confirmImport(): Promise<void> {
  if (!pendingFile.value || !importForm.name.trim()) {
    importError.value = '请选择 GLB 文件并填写资产名称'
    return
  }
  importBusy.value = true
  importError.value = ''
  try {
    const response = await uploadGlb(pendingFile.value, {
      name: importForm.name.trim(),
      kind: importForm.kind,
      civilization: importForm.civilization === '未分类' ? '' : importForm.civilization,
      unit_type: importForm.unit_type.trim(),
      tags: importForm.tags.trim(),
    })
    await loadAssets()
    const imported = response.asset as AssetRecord
    if (imported?.id) await selectAsset(imported.id)
    importOpen.value = false
    pendingFile.value = null
    pushToast(response.deduplicated ? '相同 GLB 已存在，已复用已有资产' : 'GLB 已导入并完成真实检查', 'success')
  } catch (error) {
    importError.value = error instanceof ApiError ? error.message : error instanceof Error ? error.message : String(error)
  } finally {
    importBusy.value = false
  }
}

function resetFilters(): void {
  search.value = ''
  civilization.value = '全部文明'
  typeFilter.value = '全部类型'
  navMode.value = 'all'
}

watch(
  () => [filteredAssets.value.length, selectedCount.value, store.assets.length, selectedAsset.value?.id],
  () => setStatusLeft(`筛选 ${filteredAssets.value.length} 项 · 已选 ${selectedCount.value} 项 · ${store.assets.length} 项资产`),
  { immediate: true },
)

onMounted(() => {
  if (!store.booted && !store.loading) loadAssets().catch(() => undefined)
})
</script>

<template>
  <div class="page library-page" @dragover.prevent @drop.prevent="onDrop">
    <input ref="fileInput" type="file" accept=".glb,model/gltf-binary" class="hidden-input" @change="onFileChange" />

    <aside class="library-tree panel">
      <button class="tree-main" :class="{ active: navMode === 'all' }" type="button" @click="navMode = 'all'">
        <Icon name="layers" :size="17" /><span>全部资产</span>
      </button>
      <button class="tree-main" :class="{ active: navMode === 'recent' }" type="button" @click="navMode = 'recent'">
        <Icon name="clock" :size="17" /><span>最近使用</span>
      </button>
      <button class="tree-main" :class="{ active: navMode === 'favorites' }" type="button" @click="navMode = 'favorites'">
        <Icon name="star" :size="17" /><span>我的收藏</span>
      </button>

      <div class="tree-divider" />
      <div class="tree-section-title"><Icon name="arrowDown" :size="12" /><span>文明</span></div>
      <button class="tree-child" :class="{ active: civilization === '全部文明' }" type="button" @click="civilization = '全部文明'">
        <Icon name="folder" :size="15" /><span>全部文明</span>
      </button>
      <button v-for="civ in CIVILIZATIONS" :key="civ" class="tree-child" :class="{ active: civilization === civ }" type="button" @click="civilization = civ">
        <Icon name="folder" :size="15" /><span>{{ civ }}</span>
      </button>
      <button class="tree-child" :class="{ active: civilization === '未分类' }" type="button" @click="civilization = '未分类'">
        <Icon name="folder" :size="15" /><span>未分类</span>
      </button>

      <div class="tree-divider" />
      <div class="tree-section-title"><Icon name="arrowDown" :size="12" /><span>类型</span></div>
      <button v-for="type in ['全部类型', '人物', '建筑', '静态', '坐骑', '装备']" :key="type" class="tree-check" :class="{ active: typeFilter === type }" type="button" @click="typeFilter = type">
        <span class="fake-check" :class="{ checked: typeFilter === type }"><Icon v-if="typeFilter === type" name="check" :size="11" /></span>
        <span>{{ type }}</span>
      </button>
    </aside>

    <section class="library-center panel">
      <div class="library-top">
        <div class="library-heading">
          <h1>资产库 <span class="crumb">/ {{ activeCivLabel }}</span></h1>
        </div>
        <button class="btn btn-primary" type="button" @click="pickFile"><Icon name="plus" :size="17" /> 导入资产</button>
      </div>

      <div class="library-search-row">
        <div class="search-field grow">
          <Icon name="search" :size="16" />
          <input v-model="search" type="search" placeholder="搜索资产 ID / 名称 / 标签 / 来源" />
        </div>
        <button class="btn filter-chip" type="button" @click="resetFilters"><Icon name="filter" :size="15" /> 筛选</button>
        <div class="segmented" aria-label="视图切换">
          <button type="button" :class="{ active: viewMode === 'grid' }" title="网格视图" @click="viewMode = 'grid'"><Icon name="grid" :size="15" /></button>
          <button type="button" :class="{ active: viewMode === 'list' }" title="列表视图" @click="viewMode = 'list'"><Icon name="list" :size="15" /></button>
        </div>
      </div>

      <div class="library-grid-wrap">
        <div v-if="!store.booted && store.loading" class="empty-state">
          <span class="spinner" /><p>正在读取资产库与本地检查结果…</p>
        </div>
        <div v-else-if="!store.assets.length" class="empty-state">
          <div class="empty-icon"><Icon name="library" :size="29" /></div>
          <h3>还没有资产</h3>
          <p>导入一个本地 GLB 开始。原始文件会只读保存，所有检查、绑定和导出都生成独立版本。</p>
          <button class="btn btn-primary" type="button" @click="pickFile"><Icon name="plus" :size="16" /> 导入第一个 GLB</button>
          <p class="small muted">也可以把 GLB 文件直接拖到此区域</p>
        </div>
        <div v-else-if="!filteredAssets.length" class="empty-state">
          <div class="empty-icon"><Icon name="filter" :size="26" /></div>
          <h3>当前筛选下没有资产</h3>
          <p>清除搜索或筛选条件后再试；不会自动全选资产。</p>
          <button class="btn" type="button" @click="resetFilters">清除筛选</button>
        </div>

        <div v-else-if="viewMode === 'grid'" class="asset-grid">
          <article
            v-for="(asset, index) in filteredAssets"
            :key="asset.id"
            class="asset-card"
            :class="{ selected: selectedAsset?.id === asset.id, 'batch-selected': batchSelected.has(asset.id) }"
            @click="chooseAsset(asset)"
            @dblclick="openAsset(asset)"
          >
            <button class="asset-check" :class="{ on: batchSelected.has(asset.id) }" type="button" :aria-label="`选择 ${asset.name}`" @click="toggleBatch(asset, $event)">
              <Icon v-if="batchSelected.has(asset.id)" name="check" :size="12" />
            </button>
            <span class="asset-type-icon" :title="kindLabel(asset.kind)"><Icon :name="asset.kind === 'building' || asset.kind === 'static' ? 'cube' : asset.kind === 'mount' ? 'bone' : asset.kind === 'equipment' ? 'sword' : 'model'" :size="13" /></span>
            <div class="asset-thumb">
              <GlbViewer
                v-if="index < 9 && assetPreviewUrl(asset)"
                :glb-url="assetPreviewUrl(asset)"
                :interactive="false"
                :compact="true"
                :show-grid="false"
                :show-axes="false"
                view-direction="SE"
              />
              <div v-else class="thumb-fallback"><Icon name="cube" :size="38" /></div>
            </div>
            <div class="asset-card-foot">
              <span class="asset-name ellipsis" :title="asset.name">{{ asset.name }}</span>
              <span class="asset-kind">{{ kindLabel(asset.kind) }} · {{ assetBoneText(asset) }}</span>
            </div>
          </article>
        </div>

        <table v-else class="table asset-list-table">
          <thead><tr><th style="width: 34px" /><th>资产名称</th><th>类别</th><th>文明</th><th>骨骼状态</th><th>版本</th><th>状态</th></tr></thead>
          <tbody>
            <tr v-for="asset in filteredAssets" :key="asset.id" :class="{ selected: selectedAsset?.id === asset.id }" @click="chooseAsset(asset)" @dblclick="openAsset(asset)">
              <td><button class="asset-check inline" :class="{ on: batchSelected.has(asset.id) }" type="button" @click="toggleBatch(asset, $event)"><Icon v-if="batchSelected.has(asset.id)" name="check" :size="11" /></button></td>
              <td><span class="table-name">{{ asset.name }}</span><span class="table-id mono">{{ asset.id }}</span></td>
              <td>{{ kindLabel(asset.kind) }}</td>
              <td>{{ asset.civilization || '未分类' }}</td>
              <td><span class="status-pill" :class="assetStatusTone(asset)">{{ assetBoneText(asset) }}</span></td>
              <td class="mono">{{ asset.latest_version || '—' }}</td>
              <td><span class="badge" :class="asset.status === 'ready' ? 'badge-accent' : ''">{{ asset.status }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>

      <footer class="library-footer">
        <span>已选 {{ selectedCount }} 项</span><span class="status-sep" /><span>{{ filteredAssets.length }} 项资产</span>
        <span class="spacer" />
        <span v-if="selectedCount" class="small muted">批量制作在 P2 阶段开放</span>
      </footer>
    </section>

    <aside class="library-preview panel">
      <div class="panel-head"><span>模型预览</span><span class="spacer" /><button class="btn btn-ghost btn-icon btn-sm" type="button" title="进入模型制作" :disabled="!selectedAsset" @click="enterModel"><Icon name="fullscreen" :size="16" /></button></div>
      <template v-if="selectedAsset">
        <div class="preview-stage">
          <GlbViewer
            :glb-url="previewUrl"
            :interactive="true"
            :show-grid="true"
            :show-axes="true"
            :show-skeleton="Boolean(selectedInspection?.rig?.has_skin)"
            view-direction="SE"
          />
        </div>
        <div class="preview-info">
          <div class="preview-title-row">
            <h2 class="ellipsis" :title="selectedAsset.name">{{ selectedAsset.name }}</h2>
            <span class="badge badge-accent">GLB</span>
          </div>
          <div class="preview-subtitle mono ellipsis" :title="selectedAsset.id">{{ selectedAsset.id }}</div>
          <dl class="kv preview-kv">
            <dt>所属文明</dt><dd>{{ selectedAsset.civilization || '未分类' }}<span v-if="selectedAsset.unit_type"> · {{ selectedAsset.unit_type }}</span></dd>
            <dt>资产类型</dt><dd>{{ kindLabel(selectedAsset.kind) }}</dd>
            <dt>骨骼状态</dt><dd><span class="status-pill" :class="selectedStatusClass">{{ selectedStatusLabel }}</span></dd>
            <dt>顶点 / 三角</dt><dd class="mono">{{ formatNumber(selectedStats.vertex_count) }} / {{ formatNumber(selectedStats.triangle_count) }}</dd>
            <dt>材质 / 贴图</dt><dd class="mono">{{ selectedStats.material_count ?? 0 }} / {{ selectedStats.image_count ?? 0 }}</dd>
            <dt>GLB 大小</dt><dd class="mono">{{ formatBytes(selectedGlbBytes) }}</dd>
            <dt>源指纹</dt><dd class="mono">{{ shortHash(previewVersion?.source_sha256) }}</dd>
          </dl>
          <div class="preview-tags" v-if="selectedAsset.tags?.length">
            <span v-for="tag in selectedAsset.tags" :key="tag" class="badge">{{ tag }}</span>
          </div>
          <button class="btn btn-primary btn-lg btn-wide preview-enter" type="button" @click="enterModel">进入模型制作</button>
        </div>
      </template>
      <div v-else class="empty-state preview-empty">
        <div class="empty-icon"><Icon name="model" :size="26" /></div>
        <h3>选择资产查看预览</h3>
        <p>真实 Three.js GLB 视口；不会用占位截图冒充模型。</p>
      </div>
    </aside>

    <div v-if="importOpen" class="modal-backdrop" role="presentation" @click.self="importOpen = false">
      <section class="modal import-modal" role="dialog" aria-modal="true" aria-label="导入资产">
        <div class="modal-head"><span>导入 GLB 资产</span><button class="btn btn-ghost btn-icon btn-sm" type="button" @click="importOpen = false"><Icon name="close" :size="15" /></button></div>
        <div class="modal-body">
          <div class="import-file-line"><div class="empty-icon small"><Icon name="cube" :size="22" /></div><div><div class="file-name">{{ pendingFile?.name }}</div><div class="small muted">{{ formatBytes(pendingFile?.size) }} · 原件只读保存，不覆盖</div></div></div>
          <div class="form-field"><label class="field-label" for="import-name">资产名称</label><input id="import-name" v-model="importForm.name" type="text" placeholder="例如：埃及剑士" /></div>
          <div class="import-form-grid">
            <div class="form-field"><label class="field-label" for="import-kind">资产类别 <span class="muted small">（请人工确认）</span></label><select id="import-kind" v-model="importForm.kind"><option v-for="opt in kindOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option></select></div>
            <div class="form-field"><label class="field-label" for="import-civ">所属文明</label><select id="import-civ" v-model="importForm.civilization"><option>未分类</option><option v-for="civ in CIVILIZATIONS" :key="civ">{{ civ }}</option></select></div>
          </div>
          <div class="import-form-grid">
            <div class="form-field"><label class="field-label" for="import-unit">兵种 / 用途（可选）</label><input id="import-unit" v-model="importForm.unit_type" type="text" placeholder="剑士 / 塔 / 装饰物" /></div>
            <div class="form-field"><label class="field-label" for="import-tags">标签（逗号分隔）</label><input id="import-tags" v-model="importForm.tags" type="text" placeholder="步兵, 罗马" /></div>
          </div>
          <div class="phase-banner info"><Icon name="info" :size="15" /><span>导入后会立即做真实 GLB 完整性、网格拓扑、法线/材质、边界与骨骼摘要检查；人形不会在这里偷偷绑骨。</span></div>
          <div v-if="importError" class="import-error" role="alert"><Icon name="warning" :size="15" /> {{ importError }}</div>
        </div>
        <div class="modal-actions"><button class="btn" type="button" :disabled="importBusy" @click="importOpen = false">取消</button><button class="btn btn-primary" type="button" :disabled="importBusy" @click="confirmImport">{{ importBusy ? '检查并导入…' : '导入并检查' }}</button></div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.library-page {
  display: grid;
  grid-template-columns: 214px minmax(0, 1fr) 326px;
  gap: 12px;
  height: calc(100vh - 108px);
  min-height: 560px;
  padding: 12px 14px 14px;
}
.hidden-input { display: none; }
.library-tree { padding: 12px 8px; overflow: auto; }
.tree-main, .tree-child, .tree-check { display: flex; align-items: center; gap: 10px; width: 100%; border: 0; background: transparent; color: var(--text-secondary); text-align: left; border-radius: 6px; }
.tree-main { height: 37px; padding: 0 11px; font-size: 13px; }
.tree-main:hover, .tree-child:hover, .tree-check:hover { background: var(--raised); color: var(--text); }
.tree-main.active, .tree-child.active { background: var(--accent); color: var(--on-accent); font-weight: 700; }
.tree-main.active :deep(svg), .tree-child.active :deep(svg) { color: var(--on-accent); }
.tree-divider { height: 1px; background: var(--stroke-soft); margin: 11px 9px; }
.tree-section-title { display: flex; align-items: center; gap: 8px; padding: 4px 11px 3px; color: var(--text-secondary); font-size: 12px; font-weight: 600; }
.tree-section-title :deep(svg) { transform: rotate(0deg); }
.tree-child { height: 33px; padding: 0 16px; font-size: 13px; }
.tree-child :deep(svg) { color: var(--text-muted); }
.tree-child.active :deep(svg) { color: var(--on-accent); }
.tree-check { height: 31px; padding: 0 16px; font-size: 12.5px; }
.fake-check { width: 16px; height: 16px; border-radius: 4px; border: 1px solid var(--stroke-strong); display: inline-flex; align-items: center; justify-content: center; flex: none; }
.fake-check.checked { background: var(--accent); border-color: var(--accent); color: var(--on-accent); }

.library-center { display: flex; flex-direction: column; min-width: 0; min-height: 0; overflow: hidden; }
.library-top { display: flex; align-items: center; justify-content: space-between; padding: 14px 16px 9px; gap: 12px; }
.library-heading h1 { margin: 0; font-size: 18px; letter-spacing: 0.01em; }
.library-heading .crumb { color: var(--text-muted); font-weight: 400; margin-left: 8px; }
.library-search-row { display: flex; align-items: center; gap: 8px; padding: 0 16px 12px; }
.filter-chip { height: 34px; padding: 0 12px; color: var(--text-secondary); }
.library-grid-wrap { flex: 1; min-height: 0; overflow: auto; padding: 0 14px 8px; }
.asset-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; align-content: start; }
.asset-card { position: relative; display: flex; flex-direction: column; min-width: 0; height: 194px; overflow: hidden; background: #222933; border: 1px solid var(--stroke-soft); border-radius: 7px; cursor: pointer; transition: border-color 0.14s ease, transform 0.14s ease, background 0.14s ease; }
.asset-card:hover { border-color: rgba(97, 234, 195, 0.4); background: #27303b; }
.asset-card.selected { border-color: var(--accent); box-shadow: 0 0 0 1px rgba(97, 234, 195, 0.18), 0 0 16px rgba(97, 234, 195, 0.08); }
.asset-card.batch-selected { background: linear-gradient(180deg, rgba(97, 234, 195, 0.09), #222933 80%); }
.asset-thumb { flex: 1; min-height: 0; margin: 4px 3px 0; border-radius: 4px; overflow: hidden; background: #171d26; }
.thumb-fallback { display: flex; width: 100%; height: 100%; align-items: center; justify-content: center; color: #617288; }
.asset-card-foot { padding: 5px 7px 7px; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.asset-name { font-size: 12.5px; font-weight: 600; text-align: center; }
.asset-kind { font-size: 10.5px; color: var(--text-muted); text-align: center; }
.asset-check { position: absolute; z-index: 4; top: 8px; left: 8px; width: 18px; height: 18px; display: inline-flex; align-items: center; justify-content: center; border-radius: 4px; border: 1px solid rgba(190, 205, 224, 0.6); background: rgba(15, 21, 29, 0.72); color: var(--on-accent); }
.asset-check.on { background: var(--accent); border-color: var(--accent); }
.asset-check.inline { position: static; width: 16px; height: 16px; }
.asset-type-icon { position: absolute; z-index: 4; top: 8px; right: 8px; width: 22px; height: 22px; border-radius: 5px; display: inline-flex; align-items: center; justify-content: center; background: rgba(15, 21, 29, 0.65); color: var(--text-secondary); }
.asset-list-table td { cursor: pointer; }
.table-name { display: block; font-weight: 600; }
.table-id { display: block; font-size: 10.5px; color: var(--text-muted); margin-top: 2px; }
.library-footer { display: flex; align-items: center; gap: 9px; height: 32px; padding: 0 16px; border-top: 1px solid var(--stroke-soft); color: var(--text-secondary); font-size: 11.5px; flex: none; }

.library-preview { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.preview-stage { flex: 1; min-height: 260px; margin: 8px 10px 0; border-radius: 6px; overflow: hidden; background: #151b24; }
.preview-info { padding: 12px 14px 14px; overflow: auto; }
.preview-title-row { display: flex; align-items: center; gap: 8px; }
.preview-title-row h2 { margin: 0; font-size: 19px; line-height: 1.25; }
.preview-subtitle { margin: 3px 0 13px; color: var(--text-muted); font-size: 11px; }
.preview-kv { grid-template-columns: 86px minmax(0, 1fr); row-gap: 8px; }
.preview-tags { display: flex; gap: 5px; flex-wrap: wrap; margin-top: 12px; }
.preview-enter { margin-top: 14px; }
.preview-empty { min-height: 100%; }

.import-file-line { display: flex; align-items: center; gap: 12px; padding: 10px; border: 1px solid var(--stroke-soft); border-radius: 7px; background: var(--input-bg); }
.empty-icon.small { width: 38px; height: 38px; border-radius: 9px; }
.file-name { font-weight: 600; word-break: break-all; }
.import-form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.import-error { display: flex; align-items: flex-start; gap: 8px; padding: 9px 11px; border-radius: 6px; border: 1px solid rgba(255, 137, 139, 0.3); background: rgba(255, 137, 139, 0.08); color: var(--danger); font-size: 12.5px; }
@media (max-width: 1180px) {
  .library-page { grid-template-columns: 190px minmax(0, 1fr) 280px; }
  .asset-card { height: 170px; }
}
@media (max-width: 980px) {
  .library-page { grid-template-columns: 160px minmax(0, 1fr); }
  .library-preview { display: none; }
}
</style>
