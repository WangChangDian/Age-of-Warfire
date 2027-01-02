import { syncModelCacheDiagnostics } from './lifecycle'

export const MODEL_VIEW_CACHE_POLICY = Object.freeze({
  maxResidentViews: 6,
  maxResidentBytes: 384 * 1024 * 1024,
  lruClock: 'monotonic-activation-sequence',
})

interface ModelViewCacheEntry {
  id: string
  active: boolean
  resident: boolean
  suspended: boolean
  estimatedBytes: number
  geometries: number
  textures: number
  lastUsed: number
  suspend: (reason: string) => void
}

const entries = new Map<string, ModelViewCacheEntry>()
let clock = 0
let evictions = 0
let lastEvictionReason = ''
let lastEvictedIds: string[] = []
let lastEstimatedBytes: Record<string, number> = {}

function residentEntries(): ModelViewCacheEntry[] {
  return [...entries.values()].filter((entry) => entry.resident && !entry.suspended)
}

export interface ModelViewCacheSnapshot {
  policy: typeof MODEL_VIEW_CACHE_POLICY
  registeredViews: number
  activeViews: number
  residentViews: number
  suspendedViews: number
  estimatedResidentBytes: number
  residentGeometries: number
  residentTextures: number
  evictions: number
  lastEvictionReason: string
  lastEvictedIds: string[]
  lastEstimatedBytes: Record<string, number>
}

function snapshot(): ModelViewCacheSnapshot {
  const resident = residentEntries()
  return {
    policy: { ...MODEL_VIEW_CACHE_POLICY },
    registeredViews: entries.size,
    activeViews: [...entries.values()].filter((entry) => entry.active).length,
    residentViews: resident.length,
    suspendedViews: [...entries.values()].filter((entry) => entry.suspended).length,
    estimatedResidentBytes: resident.reduce((sum, entry) => sum + entry.estimatedBytes, 0),
    residentGeometries: resident.reduce((sum, entry) => sum + entry.geometries, 0),
    residentTextures: resident.reduce((sum, entry) => sum + entry.textures, 0),
    evictions,
    lastEvictionReason,
    lastEvictedIds: [...lastEvictedIds],
    lastEstimatedBytes: { ...lastEstimatedBytes },
  }
}

function publish(): void {
  const value = snapshot()
  syncModelCacheDiagnostics({
    residentViews: value.residentViews,
    suspendedViews: value.suspendedViews,
    evictions: value.evictions,
    estimatedResidentBytes: value.estimatedResidentBytes,
  })
  if (typeof window !== 'undefined') {
    Object.defineProperty(window, '__WAS_MODEL_CACHE__', {
      configurable: true,
      get: () => value,
    })
  }
}

function enforceRetainedModelBudget(): void {
  const policy = MODEL_VIEW_CACHE_POLICY
  let reason = ''
  let evicted: string[] = []
  while (true) {
    const resident = residentEntries()
    const totalBytes = resident.reduce((sum, entry) => sum + entry.estimatedBytes, 0)
    if (resident.length <= policy.maxResidentViews && totalBytes <= policy.maxResidentBytes) break
    const candidates = resident
      .filter((entry) => !entry.active)
      .sort((left, right) => left.lastUsed - right.lastUsed)
    if (!candidates.length) break
    const victim = candidates[0]
    reason = totalBytes > policy.maxResidentBytes ? 'bytes' : 'views'
    victim.suspended = true
    victim.resident = false
    lastEstimatedBytes[victim.id] = victim.estimatedBytes
    victim.estimatedBytes = 0
    victim.geometries = 0
    victim.textures = 0
    evictions += 1
    evicted.push(victim.id)
    victim.suspend(reason)
  }
  if (evicted.length) {
    lastEvictionReason = reason
    lastEvictedIds = evicted
  }
  publish()
}

export function registerModelView(id: string, suspend: (reason: string) => void): void {
  entries.set(id, {
    id,
    active: false,
    resident: false,
    suspended: false,
    estimatedBytes: 0,
    geometries: 0,
    textures: 0,
    lastUsed: ++clock,
    suspend,
  })
  publish()
}

export function unregisterModelView(id: string): void {
  entries.delete(id)
  delete lastEstimatedBytes[id]
  publish()
}

export function updateModelViewCache(
  id: string,
  patch: Partial<Pick<ModelViewCacheEntry, 'active' | 'resident' | 'suspended' | 'estimatedBytes' | 'geometries' | 'textures'>>,
): void {
  const entry = entries.get(id)
  if (!entry) return
  Object.assign(entry, patch)
  if (patch.active || patch.resident) entry.lastUsed = ++clock
  enforceRetainedModelBudget()
}

export function modelViewCacheSnapshot(): ModelViewCacheSnapshot {
  return snapshot()
}

publish()
