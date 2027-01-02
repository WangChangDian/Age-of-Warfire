<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError, apiRequest, uploadGlb } from '../api'
import GlbViewer from '../components/GlbViewer.vue'
import Icon from '../components/Icon.vue'
import { clearBatchSelection, initializeStore, loadAssets, openAssetTab, pushToast, selectAsset, setBatchSelection, setStatusLeft, store, toggleBatchSelection } from '../store'
import type { AssetRecord, VersionRecord } from '../types'
import { CIVILIZATIONS, formatBytes, formatNumber, kindLabel, latestVersion } from '../utils'

const router = useRouter()
const search = ref('')
const civilization = ref('全部文明')
const typeFilter = ref('全部类型')
const navMode = ref<'all' | 'recent' | 'favorites'>('all')
const viewMode = ref<'grid' | 'list'>('grid')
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
const selectedCount = computed(() => store.batchSelectionIds.length)
const versionDialogOpen = ref(false)
const versionActionBusy = ref('')
const versionActionError = ref('')
const versionConfirm = ref<{ version: VersionRecord; action: 'promote' | 'rollback' } | null>(null)

function versionNumber(version?: string | null): number {
  const value = String(version || '').replace(/^v/i, '')
  return /^\d+$/.test(value) ? Number(value) : 0
}

function versionCanActivate(version: VersionRecord): boolean {
  return ['published', 'imported'].includes(version.state) && version.version !== selectedAsset.value?.latest_version
}

function versionActionFor(version: VersionRecord): 'promote' | 'rollback' {
  return versionNumber(version.version) < versionNumber(selectedAsset.value?.latest_version) ? 'rollback' : 'promote'
}

function versionActionLabel(version: VersionRecord): string {
  return versionActionFor(version) === 'rollback' ? '回滚到此版本' : '提升为当前'
}

function versionStateLabel(version: VersionRecord): string {
  if (version.version === selectedAsset.value?.latest_version) return '当前版本'
  if (version.state === 'published') return '已发布'
  if (version.state === 'candidate') return '预览候选（未发布）'
  if (version.state === 'publishing') return '发布中'
  if (version.state === 'imported') return '原始导入'
  return version.state
}

function openVersionDialog(): void {
  versionConfirm.value = null
  versionActionError.value = ''
  versionDialogOpen.value = true
}

function closeVersionDialog(): void {
  if (versionActionBusy.value) return
  versionConfirm.value = null
  versionDialogOpen.value = false
}

function chooseVersionAction(version: VersionRecord): void {
  if (!versionCanActivate(version) || versionActionBusy.value) return
  versionActionError.value = ''
  versionConfirm.value = { version, action: versionActionFor(version) }
}

async function confirmVersionAction(): Promise<void> {
  const request = versionConfirm.value
  const asset = selectedAsset.value
  if (!request || !asset || versionActionBusy.value) return
  versionActionBusy.value = request.version.version
  versionActionError.value = ''
  try {
    await apiRequest(`/api/assets/${encodeURIComponent(asset.id)}/versions/${encodeURIComponent(request.version.version)}/${request.action}`, {
      method: 'POST',
      body: {
        reason: request.action === 'rollback' ? '开发者在版本管理中确认回滚到既有不可变版本' : '开发者在版本管理中确认提升既有不可变版本为当前版本',
        actor: 'local-user',
      },
    })
    await loadAssets()
    await selectAsset(asset.id)
    pushToast(`已将 ${request.version.version} 设为当前版本并写入审计记录`, 'success')
    versionConfirm.value = null
    versionDialogOpen.value = false
  } catch (error) {
    versionActionError.value = error instanceof ApiError ? error.message : error instanceof Error ? error.message : String(error)
  } finally {
    versionActionBusy.value = ''
  }
}

const importOpen = ref(false)
const importBusy = ref(false)
const importError = ref('')
const pendingFile = ref<File | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const folderInput = ref<HTMLInputElement | null>(null)
const multiFileInput = ref<HTMLInputElement | null>(null)
const importForm = reactive({
  name: '',
  kind: 'humanoid',
  civilization: '未分类',
  unit_type: '',
  tags: '',
})

type BatchImportStatus = 'pending' | 'uploading' | 'success' | 'failed'

interface RelativeImportFile {
  file: File
  relativePath: string
}

interface BatchImportItem extends RelativeImportFile {
  key: number
  name: string
  kind: string
  civilization: string
  status: BatchImportStatus
  message: string
  assetId?: string
  deduplicated?: boolean
}

interface BatchImportFailure {
  path: string
  message: string
}

interface InferredImportMetadata {
  name: string
  kind: string
  civilization: string
}

interface WebkitFileSystemEntry {
  isFile: boolean
  isDirectory: boolean
  name: string
  fullPath: string
}

interface WebkitFileSystemFileEntry extends WebkitFileSystemEntry {
  isFile: true
  isDirectory: false
  file: (success: (file: File) => void, error?: (error: DOMException) => void) => void
}

interface WebkitFileSystemDirectoryReader {
  readEntries: (success: (entries: WebkitFileSystemEntry[]) => void, error?: (error: DOMException) => void) => void
}

interface WebkitFileSystemDirectoryEntry extends WebkitFileSystemEntry {
  isFile: false
  isDirectory: true
  createReader: () => WebkitFileSystemDirectoryReader
}

interface CollectedDropFiles {
  files: RelativeImportFile[]
  hadDirectory: boolean
  failures: BatchImportFailure[]
}

const dropCollecting = ref(false)
const batchBusy = ref(false)
const batchDialogOpen = ref(false)
const batchItems = ref<BatchImportItem[]>([])
const batchIgnoredCount = ref(0)
const batchCollectionFailures = ref<BatchImportFailure[]>([])
const batchRefreshError = ref('')
let batchItemSerial = 0

