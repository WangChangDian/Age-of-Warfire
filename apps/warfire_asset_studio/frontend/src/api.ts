import { reactive } from 'vue'

export interface ConnectionInfo {
  baseUrl: string
  token: string
  source: string
}

export const connectionState = reactive({
  phase: 'idle' as 'idle' | 'connecting' | 'online' | 'offline',
  baseUrl: '',
  source: '',
  error: '',
  lastCheckedAt: '',
})

let resolvedConnection: ConnectionInfo | null = null
let resolving: Promise<ConnectionInfo> | null = null

export function isTauriRuntime(): boolean {
  return typeof window !== 'undefined' && Boolean(window.__TAURI_INTERNALS__ || window.__TAURI__)
}

function normalizeBaseUrl(raw: string): string {
  return raw.trim().replace(/\/+$/, '')
}

function parseConnectionPayload(raw: unknown, source: string): ConnectionInfo | null {
  if (typeof raw === 'string') {
    try {
      raw = JSON.parse(raw)
    } catch {
      return null
    }
  }
  if (!raw || typeof raw !== 'object') return null
  const rec = raw as Record<string, unknown>
  const url = rec.url ?? rec.api_url ?? rec.base_url
  const token = rec.token ?? rec.api_token
  if (typeof url !== 'string' || !url.trim() || typeof token !== 'string' || !token.trim()) return null
  return { baseUrl: normalizeBaseUrl(url), token: token.trim(), source }
}

export async function resolveConnection(force = false): Promise<ConnectionInfo> {
  if (resolvedConnection && !force) return resolvedConnection
  if (resolving && !force) return resolving
  resolving = (async () => {
    connectionState.phase = 'connecting'
    connectionState.error = ''
    const injected = parseConnectionPayload(window.__WARFIRE_WAS_CONNECTION__, 'tauri-window')
    if (injected) {
      resolvedConnection = injected
      Object.assign(connectionState, { phase: 'online', baseUrl: injected.baseUrl, source: injected.source })
      return injected
    }
    if (isTauriRuntime()) {
      try {
        const { invoke } = await import('@tauri-apps/api/core')
        const payload = await invoke<unknown>('studio_connection')
        window.__WARFIRE_WAS_CONNECTION__ = payload as any
        const fromTauri = parseConnectionPayload(payload, 'tauri-invoke')
        if (fromTauri) {
          resolvedConnection = fromTauri
          Object.assign(connectionState, { phase: 'online', baseUrl: fromTauri.baseUrl, source: fromTauri.source })
          return fromTauri
        }
      } catch (error) {
        connectionState.error = `调用 Tauri sidecar 连接信息失败：${String(error)}`
      }
    }
    const envUrl = import.meta.env.VITE_WAS_API_URL as string | undefined
    const envToken = import.meta.env.VITE_WAS_TOKEN as string | undefined
    if (envUrl && envToken) {
      const fromEnv: ConnectionInfo = { baseUrl: normalizeBaseUrl(envUrl), token: envToken, source: 'env' }
      resolvedConnection = fromEnv
      Object.assign(connectionState, { phase: 'online', baseUrl: fromEnv.baseUrl, source: 'env' })
      return fromEnv
    }
    if (import.meta.env.DEV) {
      const dev: ConnectionInfo = { baseUrl: 'http://127.0.0.1:8770', token: 'was-dev-token', source: 'dev-default' }
      resolvedConnection = dev
      Object.assign(connectionState, { phase: 'online', baseUrl: dev.baseUrl, source: 'dev-default' })
      return dev
    }
    connectionState.phase = 'offline'
    connectionState.error = '未找到本机服务连接信息'
    throw new Error(connectionState.error)
  })()
  try {
    return await resolving
  } catch (error) {
    connectionState.phase = 'offline'
    connectionState.error = error instanceof Error ? error.message : String(error)
    throw error
  } finally {
    resolving = null
  }
}

export class ApiError extends Error {
  readonly status: number | null
  readonly payload: unknown
  constructor(message: string, status: number | null = null, payload: unknown = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.payload = payload
  }
}

async function parseError(response: Response): Promise<ApiError> {
  const text = await response.text().catch(() => '')
  let payload: unknown = text
  try {
    payload = text ? JSON.parse(text) : null
  } catch {
    payload = text
  }
  let message = `HTTP ${response.status}`
  if (payload && typeof payload === 'object' && 'detail' in payload) {
    const detail = (payload as Record<string, unknown>).detail
    message = typeof detail === 'string' ? detail : JSON.stringify(detail)
  } else if (text) {
    message = text
  }
  return new ApiError(message, response.status, payload)
}

