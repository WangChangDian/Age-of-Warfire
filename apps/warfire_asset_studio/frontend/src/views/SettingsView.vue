<script setup lang="ts">
import TermHelp from '../components/TermHelp.vue'
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../components/Icon.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { ApiError, apiRequest } from '../api'
import { loadEnvironment, pushToast, saveSetting, setStatusLeft, store } from '../store'
import { useTabGuard } from '../tabGuards'
import type { EnvironmentTool } from '../types'
import { formatTime } from '../utils'

const router = useRouter()
type Section = 'general' | 'services' | 'tools' | 'render' | 'cache' | 'shortcuts'
type ToolTone = 'pass' | 'warn' | 'muted'
type EnvironmentToolWithDiagnostics = EnvironmentTool & { reason_code?: string }
type ToolStatusPresentation = { label: string; tone: ToolTone; icon: string }

const TOOL_REASON_STATUS: Record<string, ToolStatusPresentation> = {
  home_missing: { label: '未安装/未配置', tone: 'muted', icon: 'minus' },
  manifest_missing: { label: '缺少工具清单', tone: 'warn', icon: 'warning' },
  manifest_invalid: { label: '清单无效', tone: 'warn', icon: 'warning' },
  entrypoint_missing: { label: '入口异常', tone: 'warn', icon: 'warning' },
  entrypoint_not_executable: { label: '入口异常', tone: 'warn', icon: 'warning' },
  not_executable: { label: '入口异常', tone: 'warn', icon: 'warning' },
  weights_missing: { label: '缺少模型权重文件', tone: 'warn', icon: 'warning' },
  license_missing: { label: '缺少许可信息', tone: 'warn', icon: 'warning' },
  policy_blocked: { label: '本机禁用', tone: 'muted', icon: 'minus' },
}
const PENDING_TOOL_STATUS: ToolStatusPresentation = { label: '检测中', tone: 'muted', icon: 'minus' }
const OPTIONAL_TOOL_WEIGHT_HELP = '可选工具缺失不阻塞本地模板路线；不会自动安装或下载。模型权重仅指可选 UniRig 工具自己的推理 checkpoint/参数文件，不等于动作库，也不等于 GLB 的蒙皮 vertex weights。'
const WEIGHTS_MISSING_HELP = '缺少的是可选 UniRig 工具自己的推理 checkpoint/参数文件，不是动作库，也不是 GLB 的蒙皮 vertex weights。'

const activeSection = ref<Section>('tools')
const environmentBusy = ref(false)
const providerCaps = ref<any>(null)
const saving = ref(false)
const toolConfig = ref<{ overrides: Record<string, string>; effective: Record<string, string>; sources: Record<string, string> } | null>(null)
const toolConfigOpen = ref(false)
const toolConfigTarget = ref<{ id: string; key: string; name: string; kind: 'executable' | 'manifest' } | null>(null)
const toolPathInput = ref('')
const toolPathConfirm = ref(false)
const toolPathSaving = ref(false)
const toolPathError = ref('')
const settingsBaseline = ref('')

function settingsFingerprint(): string {
  return JSON.stringify({ renderDefaults: store.renderDefaults, preprocessDefaults: store.preprocessDefaults })
}

const settingsDirty = computed(() => Boolean(settingsBaseline.value) && settingsFingerprint() !== settingsBaseline.value)

const sections: Array<{ id: Section; label: string; icon: string }> = [
  { id: 'general', label: '通用设置', icon: 'settings' },
  { id: 'services', label: '模型服务', icon: 'layers' },
  { id: 'tools', label: '工具环境', icon: 'terminal' },
  { id: 'render', label: '渲染默认值', icon: 'sliders' },
  { id: 'cache', label: '性能与缓存', icon: 'database' },
  { id: 'shortcuts', label: '快捷键', icon: 'keyboard' },
]

const sectionTitle = computed(() => ({
  general: '通用设置', services: '模型服务', tools: '工具环境', render: '渲染默认值', cache: '性能与缓存', shortcuts: '快捷键',
}[activeSection.value]))

const env = computed(() => store.environment)
const platformLabel = computed(() => {
  const p = env.value?.platform
  if (!p) return '本机 · 检测中'
  const system = p.system === 'Darwin' ? 'macOS' : p.system
  const arch = p.machine === 'arm64' ? 'Apple Silicon' : p.machine
  return `${system} · ${arch}`
})
const unirig = computed(() => env.value?.optional_tools.find((x) => x.id === 'unirig'))
const kimodo = computed(() => env.value?.optional_tools.find((x) => x.id === 'kimodo'))
const fallbackText = computed(() => env.value?.fallback_summary || 'UniRig 不可用，已选用标准骨架与自动权重。')