const importLocked = computed(() => importBusy.value || batchBusy.value || dropCollecting.value)
const batchTotal = computed(() => batchItems.value.length)
const batchDone = computed(() => batchItems.value.filter((item) => item.status === 'success' || item.status === 'failed').length)
const batchSuccessCount = computed(() => batchItems.value.filter((item) => item.status === 'success').length)
const batchFailedCount = computed(() => batchItems.value.filter((item) => item.status === 'failed').length + batchCollectionFailures.value.length)
const batchPercent = computed(() => (batchTotal.value ? Math.round((batchDone.value / batchTotal.value) * 100) : 0))
const currentBatchItem = computed(() => batchItems.value.find((item) => item.status === 'uploading') ?? null)
const batchSummaryText = computed(() => {
  const ignored = batchIgnoredCount.value ? `；已忽略 ${batchIgnoredCount.value} 个非 .glb 文件` : ''
  if (batchBusy.value) {
    if (batchTotal.value && batchDone.value === batchTotal.value) return `上传完成，正在刷新资产库并写入批量选择${ignored}`
    const current = currentBatchItem.value ? `（当前：${currentBatchItem.value.file.name}）` : ''
    return `正在逐个上传并检查：${batchDone.value} / ${batchTotal.value}${current}`
  }
  if (batchRefreshError.value) return `资产导入流程结束，但资产库刷新失败；成功项已保留在批量选择中${ignored}`
  if (!batchFailedCount.value) return `全部 ${batchSuccessCount.value} 个 GLB 导入成功，已加入批量选择${ignored}`
  if (!batchSuccessCount.value) return `导入失败：${batchFailedCount.value} 项未成功${ignored}`
  return `导入完成：成功 ${batchSuccessCount.value} 个，失败 ${batchFailedCount.value} 个；成功项已加入批量选择${ignored}`
})
const batchSummaryBannerClass = computed(() => {
  if (batchBusy.value) return 'info'
  return batchFailedCount.value || batchRefreshError.value ? '' : 'success'
})

const CIVILIZATION_HINTS: Array<{ name: string; words: string[]; chinese: string[] }> = [
  { name: '古埃及', words: ['egypt', 'egyptian', 'egyptians'], chinese: ['古埃及', '埃及'] },
  { name: '华夏', words: ['china', 'chinese', 'huaxia'], chinese: ['华夏'] },
  { name: '古罗马', words: ['rome', 'roman', 'romans', 'romanus'], chinese: ['古罗马', '罗马'] },
  { name: '玛雅', words: ['maya', 'mayan', 'mayans'], chinese: ['玛雅'] },
  { name: '蒙古', words: ['mongol', 'mongolia', 'mongolian', 'mongols'], chinese: ['蒙古'] },
]

const KIND_HINTS: Array<{ kind: string; words: string[]; chinese: string[] }> = [
  {
    kind: 'chariot',
    words: ['chariot', 'chariots', 'vehicle', 'vehicles', 'cart', 'carts', 'wagon', 'wagons', 'carriage', 'carriages'],
    chinese: ['战车', '载具'],
  },
  {
    kind: 'building',
    words: ['building', 'buildings', 'structure', 'structures', 'tower', 'towers', 'wall', 'walls', 'gate', 'gates', 'house', 'houses', 'temple', 'temples', 'barracks', 'palace', 'palaces', 'mill', 'mills', 'farm', 'farms', 'warehouse', 'warehouses', 'bunker', 'bunkers', 'fort', 'fortress', 'monument', 'statue'],
    chinese: ['建筑', '塔', '城墙', '门楼', '神庙', '兵营', '主城', '房屋', '仓库'],
  },
  {
    kind: 'environment',
    words: ['environment', 'environments', 'terrain', 'decor', 'decoration', 'decorations', 'prop', 'props', 'tree', 'trees', 'rock', 'rocks', 'bush', 'bushes', 'grass', 'ruin', 'ruins', 'foliage', 'cliff', 'mountain'],
    chinese: ['环境', '地形', '装饰', '树木', '岩石', '灌木', '遗迹'],
  },
  {
    kind: 'mount',
    words: ['mount', 'mounts', 'horse', 'horses', 'warhorse', 'steed', 'steeds', 'camel', 'camels', 'elephant', 'elephants', 'cavalry'],
    chinese: ['坐骑', '战马', '战象', '骆驼'],
  },
  {
    kind: 'humanoid',
    words: ['humanoid', 'humanoids', 'unit', 'units', 'character', 'characters', 'soldier', 'soldiers', 'warrior', 'warriors', 'villager', 'villagers', 'worker', 'workers', 'archer', 'archers', 'spearman', 'spearmen', 'swordsman', 'swordsmen', 'knight', 'knights', 'infantry', 'priest', 'priests', 'hero', 'heroes', 'person', 'people', 'guard', 'guards'],
    chinese: ['人物', '单位', '角色', '士兵', '剑士', '农民', '工人', '弓箭手', '骑士'],
  },
  {
    kind: 'equipment',
    words: ['equipment', 'equipments', 'weapon', 'weapons', 'gear', 'sword', 'swords', 'shield', 'shields', 'spear', 'spears', 'bow', 'bows', 'armor', 'armour', 'helmet', 'helmets', 'quiver', 'quivers'],
    chinese: ['装备', '武器', '盾牌', '长剑', '盔甲'],
  },
  { kind: 'static', words: ['static', 'statics'], chinese: ['静态'] },
]

function isGlbFile(file: File): boolean {
  return file.name.toLowerCase().endsWith('.glb')
}

function normalizeImportPath(path: string | null | undefined, fallback = ''): string {
  const cleaned = String(path || '').replace(/\\/g, '/').replace(/^\/+/, '').trim()
  return cleaned || fallback
}

function baseFileName(name: string): string {
  const normalized = name.replace(/\\/g, '/').replace(/\/+$/, '')
  return normalized.split('/').pop() || name
}

function stripGlbExtension(name: string): string {
  const stem = name.trim().replace(/\.glb$/i, '').trim()
  return stem || name.trim() || '未命名资产'
}

