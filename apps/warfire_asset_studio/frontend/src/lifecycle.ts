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

if (typeof window !== 'undefined') {
  Object.defineProperty(window, '__WAS_LIFECYCLE__', {
    configurable: true,
    get: () => ({ ...lifecycleDiagnostics }),
  })
}