function toolStatus(tool: EnvironmentToolWithDiagnostics): ToolStatusPresentation {
  if (tool.ready) return { label: '就绪', tone: 'pass', icon: 'check' }
  if (tool.reason_code && TOOL_REASON_STATUS[tool.reason_code]) return TOOL_REASON_STATUS[tool.reason_code]
  if (tool.status === 'blocked') return { label: '已阻断', tone: 'muted', icon: 'warning' }
  return { label: '未配置', tone: 'muted', icon: 'minus' }
}

function toolStatusLabel(tool: EnvironmentToolWithDiagnostics): string {
  return toolStatus(tool).label
}

function toolStatusClass(tool: EnvironmentToolWithDiagnostics): ToolTone {
  return toolStatus(tool).tone
}

function toolStatusIcon(tool: EnvironmentToolWithDiagnostics): string {
  return toolStatus(tool).icon
}

function toolStatusTitle(tool: EnvironmentToolWithDiagnostics): string {
  const status = toolStatus(tool)
  const reason = tool.reason?.trim()
  const base = reason ? `${status.label}：${reason}` : status.label
  return tool.reason_code === 'weights_missing' ? `${base}。${WEIGHTS_MISSING_HELP}` : base
}

function toolBadgeClass(tone: ToolTone): string {
  if (tone === 'pass') return 'badge-accent'
  if (tone === 'warn') return 'badge-warning'
  return 'badge-muted'
}

const unirigStatus = computed(() => (unirig.value ? toolStatus(unirig.value) : PENDING_TOOL_STATUS))
const kimodoStatus = computed(() => (kimodo.value ? toolStatus(kimodo.value) : PENDING_TOOL_STATUS))
const unirigBadgeClass = computed(() => toolBadgeClass(unirigStatus.value.tone))
const kimodoBadgeClass = computed(() => toolBadgeClass(kimodoStatus.value.tone))
const unirigStatusTitle = computed(() => (unirig.value ? toolStatusTitle(unirig.value) : '等待环境检测结果'))
const kimodoStatusTitle = computed(() => (kimodo.value ? toolStatusTitle(kimodo.value) : '等待环境检测结果'))

function optionalServiceDetail(tool: EnvironmentTool | undefined, readyText: string, pendingText: string): string {
  if (!tool) return pendingText
  if (tool.reason?.trim()) return tool.reason.trim()
  if (tool.ready) return readyText
  return tool.fallback || pendingText
}

function toolIcon(tool: EnvironmentTool): string {
  if (tool.id === 'blender') return 'render'
  if (tool.id === 'python') return 'model'
  if (tool.id === 'godot') return 'cube'
  if (tool.id === 'unirig') return 'bone'
  if (tool.id === 'kimodo') return 'animation'
  return 'ai'
}

function selectSection(id: Section): void {
  activeSection.value = id
}

async function loadProviderCaps(raiseOnError = false): Promise<void> {
  try {
    providerCaps.value = await apiRequest('/api/generation/providers')
  } catch (error) {
    providerCaps.value = null
    if (raiseOnError) throw error
  }
}

async function loadToolConfig(raiseOnError = false): Promise<void> {
  try {
    toolConfig.value = await apiRequest('/api/tools/config')
  } catch (error) {
    toolConfig.value = null
    if (raiseOnError) throw error
  }
}

async function recheck(): Promise<void> {
  if (environmentBusy.value) return
  environmentBusy.value = true
  try {
    // Every sub-probe must succeed before reporting a refreshed environment;
    // previously provider/tool-config failures were swallowed and still
    // produced a success toast.
    await Promise.all([loadEnvironment(), loadProviderCaps(true), loadToolConfig(true)])
    if (env.value?.offline_ready) pushToast('核心工具已就绪，可继续制作', 'success')
    else pushToast('检测完成，核心工具仍需配置。请查看标有“已阻断”的项目。', 'warning')
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error')
  } finally {
    environmentBusy.value = false
  }
}

function toolConfigureReason(tool: EnvironmentTool): string {
  if (tool.id === 'python') return 'Python 使用后端运行环境，界面不提供切换入口'
  if (tool.id === 'trellis2') return '成本约束下不在本机安装；模型服务页只展示本地模拟与显式闸门信息'
  return '该工具不提供界面路径覆盖'
}

function toolConfigKey(toolId: string): string {
  return ({ blender: 'blender_path', godot: 'godot_path', unirig: 'unirig_manifest', kimodo: 'kimodo_manifest' } as Record<string, string>)[toolId] || ''
}

function currentToolPath(key: string): string {
  return String(toolConfig.value?.effective?.[key] || '')
}

function currentToolSource(key: string): string {
  return toolConfig.value?.sources?.[key] === 'workspace_override' ? '工作区覆盖' : '环境变量/自动发现'
}

