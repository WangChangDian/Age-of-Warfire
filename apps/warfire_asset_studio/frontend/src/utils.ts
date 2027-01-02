import type { AssetRecord, InspectionCheck, JobRecord, VersionRecord } from './types'

export const KIND_LABELS: Record<string, string> = {
  humanoid: '人物',
  unit: '人物',
  character: '人物',
  building: '建筑',
  static: '静态资产',
  environment: '环境',
  mount: '坐骑',
  vehicle: '载具',
  chariot: '战车',
  equipment: '装备',
}

export const JOB_TYPE_LABELS: Record<string, string> = {
  inspect: '模型检查',
  rig: '模板绑定',
  static_export: '静态导出',
  equip: '装备装配',
  action: '动作适配',
  actions: '动作适配',
  mesh_repair: '网格修复',
  weight_edit: '权重修正',
  bone_edit: '骨骼编辑',
  batch_item: '批量条目',
  render: '图集渲染',
  binding_diagnosis: '真实绑定诊断',
}

export const JOB_STATE_LABELS: Record<string, string> = {
  queued: '排队中',
  running: '执行中',
  passed: '已完成',
  failed: '待处理',
  interrupted: '待恢复',
  cancelled: '已取消',
}

export const OPERATION_LABELS: Record<string, string> = {
  import: '原始导入',
  inspect: '模型检查',
  rig: '骨骼绑定',
  static_export: '静态导出',
  equip: '装备装配',
  action: '动作适配',
  actions: '动作适配',
  mesh_repair: '网格修复',
  weight_edit: '权重修正',
  bone_edit: '骨骼编辑',
}

export function kindLabel(kind: string | null | undefined): string {
  return KIND_LABELS[kind ?? ''] ?? kind ?? '未知'
}

export function jobStateLabel(state: string | null | undefined): string {
  return JOB_STATE_LABELS[state ?? ''] ?? state ?? '未知'
}

export function jobTypeLabel(type: string | null | undefined): string {
  return JOB_TYPE_LABELS[type ?? ''] ?? type ?? '任务'
}

export function operationLabel(operation: string | null | undefined): string {
  return OPERATION_LABELS[operation ?? ''] ?? operation ?? '版本'
}

export function formatBytes(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return Math.round(value).toLocaleString('zh-CN')
}

export function formatTime(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleTimeString('zh-CN', { hour12: false })
}

export function formatSeconds(seconds: number): string {
  return `${seconds.toFixed(2)} 秒`
}

export function latestVersion(asset: AssetRecord | null | undefined): VersionRecord | null {
  if (!asset) return null
  if (asset.latest) return asset.latest
  if (asset.versions?.length) {
    const latest = asset.latest_version
    return asset.versions.find((v) => v.version === latest) ?? asset.versions[0]
  }
  return null
}

export function checkTone(status: InspectionCheck['status']): 'pass' | 'warn' | 'fail' | 'muted' {
  if (status === 'pass') return 'pass'
  if (status === 'warn') return 'warn'
  if (status === 'fail') return 'fail'
  return 'muted'
}

export function jobTone(job: JobRecord): 'pass' | 'warn' | 'fail' | 'info' | 'muted' {
  if (job.state === 'passed') return 'pass'
  if (job.state === 'failed' || job.state === 'interrupted') return 'warn'
  if (job.state === 'cancelled') return 'muted'
  if (job.state === 'running') return 'info'
  return 'muted'
}

export const CIVILIZATIONS = ['古埃及', '华夏', '古罗马', '玛雅', '蒙古']

export const BONE_LABELS: Record<string, string> = {
  hips: '骨盆（根）',
  spine: '脊柱',
  neck: '颈部',
  head: '头部',
  'clavicle.L': '左锁骨',
  'upper_arm.L': '左上臂',
  'forearm.L': '左前臂',
  'hand.L': '左手',
  'clavicle.R': '右锁骨',
  'upper_arm.R': '右上臂',
  'forearm.R': '右前臂',
  'hand.R': '右手',
  'thigh.L': '左大腿',
  'shin.L': '左小腿',
  'foot.L': '左脚',
  'thigh.R': '右大腿',
  'shin.R': '右小腿',
  'foot.R': '右脚',
}

export function boneLabel(name: string): string {
  return BONE_LABELS[name] ?? name
}

export const BONE_HIERARCHY: Array<{ name: string; depth: number; parent: string | null }> = [
  { name: 'hips', depth: 0, parent: null },
  { name: 'spine', depth: 1, parent: 'hips' },
  { name: 'neck', depth: 2, parent: 'spine' },
  { name: 'head', depth: 3, parent: 'neck' },
  { name: 'clavicle.L', depth: 2, parent: 'spine' },
  { name: 'upper_arm.L', depth: 3, parent: 'clavicle.L' },
  { name: 'forearm.L', depth: 4, parent: 'upper_arm.L' },
  { name: 'hand.L', depth: 5, parent: 'forearm.L' },
  { name: 'clavicle.R', depth: 2, parent: 'spine' },
  { name: 'upper_arm.R', depth: 3, parent: 'clavicle.R' },
  { name: 'forearm.R', depth: 4, parent: 'upper_arm.R' },
  { name: 'hand.R', depth: 5, parent: 'forearm.R' },
  { name: 'thigh.L', depth: 1, parent: 'hips' },
  { name: 'shin.L', depth: 2, parent: 'thigh.L' },
  { name: 'foot.L', depth: 3, parent: 'shin.L' },
  { name: 'thigh.R', depth: 1, parent: 'hips' },
  { name: 'shin.R', depth: 2, parent: 'thigh.R' },
  { name: 'foot.R', depth: 3, parent: 'shin.R' },
]
