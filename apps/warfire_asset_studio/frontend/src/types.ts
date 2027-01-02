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
    terminal_multi_skin_assembly?: boolean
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
  artifact_sha256?: string | null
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

export type Vec3 = [number, number, number]

export interface BoneParentConnection {
  type: 'root' | 'shared' | 'offset' | 'detached'
  anchor?: 'head' | 'tail'
  anchor_joint?: string
  local_offset?: Vec3
  [key: string]: unknown
}

export interface BoneRestNode {
  parent: string | null
  head: Vec3
  tail: Vec3
  head_joint?: string
  tail_joint?: string
  parent_connection?: BoneParentConnection
  axes?: [Vec3, Vec3, Vec3]
  tail_source?: string
}

export type BoneRestMap = Record<string, BoneRestNode>

export interface BoneTopologyFrame {
  local_to_world: number[]
  world_to_local: number[]
}

export interface RestMetadataInfo {
  status: 'valid_v2' | 'legacy_v1' | 'invalid' | 'missing' | 'partial'
  schema_version?: number
  signature?: string
  record_sha256?: string
  armature_name?: string
  source?: string
  errors: string[]
  warnings: string[]
}

export interface BoneEditEntry {
  bone: string
  head?: [number, number, number]
  tail?: [number, number, number]
}

export interface BoneEditManifest {
  status: string
  coordinate_space: string
  source_rest_pose?: BoneRestMap
  rest_pose: BoneRestMap
  changed_bones: string[]
  weight_migration?: Record<string, any>
  deformation_check?: Record<string, any>
  audit?: Record<string, any>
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
  preconditions?: AssetPreconditionBundle
  [key: string]: unknown
}

export interface RecoveryAction {
  label: string
  route: string
  action: string
  code?: string
}

export interface GovernanceBlockerDetail {
  code: string
  label: string
  message: string
}

export interface GovernanceRecovery extends RecoveryAction {}

export interface GovernanceSummary {
  catalog_paths: number
  total_records: number
  unique_sha256: number
  duplicate_groups: number
  duplicate_paths: number
  eligible_records: number
  blocked_records: number
  coverage_requirements_total: number
  coverage_requirements_covered: number
  coverage_requirements_blocked: number
  diagnostic_requirements_total: number
  diagnostic_requirements_completed: number
  delivery_ready: boolean
  blocker_counts: Record<string, number>
  [key: string]: unknown
}

export interface BindingDiagnosisRecord {
  id: string
  asset_id: string
  asset_version: string
  content_sha256: string
  bytes: number
  job_id: string
  report_path: string
  report_sha256: string
  rule_version: string
  blender_version: string
  status: string
  created_at: string
  evidence?: Record<string, any>
  valid_for_current_version?: boolean
  invalid_reason?: string
  [key: string]: unknown
}

export interface BindingDiagnosisStatus {
  status: string
  valid: boolean
  reason: string
  record?: BindingDiagnosisRecord | null
  asset_id?: string
  asset_version?: string
  content_sha256?: string | null
  bytes?: number | null
  [key: string]: unknown
}

export interface BindingDiagnosisListResponse {
  asset_id: string
  version: string
  latest: BindingDiagnosisStatus
  diagnoses: BindingDiagnosisRecord[]
}

export interface BindingDiagnosisTriggerResponse extends BindingDiagnosisListResponse {
  job?: JobRecord | null
  reused_active_job?: boolean
  reused_existing_diagnosis?: boolean
}

export interface AssetGovernanceStatus {
  asset_id: string
  version?: string | null
  tracked: boolean
  ok: boolean
  status: string
  code: string
  message: string
  coverage_eligible?: boolean | null
  blockers: string[]
  blocker_details: GovernanceBlockerDetail[]
  recovery?: GovernanceRecovery | null
  sample?: Record<string, any> | null
  registration?: Record<string, any> | null
  ledger_summary?: GovernanceSummary | null
  binding_diagnosis?: BindingDiagnosisStatus | null
  [key: string]: unknown
}

export interface GovernanceLedger {
  ok: boolean
  delivery_ready: boolean
  diagnostic_policy_by_category?: Record<string, string>
  binding_diagnosis_rule_version?: string
  binding_diagnosis_job_type?: string
  summary: GovernanceSummary
  coverage_matrix: Array<{
    requirement_id: string
    kind: string
    label: string
    category: string
    roles: string[]
    required: boolean
    status: string
    blockers: string[]
    reasons: string[]
    recovery?: RecoveryAction | null
    [key: string]: unknown
  }>
  blockers: string[]
  blocker_details?: GovernanceBlockerDetail[]
  records: Array<Record<string, any>>
  duplicate_groups: Array<Record<string, any>>
  [key: string]: unknown
}

export interface RigCalibrationMarkerMap {
  L: Record<string, Vec3>
  R: Record<string, Vec3>
  [key: string]: Record<string, Vec3>
}

export interface RigCalibrationCheck {
  code: string
  severity: string
  message: string
  joint?: string
  recovery?: string
}

export interface RigCalibrationAssessment {
  rule_version: string
  status: string
  blocked: boolean
  requires_confirmation: boolean
  user_confirmed: boolean
  can_bind: boolean
  markers_complete: boolean
  manual_markers_changed: boolean
  views_reviewed: string[]
  blockers: RigCalibrationCheck[]
  reviews: RigCalibrationCheck[]
  checks: RigCalibrationCheck[]
  recovery?: RecoveryAction | null
  confidence?: number | null
  provisional_reference?: Record<string, any>
  [key: string]: unknown
}

export interface RigCalibrationAnnotation {
  world: Vec3
  front_px: [number, number]
  side_px: [number, number]
  views: string[]
  source: string
  measurement_method: string
}