function openToolConfig(tool: EnvironmentTool): void {
  const key = toolConfigKey(tool.id)
  if (!key) return
  toolConfigTarget.value = {
    id: tool.id,
    key,
    name: tool.name,
    kind: key.endsWith('_manifest') ? 'manifest' : 'executable',
  }
  toolPathInput.value = String(toolConfig.value?.overrides?.[key] || toolConfig.value?.effective?.[key] || '')
  toolPathConfirm.value = false
  toolPathError.value = ''
  toolConfigOpen.value = true
}

async function saveToolConfig(): Promise<void> {
  const target = toolConfigTarget.value
  if (!target || toolPathSaving.value) return
  if (!toolPathConfirm.value) {
    toolPathError.value = '请先勾选确认，路径覆盖只影响后续任务。'
    return
  }
  toolPathSaving.value = true
  toolPathError.value = ''
  try {
    const response = await apiRequest<{ config: typeof toolConfig.value; environment: typeof store.environment }>('/api/tools/config', {
      method: 'PUT',
      body: { [target.key]: toolPathInput.value.trim() || null, confirm: true },
    })
    toolConfig.value = response.config
    if (response.environment) store.environment = response.environment
    pushToast(`${target.name} 路径已保存；后续任务将使用新设置，工具文件未被修改`, 'success')
    toolConfigOpen.value = false
  } catch (error) {
    toolPathError.value = error instanceof ApiError ? error.message : error instanceof Error ? error.message : String(error)
  } finally {
    toolPathSaving.value = false
  }
}

async function saveAll(): Promise<boolean> {
  saving.value = true
  try {
    await Promise.all([
      saveSetting('theme', store.theme),
      saveSetting('render_defaults', { ...store.renderDefaults }),
      saveSetting('preprocess_defaults', { ...store.preprocessDefaults }),
    ])
    settingsBaseline.value = settingsFingerprint()
    pushToast('设置已保存到本地 SQLite；只影响后续任务', 'success')
    return true
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error')
    return false
  } finally {
    saving.value = false
  }
}

function discardSettingsChanges(): void {
  if (!settingsBaseline.value) return
  try {
    const baseline = JSON.parse(settingsBaseline.value)
    store.renderDefaults = { ...(baseline.renderDefaults || {}) }
    store.preprocessDefaults = { ...(baseline.preprocessDefaults || {}) }
  } catch {
    // Ignore an invalid baseline and keep the live draft intact.
  }
}

async function resetDefaults(): Promise<void> {
  store.renderDefaults = { projection: 'orthographic', directions: 8, fps: 12, frameSize: '128x128', transparent: true, autoCrop: true, unifiedAnchor: true }
  store.preprocessDefaults = { autoGround: true, normalizeSize: true, targetHeight: 1.8, correctOrientation: false }
  await saveAll()
}

function changeTheme(value: boolean): void {
  saveSetting('theme', value ? 'light' : 'dark').catch((error) => pushToast(String(error), 'error'))
}

onMounted(async () => {
  await Promise.all([
    store.environment ? Promise.resolve() : loadEnvironment().catch(() => undefined),
    loadProviderCaps(),
    loadToolConfig(),
  ])
  setStatusLeft(`系统设置 · ${sectionTitle.value}`)
})

watch(() => store.booted, (booted) => {
  if (booted) settingsBaseline.value = settingsFingerprint()
}, { immediate: true })

useTabGuard({
  key: 'settings',
  path: '/settings',
  label: '渲染与预处理默认值',
  dirty: settingsDirty,
  save: saveAll,
  discard: discardSettingsChanges,
})
</script>

