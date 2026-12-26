import { onBeforeUnmount, onMounted, ref, toValue, type MaybeRefOrGetter, type Ref } from 'vue'

export interface TabGuardSpec {
  key: string
  path: string
  /** Optional stable tab identity (for example "asset:<assetId>"). */
  tabKey?: MaybeRefOrGetter<string | null | undefined>
  /** A tab can own guards for more than one asset; do not collapse them to one key. */
  assetId?: MaybeRefOrGetter<string | null | undefined>
  label: string
  dirty: Ref<boolean>
  save?: () => Promise<boolean>
  discard?: () => void
}

export interface TabGuardTarget {
  tabKey?: string | null
  assetId?: string | null
  assetIds?: Array<string | null | undefined>
  path?: string | null
}

export interface TabGuardSnapshot {
  key: string
  path: string
  tabKey: string | null
  assetId: string | null
  label: string
  dirty: boolean
}

// A Set (rather than a key-indexed map) deliberately allows several guards to coexist
// for one tab/asset (Equipment + Rigging + Animation, etc.) without overwriting each other.
const registry = new Set<TabGuardSpec>()
const registryVersion = ref(0)

function normalized(value: unknown): string | null {
  if (typeof value !== 'string') return null
  const trimmed = value.trim()
  return trimmed || null
}

function guardAssetId(guard: TabGuardSpec): string | null {
  return normalized(toValue(guard.assetId))
}

function guardTabKey(guard: TabGuardSpec): string | null {
  return normalized(toValue(guard.tabKey))
}

export function registerTabGuard(spec: TabGuardSpec): () => void {
  registry.add(spec)
  registryVersion.value += 1
  return () => {
    if (registry.delete(spec)) registryVersion.value += 1
  }
}

export function useTabGuard(spec: TabGuardSpec): void {
  let dispose: (() => void) | null = null
  onMounted(() => {
    dispose = registerTabGuard(spec)
  })
  onBeforeUnmount(() => {
    dispose?.()
    dispose = null
  })
}

export function guardsForTab(target: TabGuardTarget): TabGuardSpec[] {
  void registryVersion.value
  const targetTabKey = normalized(target.tabKey)
  const targetAssetIds = new Set<string>()
  const primaryAssetId = normalized(target.assetId)
  if (primaryAssetId) targetAssetIds.add(primaryAssetId)
  for (const value of target.assetIds ?? []) {
    const assetId = normalized(value)
    if (assetId) targetAssetIds.add(assetId)
  }
  const targetPath = normalized(target.path)

  return [...registry].filter((guard) => {
    const assetId = guardAssetId(guard)
    const tabKey = guardTabKey(guard)

    if (targetTabKey) {
      if (tabKey) {
        if (tabKey !== targetTabKey) return false
        return targetAssetIds.size === 0 || (assetId !== null && targetAssetIds.has(assetId))
      }
      // Legacy guards that predate tabKey still match by their asset or path.
      if (targetAssetIds.size) return assetId !== null && targetAssetIds.has(assetId)
      return Boolean(targetPath) && guard.path === targetPath
    }

    if (targetAssetIds.size) return assetId !== null && targetAssetIds.has(assetId)
    if (targetPath) return guard.path === targetPath
    return false
  })
}

export function tabHasUnsavedChanges(target: TabGuardTarget): boolean {
  return guardsForTab(target).some((guard) => guard.dirty.value)
}

export function listTabGuards(): TabGuardSnapshot[] {
  void registryVersion.value
  return [...registry].map((guard) => ({
    key: guard.key,
    path: guard.path,
    tabKey: guardTabKey(guard),
    assetId: guardAssetId(guard),
    label: guard.label,
    dirty: guard.dirty.value,
  }))
}

if (typeof window !== 'undefined') {
  Object.defineProperty(window, '__WAS_TAB_GUARDS__', {
    configurable: true,
    get: () => listTabGuards(),
  })
}
