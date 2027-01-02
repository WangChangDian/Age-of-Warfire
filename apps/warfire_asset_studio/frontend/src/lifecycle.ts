export interface LifecycleDiagnostics {
  activeRenderLoops: number
  renderLoopStarts: number
  renderLoopStops: number
  activeAudio: number
  audioStarts: number
  audioStops: number
  blobUrlsCreated: number
  blobUrlsRevoked: number
  activeBlobUrls: number
  blobLeasesReleased: number
  disposedModels: number
  staleModelsDisposed: number
  activeRenderers: number
  renderersCreated: number
  renderersDisposed: number
  residentModelViews: number
  suspendedModelViews: number
  modelCacheEvictions: number
  estimatedResidentModelBytes: number
  renderedFrames: number
  animationUpdates: number
  websocketOpened: number
  websocketClosed: number
  activeWebSockets: number
}

export const lifecycleDiagnostics: LifecycleDiagnostics = {
  activeRenderLoops: 0,
  renderLoopStarts: 0,
  renderLoopStops: 0,
  activeAudio: 0,
  audioStarts: 0,
  audioStops: 0,
  blobUrlsCreated: 0,
  blobUrlsRevoked: 0,
  activeBlobUrls: 0,
  blobLeasesReleased: 0,
  disposedModels: 0,
  staleModelsDisposed: 0,
  activeRenderers: 0,
  renderersCreated: 0,
  renderersDisposed: 0,
  residentModelViews: 0,
  suspendedModelViews: 0,
  modelCacheEvictions: 0,
  estimatedResidentModelBytes: 0,
  renderedFrames: 0,
  animationUpdates: 0,
  websocketOpened: 0,
  websocketClosed: 0,
  activeWebSockets: 0,
}

export function markRenderLoopStarted(): void {
  lifecycleDiagnostics.activeRenderLoops += 1
  lifecycleDiagnostics.renderLoopStarts += 1
}

export function markRenderLoopStopped(): void {
  lifecycleDiagnostics.activeRenderLoops = Math.max(0, lifecycleDiagnostics.activeRenderLoops - 1)
  lifecycleDiagnostics.renderLoopStops += 1
}

export function markAudioStarted(): void {
  lifecycleDiagnostics.activeAudio += 1
  lifecycleDiagnostics.audioStarts += 1
}

export function markAudioStopped(): void {
  lifecycleDiagnostics.activeAudio = Math.max(0, lifecycleDiagnostics.activeAudio - 1)
  lifecycleDiagnostics.audioStops += 1
}

export function markBlobUrlCreated(): void {
  lifecycleDiagnostics.activeBlobUrls += 1
  lifecycleDiagnostics.blobUrlsCreated += 1
}

export function markBlobUrlRevoked(): void {
  lifecycleDiagnostics.activeBlobUrls = Math.max(0, lifecycleDiagnostics.activeBlobUrls - 1)
  lifecycleDiagnostics.blobUrlsRevoked += 1
}

export function markBlobLeaseReleased(): void {
  lifecycleDiagnostics.blobLeasesReleased += 1
}

export function markModelDisposed(): void {
  lifecycleDiagnostics.disposedModels += 1
}

export function markStaleModelDisposed(): void {
  lifecycleDiagnostics.staleModelsDisposed += 1
}

export function markRendererCreated(): void {
  lifecycleDiagnostics.activeRenderers += 1
  lifecycleDiagnostics.renderersCreated += 1
}

export function markRendererDisposed(): void {
  lifecycleDiagnostics.activeRenderers = Math.max(0, lifecycleDiagnostics.activeRenderers - 1)
  lifecycleDiagnostics.renderersDisposed += 1
}

export function syncModelCacheDiagnostics(snapshot: {
  residentViews: number
  suspendedViews: number
  evictions: number
  estimatedResidentBytes: number
}): void {
  lifecycleDiagnostics.residentModelViews = snapshot.residentViews
  lifecycleDiagnostics.suspendedModelViews = snapshot.suspendedViews
  lifecycleDiagnostics.modelCacheEvictions = snapshot.evictions
  lifecycleDiagnostics.estimatedResidentModelBytes = snapshot.estimatedResidentBytes
}

export function markRenderFrame(): void {
  lifecycleDiagnostics.renderedFrames += 1
}

export function markAnimationUpdate(): void {
  lifecycleDiagnostics.animationUpdates += 1
}

export function markWebSocketOpened(): void {
  lifecycleDiagnostics.activeWebSockets += 1
  lifecycleDiagnostics.websocketOpened += 1
}

export function markWebSocketClosed(): void {
  lifecycleDiagnostics.activeWebSockets = Math.max(0, lifecycleDiagnostics.activeWebSockets - 1)
  lifecycleDiagnostics.websocketClosed += 1
}

if (typeof window !== 'undefined') {
  Object.defineProperty(window, '__WAS_LIFECYCLE__', {
    configurable: true,
    get: () => ({ ...lifecycleDiagnostics }),
  })
}