<template>
  <div class="page settings-page">
    <aside class="settings-nav panel">
      <div class="settings-nav-title">系统设置</div>
      <button v-for="item in sections" :key="item.id" class="settings-nav-item" :class="{ active: activeSection === item.id }" type="button" @click="selectSection(item.id)">
        <Icon :name="item.icon" :size="18" /><span>{{ item.label }}</span>
      </button>
    </aside>

    <section class="settings-main panel">
      <div class="settings-main-head">
        <div><h1>{{ sectionTitle }}</h1></div>
        <div class="row"><button class="btn" type="button" @click="router.push('/tasks')"><Icon name="list" :size="15" /> 打开日志</button><button class="btn btn-primary" type="button" :disabled="environmentBusy" @click="recheck"><Icon name="refresh" :size="15" /> {{ environmentBusy ? '检测中…' : '重新检测' }}</button></div>
      </div>

      <div v-if="activeSection === 'tools'" class="settings-body" tabindex="0" role="region" :aria-label="`${sectionTitle}内容`">
        <div class="platform-banner"><div class="platform-icon"><Icon name="model" :size="18" /></div><b>本机</b><span>{{ platformLabel }}</span><span class="spacer" /><span class="status-pill" :class="env?.offline_ready ? 'pass' : 'warn'"><i class="dot" /> {{ !env ? '检查中' : env.offline_ready ? '核心工具就绪' : '核心工具未就绪' }}</span></div>

        <div v-if="env && !env.offline_ready" class="phase-banner warning">
          <span>仍可导入和查看模型。要加工和验证成品，请先配置 {{ env.core_tools.filter(t => !t.ready).map(t => t.name).join('、') }}，再点“重新检测”。</span>
        </div>
        <div class="settings-section-title">核心工具</div>
        <div class="tool-table">
          <div class="tool-row tool-head"><span>工具</span><span>版本</span><span>状态</span><span>操作</span></div>
          <div v-for="tool in env?.core_tools ?? []" :key="tool.id" class="tool-row">
            <div class="tool-name-cell"><span class="tool-glyph"><Icon :name="toolIcon(tool)" :size="22" /></span><div><b><TermHelp :term="tool.name" /></b><small>{{ tool.role }}</small></div></div>
            <span class="mono tool-version">{{ tool.version || '—' }}</span>
            <span class="status-pill" :class="toolStatusClass(tool)" :title="toolStatusTitle(tool)"><i class="dot" /> {{ toolStatusLabel(tool) }}<span v-if="tool.reason" class="tool-reason ellipsis" :title="tool.reason"> · {{ tool.reason }}</span></span>
            <button v-if="toolConfigKey(tool.id)" class="btn btn-sm tool-configure" type="button" :title="`配置 ${tool.name} 路径；保存前需确认，不会修改工具文件`" @click="openToolConfig(tool)"><Icon name="settings" :size="14" /> 配置路径</button>
            <button v-else class="btn btn-sm tool-configure" type="button" disabled :title="toolConfigureReason(tool)"><Icon name="settings" :size="14" /> 配置（未开放）</button>
          </div>
          <div v-if="!env" class="tool-loading"><span class="spinner" />正在读取本地环境探针…</div>
        </div>

        <div class="settings-section-title optional-title">可选工具 <span v-if="env" class="optional-count">共 {{ env.optional_tools.length }} 项</span><span class="help-dot" :title="OPTIONAL_TOOL_WEIGHT_HELP">?</span></div>
        <div class="tool-table optional-table">
          <div class="tool-row tool-head"><span>工具</span><span>状态</span><span>操作</span></div>
          <div v-for="tool in env?.optional_tools ?? []" :key="tool.id" class="tool-row">
            <div class="tool-name-cell"><span class="tool-glyph optional"><Icon :name="toolIcon(tool)" :size="21" /></span><div><b><TermHelp :term="tool.name" /></b><small>{{ tool.role }}</small></div></div>
            <span class="status-pill" :class="toolStatusClass(tool)" :title="toolStatusTitle(tool)"><Icon :name="toolStatusIcon(tool)" :size="15" /> {{ toolStatusLabel(tool) }}<span v-if="tool.reason" class="tool-reason ellipsis" :title="tool.reason"> · {{ tool.reason }}</span></span>
            <button v-if="toolConfigKey(tool.id)" class="btn btn-sm tool-configure" type="button" :title="`配置 ${tool.name} 元数据清单；不会下载权重`" @click="openToolConfig(tool)"><Icon name="settings" :size="14" /> 配置清单</button>
            <button v-else class="btn btn-sm tool-configure" type="button" disabled :title="toolConfigureReason(tool)"><Icon name="folder" :size="14" /> 本机禁用</button>
          </div>
        </div>

        <div class="fallback-banner" :class="{ ok: unirig?.ready }"><Icon :name="unirig?.ready ? 'check' : 'warning'" :size="16" /><span>{{ fallbackText }}</span></div>

        <div class="settings-lower-row"><button class="btn btn-ghost" type="button" @click="activeSection = 'services'">配置示例 <Icon name="arrowRight" :size="14" /></button><span class="spacer" /><span class="small muted">最后检测：{{ formatTime(env?.checked_at) }} · 只读探针，无安装/下载</span></div>
        <div class="settings-footer"><button class="btn" type="button" :disabled="saving" @click="resetDefaults">恢复默认</button><button class="btn btn-primary btn-lg" type="button" :disabled="saving" @click="saveAll">{{ saving ? '保存中…' : '保存设置' }}</button></div>
      </div>

      <div v-else-if="activeSection === 'general'" class="settings-body functional-body" tabindex="0" role="region" :aria-label="`${sectionTitle}内容`">
        <div class="settings-section-title">界面与工作区</div>
        <div class="setting-card"><div><b>浅色主题</b><small>默认深色；只改变界面主题，不改变资产材质、阵营色或导出色彩。</small></div><ToggleSwitch :model-value="store.theme === 'light'" @update:model-value="changeTheme" /></div>
        <div class="setting-card read-only-card"><div><b>本地工作区</b><small>{{ env?.workspace || store.settings.workspace || '由本地后端管理' }}</small></div><span class="badge">SQLite</span></div>
        <div class="setting-card read-only-card"><div><b>应用版本</b><small>Warfire Asset Studio V1.0 · 本地工作台（功能状态以当前可用入口与验收结果为准）</small></div><span class="badge badge-accent">V1.0</span></div>
        <div class="settings-footer"><button class="btn btn-primary" type="button" :disabled="saving" @click="saveAll">保存设置</button></div>
      </div>

      <div v-else-if="activeSection === 'services'" class="settings-body functional-body" tabindex="0" role="region" :aria-label="`${sectionTitle}内容`">
        <div class="phase-banner warning"><Icon name="warning" :size="16" /><span>真实调用默认关闭：只有用户主动发起的静态模型生成才可能出现费用。开发、自动测试与普通使用均走本地模拟，不发网、不上传图片、不产生费用。</span></div>
        <div class="setting-card"><div><b>模型服务闸门</b><small>默认模式 {{ providerCaps?.default_mode === 'live' ? 'live' : 'simulated' }} · 自动重提 {{ providerCaps?.auto_resubmit ? '开' : '关' }} · 真实调用需环境变量 {{ providerCaps?.live_gate_env || 'WAS_ALLOW_PAID_GENERATION' }}=1 且用户当次确认</small></div><span class="badge badge-accent">默认模拟</span></div>
        <div class="service-list">
          <div v-for="provider in providerCaps?.providers || []" :key="provider.id" class="service-row">
            <b>{{ provider.label }} <span class="mono muted small">{{ provider.id }}</span></b>
            <span class="badge" :class="provider.live_available ? 'badge-warning' : ''">{{ provider.live_available ? '可进入真实确认' : '仅本地模拟' }}</span>
            <small>{{ provider.note || provider.live_block_reason }}<template v-if="provider.credential_presence"> · 凭据：{{ Object.entries(provider.credential_presence).map(([k, v]) => `${k}=${v ? '已配置（不显示值）' : '未配置'}`).join('，') }}</template></small>
          </div>
          <div class="service-row"><b>UniRig（可选免费绑定）</b><span class="badge" :class="unirigBadgeClass" :title="unirigStatusTitle">{{ unirigStatus.label }}</span><small>{{ optionalServiceDetail(unirig, 'UniRig 已就绪；仍建议人工复核绑定质量。', '等待环境检测结果；未安装时可继续使用标准模板 + Blender 自动权重。') }}</small></div>
          <div class="service-row"><b>Kimodo（可选本地动作）</b><span class="badge" :class="kimodoBadgeClass" :title="kimodoStatusTitle">{{ kimodoStatus.label }}</span><small>{{ optionalServiceDetail(kimodo, 'Kimodo 已就绪；不自动调用云端。', '等待环境检测结果；不阻塞本地动作库与 Blender 适配。') }}</small></div>
        </div>
        <div class="settings-footer"><button class="btn btn-primary" type="button" @click="saveAll">保存设置</button></div>
      </div>

      <div v-else-if="activeSection === 'render'" class="settings-body functional-body" tabindex="0" role="region" :aria-label="`${sectionTitle}内容`">
        <div class="settings-section-title">默认渲染参数（实际进入渲染任务的字段）</div>
        <div class="form-row"><label>投影方式</label><select v-model="store.renderDefaults.projection" disabled title="当前渲染管线固定正交投影"><option value="orthographic">正交（固定规范）</option></select></div>
        <div class="form-row"><label>方向</label><select v-model.number="store.renderDefaults.directions" disabled title="当前渲染管线固定 8 方向，静态资产自动为 1 方向"><option :value="8">8 方向（固定规范）</option></select></div>
        <div class="form-row"><label><TermHelp term="帧率" /></label><select v-model.number="store.renderDefaults.fps"><option :value="12">12 FPS</option></select></div>
        <div class="form-row"><label>尺寸</label><select v-model="store.renderDefaults.frameSize"><option value="128x128">128 × 128</option><option value="256x256">256 × 256</option></select></div>
        <div class="form-row"><label>透明背景</label><ToggleSwitch v-model="store.renderDefaults.transparent" disabled title="当前图集管线固定输出透明背景" /></div>
        <div class="settings-footer"><button class="btn btn-primary" type="button" :disabled="saving" @click="saveAll">保存设置</button></div>
      </div>

      <div v-else-if="activeSection === 'cache'" class="settings-body functional-body" tabindex="0" role="region" :aria-label="`${sectionTitle}内容`">
        <div class="settings-section-title">性能与缓存</div>
        <div class="setting-card read-only-card"><div><b>执行模式</b><small>本地单进程编排，耗时 Blender/Godot 任务使用隔离子进程；默认单重任务，避免抢占本机资源。</small></div><span class="badge badge-accent">单并发</span></div>
        <div class="setting-card read-only-card"><div><b>任务与缓存键</b><small>输入文件 SHA-256 + 操作参数 + 模板版本 + 工具链签名；缓存命中不会重新付费或重复发布。</small></div><span class="badge">内容哈希</span></div>
        <div class="setting-card read-only-card"><div><b>数据存储</b><small>SQLite 文件位于工作区；原件只读，失败任务输出隔离在 jobs/ 下，不覆盖 published/。</small></div><span class="badge">本机</span></div>
        <div class="settings-footer"><button class="btn btn-primary" type="button" @click="saveAll">保存设置</button></div>
      </div>

      <div v-else class="settings-body functional-body" tabindex="0" role="region" :aria-label="`${sectionTitle}内容`">
        <div class="settings-section-title">快捷键</div>
        <div class="shortcut-grid">
          <div><kbd>⌘ / Ctrl + S</kbd><span>不触发全局保存；请使用页面内“保存设置”按钮</span></div>
          <div><kbd>?</kbd><span>非输入状态打开帮助与快捷键</span></div>
          <div><kbd>F</kbd><span>聚焦当前视口；页面有搜索框时优先聚焦搜索</span></div>
          <div><kbd>Space</kbd><span>动画页播放 / 暂停（焦点不在输入框或按钮时）</span></div>
          <div><kbd>Esc</kbd><span>关闭弹窗或提示，并恢复原焦点</span></div>
          <div><kbd>Tab</kbd><span>在控件间移动；弹窗内循环焦点</span></div>
        </div>
        <div class="settings-footer"><button class="btn btn-primary" type="button" @click="saveAll">保存设置</button></div>
      </div>
    </section>

    <div v-if="toolConfigOpen && toolConfigTarget" class="modal-backdrop" role="presentation" @click.self="!toolPathSaving && (toolConfigOpen = false)">
      <section class="modal tool-config-modal" role="dialog" aria-modal="true" aria-labelledby="tool-config-title">
        <div class="modal-head">
          <span id="tool-config-title">配置 {{ toolConfigTarget.name }} {{ toolConfigTarget.kind === 'manifest' ? '元数据清单' : '可执行文件路径' }}</span>
          <button class="btn btn-ghost btn-icon btn-sm" type="button" :disabled="toolPathSaving" aria-label="关闭工具路径配置" @click="toolConfigOpen = false"><Icon name="close" :size="15" /></button>
        </div>
        <div class="modal-body">
          <div class="phase-banner info compact-banner">
            <Icon name="info" :size="14" /><span>这里只保存本工作区的路径覆盖，不安装、不复制、不修改工具文件。保存后仅影响后续任务；清空输入框可恢复环境变量/自动发现。</span>
          </div>
          <div class="form-field">
            <label class="field-label" for="tool-path-input">绝对路径</label>
            <input id="tool-path-input" v-model="toolPathInput" type="text" :placeholder="toolConfigTarget.kind === 'manifest' ? '/Users/.../was-tool.json' : '/Applications/.../可执行文件'" :disabled="toolPathSaving" />
          </div>
          <dl class="tool-config-current">
            <dt>当前生效路径</dt><dd class="mono">{{ currentToolPath(toolConfigTarget.key) || '—' }}</dd>
            <dt>来源</dt><dd>{{ currentToolSource(toolConfigTarget.key) }}</dd>
          </dl>
          <div v-if="toolPathError" class="phase-banner error compact-banner" role="alert"><Icon name="warning" :size="14" /><span>{{ toolPathError }}</span></div>
          <label class="tool-config-confirm"><input v-model="toolPathConfirm" type="checkbox" :disabled="toolPathSaving" /> 我确认将后续任务的 {{ toolConfigTarget.name }} 路径切换到上述设置；本操作不会安装或修改工具文件</label>
        </div>
        <div class="modal-actions">
          <button class="btn" type="button" :disabled="toolPathSaving" @click="toolConfigOpen = false">取消</button>
          <button class="btn btn-primary" type="button" :disabled="toolPathSaving || !toolPathConfirm" @click="saveToolConfig">{{ toolPathSaving ? '保存并重新检测…' : '保存并重新检测' }}</button>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.settings-page { display: grid; grid-template-columns: 218px minmax(0, 1fr); gap: 12px; height: calc(100vh - 108px); min-height: 570px; padding: 0 14px 14px 0; }
