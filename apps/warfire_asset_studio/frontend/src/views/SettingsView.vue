<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../components/Icon.vue'
import ToggleSwitch from '../components/ToggleSwitch.vue'
import { loadEnvironment, pushToast, saveSetting, setStatusLeft, store } from '../store'
import type { EnvironmentTool } from '../types'
import { formatTime } from '../utils'

const router = useRouter()
type Section = 'general' | 'services' | 'tools' | 'render' | 'cache' | 'shortcuts'
const activeSection = ref<Section>('tools')
const environmentBusy = ref(false)
const saving = ref(false)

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
const fallbackText = computed(() => env.value?.fallback_summary || 'UniRig 不可用，已选用标准骨架与自动权重。')

function toolStatusLabel(tool: EnvironmentTool): string {
  if (tool.ready) return '就绪'
  if (tool.id === 'unirig') return '缺少权重'
  if (tool.id === 'trellis2') return '本机禁用'
  if (tool.status === 'blocked') return '已阻断'
  return '未配置'
}

function toolStatusClass(tool: EnvironmentTool): string {
  if (tool.ready) return 'pass'
  if (tool.id === 'unirig') return 'warn'
  return 'muted'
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

async function recheck(): Promise<void> {
  environmentBusy.value = true
  try {
    await loadEnvironment()
    pushToast('环境检测已刷新（只读探针，无下载/安装）', 'success')
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error')
  } finally {
    environmentBusy.value = false
  }
}

async function configureTool(tool: EnvironmentTool): Promise<void> {
  if (tool.id === 'trellis2') {
    pushToast('根据成本约束，不在 MacBook 安装 TRELLIS.2；P4 只提供用户主动的线上静态建模入口', 'info', 4400)
    return
  }
  if (tool.id === 'unirig') {
    pushToast('UniRig 未配置权重；P1 已使用标准模板 + Blender 自动权重，不影响本地制作', 'info', 4000)
    return
  }
  if (tool.id === 'kimodo') {
    pushToast('Kimodo 未配置；P1 使用内置动作和 Blender 动作预览', 'info')
    return
  }
  pushToast(`${tool.name} 路径由本地探针检测；P1 不提供任意安装/覆盖操作`, 'info')
}

async function saveAll(): Promise<void> {
  saving.value = true
  try {
    await Promise.all([
      saveSetting('theme', store.theme),
      saveSetting('render_defaults', { ...store.renderDefaults }),
      saveSetting('preprocess_defaults', { ...store.preprocessDefaults }),
    ])
    pushToast('设置已保存到本地 SQLite；只影响后续任务', 'success')
  } catch (error) {
    pushToast(error instanceof Error ? error.message : String(error), 'error')
  } finally {
    saving.value = false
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
  if (!store.environment) await loadEnvironment().catch(() => undefined)
  setStatusLeft(`系统设置 · ${sectionTitle.value}`)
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

      <div v-if="activeSection === 'tools'" class="settings-body">
        <div class="platform-banner"><div class="platform-icon"><Icon name="model" :size="18" /></div><b>本机</b><span>{{ platformLabel }}</span><span class="spacer" /><span class="status-pill pass"><i class="dot" /> {{ env?.offline_ready ? '本地优先' : '检查中' }}</span></div>

        <div class="settings-section-title">核心工具</div>
        <div class="tool-table">
          <div class="tool-row tool-head"><span>工具</span><span>版本</span><span>状态</span><span>操作</span></div>
          <div v-for="tool in env?.core_tools ?? []" :key="tool.id" class="tool-row">
            <div class="tool-name-cell"><span class="tool-glyph"><Icon :name="toolIcon(tool)" :size="22" /></span><div><b>{{ tool.name }}</b><small>{{ tool.role }}</small></div></div>
            <span class="mono tool-version">{{ tool.version || '—' }}</span>
            <span class="status-pill" :class="toolStatusClass(tool)"><i class="dot" /> {{ toolStatusLabel(tool) }}</span>
            <button class="btn btn-sm tool-configure" type="button" @click="configureTool(tool)"><Icon name="settings" :size="14" /> 配置</button>
          </div>
          <div v-if="!env" class="tool-loading"><span class="spinner" />正在读取本地环境探针…</div>
        </div>

        <div class="settings-section-title optional-title">可选工具 <span class="help-dot" title="可选工具缺失不阻塞本地模板路线；不会自动安装或下载权重">?</span></div>
        <div class="tool-table optional-table">
          <div class="tool-row tool-head"><span>工具</span><span>状态</span><span>操作</span></div>
          <div v-for="tool in env?.optional_tools ?? []" :key="tool.id" class="tool-row">
            <div class="tool-name-cell"><span class="tool-glyph optional"><Icon :name="toolIcon(tool)" :size="21" /></span><div><b>{{ tool.name }}</b><small>{{ tool.role }}</small></div></div>
            <span class="status-pill" :class="toolStatusClass(tool)"><Icon :name="tool.ready ? 'check' : tool.status === 'blocked' ? 'warning' : 'minus'" :size="15" /> {{ toolStatusLabel(tool) }}<span v-if="tool.reason" class="tool-reason ellipsis" :title="tool.reason"> · {{ tool.reason }}</span></span>
            <button class="btn btn-sm tool-configure" type="button" @click="configureTool(tool)"><Icon :name="tool.id === 'trellis2' ? 'folder' : 'settings'" :size="14" /> {{ tool.id === 'trellis2' ? '选择路径' : '配置' }}</button>
          </div>
        </div>

        <div class="fallback-banner" :class="{ ok: unirig?.ready }"><Icon :name="unirig?.ready ? 'check' : 'warning'" :size="16" /><span>{{ fallbackText }}</span></div>

        <div class="settings-lower-row"><button class="btn btn-ghost" type="button" @click="activeSection = 'services'">配置示例 <Icon name="arrowRight" :size="14" /></button><span class="spacer" /><span class="small muted">最后检测：{{ formatTime(env?.checked_at) }} · 只读探针，无安装/下载</span></div>
        <div class="settings-footer"><button class="btn" type="button" :disabled="saving" @click="resetDefaults">恢复默认</button><button class="btn btn-primary btn-lg" type="button" :disabled="saving" @click="saveAll">{{ saving ? '保存中…' : '保存设置' }}</button></div>
      </div>

      <div v-else-if="activeSection === 'general'" class="settings-body functional-body">
        <div class="settings-section-title">界面与工作区</div>
        <div class="setting-card"><div><b>浅色主题</b><small>默认深色；只改变界面主题，不改变资产材质、阵营色或导出色彩。</small></div><ToggleSwitch :model-value="store.theme === 'light'" @update:model-value="changeTheme" /></div>
        <div class="setting-card read-only-card"><div><b>本地工作区</b><small>{{ env?.workspace || store.settings.workspace || '由本地后端管理' }}</small></div><span class="badge">SQLite</span></div>
        <div class="setting-card read-only-card"><div><b>应用版本</b><small>Warfire Asset Studio V1.0 · P1 离线单件路线</small></div><span class="badge badge-accent">P1</span></div>
        <div class="settings-footer"><button class="btn btn-primary" type="button" :disabled="saving" @click="saveAll">保存设置</button></div>
      </div>

      <div v-else-if="activeSection === 'services'" class="settings-body functional-body">
        <div class="phase-banner warning"><Icon name="warning" :size="16" /><span>当前未启用任何收费云服务。只有用户主动发起的参考图生成静态 GLB（P4）允许使用收费 API；开发与测试期间禁止实际请求。</span></div>
        <div class="setting-card"><div><b>云端服务状态</b><small>默认关闭 · 无密钥 · 无自动重提 · 无后台收费后处理</small></div><span class="badge badge-accent">OFF</span></div>
        <div class="service-list">
          <div class="service-row"><b>TRELLIS.2（线上静态建模）</b><span class="badge">P4 待接入</span><small>本机不安装 TRELLIS.2；P4 将提供用户主动触发的 fal 队列与模拟响应测试。</small></div>
          <div class="service-row"><b>UniRig（可选免费绑定）</b><span class="badge badge-warning">缺少权重</span><small>{{ unirig?.reason || '未安装权重/依赖，P1 使用标准模板 + Blender 自动权重。' }}</small></div>
          <div class="service-row"><b>Kimodo（可选本地动作）</b><span class="badge badge-muted">未配置</span><small>不自动调用云端，不阻塞 P1 动作预览。</small></div>
        </div>
        <div class="settings-footer"><button class="btn btn-primary" type="button" @click="saveAll">保存设置</button></div>
      </div>

      <div v-else-if="activeSection === 'render'" class="settings-body functional-body">
        <div class="settings-section-title">默认渲染参数（P3 正式生成时使用）</div>
        <div class="form-row"><label>投影方式</label><select v-model="store.renderDefaults.projection"><option value="orthographic">正交</option></select></div>
        <div class="form-row"><label>方向</label><select v-model.number="store.renderDefaults.directions"><option :value="8">8 方向</option></select></div>
        <div class="form-row"><label>帧率</label><select v-model.number="store.renderDefaults.fps"><option :value="12">12 FPS</option></select></div>
        <div class="form-row"><label>尺寸</label><select v-model="store.renderDefaults.frameSize"><option value="128x128">128 × 128</option></select></div>
        <div class="form-row"><label>透明背景</label><ToggleSwitch v-model="store.renderDefaults.transparent" /></div>
        <div class="settings-footer"><button class="btn btn-primary" type="button" :disabled="saving" @click="saveAll">保存设置</button></div>
      </div>

      <div v-else-if="activeSection === 'cache'" class="settings-body functional-body">
        <div class="settings-section-title">性能与缓存</div>
        <div class="setting-card read-only-card"><div><b>执行模式</b><small>本地单进程编排，耗时 Blender/Godot 任务使用隔离子进程；默认单重任务，避免抢占本机资源。</small></div><span class="badge badge-accent">单并发</span></div>
        <div class="setting-card read-only-card"><div><b>任务与缓存键</b><small>输入文件 SHA-256 + 操作参数 + 模板版本 + 工具链签名；缓存命中不会重新付费或重复发布。</small></div><span class="badge">内容哈希</span></div>
        <div class="setting-card read-only-card"><div><b>数据存储</b><small>SQLite 文件位于工作区；原件只读，失败任务输出隔离在 jobs/ 下，不覆盖 published/。</small></div><span class="badge">本机</span></div>
        <div class="settings-footer"><button class="btn btn-primary" type="button" @click="saveAll">保存设置</button></div>
      </div>

      <div v-else class="settings-body functional-body">
        <div class="settings-section-title">快捷键</div>
        <div class="shortcut-grid">
          <div><kbd>⌘ S</kbd><span>保存 / 持久化当前设置</span></div><div><kbd>⌘ Z</kbd><span>撤销当前编辑（P2 开放）</span></div>
          <div><kbd>⇧ ⌘ Z</kbd><span>重做（P2 开放）</span></div><div><kbd>Space</kbd><span>动画预览播放 / 暂停</span></div>
          <div><kbd>F</kbd><span>聚焦当前视口</span></div><div><kbd>Esc</kbd><span>取消当前弹层 / 结束选择</span></div>
        </div>
        <div class="settings-footer"><button class="btn btn-primary" type="button" @click="saveAll">保存设置</button></div>
      </div>
    </section>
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
.settings-body { flex: 1; min-height: 0; overflow: auto; padding: 15px 22px 0; display: flex; flex-direction: column; gap: 11px; }
.functional-body { gap: 14px; }
.platform-banner { display: flex; align-items: center; gap: 10px; min-height: 43px; padding: 0 13px; border: 1px solid var(--stroke-soft); border-radius: 6px; background: var(--input-bg); font-size: 13px; }
.platform-banner .spacer { flex: 1; }
.platform-icon { width: 27px; height: 27px; display: inline-flex; align-items: center; justify-content: center; border-radius: 6px; color: var(--accent); background: var(--accent-soft); }
.platform-banner b { font-weight: 500; }
.settings-section-title { display: flex; align-items: center; gap: 6px; margin-top: 2px; color: var(--text); font-size: 17px; font-weight: 650; }
.optional-title { margin-top: 5px; font-size: 16px; }
.tool-table { border: 1px solid var(--stroke-soft); border-radius: 6px; overflow: hidden; background: #1a2029; }
.tool-row { display: grid; grid-template-columns: minmax(220px, 1.4fr) minmax(86px, .7fr) minmax(150px, 1.1fr) 90px; align-items: center; min-height: 55px; padding: 0 13px; border-bottom: 1px solid var(--stroke-soft); gap: 10px; }
.tool-row:last-child { border-bottom: 0; }
.optional-table .tool-row { grid-template-columns: minmax(220px, 1.3fr) minmax(190px, 1.6fr) 106px; }
.tool-head { min-height: 33px; color: var(--text-secondary); font-size: 12px; background: rgba(255, 255, 255, 0.025); }
.tool-name-cell { display: flex; align-items: center; gap: 11px; min-width: 0; }
.tool-name-cell > div { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.tool-name-cell b { font-size: 13.5px; font-weight: 600; }
.tool-name-cell small { color: var(--text-muted); font-size: 11px; }
.tool-glyph { width: 33px; height: 33px; display: inline-flex; align-items: center; justify-content: center; border-radius: 6px; color: #ffb44d; background: #27313d; flex: none; }
.tool-glyph.optional { color: #85b6ff; }
.tool-version { font-size: 13px; color: var(--text); }
.tool-reason { color: var(--text-muted); font-size: 11px; font-weight: 400; max-width: 190px; }
.tool-configure { justify-self: end; min-width: 72px; }
.tool-loading { display: flex; align-items: center; justify-content: center; gap: 8px; height: 110px; color: var(--text-secondary); font-size: 12px; }
.fallback-banner { display: flex; align-items: center; gap: 9px; min-height: 37px; margin-top: 5px; padding: 0 12px; border: 1px solid rgba(255, 196, 77, 0.38); border-radius: 5px; background: rgba(255, 196, 77, 0.08); color: var(--warning); font-size: 12px; }
.fallback-banner.ok { border-color: rgba(97, 234, 195, 0.3); color: var(--accent); background: var(--accent-soft); }
.settings-lower-row { display: flex; align-items: center; gap: 8px; }
.settings-footer { display: flex; justify-content: flex-end; align-items: center; gap: 10px; margin-top: auto; padding: 14px 0 18px; border-top: 1px solid var(--stroke-soft); position: sticky; bottom: 0; background: linear-gradient(180deg, transparent, var(--panel) 18%); }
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
@media (max-width: 820px) { .settings-page { grid-template-columns: 1fr; padding-left: 12px; } .settings-nav { border-radius: 8px; flex-direction: row; flex-wrap: wrap; padding: 10px; } .settings-nav-title { width: 100%; padding-bottom: 4px; } .settings-main { border-radius: 8px; } .tool-row, .optional-table .tool-row { grid-template-columns: 1fr 1fr; padding: 8px 11px; } .tool-head { display: none; } .tool-configure { justify-self: start; } }
</style>