function pathTokens(value: string): string[] {
  return value
    .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
    .toLowerCase()
    .split(/[^a-z0-9\u3400-\u9fff]+/)
    .filter(Boolean)
}

function matchKindHint(value: string): string | null {
  const normalized = value.replace(/([a-z0-9])([A-Z])/g, '$1 $2').toLowerCase()
  const tokens = pathTokens(value)
  for (const hint of KIND_HINTS) {
    if (hint.words.some((word) => tokens.includes(word)) || hint.chinese.some((word) => normalized.includes(word))) {
      return hint.kind
    }
  }
  return null
}

function inferCivilization(relativePath: string): string {
  const normalized = relativePath.replace(/([a-z0-9])([A-Z])/g, '$1 $2').toLowerCase()
  const tokens = pathTokens(relativePath)
  for (const hint of CIVILIZATION_HINTS) {
    if (hint.words.some((word) => tokens.includes(word)) || hint.chinese.some((word) => normalized.includes(word))) {
      return hint.name
    }
  }
  return ''
}

function inferImportMetadata(file: File, relativePath: string): InferredImportMetadata {
  const normalizedPath = normalizeImportPath(relativePath, file.name)
  const segments = normalizedPath.split('/').filter(Boolean)
  const filename = baseFileName(segments.at(-1) || file.name)
  const directorySegments = segments.slice(0, -1)
  let kind: string | null = null
  for (let index = directorySegments.length - 1; index >= 0 && !kind; index -= 1) {
    kind = matchKindHint(directorySegments[index])
  }
  if (!kind) kind = matchKindHint(filename)
  return {
    name: stripGlbExtension(filename),
    // Fall back to the same default as the single-file import form when no clear path hint exists.
    kind: kind || 'humanoid',
    civilization: inferCivilization(normalizedPath),
  }
}

function importErrorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return String(error)
}

function relativeFileFromFile(file: File): RelativeImportFile {
  return {
    file,
    relativePath: normalizeImportPath(file.webkitRelativePath || file.name, file.name),
  }
}

function batchStatusLabel(status: BatchImportStatus): string {
  if (status === 'uploading') return '上传中'
  if (status === 'success') return '成功'
  if (status === 'failed') return '失败'
  return '等待中'
}

function batchStatusBadgeClass(status: BatchImportStatus): string {
  if (status === 'uploading') return 'badge-info'
  if (status === 'success') return 'badge-accent'
  if (status === 'failed') return 'badge-danger'
  return 'badge-muted'
}

function readDroppedFile(entry: WebkitFileSystemFileEntry): Promise<File> {
  return new Promise((resolve, reject) => {
    entry.file(resolve, (error) => reject(error || new Error('浏览器未能读取该文件')))
  })
}

function readDirectoryBatch(reader: WebkitFileSystemDirectoryReader): Promise<WebkitFileSystemEntry[]> {
  return new Promise((resolve, reject) => {
    reader.readEntries(resolve, (error) => reject(error || new Error('浏览器未能读取文件夹内容')))
  })
}

function isDirectoryEntry(entry: WebkitFileSystemEntry): entry is WebkitFileSystemDirectoryEntry {
  return entry.isDirectory && typeof (entry as WebkitFileSystemDirectoryEntry).createReader === 'function'
}

function isFileEntry(entry: WebkitFileSystemEntry): entry is WebkitFileSystemFileEntry {
  return entry.isFile && typeof (entry as WebkitFileSystemFileEntry).file === 'function'
}

async function collectDroppedEntry(entry: WebkitFileSystemEntry, output: CollectedDropFiles): Promise<void> {
  const entryPath = normalizeImportPath(entry.fullPath || entry.name)
  if (isDirectoryEntry(entry)) {
    output.hadDirectory = true
    try {
      const reader = entry.createReader()
      let children: WebkitFileSystemEntry[] = []
      do {
        children = await readDirectoryBatch(reader)
        for (const child of children) await collectDroppedEntry(child, output)
      } while (children.length > 0)
    } catch (error) {
      output.failures.push({ path: entryPath || '未命名文件夹', message: `读取文件夹失败：${importErrorMessage(error)}` })
    }
    return
  }
  if (!isFileEntry(entry)) {
    output.failures.push({ path: entryPath || '未知项目', message: '无法识别拖放项目的文件类型' })
    return
  }
  try {
    const file = await readDroppedFile(entry)
    output.files.push({ file, relativePath: normalizeImportPath(entryPath, file.name) })
  } catch (error) {
    output.failures.push({ path: entryPath || entry.name, message: `读取文件失败：${importErrorMessage(error)}` })
  }
}

async function collectDroppedFiles(dataTransfer: DataTransfer): Promise<CollectedDropFiles> {
  // Capture both collections before the first await; browsers may invalidate DataTransfer afterwards.
  const items = Array.from(dataTransfer.items ?? [])
  const fallbackFiles = Array.from(dataTransfer.files ?? []).map(relativeFileFromFile)
  const entries: WebkitFileSystemEntry[] = []
  let hasEntryApi = false
  for (const item of items) {
    if (item.kind !== 'file') continue
    const getter = (item as unknown as { webkitGetAsEntry?: () => WebkitFileSystemEntry | null }).webkitGetAsEntry
    if (typeof getter !== 'function') continue
    hasEntryApi = true
    try {
      const entry = getter.call(item)
      if (entry) entries.push(entry)
    } catch {
      hasEntryApi = false
      entries.length = 0
      break
    }
  }
  if (!hasEntryApi || !entries.length) {
    return { files: fallbackFiles, hadDirectory: false, failures: [] }
  }
  const output: CollectedDropFiles = { files: [], hadDirectory: false, failures: [] }
  for (const entry of entries) await collectDroppedEntry(entry, output)
  return output
}

function closeBatchDialog(): void {
  if (batchBusy.value) return
  batchDialogOpen.value = false
  batchItems.value = []
  batchCollectionFailures.value = []
  batchIgnoredCount.value = 0
  batchRefreshError.value = ''
}