.settings-nav { border-radius: 0 0 8px 8px; padding: 18px 10px; display: flex; flex-direction: column; gap: 4px; min-height: 0; }
.settings-nav-title { font-size: 18px; font-weight: 700; padding: 0 10px 17px; }
.settings-nav-item { display: flex; align-items: center; gap: 11px; height: 42px; padding: 0 13px; border-radius: 6px; border: 1px solid transparent; background: transparent; color: var(--text-secondary); text-align: left; font-size: 13px; }
.settings-nav-item:hover { background: var(--raised); color: var(--text); }
.settings-nav-item.active { background: var(--selection); color: var(--accent); border-color: rgba(97, 234, 195, 0.25); font-weight: 650; }
.settings-main { border-radius: 0 0 8px 8px; display: flex; flex-direction: column; min-width: 0; min-height: 0; overflow: hidden; }
.settings-main-head { height: 66px; flex: none; display: flex; align-items: center; justify-content: space-between; padding: 0 20px; border-bottom: 1px solid var(--stroke-soft); }
.settings-main-head h1 { margin: 0; font-size: 25px; letter-spacing: -0.01em; }
.settings-body { flex: 1; min-height: 0; overflow-y: auto; overflow-x: hidden; padding: 15px 22px 0; display: flex; flex-direction: column; gap: 11px; overscroll-behavior: contain; scrollbar-gutter: stable; scrollbar-width: thin; scrollbar-color: var(--scrollbar-thumb) transparent; }
.settings-body > * { flex: 0 0 auto; }
.settings-body:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.settings-body::-webkit-scrollbar { width: 10px; }
.settings-body::-webkit-scrollbar-track { background: color-mix(in srgb, var(--raised) 55%, transparent); border-radius: 8px; }
.settings-body::-webkit-scrollbar-thumb { min-height: 40px; border: 2px solid var(--panel); border-radius: 8px; background: var(--scrollbar-thumb); background: color-mix(in srgb, var(--text-muted) 72%, transparent); }
.settings-body::-webkit-scrollbar-thumb:hover { background: var(--scrollbar-thumb-hover); background: color-mix(in srgb, var(--text-secondary) 86%, transparent); }
.functional-body { gap: 14px; }
.platform-banner { display: flex; align-items: center; gap: 10px; min-height: 43px; padding: 0 13px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); font-size: 13px; }
.platform-banner .spacer { flex: 1; }
.platform-icon { width: 27px; height: 27px; display: inline-flex; align-items: center; justify-content: center; border-radius: 6px; color: var(--accent); background: var(--accent-soft); }
.platform-banner b { font-weight: 500; }
.settings-section-title { display: flex; align-items: center; gap: 6px; margin-top: 2px; color: var(--text); font-size: 17px; font-weight: 650; }
.optional-title { margin-top: 5px; font-size: 16px; flex-wrap: wrap; }
.optional-count { display: inline-flex; align-items: center; height: 21px; padding: 0 8px; border: 1px solid var(--stroke-soft); border-radius: 999px; background: var(--raised); color: var(--text-secondary); font-size: 11px; font-weight: 600; white-space: nowrap; }
.tool-table { border: 1px solid var(--stroke-soft); border-radius: 6px; overflow: hidden; background: var(--surface-table); }
.tool-row { display: grid; grid-template-columns: minmax(220px, 1.4fr) minmax(86px, .7fr) minmax(150px, 1.1fr) 90px; align-items: center; min-height: 55px; padding: 0 13px; border-bottom: 1px solid var(--stroke-soft); gap: 10px; }
.tool-row:last-child { border-bottom: 0; }
.optional-table .tool-row { grid-template-columns: minmax(220px, 1.3fr) minmax(190px, 1.6fr) 106px; }
.tool-head { min-height: 33px; color: var(--text-secondary); font-size: 12px; background: var(--surface-header-row); }
.tool-name-cell { display: flex; align-items: center; gap: 11px; min-width: 0; }
.tool-name-cell > div { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.tool-name-cell b { font-size: 13.5px; font-weight: 600; }
.tool-name-cell small { color: var(--text-muted); font-size: 11px; }
.tool-glyph { width: 33px; height: 33px; display: inline-flex; align-items: center; justify-content: center; border-radius: 6px; color: var(--warning); background: var(--surface-tool-glyph); flex: none; }
.tool-glyph.optional { color: var(--info); }
.tool-version { font-size: 13px; color: var(--text); }
.tool-row .status-pill { min-width: 0; max-width: 100%; overflow: hidden; }
.tool-reason { color: var(--text-muted); font-size: 11px; font-weight: 400; max-width: 190px; min-width: 0; flex: 0 1 auto; }
.tool-configure { justify-self: end; min-width: 72px; }
.tool-config-modal { width: min(600px, calc(100vw - 24px)); }
.tool-config-current { display: grid; grid-template-columns: 110px minmax(0, 1fr); gap: 6px 10px; margin: 10px 0 12px; padding: 10px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); font-size: 12px; }
.tool-config-current dt { color: var(--text-muted); }
.tool-config-current dd { margin: 0; overflow-wrap: anywhere; }
.tool-config-confirm { display: flex; align-items: flex-start; gap: 8px; color: var(--warning); font-size: 12px; line-height: 1.55; }
.tool-loading { display: flex; align-items: center; justify-content: center; gap: 8px; height: 110px; color: var(--text-secondary); font-size: 12px; }
.fallback-banner { display: flex; align-items: center; gap: 9px; min-height: 37px; margin-top: 5px; padding: 0 12px; border: 1px solid rgba(255, 196, 77, 0.38); border-radius: 5px; background: rgba(255, 196, 77, 0.08); color: var(--warning); font-size: 12px; }
.fallback-banner.ok { border-color: rgba(97, 234, 195, 0.3); color: var(--accent); background: var(--accent-soft); }
.settings-lower-row { display: flex; align-items: center; gap: 8px; }
.settings-footer { display: flex; justify-content: flex-end; align-items: center; gap: 10px; margin-top: auto; z-index: 2; padding: 14px 0 18px; border-top: 1px solid var(--stroke-soft); position: sticky; bottom: 0; background: var(--panel); box-shadow: 0 -10px 18px color-mix(in srgb, var(--panel) 94%, transparent); }
.settings-footer .btn-primary { min-width: 124px; }
.setting-card { display: flex; align-items: center; justify-content: space-between; gap: 20px; padding: 12px 14px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); }
.setting-card > div { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.setting-card b { font-size: 13px; }
.setting-card small { color: var(--text-muted); font-size: 11.5px; line-height: 1.4; word-break: break-word; }
.service-list { display: flex; flex-direction: column; gap: 8px; }
.service-row { display: flex; flex-direction: column; gap: 4px; padding: 11px 13px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); }
.service-row .badge { align-self: flex-start; }
.service-row small { color: var(--text-muted); font-size: 11.5px; }
.shortcut-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.shortcut-grid > div { display: flex; align-items: center; gap: 12px; min-height: 38px; padding: 0 12px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); font-size: 12px; color: var(--text-secondary); }
kbd { display: inline-flex; align-items: center; min-width: 58px; justify-content: center; height: 24px; padding: 0 7px; border: 1px solid var(--stroke-strong); border-bottom-width: 2px; border-radius: 4px; background: var(--raised); color: var(--text); font-family: var(--mono); font-size: 11px; }
@media (max-width: 1020px) { .settings-page { grid-template-columns: 185px minmax(0, 1fr); } .tool-row { grid-template-columns: minmax(180px, 1.3fr) minmax(68px, .6fr) minmax(120px, 1fr) 76px; } .optional-table .tool-row { grid-template-columns: minmax(180px, 1.3fr) minmax(150px, 1.5fr) 82px; } }
@media (max-width: 820px) { .settings-page { grid-template-columns: 1fr; grid-template-rows: auto minmax(0, 1fr); padding-left: 12px; } .settings-nav { border-radius: 8px; flex-direction: row; flex-wrap: wrap; padding: 10px; } .settings-nav-title { width: 100%; padding-bottom: 4px; } .settings-main { border-radius: 8px; } .tool-row, .optional-table .tool-row { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); padding: 8px 11px; } .tool-head { display: none; } .tool-configure { justify-self: start; } }
@media (max-width: 720px) {
  .settings-page { grid-template-columns: minmax(0, 1fr); height: auto; min-height: 0; padding: 8px; }
  .settings-nav { flex-direction: row; flex-wrap: wrap; gap: 5px; }
  .settings-nav-item { flex: 1 1 120px; justify-content: center; }
  .settings-main { min-height: 0; }
  .settings-main-head { height: auto; min-height: 64px; flex-wrap: wrap; gap: 8px; padding: 10px 12px; }
  .settings-main-head .row { width: 100%; flex-wrap: wrap; }
  .settings-body { overflow: visible; padding: 12px; scrollbar-gutter: auto; }
  .tool-row, .optional-table .tool-row { grid-template-columns: minmax(0, 1fr); min-width: 0; }
  .tool-row > * { min-width: 0; max-width: 100%; }
  .tool-row .status-pill { width: 100%; align-items: flex-start; flex-wrap: wrap; overflow: visible; white-space: normal; }
  .tool-name-cell, .tool-reason { min-width: 0; max-width: 100%; }
  .tool-reason { overflow: visible; text-overflow: clip; white-space: normal; overflow-wrap: anywhere; }
  .tool-configure { justify-self: start; }
  .shortcut-grid { grid-template-columns: 1fr; }
  .settings-footer { flex-wrap: wrap; position: static; box-shadow: none; }
  .fallback-banner { align-items: flex-start; }
}
</style>
