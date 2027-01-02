import { reactive } from 'vue'
import { markBlobLeaseReleased, markBlobUrlCreated, markBlobUrlRevoked } from './lifecycle'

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
  readonly code: string
  constructor(message: string, status: number | null = null, payload: unknown = null, code = '') {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.payload = payload
    this.code = code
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
  let code = ''
  if (payload && typeof payload === 'object' && 'detail' in payload) {
    const detail = (payload as Record<string, unknown>).detail
    if (typeof detail === 'string') {
      message = detail
    } else if (detail && typeof detail === 'object') {
      const record = detail as Record<string, unknown>
      code = typeof record.code === 'string' ? record.code : ''
      const readable = record.message ?? record.reason ?? record.label
      message = typeof readable === 'string' && readable.trim()
        ? readable
        : JSON.stringify(detail)
    } else {
      message = JSON.stringify(detail)
    }
  } else if (text) {
    message = text
  }
  return new ApiError(message, response.status, payload, code)
}

function markOnline(): void {
  connectionState.phase = 'online'
  connectionState.error = ''
  connectionState.lastCheckedAt = new Date().toISOString()
}

export function isAbortError(error: unknown): boolean {
  return typeof error === 'object' && error !== null && 'name' in error && (error as { name?: unknown }).name === 'AbortError'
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
    if (options.signal?.aborted || isAbortError(error)) throw error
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

export async function apiBlob(path: string, signal?: AbortSignal): Promise<Blob> {
  let conn: ConnectionInfo
  try {
    conn = await resolveConnection()
  } catch (error) {
    throw markOffline(error)
  }
  let response: Response
  try {
    response = await fetch(`${conn.baseUrl}${path}`, {
      headers: { Authorization: `Bearer ${conn.token}`, Accept: '*/*' },
      credentials: 'omit',
      signal,
    })
  } catch (error) {
    if (signal?.aborted || isAbortError(error)) throw error
    throw markOffline(error)
  }
  if (!response.ok) throw await parseError(response)
  markOnline()
  return await response.blob()
}

interface BlobLease {
  refs: number
  settled: boolean
  controller: AbortController
  promise: Promise<string>
}

const blobUrlCache = new Map<string, BlobLease>()

function revokeWhenReady(promise: Promise<string>): void {
  promise.then((url) => {
    URL.revokeObjectURL(url)
    markBlobUrlRevoked()
  }).catch(() => undefined)
}

export function acquireCachedBlobUrl(path: string): Promise<string> {
  let entry = blobUrlCache.get(path)
  if (!entry) {
    const controller = new AbortController()
    let created!: BlobLease
    const promise = apiBlob(path, controller.signal)
      .then((blob) => {
        if (controller.signal.aborted) throw new DOMException('Blob request aborted', 'AbortError')
        const url = URL.createObjectURL(blob)
        created.settled = true
        markBlobUrlCreated()
        return url
      })
      .catch((error) => {
        created.settled = true
        if (blobUrlCache.get(path) === created) blobUrlCache.delete(path)
        throw error
      })
    created = { refs: 0, settled: false, controller, promise }
    entry = created
    blobUrlCache.set(path, entry)
  }
  entry.refs += 1
  return entry.promise
}

export function releaseCachedBlobUrl(path: string): void {
  const entry = blobUrlCache.get(path)
  if (!entry) return
  entry.refs = Math.max(0, entry.refs - 1)
  markBlobLeaseReleased()
  if (entry.refs > 0) return
  blobUrlCache.delete(path)
  if (!entry.settled) entry.controller.abort()
  revokeWhenReady(entry.promise)
}

export function invalidateBlobUrl(path: string): void {
  const existing = blobUrlCache.get(path)
  if (!existing) return
  blobUrlCache.delete(path)
  if (!existing.settled) existing.controller.abort()
  revokeWhenReady(existing.promise)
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
      body: file,
      credentials: 'omit',
    })
  } catch (error) {
    throw markOffline(error)
  }
  if (!response.ok) throw await parseError(response)
  markOnline()
  return await response.json()
}

/** Save one loose export file. The studio currently exports individual files only. */
export function saveBlobAs(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.rel = 'noopener'
  document.body.appendChild(a)
  a.click()
  a.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export async function downloadBlob(path: string, filename: string): Promise<void> {
  const blob = await apiBlob(path)
  if (!blob || blob.size <= 0) throw new Error(`下载文件为空：${filename}`)
  saveBlobAs(blob, filename)
}

export async function buildWebSocketUrl(afterId = 0): Promise<string> {
  const conn = await resolveConnection()
  const ticket = await apiRequest<{ ticket: string; expires_in?: number }>('/api/ws/ticket', { method: 'POST' })
  if (!ticket || typeof ticket.ticket !== 'string' || !ticket.ticket.trim()) {
    throw new Error('本地服务未返回有效的 WebSocket 一次性票据')
  }
  const url = new URL(conn.baseUrl)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  url.pathname = '/api/ws'
  url.searchParams.set('ticket', ticket.ticket.trim())
  url.searchParams.set('after_id', String(afterId))
  return url.toString()
}

export async function uploadBinary(path: string, file: File | Blob, filename = 'upload.bin'): Promise<any> {
  const conn = await resolveConnection()
  let response: Response
  try {
    response = await fetch(`${conn.baseUrl}${path}`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${conn.token}`,
        Accept: 'application/json',
        'Content-Type': file.type || 'application/octet-stream',
      },
      body: file,
      credentials: 'omit',
    })
  } catch (error) {
    throw markOffline(error)
  }
  if (!response.ok) throw await parseError(response)
  markOnline()
  const contentType = response.headers.get('content-type') ?? ''
  return contentType.includes('application/json') ? await response.json() : await response.text()
}