async function beginBatchImport(candidates: RelativeImportFile[], initialFailures: BatchImportFailure[] = []): Promise<void> {
  if (batchBusy.value) return
  const glbFiles = candidates.filter((entry) => isGlbFile(entry.file))
  const ignoredCount = candidates.length - glbFiles.length
  batchIgnoredCount.value = ignoredCount
  batchCollectionFailures.value = [...initialFailures]
  batchRefreshError.value = ''
  if (ignoredCount > 0) {
    pushToast(`已忽略 ${ignoredCount} 个非 .glb 文件，仅导入 .glb 模型`, 'warning', 5200)
  }
  if (!glbFiles.length) {
    const detail = [
      ignoredCount ? `已忽略 ${ignoredCount} 个非 .glb 文件` : '',
      initialFailures.length ? `${initialFailures.length} 个路径读取失败` : '',
    ].filter(Boolean).join('，')
    pushToast(`没有可导入的 .glb 模型${detail ? `（${detail}）` : ''}`, initialFailures.length ? 'error' : 'warning', 5600)
    return
  }

  batchItems.value = glbFiles.map((entry) => {
    const metadata = inferImportMetadata(entry.file, entry.relativePath)
    batchItemSerial += 1
    return {
      key: batchItemSerial,
      file: entry.file,
      relativePath: entry.relativePath,
      name: metadata.name,
      kind: metadata.kind,
      civilization: metadata.civilization,
      status: 'pending',
      message: '等待逐个上传与真实 GLB 检查',
    }
  })
  batchDialogOpen.value = true
  batchBusy.value = true
  const importedIds: string[] = []

  try {
    for (const item of batchItems.value) {
      item.status = 'uploading'
      item.message = '正在上传并执行真实 GLB 检查…'
      try {
        const response = (await uploadGlb(item.file, {
          name: item.name,
          kind: item.kind,
          civilization: item.civilization,
          unit_type: '',
          tags: '',
        })) as { asset?: AssetRecord; deduplicated?: boolean }
        const assetId = typeof response?.asset?.id === 'string' ? response.asset.id.trim() : ''
        if (!assetId) throw new Error('导入接口未返回有效资产 ID')
        item.assetId = assetId
        item.deduplicated = Boolean(response.deduplicated)
        item.status = 'success'
        item.message = response.deduplicated ? '相同 GLB 已存在，复用已有资产' : '上传并检查成功，已加入批量选择'
        importedIds.push(assetId)
      } catch (error) {
        item.status = 'failed'
        item.message = importErrorMessage(error)
      }
    }

    if (importedIds.length) {
      try {
        await loadAssets()
      } catch (error) {
        batchRefreshError.value = `资产库刷新失败：${importErrorMessage(error)}`
      }
      setBatchSelection([...store.batchSelectionIds, ...importedIds])
    }
  } finally {
    batchBusy.value = false
  }

  const failures = batchItems.value.filter((item) => item.status === 'failed').length + batchCollectionFailures.value.length
  if (batchRefreshError.value) {
    pushToast(`导入流程结束，但资产库刷新失败；成功项已保留在批量选择中`, 'warning', 6800)
  } else if (importedIds.length && !failures) {
    pushToast(`已导入 ${importedIds.length} 个 GLB，并加入批量选择`, 'success', 5600)
  } else if (importedIds.length) {
    pushToast(`导入完成：成功 ${importedIds.length} 个，失败 ${failures} 个，请查看详情`, 'warning', 6800)
  } else {
    pushToast(`导入失败：${failures || 1} 项未成功，请查看详情`, 'error', 6800)
  }
}

const kindOptions = [
  { value: 'humanoid', label: '人形单位（模板绑定）' },
  { value: 'building', label: '静态建筑（跳过绑骨）' },
  { value: 'static', label: '静态资产（跳过绑骨）' },
  { value: 'environment', label: '环境资源（跳过绑骨）' },
  { value: 'mount', label: '坐骑' },
  { value: 'chariot', label: '战车 / 载具' },
  { value: 'equipment', label: '装备（挂点）' },
]

function assetPreviewUrl(asset: AssetRecord): string | null {
  const v = latestVersion(asset)
  return v?.glb_url ?? asset.versions?.[0]?.glb_url ?? null
}

const COMPACT_PREVIEW_TRIANGLE_LIMIT = 100_000

function compactPreviewAllowed(asset: AssetRecord): boolean {
  const v = latestVersion(asset)
  const raw = v?.inspection?.summary?.triangle_count
    ?? asset.inspection?.summary?.triangle_count
    ?? 0
  const triangles = Number(raw)
  return !Number.isFinite(triangles) || triangles <= COMPACT_PREVIEW_TRIANGLE_LIMIT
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
  toggleBatchSelection(asset.id)
}

function selectFilteredForBatch(): void {
  setBatchSelection([...new Set([...store.batchSelectionIds, ...filteredAssets.value.map((asset) => asset.id)])])
}

function enterBatch(): void {
  if (!selectedCount.value) return
  store.activeBatchId = ''
  localStorage.removeItem('was-active-batch')
  router.push('/batch')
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
  if (importLocked.value) return
  fileInput.value?.click()
}

function pickFolder(): void {
  if (importLocked.value) return
  folderInput.value?.click()
}

function pickMultipleFiles(): void {
  if (importLocked.value) return
  multiFileInput.value?.click()
}

function closeImportDialog(): void {
  if (!importBusy.value) importOpen.value = false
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
  const file = target.files?.[0]
  target.value = ''
  acceptFile(file)
}

function onMultiFileChange(event: Event): void {
  const target = event.target as HTMLInputElement
  const selected = Array.from(target.files ?? []).map(relativeFileFromFile)
  target.value = ''
  void beginBatchImport(selected)
}

function onFolderChange(event: Event): void {
  const target = event.target as HTMLInputElement
  const selected = Array.from(target.files ?? []).map(relativeFileFromFile)
  target.value = ''
  void beginBatchImport(selected)
}