function markOnline(): void {
  connectionState.phase = 'online'
  connectionState.error = ''
  connectionState.lastCheckedAt = new Date().toISOString()
}

function markOffline(error: unknown): ApiError {
  if (error instanceof ApiError) return error
  const message = error instanceof Error ? error.message : String(error)
  connectionState.phase = 'offline'
  connectionState.error = `无法连接 Warfire Asset Studio 本地服务：${message}`
  const apiError = new ApiError(connectionState.error)
  return apiError
}

export interface RequestOptions {
  method?: string
  body?: unknown
  rawBody?: BodyInit
  headers?: Record<string, string>
  signal?: AbortSignal
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  let conn: ConnectionInfo
  try {
    conn = await resolveConnection()
  } catch (error) {
    throw markOffline(error)
  }
  const headers: Record<string, string> = {
    Accept: 'application/json',
    Authorization: `Bearer ${conn.token}`,
    ...(options.headers ?? {}),
  }
  let body: BodyInit | undefined
  if (options.rawBody !== undefined) {
    body = options.rawBody
  } else if (options.body !== undefined) {
    headers['Content-Type'] = headers['Content-Type'] ?? 'application/json'
    body = JSON.stringify(options.body)
  }
  let response: Response
  try {
    response = await fetch(`${conn.baseUrl}${path}`, {
      method: options.method ?? 'GET',
      headers,
      body,
      signal: options.signal,
      credentials: 'omit',
    })
  } catch (error) {
    throw markOffline(error)
  }
  if (!response.ok) {
    const error = await parseError(response)
    if (error.status === 401 || error.status === 403) {
      connectionState.phase = 'offline'
      connectionState.error = error.message
    }
    throw error
  }
  markOnline()
  if (response.status === 204) return undefined as T
  const contentType = response.headers.get('content-type') ?? ''
  if (contentType.includes('application/json')) return (await response.json()) as T
  return (await response.text()) as T
}

export async function apiBlob(path: string): Promise<Blob> {
  const conn = await resolveConnection()
  let response: Response
  try {
    response = await fetch(`${conn.baseUrl}${path}`, {
      headers: { Authorization: `Bearer ${conn.token}`, Accept: '*/*' },
      credentials: 'omit',
    })
  } catch (error) {
    throw markOffline(error)
  }
  if (!response.ok) throw await parseError(response)
  markOnline()
  return await response.blob()
}

const blobUrlCache = new Map<string, Promise<string>>()

export function getCachedBlobUrl(path: string): Promise<string> {
  const existing = blobUrlCache.get(path)
  if (existing) return existing
  const created = apiBlob(path)
    .then((blob) => URL.createObjectURL(blob))
    .catch((error) => {
      blobUrlCache.delete(path)
      throw error
    })
  blobUrlCache.set(path, created)
  return created
}

export function invalidateBlobUrl(path: string): void {
  const existing = blobUrlCache.get(path)
  blobUrlCache.delete(path)
  if (existing) {
    existing.then((url) => URL.revokeObjectURL(url)).catch(() => undefined)
  }
}

export async function uploadGlb(file: File, params: Record<string, string>): Promise<any> {
  const conn = await resolveConnection()
  const query = new URLSearchParams({ filename: file.name, ...params })
  let response: Response
  try {
    response = await fetch(`${conn.baseUrl}/api/assets/import?${query.toString()}`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${conn.token}`,
        Accept: 'application/json',
        'Content-Type': 'application/octet-stream',
      },
      body: await file.arrayBuffer(),
      credentials: 'omit',
    })
  } catch (error) {
    throw markOffline(error)
  }
  if (!response.ok) throw await parseError(response)
  markOnline()
  return await response.json()
}

export async function downloadBlob(path: string, filename: string): Promise<void> {
  const blob = await apiBlob(path)
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export async function buildWebSocketUrl(afterId = 0): Promise<string> {
  const conn = await resolveConnection()
  const url = new URL(conn.baseUrl)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  url.pathname = '/api/ws'
  url.searchParams.set('token', conn.token)
  url.searchParams.set('after_id', String(afterId))
  return url.toString()
}
