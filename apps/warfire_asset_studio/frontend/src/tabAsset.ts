import { computed, getCurrentInstance, onActivated, onBeforeUnmount, onDeactivated, ref, watch, type ComputedRef, type Ref } from 'vue'
import { store } from './store'
import type { AssetRecord } from './types'

export interface TabAssetBinding {
  assetId: Ref<string | null>
  asset: ComputedRef<AssetRecord | null>
  active: Ref<boolean>
  componentKey: string
  tabKey: ComputedRef<string>
  guardKey: (name: string) => string
}

let fallbackInstanceSerial = 0

/**
 * Binds a cached asset view to the asset it was opened for.
 *
 * App keys the route view by route + selectedAssetId. A background tab must never
 * re-read the global selectedAsset: it keeps the first asset id it was created with
 * and resolves only that id from the shared asset list.
 */
export function useTabAsset(): TabAssetBinding {
  const instance = getCurrentInstance()
  const instanceId = instance?.uid ?? `anon-${++fallbackInstanceSerial}`
  const componentKey = `tab-${instanceId}`
  const assetId = ref<string | null>(store.selectedAssetId || null)
  let stopBinding: (() => void) | null = null

  const bindInitial = (value: string | null | undefined): void => {
    if (assetId.value || !value) return
    assetId.value = value
    stopBinding?.()
    stopBinding = null
  }

  bindInitial(store.selectedAssetId)
  if (!assetId.value) {
    stopBinding = watch(
      () => store.selectedAssetId,
      (value) => bindInitial(value),
      { flush: 'sync' },
    )
  }

  const asset = computed<AssetRecord | null>(() => {
    const id = assetId.value
    if (!id) return null
    return store.assets.find((item) => item.id === id)
      ?? (store.selectedAsset?.id === id ? store.selectedAsset : null)
  })

  const active = ref(true)
  onActivated(() => { active.value = true })
  onDeactivated(() => { active.value = false })
  onBeforeUnmount(() => {
    stopBinding?.()
    stopBinding = null
  })

  const tabKey = computed(() => assetId.value ? `asset:${assetId.value}` : `instance:${componentKey}`)

  return {
    assetId,
    asset,
    active,
    componentKey,
    tabKey,
    guardKey: (name: string) => `${name}:${assetId.value || 'none'}:${componentKey}`,
  }
}