async function onDrop(event: DragEvent): Promise<void> {
  if (importLocked.value) {
    pushToast('当前有导入任务正在进行，请稍候', 'warning')
    return
  }
  const dataTransfer = event.dataTransfer
  if (!dataTransfer) return
  dropCollecting.value = true
  try {
    const collected = await collectDroppedFiles(dataTransfer)
    if (!collected.files.length && !collected.failures.length) {
      pushToast('未检测到可导入的文件或文件夹', 'warning')
      return
    }
    if (!collected.hadDirectory && !collected.failures.length && collected.files.length === 1) {
      acceptFile(collected.files[0].file)
      return
    }
    await beginBatchImport(collected.files, collected.failures)
  } finally {
    dropCollecting.value = false
  }
}

async function confirmImport(): Promise<void> {
  if (importLocked.value) return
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

onMounted(async () => {
  await initializeStore()
})
</script>

<template>
  <div
    class="page library-page"
    :data-store-ready="store.booted && !store.loading && !store.bootError ? 'true' : 'false'"
    :data-store-loading="store.loading ? 'true' : 'false'"
    :data-asset-count="store.assets.length"
    @dragover.prevent
    @drop.prevent="onDrop"
  >
    <input ref="fileInput" type="file" accept=".glb,model/gltf-binary" class="hidden-input" aria-label="选择单个 GLB 文件" :disabled="importLocked" @change="onFileChange" />
    <input ref="folderInput" type="file" accept=".glb,model/gltf-binary" class="hidden-input" aria-label="选择包含 GLB 的文件夹" multiple webkitdirectory :disabled="importLocked" @change="onFolderChange" />
    <input ref="multiFileInput" type="file" accept=".glb,model/gltf-binary" class="hidden-input" aria-label="一次多选多个 GLB 文件" multiple :disabled="importLocked" @change="onMultiFileChange" />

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
        <div class="library-actions">
          <button class="btn btn-primary" type="button" :disabled="importLocked" @click="pickFile"><Icon name="plus" :size="17" /> 导入资产</button>
          <button class="btn" type="button" :disabled="importLocked" @click="pickFolder"><Icon name="folder" :size="16" /> 导入文件夹</button>
          <button class="btn btn-ghost" type="button" :disabled="importLocked" @click="pickMultipleFiles">多选 GLB</button>
        </div>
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
          <button class="btn btn-primary" type="button" :disabled="importLocked" @click="pickFile"><Icon name="plus" :size="16" /> 导入第一个 GLB</button>
          <p class="small muted">也可以把单个 GLB、多个 GLB 或整个文件夹直接拖到此区域；顶部「导入文件夹 / 多选 GLB」会逐个检查并自动加入批量选择。</p>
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
            :class="{ selected: selectedAsset?.id === asset.id, 'batch-selected': store.batchSelectionIds.includes(asset.id) }"
            @click="chooseAsset(asset)"
            @dblclick="openAsset(asset)"
          >
            <button class="asset-check" :class="{ on: store.batchSelectionIds.includes(asset.id) }" type="button" :aria-label="`选择 ${asset.name}`" @click="toggleBatch(asset, $event)">
              <Icon v-if="store.batchSelectionIds.includes(asset.id)" name="check" :size="12" />
            </button>
            <span class="asset-type-icon" :title="kindLabel(asset.kind)"><Icon :name="asset.kind === 'building' || asset.kind === 'static' ? 'cube' : asset.kind === 'mount' ? 'bone' : asset.kind === 'equipment' ? 'sword' : 'model'" :size="13" /></span>
            <div class="asset-thumb">
              <GlbViewer
                v-if="index < 9 && assetPreviewUrl(asset) && compactPreviewAllowed(asset)"
                :glb-url="assetPreviewUrl(asset)"
                :interactive="false"
                :compact="true"
                :show-grid="false"
                :show-axes="false"
                :cache-when-inactive="false"
                view-direction="SE"
              />
              <div v-else class="thumb-fallback" :title="index < 9 ? '大模型不在列表中加载缩略图，选中后在右侧预览' : ''"><Icon name="cube" :size="38" /></div>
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
            <tr v-for="asset in filteredAssets" :key="asset.id" :class="{ selected: selectedAsset?.id === asset.id }" tabindex="0" :aria-selected="selectedAsset?.id === asset.id" @click="chooseAsset(asset)" @dblclick="openAsset(asset)" @keydown.enter.prevent="chooseAsset(asset)" @keydown.space.prevent="chooseAsset(asset)">
              <td><button class="asset-check inline" :class="{ on: store.batchSelectionIds.includes(asset.id) }" type="button" :aria-label="`选择 ${asset.name} 加入批量制作`" @click="toggleBatch(asset, $event)"><Icon v-if="store.batchSelectionIds.includes(asset.id)" name="check" :size="11" /></button></td>
              <td><span class="table-name" :title="asset.name">{{ asset.name }}</span><span class="table-id mono">{{ asset.id }}</span></td>
              <td>{{ kindLabel(asset.kind) }}</td>
              <td>{{ asset.civilization || '未分类' }}</td>
              <td><span class="status-pill" :class="assetStatusTone(asset)">{{ assetBoneText(asset) }}</span></td>
              <td class="mono">{{ asset.latest_version || '—' }}</td>
              <td><span class="badge" :class="asset.status === 'ready' ? 'badge-accent' : ''">{{ asset.status }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>

      <footer class="library-footer batch-footer">
        <span>已选 {{ selectedCount }} 项</span><span class="status-sep" /><span>{{ filteredAssets.length }} 项资产</span>
        <span class="spacer" />
        <template v-if="selectedCount">
          <button class="btn btn-ghost btn-sm" type="button" @click="clearBatchSelection">清空选择</button>
          <button class="btn btn-primary btn-sm" type="button" @click="enterBatch"><Icon name="batch" :size="14" /> 批量制作 {{ selectedCount }} 项</button>
        </template>
        <button v-else class="btn btn-sm" type="button" :disabled="!filteredAssets.length" @click="selectFilteredForBatch">选择当前筛选</button>
      </footer>
    </section>

    <aside class="library-preview panel">
      <div class="panel-head"><span>模型预览</span><span class="spacer" /><button class="btn btn-ghost btn-icon btn-sm" type="button" title="进入模型制作" :disabled="!selectedAsset" @click="enterModel"><Icon name="fullscreen" :size="16" /></button></div>
      <template v-if="selectedAsset">
        <div class="preview-stage">
          <GlbViewer
            :glb-url="previewUrl"
            :interactive="true"
            :cache-when-inactive="false"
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
          <button class="btn btn-wide preview-version-btn" type="button" @click="openVersionDialog">
            <Icon name="layers" :size="15" /> 版本管理与回滚（{{ selectedAsset.versions?.length || 0 }}）
          </button>
        </div>
      </template>
      <div v-else class="empty-state preview-empty">
        <div class="empty-icon"><Icon name="model" :size="26" /></div>
        <h3>选择资产查看预览</h3>
        <p>真实 Three.js GLB 视口；不会用占位截图冒充模型。</p>
      </div>
    </aside>

    <div v-if="versionDialogOpen" class="modal-backdrop" role="presentation" @click.self="closeVersionDialog">
      <section class="modal version-modal" role="dialog" aria-modal="true" aria-labelledby="version-dialog-title">
        <div class="modal-head">
          <span id="version-dialog-title">版本管理与回滚 · {{ selectedAsset?.name }}</span>
          <button class="btn btn-ghost btn-icon btn-sm" type="button" aria-label="关闭版本管理" :disabled="Boolean(versionActionBusy)" @click="closeVersionDialog"><Icon name="close" :size="15" /></button>
        </div>
        <div class="modal-body version-dialog-body">
          <div class="phase-banner info">
            <Icon name="info" :size="14" />
            <span>版本文件只增不改。提升或回滚只切换当前指针并写入审计事件；预览候选不可直接发布，必须走正式执行。</span>
          </div>
          <div class="version-list">
            <div v-for="version in selectedAsset?.versions || []" :key="version.version" class="version-row" :class="{ current: version.version === selectedAsset?.latest_version }">
              <div class="version-main">
                <strong class="mono">{{ version.version }}</strong>
                <span class="badge">{{ version.operation }}</span>
                <span class="badge" :class="{ pass: version.version === selectedAsset?.latest_version, warn: version.state === 'candidate' }">{{ versionStateLabel(version) }}</span>
                <span class="small muted">{{ version.created_at }}</span>
              </div>
              <div class="version-meta small muted">
                <span>父版本：{{ version.parent_version || '—' }}</span>
                <span class="mono">GLB：{{ shortHash(version.artifact_sha256 || version.source_sha256) }}</span>
              </div>
              <button v-if="versionCanActivate(version)" class="btn btn-sm" type="button" :disabled="Boolean(versionActionBusy)" @click="chooseVersionAction(version)">
                {{ versionActionLabel(version) }}
              </button>
              <span v-else-if="version.version === selectedAsset?.latest_version" class="small muted">当前生效</span>
              <span v-else class="small muted">{{ version.state === 'candidate' ? '需正式执行发布' : '不可切换' }}</span>
            </div>
          </div>
          <div v-if="versionConfirm" class="version-confirm">
            <div class="phase-banner warning">
              <Icon name="warning" :size="15" />
              <span>
                确认{{ versionConfirm.action === 'rollback' ? '回滚' : '提升' }}到 <strong class="mono">{{ versionConfirm.version.version }}</strong>？
                历史文件不会被覆盖，当前版本会切换为 {{ versionConfirm.version.version }} 并记录操作者、原因与时间。
              </span>
            </div>
            <div class="version-confirm-actions">
              <button class="btn btn-sm" type="button" :disabled="Boolean(versionActionBusy)" @click="versionConfirm = null">取消</button>
              <button class="btn btn-danger btn-sm" type="button" :disabled="Boolean(versionActionBusy)" @click="confirmVersionAction">
                {{ versionActionBusy ? '正在切换…' : (versionConfirm.action === 'rollback' ? '确认回滚' : '确认提升') }}
              </button>
            </div>
          </div>
          <div v-if="versionActionError" class="phase-banner danger"><Icon name="warning" :size="15" /><span>{{ versionActionError }}</span></div>
        </div>
        <div class="modal-actions">
          <button class="btn" type="button" :disabled="Boolean(versionActionBusy)" @click="closeVersionDialog">关闭</button>
        </div>
      </section>
    </div>

    <div v-if="batchDialogOpen" class="modal-backdrop" role="presentation" @click.self="closeBatchDialog">
      <section class="modal batch-import-modal" role="dialog" aria-modal="true" aria-labelledby="batch-import-title">
        <div class="modal-head">
          <span id="batch-import-title">批量导入 GLB</span>
          <button class="btn btn-ghost btn-icon btn-sm" type="button" aria-label="关闭批量导入详情" :disabled="batchBusy" @click="closeBatchDialog"><Icon name="close" :size="15" /></button>
        </div>
        <div class="modal-body">
          <div class="batch-progress-head">
            <span>当前进度</span>
            <span class="batch-progress-count mono">{{ batchDone }} / {{ batchTotal }}</span>
          </div>
          <div class="progress" :class="{ 'is-info': batchBusy }" role="progressbar" aria-label="批量导入进度" aria-valuemin="0" aria-valuemax="100" :aria-valuenow="batchPercent">
            <span :style="{ width: `${batchPercent}%` }" />
          </div>
          <div class="phase-banner" :class="batchSummaryBannerClass" role="status">
            <Icon :name="batchBusy ? 'info' : batchFailedCount ? 'warning' : 'check'" :size="15" />
            <span>{{ batchSummaryText }}</span>
          </div>
          <div v-if="batchIgnoredCount" class="phase-banner warning">
            <Icon name="warning" :size="15" />
            <span>已忽略 {{ batchIgnoredCount }} 个非 .glb 文件，仅上传 .glb 模型。</span>
          </div>
          <div v-if="batchRefreshError" class="phase-banner danger" role="alert">
            <Icon name="warning" :size="15" />
            <span>{{ batchRefreshError }}。成功项已保留在批量选择中，请稍后手动刷新资产库。</span>
          </div>
          <div v-if="batchItems.length || batchCollectionFailures.length" class="batch-import-list" aria-label="批量导入文件明细">
            <div v-for="item in batchItems" :key="item.key" class="batch-import-row" :class="item.status">
              <div class="batch-import-main">
                <div class="batch-import-name">{{ item.name }}</div>
                <div class="batch-import-meta">{{ item.relativePath }} · {{ kindLabel(item.kind) }} · {{ item.civilization || '未分类' }}</div>
              </div>
              <span class="badge" :class="batchStatusBadgeClass(item.status)">{{ batchStatusLabel(item.status) }}</span>
              <div class="batch-import-detail">{{ item.message }}<template v-if="item.assetId"> · {{ item.assetId }}</template></div>
            </div>
            <div v-for="(failure, index) in batchCollectionFailures" :key="`collection-${index}`" class="batch-import-row failed">
              <div class="batch-import-main">
                <div class="batch-import-name">{{ failure.path || '未命名路径' }}</div>
                <div class="batch-import-meta">拖放目录读取失败</div>
              </div>
              <span class="badge badge-danger">读取失败</span>
              <div class="batch-import-detail">{{ failure.message }}</div>
            </div>
          </div>
        </div>
        <div class="modal-actions">
          <button class="btn btn-primary" type="button" :disabled="batchBusy" @click="closeBatchDialog">{{ batchBusy ? '导入进行中…' : '关闭' }}</button>
        </div>
      </section>
    </div>

    <div v-if="importOpen" class="modal-backdrop" role="presentation" @click.self="closeImportDialog">
      <section class="modal import-modal" role="dialog" aria-modal="true" aria-label="导入资产">
        <div class="modal-head"><span>导入 GLB 资产</span><button class="btn btn-ghost btn-icon btn-sm" type="button" aria-label="关闭导入资产" :disabled="importBusy" @click="closeImportDialog"><Icon name="close" :size="15" /></button></div>
        <div class="modal-body">
          <div class="import-file-line"><div class="empty-icon small"><Icon name="cube" :size="22" /></div><div><div class="file-name">{{ pendingFile?.name }}</div><div class="small muted">{{ formatBytes(pendingFile?.size) }} · 原件只读保存，不覆盖</div></div></div>
          <div class="form-field"><label class="field-label" for="import-name">资产名称</label><input id="import-name" v-model="importForm.name" type="text" placeholder="例如：埃及剑士" :disabled="importBusy" /></div>
          <div class="import-form-grid">
            <div class="form-field"><label class="field-label" for="import-kind">资产类别 <span class="muted small">（请人工确认）</span></label><select id="import-kind" v-model="importForm.kind" :disabled="importBusy"><option v-for="opt in kindOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option></select></div>
            <div class="form-field"><label class="field-label" for="import-civ">所属文明</label><select id="import-civ" v-model="importForm.civilization" :disabled="importBusy"><option>未分类</option><option v-for="civ in CIVILIZATIONS" :key="civ">{{ civ }}</option></select></div>
          </div>
          <div class="import-form-grid">
            <div class="form-field"><label class="field-label" for="import-unit">兵种 / 用途（可选）</label><input id="import-unit" v-model="importForm.unit_type" type="text" placeholder="剑士 / 塔 / 装饰物" :disabled="importBusy" /></div>
            <div class="form-field"><label class="field-label" for="import-tags">标签（逗号分隔）</label><input id="import-tags" v-model="importForm.tags" type="text" placeholder="步兵, 罗马" :disabled="importBusy" /></div>
          </div>
          <div class="phase-banner info"><Icon name="info" :size="15" /><span>导入后会立即做真实 GLB 完整性、网格拓扑、法线/材质、边界与骨骼摘要检查；人形不会在这里偷偷绑骨。</span></div>
          <div v-if="importError" class="import-error" role="alert"><Icon name="warning" :size="15" /> {{ importError }}</div>
        </div>
        <div class="modal-actions"><button class="btn" type="button" :disabled="importBusy" @click="closeImportDialog">取消</button><button class="btn btn-primary" type="button" :disabled="importBusy" @click="confirmImport">{{ importBusy ? '检查并导入…' : '导入并检查' }}</button></div>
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
.library-actions { display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 8px; }
.library-heading h1 { margin: 0; font-size: 18px; letter-spacing: 0.01em; }
.library-heading .crumb { color: var(--text-muted); font-weight: 400; margin-left: 8px; }
.library-search-row { display: flex; align-items: center; gap: 8px; padding: 0 16px 12px; }
.filter-chip { height: 34px; padding: 0 12px; color: var(--text-secondary); }
.library-grid-wrap { flex: 1; min-height: 0; overflow: auto; padding: 0 14px 8px; }
.asset-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; align-content: start; }
.asset-card { position: relative; display: flex; flex-direction: column; min-width: 0; height: 194px; overflow: hidden; background: var(--surface-card); border: 1px solid var(--stroke-soft); border-radius: 7px; cursor: pointer; transition: border-color 0.14s ease, transform 0.14s ease, background 0.14s ease; }
.asset-card:hover { border-color: rgba(97, 234, 195, 0.4); background: var(--surface-card-hover); }
.asset-card.selected { border-color: var(--accent); box-shadow: 0 0 0 1px rgba(97, 234, 195, 0.18), 0 0 16px rgba(97, 234, 195, 0.08); }
.asset-card.batch-selected { background: linear-gradient(180deg, var(--accent-soft), var(--surface-card) 80%); }
.asset-thumb { flex: 1; min-height: 0; margin: 4px 3px 0; border-radius: 4px; overflow: hidden; background: var(--surface-viewer); }
.thumb-fallback { display: flex; width: 100%; height: 100%; align-items: center; justify-content: center; color: var(--text-muted); }
.asset-card-foot { padding: 5px 7px 7px; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.asset-name { font-size: 12.5px; font-weight: 600; text-align: center; }
.asset-kind { font-size: 10.5px; color: var(--text-muted); text-align: center; }
.asset-check { position: absolute; z-index: 4; top: 8px; left: 8px; width: 18px; height: 18px; display: inline-flex; align-items: center; justify-content: center; border-radius: 4px; border: 1px solid rgba(190, 205, 224, 0.6); background: var(--input-overlay); color: var(--on-accent); }
.asset-check.on { background: var(--accent); border-color: var(--accent); }
.asset-check.inline { position: static; width: 16px; height: 16px; }
.asset-type-icon { position: absolute; z-index: 4; top: 8px; right: 8px; width: 22px; height: 22px; border-radius: 5px; display: inline-flex; align-items: center; justify-content: center; background: var(--input-overlay); color: var(--text-secondary); }
.asset-list-table td { cursor: pointer; }
.asset-list-table tbody tr:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.table-name { display: block; max-width: 320px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.table-id { display: block; font-size: 10.5px; color: var(--text-muted); margin-top: 2px; }
.library-footer { display: flex; align-items: center; gap: 9px; height: 32px; padding: 0 16px; border-top: 1px solid var(--stroke-soft); color: var(--text-secondary); font-size: 11.5px; flex: none; }

.library-preview { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.preview-stage { flex: 1; min-height: 260px; margin: 8px 10px 0; border-radius: 6px; overflow: hidden; background: var(--surface-viewer); }
.preview-info { padding: 12px 14px 14px; overflow: auto; }
.preview-title-row { display: flex; align-items: center; gap: 8px; }
.preview-title-row h2 { margin: 0; font-size: 19px; line-height: 1.25; }
.preview-subtitle { margin: 3px 0 13px; color: var(--text-muted); font-size: 11px; }
.preview-kv { grid-template-columns: 86px minmax(0, 1fr); row-gap: 8px; }
.preview-tags { display: flex; gap: 5px; flex-wrap: wrap; margin-top: 12px; }
.preview-enter { margin-top: 14px; }
.preview-version-btn { margin-top: 7px; justify-content: center; }
.preview-empty { min-height: 100%; }
.version-modal { width: min(760px, calc(100vw - 24px)); max-height: min(82vh, 760px); }
.version-dialog-body { display: flex; flex-direction: column; gap: 12px; overflow: auto; }
.version-list { display: flex; flex-direction: column; gap: 8px; }
.version-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 5px 12px; align-items: center; padding: 10px 12px; border: 1px solid var(--stroke-soft); border-radius: 7px; background: var(--surface-card); }
.version-row.current { border-color: rgba(97, 234, 195, 0.45); background: var(--surface-card-hover); }
.version-main { display: flex; flex-wrap: wrap; gap: 7px; align-items: center; min-width: 0; }
.version-meta { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: 4px 14px; }
.version-row > .btn, .version-row > .small { grid-column: 2; grid-row: 1; }
.version-confirm { display: flex; flex-direction: column; gap: 8px; padding-top: 4px; }
.version-confirm-actions { display: flex; justify-content: flex-end; gap: 8px; }

.batch-import-modal { width: min(680px, calc(100vw - 24px)); max-height: min(86vh, 760px); }
.batch-progress-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; color: var(--text-secondary); font-size: 12.5px; }
.batch-progress-count { color: var(--text); font-size: 13px; font-weight: 650; }
.batch-import-list { display: flex; flex-direction: column; gap: 7px; max-height: 330px; overflow: auto; padding-right: 2px; }
.batch-import-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 4px 12px; padding: 9px 11px; border: 1px solid var(--stroke-soft); border-radius: 7px; background: var(--surface-card); }
.batch-import-row.uploading { border-color: rgba(109, 184, 255, 0.35); background: var(--surface-card-hover); }
.batch-import-row.success { border-color: rgba(97, 234, 195, 0.35); }
.batch-import-row.failed { border-color: rgba(255, 137, 139, 0.4); }
.batch-import-main { min-width: 0; }
.batch-import-name { font-size: 12.5px; font-weight: 600; word-break: break-all; }
.batch-import-meta { margin-top: 2px; color: var(--text-muted); font-size: 11px; line-height: 1.4; word-break: break-all; }
.batch-import-detail { grid-column: 1 / -1; color: var(--text-secondary); font-size: 11.5px; line-height: 1.45; word-break: break-word; }
.batch-import-row.failed .batch-import-detail { color: var(--danger); }
.phase-banner.warning { border-color: rgba(255, 196, 77, 0.32); color: var(--warning); }
.phase-banner.danger { border-color: rgba(255, 137, 139, 0.4); background: rgba(255, 137, 139, 0.08); color: var(--danger); }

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
  .library-page { grid-template-columns: minmax(0, 1fr); height: auto; min-height: 0; padding: 8px; overflow-x: hidden; }
  .library-tree { max-height: 220px; }
  .library-center { min-height: 360px; }
  .library-preview { display: flex; min-height: 460px; }
  .library-top { flex-wrap: wrap; padding: 10px; }
  .library-actions { width: 100%; justify-content: flex-start; }
  .library-search-row { flex-wrap: wrap; padding: 0 10px 10px; }
  .asset-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
  .library-grid-wrap { padding: 0 10px 8px; }
  .library-footer { height: auto; min-height: 32px; flex-wrap: wrap; padding: 6px 10px; }
  .import-form-grid { grid-template-columns: 1fr; }
  .batch-import-row { grid-template-columns: minmax(0, 1fr) auto; }
  .preview-stage { min-height: 280px; }
}
</style>