export interface RigCalibrationDraft {
  id: string
  asset_id: string
  asset_version: string
  source_sha256: string
  source_bytes: number
  template_id: string
  status: string
  revision: number
  options: Record<string, any>
  auto_markers: RigCalibrationMarkerMap
  markers: RigCalibrationMarkerMap
  probe: Record<string, any>
  assessment: RigCalibrationAssessment
  views: {
    canvas: number
    margin: number
    front_basis: string
    side_basis: string
    auto: Record<string, RigCalibrationAnnotation>
    current: Record<string, RigCalibrationAnnotation>
  }
  report_path?: string | null
  report_sha256?: string | null
  user_confirmed: boolean
  views_reviewed: string[]
  confirmed_at?: string | null
  created_at: string
  updated_at: string
  provisional_reference?: Record<string, any>
  [key: string]: unknown
}

export interface PreconditionResult {
  ok: boolean
  code: string
  message: string
  recovery?: RecoveryAction | null
  details?: Record<string, any>
  version?: string | null
  [key: string]: unknown
}

export interface AssetPreconditionBundle {
  asset_id: string
  version?: string | null
  binding: PreconditionResult
  operations: Record<string, PreconditionResult>
  actions: Record<string, PreconditionResult>
  tools?: { blender?: string; godot?: string }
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
  retry_precondition?: PreconditionResult
}

export interface EnvironmentTool {
  id: string
  name: string
  role: string
  path?: string
  path_source?: string
  home?: string
  manifest_path?: string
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
  tool_paths?: {
    overrides: Record<string, string>
    effective: Record<string, string>
    sources: Record<string, string>
  }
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
  equipment?: EquipmentDefinition[]
  sockets?: SocketDefinition[]
  mounts?: Array<Record<string, any>>
  sounds?: Array<Record<string, any>>
  items?: Array<Record<string, any>>
  action_capabilities?: Record<string, any>
  action_quality_policy?: Record<string, any>
  compatible_kinds?: Record<string, string[]>
  static_categories: string[]
  humanoid_categories: string[]
}

export interface ToastAction {
  label: string
  to?: string
  app_action?: 'open-help'
}

export interface ToastMessage {
  id: number
  message: string
  tone: 'info' | 'success' | 'warning' | 'error'
  action?: ToastAction
}

export interface EquipmentDefinition {
  id: string
  name: string
  equipment_type: string
  allowed_slots: string[]
  mesh_shape?: string
  version?: string
  grip_calibrated?: boolean
  grip_transform?: Record<string, any>
  material_color?: number[]
  origin?: string
  license?: string
  path?: string | null
  [key: string]: unknown
}

export interface SocketDefinition {
  id: string
  name: string
  slot: string
  bone: string
  allowed_types: string[]
  version?: string
  local_transform?: Record<string, any>
  [key: string]: unknown
}

export interface ActionDefinition {
  id: string
  name: string
  label?: string
  duration_seconds: number
  fps?: number
  frame_end?: number
  loop?: boolean
  rig_templates?: string[]
  requires_equipment_slots?: string[]
  description?: string
  tracks?: Array<Record<string, unknown>>
  events?: Array<Record<string, unknown>>
  data_grade?: string
  quality?: Record<string, any>
  [key: string]: unknown
}

export interface BatchOperation {
  step: 'rig' | 'equip' | 'action'
  action: string
  reason_code?: string
  reason?: string
  slot?: string
  equipment_id?: string
  action_id?: string
  name?: string
  replaces?: string | null
  [key: string]: unknown
}

export interface BatchPrecheck {
  state?: string
  reason_code?: string | null
  reason?: string
  reasons?: string[]
  blocking?: string[]
  operations?: BatchOperation[]
  effective?: {
    steps?: Record<string, boolean>
    rig_template_id?: string
    keep_valid_rigs?: boolean
    required_equipment_slots?: string[]
    equipment?: Record<string, any>
    actions?: string[]
    action_policy?: string
    required_equipment_slots_source?: string
    config_hash?: string
    [key: string]: any
  }
  has_rig?: boolean
  existing_rig_template?: string | null
  recovery?: RecoveryAction | null
  [key: string]: unknown
}

export interface BatchRow {
  snapshot_id: string
  asset_id: string
  asset_version?: string | null
  position: number
  selected: boolean
  overrides: Record<string, any>
  state: string
  reason_code?: string | null
  reason?: string | null
  precheck?: BatchPrecheck
  job_id?: string | null
  result?: Record<string, any>
  recovery?: RecoveryAction | null
  updated_at?: string
  asset?: {
    id: string
    name: string
    kind: string
    civilization?: string | null
    unit_type?: string | null
    latest_version?: string | null
  }
}

export interface BatchCounts {
  total: number
  selected: number
  excluded: number
  ready: number
  pending?: number
  blocked?: number
  not_applicable?: number
  bypassed?: number
  passed?: number
  failed?: number
  running?: number
}

export interface BatchSnapshot {
  id: string
  name: string
  state: string
  revision: number
  options: {
    steps: { rig: boolean; equip: boolean; action: boolean }
    rig_template_id: string
    keep_valid_rigs: boolean
    actions: string[]
    action_policy: string
    allow_replace_manual?: boolean
    required_equipment_slots: string[]
    equipment_defaults: Record<string, any>
    skip_blocked: boolean
    [key: string]: any
  }
  counts: BatchCounts
  preflight_counts: BatchCounts
  execution_counts: Record<string, number>
  rows: BatchRow[]
  parent_snapshot_id?: string | null
  preview_row_id?: string | null
  preview_job_id?: string | null
  preview_fingerprint?: string | null
  created_at: string
  updated_at: string
}
