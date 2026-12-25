export type CheckStatus = 'pass' | 'warn' | 'fail' | 'skipped'

export interface InspectionCheck {
  id: string
  label: string
  status: CheckStatus
  detail: string
}

export interface InspectionReport {
  schema_version?: number
  path?: string
  filename?: string
  bytes?: number
  sha256?: string
  ok: boolean
  checks: InspectionCheck[]
  errors: string[]
  warnings: string[]
  summary?: Record<string, number>
  bounds?: {
    min: number[]
    max: number[]
    size: number[]
    center: number[]
    height: number
    ground_y: number
  }
  topology?: Record<string, number>
  normals?: Record<string, number>
  materials?: {
    materials: string[]
    used_material_indices: number[]
    textures: number
    images: Array<Record<string, unknown>>
  }
  rig?: {
    has_skin: boolean
    joint_count: number
    joint_names: string[]
    weighted_vertex_count: number
    unweighted_vertices: number
    max_influences: number
    max_weight_error: number
    invalid_joint_references: number
  }
  animations?: {
    count: number
    names: string[]
    items: Array<{ name: string; channels: number; duration_seconds: number }>
  }
}

export interface VersionManifest {
  schema_version: number
  asset_id: string
  asset_name?: string
  kind: string
  version: string
  operation: string
  parent_version?: string
  source_sha256?: string
  cache_key?: string
  created_at: string
  glb: { path: string; sha256: string; bytes: number }
  files: Array<{ role: string; path: string; sha256: string; bytes: number }>
  inspection?: InspectionReport
  rig?: Record<string, unknown>
  actions?: string[]
  godot?: { ok: boolean; result: Record<string, unknown> }
  formal_gameplay_asset: boolean
  manual_art_review_required: boolean
  manual_art_review_status: string
  [key: string]: unknown
}

export interface VersionRecord {
  asset_id: string
  version: string
  parent_version?: string | null
  operation: string
  state: string
  source_sha256: string
  cache_key?: string | null
  glb_path?: string
  manifest_path?: string
  report_path?: string
  created_at: string
  updated_at: string
  glb_url: string
  report_url: string
  inspection?: InspectionReport
  manifest?: VersionManifest
  [key: string]: unknown
}

export interface AssetRecord {
  id: string
  name: string
  kind: string
  civilization?: string | null
  unit_type?: string | null
  status: string
  tags: string[]
  source_filename?: string | null
  latest_version?: string | null
  created_at: string
  updated_at: string
  versions?: VersionRecord[]
  latest?: VersionRecord | null
  inspection?: InspectionReport
  [key: string]: unknown
}

export interface JobEvent {
  id: number
  job_id: string
  seq: number
  ts: string
  level: string
  event_type: string
  message: string
  data?: Record<string, unknown>
}

export interface JobStep {
  name: string
  state: string
  started_at?: string | null
  finished_at?: string | null
  message?: string
}

export interface JobRecord {
  id: string
  asset_id?: string | null
  asset_name?: string | null
  type: string
  state: 'queued' | 'running' | 'passed' | 'failed' | 'interrupted' | 'cancelled'
  step?: string | null
  progress: number
  params: Record<string, unknown>
  checkpoint?: { completed?: Record<string, unknown>; data?: Record<string, unknown> }
  result?: Record<string, any>
  error_code?: string | null
  error_message?: string | null
  created_at: string
  started_at?: string | null
  finished_at?: string | null
  attempt: number
  cancel_requested?: number
  events?: JobEvent[]
  steps?: JobStep[]
}

export interface EnvironmentTool {
  id: string
  name: string
  role: string
  path?: string
  version: string
  status: string
  ready: boolean
  reason: string
  fallback: string
}

export interface EnvironmentResponse {
  schema_version: number
  checked_at: string
  platform: Record<string, string>
  workspace: string
  core_tools: EnvironmentTool[]
  optional_tools: EnvironmentTool[]
  offline_ready: boolean
  fallback_active: boolean
  fallback_summary: string
  paid_cloud_enabled: boolean
}

export interface LibraryItem {
  id: string
  category: string
  name: string
  version?: string | null
  tags?: string[]
  metadata?: Record<string, any>
  path?: string | null
}

export interface LibraryResponse {
  schema_version: number
  rig_templates: Array<Record<string, any>>
  actions: Array<Record<string, any>>
  static_categories: string[]
  humanoid_categories: string[]
}

export interface ToastMessage {
  id: number
  message: string
  tone: 'info' | 'success' | 'warning' | 'error'
}
