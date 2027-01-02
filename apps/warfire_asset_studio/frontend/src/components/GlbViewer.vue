<script setup lang="ts">
import { nextTick, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { acquireCachedBlobUrl, isAbortError, releaseCachedBlobUrl } from '../api'
import { applyBoneEdit } from '../boneTopology'
import { solveTwoBoneIk, twoBoneLengthError } from '../twoBoneIk'
import { BoneOverlay, cloneBoneRestMap, type BonePickPart } from '../threeBoneOverlay'
import type { BoneRestMap, BoneTopologyFrame, Vec3 } from '../types'
import {
  markModelDisposed,
  markAnimationUpdate,
  markRendererCreated,
  markRendererDisposed,
  markRenderFrame,
  markRenderLoopStarted,
  markRenderLoopStopped,
  markStaleModelDisposed,
} from '../lifecycle'
import { registerModelView, unregisterModelView, updateModelViewCache } from '../modelViewCache'

const props = withDefaults(defineProps<{
  glbUrl?: string | null
  interactive?: boolean
  compact?: boolean
  showGrid?: boolean
  showAxes?: boolean
  showSkeleton?: boolean
  wireframe?: boolean
  checker?: boolean
  clipName?: string | null
  playing?: boolean
  time?: number
  loop?: boolean
  speed?: number
  inPlace?: boolean
  viewDirection?: string
  cameraDistance?: number
  cameraYaw?: number | null
  cameraElevation?: number | null
  alignFeet?: boolean
  weightBrush?: boolean
  brushRadius?: number
  brushStrength?: number
  brushMode?: 'add' | 'subtract' | 'smooth'
  boneEdit?: boolean
  boneRest?: BoneRestMap | null
  boneSubtreeMove?: boolean
  boneIsolate?: boolean
  posePreview?: boolean
  poseMode?: 'fk' | 'ik'
  poseBone?: string | null
  poseFkRotation?: Vec3
  poseIkChain?: [string, string, string] | null
  poseIkTarget?: Vec3 | null
  poseIkPole?: Vec3 | null
  selectedBone?: string | null
  focusBone?: string | null
  focusNonce?: number
  snapStep?: number
  snapToMesh?: boolean
  skeletonXray?: boolean
  skeletonOpacity?: number
  showBoneLabels?: boolean
  modelOpacity?: number
  cacheWhenInactive?: boolean
}>(), {
  glbUrl: null,
  interactive: true,
  compact: false,
  showGrid: true,
  showAxes: true,
  showSkeleton: false,
  wireframe: false,
  checker: false,
  clipName: null,
  playing: false,
  time: 0,
  loop: true,
  speed: 1,
  inPlace: false,
  viewDirection: 'SE',
  cameraDistance: 0,
  cameraYaw: null,
  cameraElevation: null,
  alignFeet: false,
  weightBrush: false,
  brushRadius: 0.2,
  brushStrength: 0.5,
  brushMode: 'add',
  boneEdit: false,
  boneRest: null,
  boneSubtreeMove: false,
  boneIsolate: false,
  posePreview: false,
  poseMode: 'fk',
  poseBone: null,
  poseFkRotation: () => [0, 0, 0] as Vec3,
  poseIkChain: null,
  poseIkTarget: null,
  poseIkPole: () => [0, 0, -1] as Vec3,
  selectedBone: null,
  focusBone: null,
  focusNonce: 0,
  snapStep: 0.01,
  snapToMesh: true,
  skeletonXray: true,
  skeletonOpacity: 0.84,
  showBoneLabels: true,
  modelOpacity: 1,
  cacheWhenInactive: true,
})

const emit = defineEmits<{
  (e: 'ready', info: { clips: string[]; duration: number; bones: number; binds: number; triangles: number; meshes: number }): void
  (e: 'time', value: number): void
  (e: 'duration', value: number): void
  (e: 'error', message: string): void
  (e: 'ended'): void
  (e: 'camera', value: { yaw: number; elevation: number; distance: number; target: number[] }): void
  (e: 'brush', value: { center: number[]; radius: number; strength: number; mode: string; mesh: string }): void
  (e: 'bones-ready', value: { base: BoneRestMap; current: BoneRestMap; frame?: BoneTopologyFrame }): void
  (e: 'bone-select', value: { bone: string; part: BonePickPart }): void
  (e: 'bone-change', value: { bones: BoneRestMap; commit: boolean; reason: string; bone: string; part: BonePickPart }): void
  (e: 'pose-state', value: Record<string, unknown>): void
  (e: 'pose-target', value: { target: Vec3 }): void
  (e: 'clip-motion', value: Record<string, ClipMotionSummary>): void
}>()

interface ClipMotionSummary {
  hasHorizontalRootMotion: boolean
  maxHorizontalDisplacement: number
  maxVerticalDisplacement: number
  supported: boolean
  reason: string
  rootBones: string[]
  rootTranslationTracks: number
  rootRotationTracks: number
  nonRootRotationTracks: number
}

const host = ref<HTMLDivElement | null>(null)
const loading = ref(false)
const errorText = ref('')
const hasModel = ref(false)
const activeCameraDistance = ref(0)
const clipNames = ref<string[]>([])
const rafActive = ref(false)
const lifecycleState = ref<'deactivated' | 'hidden' | 'offscreen' | 'idle' | 'running'>('idle')
const modelLoadedAt = ref(0)
const firstFrameAt = ref(0)
const cameraYawDeg = ref(0)
const cameraElevationDeg = ref(0)
const viewerCacheId = `glb-viewer-${typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
  ? crypto.randomUUID()
  : `${Date.now()}-${Math.random().toString(36).slice(2)}`}`

let renderer: THREE.WebGLRenderer | null = null
let scene: THREE.Scene | null = null
let camera: THREE.PerspectiveCamera | null = null
let controls: OrbitControls | null = null
let mixer: THREE.AnimationMixer | null = null
let activeAction: THREE.AnimationAction | null = null
let actions = new Map<string, THREE.AnimationAction>()
let rawClipList: THREE.AnimationClip[] = []
let activeClipList: THREE.AnimationClip[] = []
let bonesList: THREE.Bone[] = []
let rootBoneNames: string[] = []
let rootBonesByName = new Map<string, THREE.Bone>()
let rootRestPositions = new Map<string, THREE.Vector3>()
let restBoneQuaternions = new Map<string, THREE.Quaternion>()
let clipMotionSummaries: Record<string, ClipMotionSummary> = {}
let model: THREE.Object3D | null = null
let boneOverlay: BoneOverlay | null = null
let gridHelper: THREE.GridHelper | null = null
let axesHelper: THREE.AxesHelper | null = null
let resizeObserver: ResizeObserver | null = null
let intersectionObserver: IntersectionObserver | null = null
let raf = 0
let lastFrame = 0
let needsRender = true
let loadGeneration = 0
let modelRadius = 1.5
let modelCenter = new THREE.Vector3()
let modelMinY = 0
let applyingExternalCamera = false
let animateFrame: ((now: number) => void) | null = null
let componentActive = false
let pageVisible = true
let inViewport = true
let renderLoopActive = false
let visibilityAttached = false
let leasedBlobPath: string | null = null
let leasedBlobUrl: string | null = null
let loadedUrl: string | null = null
let playbackPausedByInactive = false
let sceneSuspended = false
let mountedReady = false
let activationSerial = 0
let modelEstimatedBytes = 0
let modelGeometryCount = 0
let modelTextureCount = 0
let brushCursor: THREE.Mesh | null = null
let brushPainting = false
let lastBrushAt = 0
let lastBrushPoint: THREE.Vector3 | null = null
const brushRaycaster = new THREE.Raycaster()
const brushPointer = new THREE.Vector2()
const boneRaycaster = new THREE.Raycaster()
const bonePointer = new THREE.Vector2()
let boneDrag: {
  pointerId: number
  bone: string
  part: BonePickPart
  startRest: BoneRestMap
  plane: THREE.Plane
  startWorld: THREE.Vector3
  startAnchor: THREE.Vector3
  lastSnapPoint: THREE.Vector3 | null
  lastSnapDepth: number | null
  snapAmbiguous: boolean
  changed: boolean
} | null = null
let poseDrag: { pointerId: number; plane: THREE.Plane; startTarget: Vec3; chain: [string, string, string] } | null = null
let boneClickCandidate: { pointerId: number; bone: string; part: BonePickPart; x: number; y: number } | null = null
let hoveredBone: string | null = null
let savedCameraState: {
  position: [number, number, number]
  target: [number, number, number]
  near: number
  far: number
  distance: number
} | null = null
const modelMaterialOriginals = new Map<THREE.Material, { transparent: boolean; opacity: number; depthWrite: boolean }>()

function loopAllowed(): boolean {
  return componentActive && pageVisible && inViewport && Boolean(renderer) && Boolean(animateFrame)
    && Boolean(props.glbUrl) && Boolean(model)
}

function updateLifecycleState(): void {
  if (!componentActive) lifecycleState.value = 'deactivated'
  else if (!pageVisible) lifecycleState.value = 'hidden'
  else if (!inViewport) lifecycleState.value = 'offscreen'
  else if (!animateFrame) lifecycleState.value = 'idle'
  else lifecycleState.value = renderLoopActive ? 'running' : 'idle'
}

function stopRenderLoop(): void {
  if (raf) {
    cancelAnimationFrame(raf)
    raf = 0
  }
  if (renderLoopActive) {
    renderLoopActive = false
    markRenderLoopStopped()
  }
  rafActive.value = false
  updateLifecycleState()
}

function scheduleRender(): void {
  needsRender = true
  if (componentActive && renderer && animateFrame && !renderLoopActive) syncRenderLoop()
}

function startRenderLoop(): void {
  if (!loopAllowed() || renderLoopActive || !animateFrame) {
    updateLifecycleState()
    return
  }
  renderLoopActive = true
  rafActive.value = true
  markRenderLoopStarted()
  updateLifecycleState()
  lastFrame = performance.now()
  raf = requestAnimationFrame(animateFrame)
}

function pausePlaybackForInactive(): void {
  if (!activeAction || activeAction.paused) return
  activeAction.paused = true
  playbackPausedByInactive = true
}

function resumePlaybackIfActive(): void {
  if (!componentActive || !activeAction || !props.playing) {
    playbackPausedByInactive = false
    return
  }
  const clip = activeAction.getClip()
  if (!props.loop && activeAction.time >= clip.duration - 0.001) activeAction.time = 0
  activeAction.paused = false
  activeAction.play()
  playbackPausedByInactive = false
}

function syncRenderLoop(): void {
  if (loopAllowed()) {
    startRenderLoop()
    if (playbackPausedByInactive) resumePlaybackIfActive()
  } else {
    pausePlaybackForInactive()
    stopRenderLoop()
  }
}

function onDocumentVisibility(): void {
  pageVisible = !document.hidden
  syncRenderLoop()
}

function attachVisibilityListener(): void {
  if (visibilityAttached || !componentActive || typeof document === 'undefined') return
  document.addEventListener('visibilitychange', onDocumentVisibility)
  visibilityAttached = true
}

function detachVisibilityListener(): void {
  if (!visibilityAttached || typeof document === 'undefined') return
  document.removeEventListener('visibilitychange', onDocumentVisibility)
  visibilityAttached = false
}

function rectIntersectsViewport(): boolean {
  if (!host.value) return true
  const rect = host.value.getBoundingClientRect()
  return rect.width > 0 && rect.height > 0 && rect.bottom > 0 && rect.right > 0 && rect.top < window.innerHeight && rect.left < window.innerWidth
}

function attachIntersectionObserver(): void {
  if (!host.value || intersectionObserver) return
  inViewport = rectIntersectsViewport()
  if (typeof IntersectionObserver === 'undefined') {
    syncRenderLoop()
    return
  }
  intersectionObserver = new IntersectionObserver((entries) => {
    const entry = entries[entries.length - 1]
    inViewport = Boolean(entry?.isIntersecting && entry.intersectionRatio > 0)
    syncRenderLoop()
  }, { threshold: [0, 0.01, 0.25] })
  intersectionObserver.observe(host.value)
  syncRenderLoop()
}

function detachIntersectionObserver(): void {
  intersectionObserver?.disconnect()
  intersectionObserver = null
}

function releaseBlobLease(onlyGeneration?: number): void {
  if (onlyGeneration !== undefined && onlyGeneration !== loadGeneration) return
  if (!leasedBlobPath) return
  releaseCachedBlobUrl(leasedBlobPath)
  leasedBlobPath = null
  leasedBlobUrl = null
}

function cancelPendingLoad(): void {
  loadGeneration += 1
  loading.value = false
  releaseBlobLease()
}

function isCurrent(generation: number): boolean {
  return generation === loadGeneration
}

function disposeObjectTree(root: THREE.Object3D): void {
  const geometries = new Set<THREE.BufferGeometry>()
  const materials = new Set<THREE.Material>()
  const skeletons = new Set<THREE.Skeleton>()
  root.traverse((obj) => {
    const mesh = obj as THREE.Mesh
    if (mesh.geometry) geometries.add(mesh.geometry)
    const meshMaterials = Array.isArray(mesh.material) ? mesh.material : mesh.material ? [mesh.material] : []
    for (const material of meshMaterials) materials.add(material)
    const skinned = obj as THREE.SkinnedMesh
    if (skinned.isSkinnedMesh && skinned.skeleton) skeletons.add(skinned.skeleton)
  })
  const textures = new Set<THREE.Texture>()
  for (const material of materials) {
    for (const value of Object.values(material as unknown as Record<string, unknown>)) {
      if (value instanceof THREE.Texture) textures.add(value)
    }
    material.dispose()
  }
  for (const geometry of geometries) geometry.dispose()
  for (const texture of textures) texture.dispose()
  for (const skeleton of skeletons) {
    if (typeof skeleton.dispose === 'function') skeleton.dispose()
  }
}

function measureModelResources(root: THREE.Object3D): { bytes: number; geometries: number; textures: number } {
  const geometries = new Set<THREE.BufferGeometry>()
  const textures = new Set<THREE.Texture>()
  root.traverse((obj) => {
    const mesh = obj as THREE.Mesh
    if (mesh.geometry) geometries.add(mesh.geometry)
    const materials = Array.isArray(mesh.material) ? mesh.material : mesh.material ? [mesh.material] : []
    for (const material of materials) {
      for (const value of Object.values(material as unknown as Record<string, unknown>)) {
        if (value instanceof THREE.Texture) textures.add(value)
      }
    }
  })
  let bytes = 0
  for (const geometry of geometries) {
    for (const attribute of Object.values(geometry.attributes)) {
      const array = (attribute as { array?: ArrayBufferView }).array
      if (array?.byteLength) bytes += array.byteLength
    }
    const indexArray = geometry.index?.array
    if (indexArray?.byteLength) bytes += indexArray.byteLength
  }
  for (const texture of textures) {
    const image = texture.image as { width?: number; height?: number } | undefined
    if (Number(image?.width) > 0 && Number(image?.height) > 0) bytes += Number(image?.width) * Number(image?.height) * 4
  }
  return {
    bytes: Math.max(0, Math.round(bytes)),
    geometries: geometries.size,
    textures: textures.size,
  }
}

function disposeBoneOverlay(): void {
  boneOverlay?.dispose()
  boneOverlay = null
  boneDrag = null
  poseDrag = null
  boneClickCandidate = null
  hoveredBone = null
}

function clearModel(): void {
  if (mixer) {
    mixer.stopAllAction()
    if (model) mixer.uncacheRoot(model)
    mixer = null
  }
  activeAction = null
  actions.clear()
  rawClipList = []
  activeClipList = []
  bonesList = []
  rootBoneNames = []
  rootBonesByName.clear()
  rootRestPositions.clear()
  restBoneQuaternions.clear()
  clipMotionSummaries = {}
  clipNames.value = []
  disposeBoneOverlay()
  if (model) {
    if (scene) scene.remove(model)
    disposeObjectTree(model)
    markModelDisposed()
  }
  model = null
  modelEstimatedBytes = 0
  modelGeometryCount = 0
  modelTextureCount = 0
  updateModelViewCache(viewerCacheId, { resident: false, estimatedBytes: 0, geometries: 0, textures: 0 })
  modelMaterialOriginals.clear()
  loadedUrl = null
  playbackPausedByInactive = false
  brushPainting = false
  lastBrushPoint = null
  if (brushCursor) brushCursor.visible = false
  hasModel.value = false
  modelLoadedAt.value = 0
  firstFrameAt.value = 0
  scheduleRender()
}

function brushCursorRadius(): number {
  const radius = Number(props.brushRadius)
  return Number.isFinite(radius) ? Math.max(0.005, Math.min(10, radius)) : 0.2
}

function updateBrushCursor(point: THREE.Vector3 | null): void {
  if (!brushCursor) return
  if (!point || !props.weightBrush) {
    brushCursor.visible = false
    scheduleRender()
    return
  }
  brushCursor.position.copy(point)
  brushCursor.scale.setScalar(brushCursorRadius())
  brushCursor.visible = true
  const material = brushCursor.material as THREE.MeshBasicMaterial
  material.color.set(props.brushMode === 'subtract' ? 0xff8c55 : props.brushMode === 'smooth' ? 0x67d9ff : 0x65f0a6)
  scheduleRender()
}

function raycastBrush(event: PointerEvent): { point: THREE.Vector3; mesh: string } | null {
  if (!model || !camera || !renderer) return null
  const rect = renderer.domElement.getBoundingClientRect()
  if (rect.width <= 0 || rect.height <= 0) return null
  brushPointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1
  brushPointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1
  brushRaycaster.setFromCamera(brushPointer, camera)
  const hits = brushRaycaster.intersectObject(model, true).filter((hit) => {
    const mesh = hit.object as THREE.Mesh
    return Boolean(mesh.isMesh && mesh.visible)
  })
  const hit = hits[0]
  if (!hit) return null
  return { point: hit.point.clone(), mesh: hit.object.name || 'mesh' }
}

function emitBrushStroke(hit: { point: THREE.Vector3; mesh: string }): void {
  emit('brush', {
    center: [hit.point.x, hit.point.y, hit.point.z],
    radius: brushCursorRadius(),
    strength: Math.max(0.01, Math.min(1, Number(props.brushStrength) || 0.5)),
    mode: props.brushMode,
    mesh: hit.mesh,
  })
  lastBrushPoint = hit.point.clone()
  lastBrushAt = performance.now()
}

function onBrushPointerMove(event: PointerEvent): void {
  if (!props.weightBrush || props.boneEdit) return
  const hit = raycastBrush(event)
  updateBrushCursor(hit?.point ?? null)
  if (!hit || !brushPainting) return
  const now = performance.now()
  const moved = lastBrushPoint ? hit.point.distanceTo(lastBrushPoint) : Infinity
  if (now - lastBrushAt < 35 && moved < brushCursorRadius() * 0.12) return
  emitBrushStroke(hit)
}

function onBrushPointerDown(event: PointerEvent): void {
  if (!props.weightBrush || props.boneEdit || event.button !== 0) return
  const hit = raycastBrush(event)
  if (!hit) return
  event.preventDefault()
  event.stopPropagation()
  brushPainting = true
  try {
    renderer?.domElement.setPointerCapture(event.pointerId)
  } catch {
    // Synthetic tests do not always implement pointer capture.
  }
  updateBrushCursor(hit.point)
  emitBrushStroke(hit)
}

function onBrushPointerUp(event: PointerEvent): void {
  if (!brushPainting) return
  brushPainting = false
  try {
    if (renderer?.domElement.hasPointerCapture(event.pointerId)) renderer.domElement.releasePointerCapture(event.pointerId)
  } catch {
    // Ignore synthetic pointer capture failures.
  }
}

function onBrushPointerLeave(): void {
  if (!brushPainting) updateBrushCursor(null)
}

function applyInteractionMode(): void {
  if (!controls) return
  // Bone editing keeps OrbitControls available: a pointer that hits a joint or
  // bone is captured for editing, while empty-space drags rotate and wheel
  // zooms the view for depth adjustment from another angle.
  const enabled = Boolean(props.interactive) && !props.weightBrush
  controls.enabled = enabled
  controls.enablePan = enabled
  controls.enableRotate = enabled
  controls.enableZoom = enabled
  if (!props.weightBrush || props.boneEdit) updateBrushCursor(null)
  scheduleRender()
}

function triangleCount(root: THREE.Object3D): { triangles: number; meshes: number } {
  let triangles = 0
  let meshes = 0
  root.traverse((obj) => {
    const mesh = obj as THREE.Mesh
    if (!mesh.isMesh || !mesh.geometry) return
    meshes += 1
    const geom = mesh.geometry as THREE.BufferGeometry
    if (geom.index) triangles += Math.floor(geom.index.count / 3)
    else {
      const pos = geom.getAttribute('position')
      if (pos) triangles += Math.floor(pos.count / 3)
    }
  })
  return { triangles, meshes }
}

function boxFor(root: THREE.Object3D): THREE.Box3 {
  const box = new THREE.Box3().setFromObject(root)
  if (box.isEmpty()) return new THREE.Box3(new THREE.Vector3(-1, 0, -1), new THREE.Vector3(1, 1, 1))
  return box
}

const DIRECTIONS: Record<string, number> = {
  N: 0,
  NE: Math.PI / 4,
  E: Math.PI / 2,
  SE: (3 * Math.PI) / 4,
  S: Math.PI,
  SW: (-3 * Math.PI) / 4,
  W: -Math.PI / 2,
  NW: -Math.PI / 4,
  FRONT: 0,
  ISO: (3 * Math.PI) / 4,
}

function applyCameraView(direction = 'SE'): void {
  if (!camera || !controls) return
  const az = props.cameraYaw != null ? props.cameraYaw : (DIRECTIONS[String(direction).toUpperCase()] ?? DIRECTIONS.SE)
  const elevation = props.cameraElevation != null ? props.cameraElevation : (props.compact ? 0.16 : 0.28)
  const verticalFov = THREE.MathUtils.degToRad(camera.fov)
  const aspect = Math.max(0.3, camera.aspect || 1)
  const horizontalFov = 2 * Math.atan(Math.tan(verticalFov * 0.5) * aspect)
  const limitingFov = Math.min(verticalFov, horizontalFov)
  const focusOffset = props.alignFeet ? Math.abs(modelCenter.y - modelMinY) : 0
  const fitRadius = Math.hypot(modelRadius, focusOffset)
  const fitDistance = fitRadius / Math.max(0.12, Math.sin(limitingFov * 0.5)) * (props.compact ? 1.0 : 1.12)
  const distance = props.cameraDistance > 0 ? props.cameraDistance : Math.max(2.0, fitDistance)
  activeCameraDistance.value = distance
  const targetX = modelCenter.x
  const targetY = props.alignFeet ? modelMinY : modelCenter.y
  const targetZ = modelCenter.z
  const cosE = Math.cos(elevation)
  camera.position.set(
    targetX + Math.sin(az) * cosE * distance,
    targetY + Math.sin(elevation) * distance,
    targetZ + Math.cos(az) * cosE * distance,
  )
  camera.near = Math.max(0.01, distance / 80)
  camera.far = Math.max(100, distance * 40)
  camera.updateProjectionMatrix()
  applyingExternalCamera = true
  controls.target.set(targetX, targetY, targetZ)
  controls.update()
  applyingExternalCamera = false
  captureCameraState()
  scheduleRender()
}

function captureCameraState(): void {
  if (!camera || !controls) return
  const offset = camera.position.clone().sub(controls.target)
  const distance = Math.max(0.001, offset.length())
  const yaw = Math.atan2(offset.x, offset.z)
  const elevation = Math.asin(Math.max(-1, Math.min(1, offset.y / distance)))
  activeCameraDistance.value = distance
  cameraYawDeg.value = THREE.MathUtils.radToDeg(yaw)
  cameraElevationDeg.value = THREE.MathUtils.radToDeg(elevation)
  savedCameraState = {
    position: camera.position.toArray() as [number, number, number],
    target: controls.target.toArray() as [number, number, number],
    near: camera.near,
    far: camera.far,
    distance,
  }
}

function restoreCameraState(): boolean {
  if (!savedCameraState || !camera || !controls) return false
  camera.position.fromArray(savedCameraState.position)
  controls.target.fromArray(savedCameraState.target)
  camera.near = savedCameraState.near
  camera.far = savedCameraState.far
  camera.updateProjectionMatrix()
  controls.update()
  activeCameraDistance.value = savedCameraState.distance
  scheduleRender()
  return true
}

function resetView(): boolean {
  if (!camera || !controls || !hasModel.value) return false
  savedCameraState = null
  applyCameraView(props.viewDirection)
  return true
}

defineExpose({ resetView })

function applyBoneFocus(name: string | null | undefined): void {
  if (!name || !camera || !controls || !boneOverlay) return
  const node = boneOverlay.getRestMap()[name]
  if (!node) return
  const head = new THREE.Vector3(...node.head)
  const tail = new THREE.Vector3(...node.tail)
  const target = head.clone().lerp(tail, 0.5)
  const boneLength = head.distanceTo(tail)
  const direction = camera.position.clone().sub(controls.target)
  if (direction.lengthSq() <= 1e-10) direction.set(0, 0, 1)
  direction.normalize()
  const distance = THREE.MathUtils.clamp(
    Math.max(boneLength * 5.2, modelRadius * 0.85),
    0.7,
    Math.max(2.0, modelRadius * 4.0),
  )
  controls.target.copy(target)
  camera.position.copy(target).addScaledVector(direction, distance)
  camera.near = Math.max(0.005, distance / 120)
  camera.far = Math.max(100, distance * 60)
  camera.updateProjectionMatrix()
  controls.update()
  activeCameraDistance.value = distance
  captureCameraState()
  scheduleRender()
}

function updateGrid(): void {
  if (!scene) return
  if (gridHelper) {
    scene.remove(gridHelper)
    gridHelper.dispose()
    gridHelper = null
  }
  if (props.showGrid) {
    const span = Math.max(4, Math.ceil(modelRadius * 4.2))
    gridHelper = new THREE.GridHelper(span, Math.max(8, Math.round(span * 2)), 0x4f5d6c, 0x2a333f)
    gridHelper.position.set(modelCenter.x, modelMinY - 0.001, modelCenter.z)
    scene.add(gridHelper)
  }
  scheduleRender()
}

function rebuildAxes(): void {
  if (!scene) return
  if (axesHelper) {
    scene.remove(axesHelper)
    axesHelper.dispose()
    axesHelper = null
  }
  if (props.showAxes && !props.compact) {
    const size = Math.max(0.3, Math.min(1.2, modelRadius * 0.35))
    axesHelper = new THREE.AxesHelper(size)
    axesHelper.position.set(modelCenter.x, modelMinY, modelCenter.z)
    scene.add(axesHelper)
  }
  scheduleRender()
}

function applyBoneOverlayAppearance(): void {
  if (!boneOverlay) return
  boneOverlay.group.visible = Boolean(props.showSkeleton)
  boneOverlay.setSelected(props.selectedBone || null)
  boneOverlay.setAppearance({
    xray: props.skeletonXray,
    opacity: Math.max(0.15, Math.min(1, Number(props.skeletonOpacity) || 0.84)),
    showLabels: Boolean(props.showBoneLabels),
  })
  boneOverlay.setIsolation(props.boneIsolate && props.boneEdit ? (props.selectedBone || null) : null)
  scheduleRender()
}

function captureModelMaterials(): void {
  modelMaterialOriginals.clear()
  if (!model) return
  model.traverse((object) => {
    const mesh = object as THREE.Mesh
    if (!mesh.isMesh) return
    const materials = Array.isArray(mesh.material) ? mesh.material : mesh.material ? [mesh.material] : []
    for (const material of materials) {
      if (!modelMaterialOriginals.has(material)) {
        modelMaterialOriginals.set(material, {
          transparent: material.transparent,
          opacity: material.opacity,
          depthWrite: material.depthWrite,
        })
      }
    }
  })
}

function applyModelOpacity(): void {
  if (!model) return
  const opacity = Math.max(0.05, Math.min(1, Number(props.modelOpacity) || 1))
  const translucent = opacity < 0.995
  for (const [material, original] of modelMaterialOriginals) {
    material.transparent = translucent ? true : original.transparent
    material.opacity = translucent ? original.opacity * opacity : original.opacity
    material.depthWrite = translucent ? false : original.depthWrite
    material.needsUpdate = true
  }
  scheduleRender()
}

function buildBoneOverlay(): void {
  disposeBoneOverlay()
  if (!scene || !model) return
  boneOverlay = new BoneOverlay(scene)
  boneOverlay.setOccluder(model)
  const ready = boneOverlay.build(model, modelRadius, props.boneRest)
  if (camera && renderer) boneOverlay.setSpatialView(camera, renderer.domElement.clientHeight)
  applyBoneOverlayAppearance()
  const editableRest = props.boneEdit
    ? cloneBoneRestMap(props.boneRest || ready.base)
    : null
  if (editableRest) {
    boneOverlay.setRestMode(true)
    boneOverlay.setRestOverride(editableRest, true)
  } else {
    boneOverlay.setRestMode(false)
    boneOverlay.setRestOverride(props.boneRest, false)
  }
  applyBoneOverlayAppearance()
  if (props.posePreview) applyPosePreview()
  emit('bones-ready', { base: ready.base, current: cloneBoneRestMap(editableRest || ready.current), frame: boneOverlay.getTopologyFrame() })
  scheduleRender()
}

function syncBoneOverlayRest(): void {
  if (!boneOverlay) return
  if (props.boneEdit) {
    boneOverlay.setRestMode(true)
    boneOverlay.setRestOverride(props.boneRest || boneOverlay.getBaseRestMap(), true)
  } else {
    boneOverlay.setRestMode(false)
    boneOverlay.setRestOverride(props.boneRest, false)
  }
  scheduleRender()
}

function restoreBoneOverlayAnimation(): void {
  if (!boneOverlay) return
  boneOverlay.restoreBaseSkeleton()
  boneOverlay.setRestMode(false)
  boneOverlay.setRestOverride(props.boneRest, false)
  applyBoneOverlayAppearance()
}

function setClip(name: string | null | undefined, seekTime = props.time): void {
  if (!mixer || !actions.size) return
  if (props.posePreview) {
    if (activeAction) activeAction.paused = true
    updateAnimationDiagnostics()
    return
  }
  const nextName = name && actions.has(name) ? name : clipNames.value[0]
  if (!nextName) return
  const next = actions.get(nextName)
  if (!next) return
  if (props.boneEdit) {
    if (activeAction && activeAction !== next) activeAction.stop()
    activeAction = null
    emit('duration', next.getClip().duration)
    emit('time', Math.max(0, Math.min(seekTime || 0, next.getClip().duration)))
    scheduleRender()
    updateAnimationDiagnostics()
    return
  }
  if (activeAction && activeAction !== next) activeAction.stop()
  activeAction = next
  activeAction.reset()
  activeAction.enabled = true
  activeAction.setEffectiveTimeScale(props.speed || 1)
  activeAction.setEffectiveWeight(1)
  activeAction.setLoop(props.loop ? THREE.LoopRepeat : THREE.LoopOnce, props.loop ? Infinity : 1)
  activeAction.clampWhenFinished = !props.loop
  activeAction.time = Math.max(0, Math.min(seekTime || 0, next.getClip().duration))
  activeAction.paused = !props.playing || props.boneEdit
  activeAction.play()
  mixer.update(0)
  emit('duration', next.getClip().duration)
  emit('time', activeAction.time)
  scheduleRender()
  updateAnimationDiagnostics()
}

function updateBonePointer(event: PointerEvent): boolean {
  if (!camera || !renderer) return false
  const rect = renderer.domElement.getBoundingClientRect()
  if (rect.width <= 0 || rect.height <= 0) return false
  bonePointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1
  bonePointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1
  boneRaycaster.setFromCamera(bonePointer, camera)
  return true
}

function raycastBone(event: PointerEvent) {
  if (!boneOverlay || !props.showSkeleton || props.weightBrush) return null
  if (!updateBonePointer(event)) return null
  return boneOverlay.raycast(boneRaycaster)
}

const BONE_SCREEN_DIAGNOSTIC_KEYS = [
  'boneHeadScreen',
  'boneTailScreen',
  'boneLabelText',
  'boneLabelScreenWidth',
  'boneLabelScreenHeight',
  'boneLabelScreenCenter',
  'boneModelCenterScreen',
  'boneModelRadiusScreen',
  'boneCalloutVisible',
  'boneCalloutStart',
  'boneCalloutEnd',
  'boneJointDiameter',
  'boneSegmentDiameter',
  'bonePickDiameter',
  'boneRestStatus',
  'boneRestSignature',
  'boneJointVisualCount',
  'boneEndpointCount',
  'boneOffsetBranchCount',
  'bonePickTargetCount',
  'boneIsolatedCount',
  'boneIsolateBone',
] as const

function clearBoneScreenDiagnostics(root: HTMLElement): void {
  for (const key of BONE_SCREEN_DIAGNOSTIC_KEYS) delete root.dataset[key]
}

function updateSelectedBoneScreenDiagnostics(): void {
  const root = host.value?.closest('.glb-viewer') as HTMLElement | null
  if (!root) return
  if ((!props.boneEdit && !props.posePreview) || !props.selectedBone || !boneOverlay || !camera || !renderer) {
    clearBoneScreenDiagnostics(root)
    return
  }
  const activeBoneOverlay = boneOverlay
  const activeCamera = camera
  const activeRenderer = renderer
  const endpoints = activeBoneOverlay.getDisplayedBoneEndpoints(props.selectedBone)
  if (!endpoints) {
    clearBoneScreenDiagnostics(root)
    return
  }
  const width = Math.max(1, activeRenderer.domElement.clientWidth)
  const height = Math.max(1, activeRenderer.domElement.clientHeight)
  const projectVector = (point: THREE.Vector3): [number, number] => {
    const ndc = point.clone().project(activeCamera)
    return [(ndc.x + 1) * 0.5 * width, (1 - ndc.y) * 0.5 * height]
  }
  const project = (point: [number, number, number]): [number, number] => projectVector(new THREE.Vector3(point[0], point[1], point[2]))
  const head = projectVector(endpoints.head)
  const tail = projectVector(endpoints.tail)
  root.dataset.boneHeadScreen = `${head[0].toFixed(2)},${head[1].toFixed(2)}`
  root.dataset.boneTailScreen = `${tail[0].toFixed(2)},${tail[1].toFixed(2)}`
  const label = activeBoneOverlay.getLabelMetrics(props.selectedBone)
  if (!label) {
    clearBoneScreenDiagnostics(root)
    return
  }
  const cameraRight = new THREE.Vector3(1, 0, 0).applyQuaternion(activeCamera.quaternion)
  const cameraUp = new THREE.Vector3(0, 1, 0).applyQuaternion(activeCamera.quaternion)
  const left = projectVector(label.position.clone().addScaledVector(cameraRight, -label.worldWidth / 2))
  const right = projectVector(label.position.clone().addScaledVector(cameraRight, label.worldWidth / 2))
  const bottom = projectVector(label.position.clone().addScaledVector(cameraUp, -label.worldHeight / 2))
  const top = projectVector(label.position.clone().addScaledVector(cameraUp, label.worldHeight / 2))
  const labelCenter = projectVector(label.position)
  const modelCenterScreen = projectVector(modelCenter)
  const radiusScreen = projectVector(modelCenter.clone().addScaledVector(cameraRight, modelRadius))
  root.dataset.boneLabelText = label.text
  root.dataset.boneLabelScreenWidth = Math.abs(right[0] - left[0]).toFixed(2)
  root.dataset.boneLabelScreenHeight = Math.abs(top[1] - bottom[1]).toFixed(2)
  root.dataset.boneLabelScreenCenter = `${labelCenter[0].toFixed(2)},${labelCenter[1].toFixed(2)}`
  root.dataset.boneModelCenterScreen = `${modelCenterScreen[0].toFixed(2)},${modelCenterScreen[1].toFixed(2)}`
  root.dataset.boneModelRadiusScreen = Math.abs(radiusScreen[0] - modelCenterScreen[0]).toFixed(2)
  const callout = activeBoneOverlay.getCalloutMetrics()
  if (callout.active) {
    const start = projectVector(callout.start)
    const end = projectVector(callout.end)
    root.dataset.boneCalloutVisible = 'true'
    root.dataset.boneCalloutStart = `${start[0].toFixed(2)},${start[1].toFixed(2)}`
    root.dataset.boneCalloutEnd = `${end[0].toFixed(2)},${end[1].toFixed(2)}`
  } else {
    delete root.dataset.boneCalloutVisible
    delete root.dataset.boneCalloutStart
    delete root.dataset.boneCalloutEnd
  }
  const visualMetrics = activeBoneOverlay.getBoneVisualMetrics(props.selectedBone)
  if (visualMetrics) {
    root.dataset.boneJointDiameter = visualMetrics.jointDiameterPx.toFixed(2)
    root.dataset.boneSegmentDiameter = visualMetrics.segmentDiameterPx.toFixed(2)
    root.dataset.bonePickDiameter = visualMetrics.pickDiameterPx.toFixed(2)
  } else {
    delete root.dataset.boneJointDiameter
    delete root.dataset.boneSegmentDiameter
    delete root.dataset.bonePickDiameter
  }
  const restMeta = activeBoneOverlay.getRestMetadataInfo()
  root.dataset.boneRestStatus = restMeta.status
  root.dataset.boneRestSignature = restMeta.signature || ''
  const topology = activeBoneOverlay.getTopologyMetrics()
  root.dataset.boneJointVisualCount = String(topology.jointVisualCount)
  root.dataset.boneEndpointCount = String(topology.endpointCount)
  root.dataset.boneOffsetBranchCount = String(topology.offsetBranchCount)
  root.dataset.bonePickTargetCount = String(topology.pickTargetCount)
  root.dataset.boneIsolatedCount = String(topology.isolatedBoneCount)
  root.dataset.boneIsolateBone = topology.isolateBone || ''
}

interface ModelSnapResult {
  point: THREE.Vector3
  depth: number
  thickness: number
  ambiguous: boolean
  candidateCount: number
}

const POSE_DIAGNOSTIC_KEYS = [
  'posePreview',
  'poseMode',
  'poseIkReachable',
  'poseIkClamped',
  'poseIkReason',
  'poseIkBendAngle',
  'poseIkTargetError',
  'poseBoneLengthError',
  'poseBoneRestDirty',
  'poseFkRotation',
  'poseIkAdjustedTarget',
  'poseIkRoot',
  'poseIkEnd',
  'poseFkHead',
  'poseFkTail',
] as const

function writeBoneSnapDiagnostics(values: Record<string, string | number | boolean>): void {
  const root = host.value?.closest('.glb-viewer') as HTMLElement | null
  if (!root) return
  for (const [key, value] of Object.entries(values)) {
    root.dataset[key] = typeof value === 'boolean' ? (value ? 'true' : 'false') : String(value)
  }
}

function clearPoseDiagnostics(): void {
  const root = host.value?.closest('.glb-viewer') as HTMLElement | null
  if (!root) return
  for (const key of POSE_DIAGNOSTIC_KEYS) delete root.dataset[key]
}

function writePoseDiagnostics(values: Record<string, string | number | boolean>): void {
  const root = host.value?.closest('.glb-viewer') as HTMLElement | null
  if (!root) return
  clearPoseDiagnostics()
  for (const [key, value] of Object.entries(values)) {
    root.dataset[key] = typeof value === 'boolean' ? (value ? 'true' : 'false') : String(value)
  }
}

function vecFrom(value: Vec3): THREE.Vector3 {
  return new THREE.Vector3(Number(value[0]) || 0, Number(value[1]) || 0, Number(value[2]) || 0)
}

function setBoneWorldQuaternion(bone: THREE.Bone, desiredWorld: THREE.Quaternion): void {
  const parentWorld = bone.parent
    ? bone.parent.getWorldQuaternion(new THREE.Quaternion())
    : new THREE.Quaternion()
  bone.quaternion.copy(parentWorld.invert().multiply(desiredWorld))
  bone.updateMatrixWorld(true)
}

function aimBoneTowardWorldPoint(bone: THREE.Bone, child: THREE.Bone, targetWorld: THREE.Vector3): boolean {
  bone.updateWorldMatrix(true, false)
  child.updateWorldMatrix(true, false)
  const head = bone.getWorldPosition(new THREE.Vector3())
  const currentChild = child.getWorldPosition(new THREE.Vector3())
  const currentDirection = currentChild.clone().sub(head)
  const desiredDirection = targetWorld.clone().sub(head)
  if (currentDirection.lengthSq() <= 1e-12 || desiredDirection.lengthSq() <= 1e-12) return false
  const delta = new THREE.Quaternion().setFromUnitVectors(
    currentDirection.normalize(),
    desiredDirection.normalize(),
  )
  const currentWorld = bone.getWorldQuaternion(new THREE.Quaternion())
  const desiredWorld = delta.multiply(currentWorld)
  setBoneWorldQuaternion(bone, desiredWorld)
  return true
}

function resetPoseBones(): void {
  if (!boneOverlay) return
  boneOverlay.restoreBaseSkeleton()
  model?.updateMatrixWorld(true)
}

function applyPosePreview(): void {
  if (!boneOverlay || !model) return
  if (!props.posePreview) {
    resetPoseBones()
    boneOverlay.setRestMode(Boolean(props.boneEdit))
    clearPoseDiagnostics()
    scheduleRender()
    return
  }
  boneOverlay.setRestMode(false)
  resetPoseBones()
  const primary = boneOverlay.getSkeleton()
  if (!primary) return
  const reportBase: Record<string, unknown> = {
    mode: props.poseMode,
    restDirty: false,
    writeBack: false,
  }
  if (props.poseMode === 'fk') {
    const bone = boneOverlay.getBoneObject(props.poseBone)
    if (!bone) {
      writePoseDiagnostics({ posePreview: true, poseMode: 'fk', poseBoneRestDirty: false })
      emit('pose-state', { ...reportBase, ok: false, error: 'fk_bone_missing' })
      return
    }
    const rotation = props.poseFkRotation || [0, 0, 0]
    const delta = new THREE.Quaternion().setFromEuler(new THREE.Euler(
      THREE.MathUtils.degToRad(Number(rotation[0]) || 0),
      THREE.MathUtils.degToRad(Number(rotation[1]) || 0),
      THREE.MathUtils.degToRad(Number(rotation[2]) || 0),
      'XYZ',
    ))
    bone.quaternion.multiply(delta)
    bone.updateMatrix()
    model.updateMatrixWorld(true)
    boneOverlay.update(false)
    const displayed = props.poseBone ? boneOverlay.getDisplayedBoneEndpoints(props.poseBone) : null
    writePoseDiagnostics({
      posePreview: true,
      poseMode: 'fk',
      poseFkRotation: `${rotation[0]},${rotation[1]},${rotation[2]}`,
      poseBoneRestDirty: false,
      ...(displayed ? {
        poseFkHead: displayed.head.toArray().map((value) => value.toFixed(6)).join(','),
        poseFkTail: displayed.tail.toArray().map((value) => value.toFixed(6)).join(','),
      } : {}),
    })
    emit('pose-state', { ...reportBase, ok: true, bone: props.poseBone, rotation: [...rotation] })
    scheduleRender()
    return
  }
  const chain = props.poseIkChain
  if (!chain || chain.length !== 3) {
    writePoseDiagnostics({ posePreview: true, poseMode: 'ik', poseBoneRestDirty: false })
    emit('pose-state', { ...reportBase, ok: false, error: 'ik_chain_binding_required' })
    return
  }
  const root = boneOverlay.getBoneObject(chain[0])
  const mid = boneOverlay.getBoneObject(chain[1])
  const end = boneOverlay.getBoneObject(chain[2])
  if (!root || !mid || !end) {
    writePoseDiagnostics({ posePreview: true, poseMode: 'ik', poseBoneRestDirty: false })
    emit('pose-state', { ...reportBase, ok: false, error: 'ik_chain_missing' })
    return
  }
  const rootWorld = root.getWorldPosition(new THREE.Vector3())
  const midWorld = mid.getWorldPosition(new THREE.Vector3())
  const endWorld = end.getWorldPosition(new THREE.Vector3())
  const upperLength = rootWorld.distanceTo(midWorld)
  const lowerLength = midWorld.distanceTo(endWorld)
  const requestedTarget = props.poseIkTarget ? vecFrom(props.poseIkTarget) : endWorld.clone()
  const pole = props.poseIkPole ? vecFrom(props.poseIkPole) : new THREE.Vector3(0, 0, -1)
  const result = solveTwoBoneIk({
    root: rootWorld.toArray() as Vec3,
    mid: midWorld.toArray() as Vec3,
    end: endWorld.toArray() as Vec3,
    target: requestedTarget.toArray() as Vec3,
    pole: pole.toArray() as Vec3,
    minBendDeg: chain[0].startsWith('thigh') ? 3 : 5,
    maxBendDeg: 150,
  })
  let applyError: string | null = null
  if (!result.ok) {
    applyError = result.reason
  } else {
    const baseEndWorldQuat = chain[2].startsWith('foot')
      ? end.getWorldQuaternion(new THREE.Quaternion())
      : null
    const midTarget = new THREE.Vector3(...result.mid)
    const endTarget = new THREE.Vector3(...result.end)
    aimBoneTowardWorldPoint(root, mid, midTarget)
    model.updateMatrixWorld(true)
    aimBoneTowardWorldPoint(mid, end, endTarget)
    model.updateMatrixWorld(true)
    if (baseEndWorldQuat) setBoneWorldQuaternion(end, baseEndWorldQuat)
    model.updateMatrixWorld(true)
    boneOverlay.update(false)
  }
  const actualRoot = root.getWorldPosition(new THREE.Vector3()).toArray() as Vec3
  const actualMid = mid.getWorldPosition(new THREE.Vector3()).toArray() as Vec3
  const actualEnd = end.getWorldPosition(new THREE.Vector3()).toArray() as Vec3
  const lengthError = twoBoneLengthError({ root: actualRoot, mid: actualMid, end: actualEnd }, upperLength, lowerLength).maxError
  const targetError = new THREE.Vector3(...actualEnd).distanceTo(new THREE.Vector3(...result.adjustedTarget))
  const geometryFailed = !Number.isFinite(lengthError) || !Number.isFinite(targetError) || lengthError > 2e-4 || targetError > 2e-4
  if (geometryFailed) applyError = 'geometry_error'
  const solvedOk = result.ok && !applyError && !geometryFailed
  writePoseDiagnostics({
    posePreview: true,
    poseMode: 'ik',
    poseIkReachable: result.reachable,
    poseIkClamped: result.clamped,
    poseIkReason: applyError || result.reason,
    poseIkBendAngle: result.bendAngleDeg.toFixed(4),
    poseIkTargetError: targetError.toFixed(8),
    poseBoneLengthError: lengthError.toFixed(8),
    poseBoneRestDirty: false,
    poseIkAdjustedTarget: result.adjustedTarget.map((value) => value.toFixed(6)).join(','),
    poseIkRoot: actualRoot.map((value) => value.toFixed(6)).join(','),
    poseIkEnd: actualEnd.map((value) => value.toFixed(6)).join(','),
  })
  emit('pose-state', {
    ...reportBase,
    ok: solvedOk,
    chain: [...chain],
    reachable: result.reachable,
    clamped: result.clamped,
    reason: applyError || result.reason,
    bendAngleDeg: result.bendAngleDeg,
    requestedTarget: requestedTarget.toArray(),
    adjustedTarget: result.adjustedTarget,
    targetError,
    boneLengthError: lengthError,
    upperLength,
    lowerLength,
    root: actualRoot,
    mid: actualMid,
    end: actualEnd,
    restDirty: false,
  })
  scheduleRender()
}

function modelSnapPoint(
  raycaster: THREE.Raycaster,
  anchorWorld: THREE.Vector3,
  lockedDepth: number | null = null,
): ModelSnapResult | null {
  if (!model) return null
  const savedSides = new Map<THREE.Material, THREE.Side>()
  const forceDoubleSided = (material: THREE.Material | THREE.Material[]) => {
    for (const entry of Array.isArray(material) ? material : [material]) {
      if (!savedSides.has(entry)) {
        savedSides.set(entry, entry.side)
        entry.side = THREE.DoubleSide
      }
    }
  }
  model.traverse((object) => {
    const mesh = object as THREE.Mesh
    if (mesh.isMesh && mesh.material) forceDoubleSided(mesh.material)
  })
  let hits: THREE.Intersection[] = []
  try {
    hits = raycaster.intersectObject(model, true).filter((hit) => {
      const mesh = hit.object as THREE.Mesh
      if (!mesh.isMesh || !mesh.visible) return false
      let cursor: THREE.Object3D | null = mesh.parent
      while (cursor) {
        if (!cursor.visible) return false
        cursor = cursor.parent
      }
      return true
    })
  } catch {
    hits = []
  } finally {
    for (const [material, side] of savedSides) material.side = side
  }
  if (!hits.length) return null
  const ray = raycaster.ray
  const minGap = Math.max(0.0015, modelRadius * 0.0015)
  const maxThickness = Math.max(0.08, modelRadius * 0.72)
  const byObject = new Map<THREE.Object3D, THREE.Intersection[]>()
  for (const hit of hits) {
    const list = byObject.get(hit.object) || []
    list.push(hit)
    byObject.set(hit.object, list)
  }
  const candidates: Array<{ point: THREE.Vector3; depth: number; thickness: number }> = []
  for (const objectHits of byObject.values()) {
    objectHits.sort((left, right) => left.distance - right.distance)
    let front: THREE.Intersection | null = null
    for (const hit of objectHits) {
      if (!hit.face) {
        front = null
        continue
      }
      const normal = hit.face.normal.clone().transformDirection(hit.object.matrixWorld).normalize()
      const facing = normal.dot(ray.direction)
      if (facing <= 0.02) {
        if (!front) front = hit
        continue
      }
      if (front) {
        const thickness = hit.distance - front.distance
        if (thickness > minGap && thickness <= maxThickness) {
          const midpoint = front.point.clone().lerp(hit.point, 0.5)
          candidates.push({
            point: midpoint,
            depth: midpoint.clone().sub(ray.origin).dot(ray.direction),
            thickness,
          })
        }
        front = null
      }
    }
  }
  if (!candidates.length) {
    const first = hits[0]
    const inward = Math.min(0.05, Math.max(0.012, modelRadius * 0.025))
    const point = first.point.clone().add(ray.direction.clone().multiplyScalar(inward))
    const depth = point.clone().sub(ray.origin).dot(ray.direction)
    return { point, depth, thickness: inward * 2, ambiguous: false, candidateCount: 1 }
  }
  const anchorDepth = anchorWorld.clone().sub(ray.origin).dot(ray.direction)
  candidates.sort((left, right) =>
    (Math.abs(left.depth - anchorDepth) - Math.abs(right.depth - anchorDepth))
    || (Math.abs(left.thickness - modelRadius * 0.16) - Math.abs(right.thickness - modelRadius * 0.16)),
  )
  const best = candidates[0]
  // Every additional entry/exit pair along the same ray is another plausible
  // surface (clothing layer, the opposite arm, or torso behind a limb).  A
  // distance-only threshold misses overlapping arms when their shells are
  // several centimetres apart, so once the anchor selects the first depth,
  // lock that depth for the rest of the drag.
  const ambiguous = candidates.length > 1
  if (ambiguous) {
    const depth = lockedDepth !== null && Number.isFinite(lockedDepth) ? lockedDepth : best.depth
    const point = ray.origin.clone().addScaledVector(ray.direction, depth)
    return { point, depth, thickness: best.thickness, ambiguous: true, candidateCount: candidates.length }
  }
  return {
    point: best.point.clone(),
    depth: best.depth,
    thickness: best.thickness,
    ambiguous: false,
    candidateCount: candidates.length,
  }
}

function snappedBoneDelta(delta: THREE.Vector3, rawStep: number, viewCamera: THREE.PerspectiveCamera): THREE.Vector3 {
  const step = Number.isFinite(rawStep) ? Math.max(0, rawStep) : 0
  if (step <= 0) return delta.clone()
  viewCamera.updateMatrixWorld()
  const right = new THREE.Vector3().setFromMatrixColumn(viewCamera.matrixWorld, 0).normalize()
  const up = new THREE.Vector3().setFromMatrixColumn(viewCamera.matrixWorld, 1).normalize()
  const dx = Math.round(delta.dot(right) / step) * step
  const dy = Math.round(delta.dot(up) / step) * step
  return right.multiplyScalar(dx).add(up.multiplyScalar(dy))
}


function onBonePointerDown(event: PointerEvent): void {
  if (!boneOverlay || !camera || !renderer || props.weightBrush || event.button !== 0) return
  const hit = raycastBone(event)
  if (!hit) return
  if (
    props.posePreview
    && props.poseMode === 'ik'
    && props.poseIkChain
    && hit.bone === props.poseIkChain[2]
    && (hit.part === 'joint' || hit.part === 'tail')
  ) {
    event.preventDefault()
    event.stopImmediatePropagation()
    if (controls) controls.enabled = false
    camera.updateMatrixWorld()
    const normal = camera.getWorldDirection(new THREE.Vector3()).normalize()
    const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(normal, hit.point)
    const fallbackTarget = (props.poseIkTarget || [hit.point.x, hit.point.y, hit.point.z]) as Vec3
    poseDrag = {
      pointerId: event.pointerId,
      plane,
      startTarget: [Number(fallbackTarget[0]), Number(fallbackTarget[1]), Number(fallbackTarget[2])],
      chain: [...props.poseIkChain] as [string, string, string],
    }
    boneClickCandidate = null
    try {
      renderer.domElement.setPointerCapture(event.pointerId)
    } catch {
      // Synthetic tests do not always implement pointer capture.
    }
    renderer.domElement.style.cursor = 'grabbing'
    return
  }
  if (!props.boneEdit) {
    boneClickCandidate = {
      pointerId: event.pointerId,
      bone: hit.bone,
      part: hit.part,
      x: event.clientX,
      y: event.clientY,
    }
    return
  }
  event.preventDefault()
  event.stopImmediatePropagation()
  if (controls) controls.enabled = false
  camera.updateMatrixWorld()
  const normal = camera.getWorldDirection(new THREE.Vector3()).normalize()
  const startRest = cloneBoneRestMap(props.boneRest || boneOverlay.getRestMap())
  const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(normal, hit.point)
  const restNode = startRest[hit.bone]
  if (!restNode) return
  const startAnchor = hit.part === 'joint'
    ? new THREE.Vector3(...restNode.head)
    : hit.part === 'tail'
      ? new THREE.Vector3(...restNode.tail)
      : new THREE.Vector3(...restNode.head).lerp(new THREE.Vector3(...restNode.tail), 0.5)
  boneOverlay.setRestMode(true)
  boneOverlay.setRestOverride(startRest, true)
  boneOverlay.setSelected(hit.bone)
  emit('bone-select', { bone: hit.bone, part: hit.part })
  boneDrag = {
    pointerId: event.pointerId,
    bone: hit.bone,
    part: hit.part,
    startRest,
    plane,
    startWorld: hit.point.clone(),
    startAnchor,
    lastSnapPoint: null,
    lastSnapDepth: null,
    snapAmbiguous: false,
    changed: false,
  }
  boneClickCandidate = null
  try {
    renderer.domElement.setPointerCapture(event.pointerId)
  } catch {
    // Synthetic tests do not always implement pointer capture.
  }
  renderer.domElement.style.cursor = 'grabbing'
  scheduleRender()
}

function onBonePointerMove(event: PointerEvent): void {
  if (!boneOverlay || !camera || !renderer || props.weightBrush) return
  if (poseDrag) {
    if (event.pointerId !== poseDrag.pointerId) return
    event.preventDefault()
    event.stopImmediatePropagation()
    if (!updateBonePointer(event)) return
    const point = new THREE.Vector3()
    if (!boneRaycaster.ray.intersectPlane(poseDrag.plane, point)) return
    emit('pose-target', { target: [point.x, point.y, point.z] })
    return
  }
  if (boneDrag) {
    if (event.pointerId !== boneDrag.pointerId) return
    event.preventDefault()
    event.stopImmediatePropagation()
    if (!updateBonePointer(event)) return
    const point = new THREE.Vector3()
    if (!boneRaycaster.ray.intersectPlane(boneDrag.plane, point)) return
    let delta: THREE.Vector3
    if (props.snapToMesh) {
      const snapped = modelSnapPoint(
        boneRaycaster,
        boneDrag.startAnchor,
        boneDrag.snapAmbiguous ? boneDrag.lastSnapDepth : null,
      )
      if (snapped) {
        boneDrag.lastSnapPoint = snapped.point.clone()
        boneDrag.lastSnapDepth = snapped.depth
        boneDrag.snapAmbiguous = snapped.ambiguous
        const anchorDepth = boneDrag.startAnchor.clone().sub(boneRaycaster.ray.origin).dot(boneRaycaster.ray.direction)
        writeBoneSnapDiagnostics({
          boneSnapToMesh: true,
          boneSnapThickness: snapped.thickness.toFixed(6),
          boneSnapDepth: snapped.depth.toFixed(6),
          boneSnapAnchorDepthDelta: Math.abs(snapped.depth - anchorDepth).toFixed(6),
          boneSnapAmbiguous: snapped.ambiguous,
          boneSnapCandidates: snapped.candidateCount,
          boneSnapCenter: true,
        })
        // Snap the selected joint to the limb center instead of preserving
        // the initial bone-to-surface depth offset.
        delta = snapped.point.clone().sub(boneDrag.startAnchor)
      } else if (boneDrag.lastSnapPoint) {
        delta = boneDrag.lastSnapPoint.clone().sub(boneDrag.startAnchor)
      } else {
        delta = point.clone().sub(boneDrag.startWorld)
      }
    } else {
      const rawDelta = point.clone().sub(boneDrag.startWorld)
      delta = snappedBoneDelta(rawDelta, Number(props.snapStep) || 0, camera)
    }
    if (delta.lengthSq() <= 1e-12) return
    const map = applyBoneEdit(
      boneDrag.startRest,
      boneDrag.bone,
      boneDrag.part,
      [delta.x, delta.y, delta.z],
      { subtree: Boolean(props.boneSubtreeMove) },
    )
    boneDrag.changed = true
    boneOverlay.setRestMode(true)
    boneOverlay.setRestOverride(map, true)
    emit('bone-change', {
      bones: cloneBoneRestMap(map),
      commit: false,
      reason: 'drag',
      bone: boneDrag.bone,
      part: boneDrag.part,
    })
    scheduleRender()
    return
  }
  if (event.buttons !== 0) return
  const hit = raycastBone(event)
  const nextHover = hit?.bone || null
  if (nextHover !== hoveredBone) {
    hoveredBone = nextHover
    boneOverlay.setHovered(nextHover)
    scheduleRender()
  }
  renderer.domElement.style.cursor = nextHover ? (props.boneEdit ? 'grab' : 'pointer') : ''
}

function cancelBoneDrag(pointerId?: number): void {
  if (!boneDrag || (pointerId !== undefined && pointerId !== boneDrag.pointerId)) return
  const finished = boneDrag
  boneDrag = null
  applyInteractionMode()
  try {
    if (renderer?.domElement.hasPointerCapture(finished.pointerId)) {
      renderer.domElement.releasePointerCapture(finished.pointerId)
    }
  } catch {
    // Ignore synthetic pointer capture failures.
  }
  if (renderer) renderer.domElement.style.cursor = props.boneEdit ? 'grab' : ''
  if (boneOverlay) {
    boneOverlay.setRestMode(true)
    boneOverlay.setRestOverride(finished.startRest, true)
  }
  emit('bone-change', {
    bones: cloneBoneRestMap(finished.startRest),
    commit: false,
    reason: 'cancel',
    bone: finished.bone,
    part: finished.part,
  })
  scheduleRender()
}

function cancelPoseDrag(pointerId?: number): void {
  if (!poseDrag || (pointerId !== undefined && pointerId !== poseDrag.pointerId)) return
  const finished = poseDrag
  poseDrag = null
  applyInteractionMode()
  try {
    if (renderer?.domElement.hasPointerCapture(finished.pointerId)) {
      renderer.domElement.releasePointerCapture(finished.pointerId)
    }
  } catch {
    // Ignore synthetic pointer capture failures.
  }
  if (renderer) renderer.domElement.style.cursor = ''
  emit('pose-target', { target: [...finished.startTarget] as Vec3 })
  scheduleRender()
}

function onBonePointerCancel(event: PointerEvent): void {
  if (poseDrag && event.pointerId === poseDrag.pointerId) {
    event.preventDefault()
    event.stopImmediatePropagation()
    cancelPoseDrag(event.pointerId)
    return
  }
  if (!boneDrag || event.pointerId !== boneDrag.pointerId) return
  event.preventDefault()
  event.stopImmediatePropagation()
  cancelBoneDrag(event.pointerId)
}

function onBoneKeyDown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && poseDrag) {
    event.preventDefault()
    event.stopPropagation()
    cancelPoseDrag()
    return
  }
  if (event.key === 'Escape' && boneDrag) {
    event.preventDefault()
    event.stopPropagation()
    cancelBoneDrag()
  }
}

function onBonePointerUp(event: PointerEvent): void {
  if (poseDrag && event.pointerId === poseDrag.pointerId) {
    event.preventDefault()
    event.stopImmediatePropagation()
    poseDrag = null
    applyInteractionMode()
    try {
      if (renderer?.domElement.hasPointerCapture(event.pointerId)) {
        renderer.domElement.releasePointerCapture(event.pointerId)
      }
    } catch {
      // Ignore synthetic pointer capture failures.
    }
    if (renderer) renderer.domElement.style.cursor = ''
    scheduleRender()
    return
  }
  if (boneDrag && event.pointerId === boneDrag.pointerId) {
    event.preventDefault()
    event.stopImmediatePropagation()
    const finished = boneDrag
    boneDrag = null
    applyInteractionMode()
    try {
      if (renderer?.domElement.hasPointerCapture(event.pointerId)) {
        renderer.domElement.releasePointerCapture(event.pointerId)
      }
    } catch {
      // Ignore synthetic pointer capture failures.
    }
    if (renderer) renderer.domElement.style.cursor = props.boneEdit ? 'grab' : ''
    if (finished.changed && boneOverlay) {
      emit('bone-change', {
        bones: boneOverlay.getRestMap(),
        commit: true,
        reason: 'drag',
        bone: finished.bone,
        part: finished.part,
      })
    }
    scheduleRender()
    return
  }
  if (boneClickCandidate && event.pointerId === boneClickCandidate.pointerId) {
    const click = boneClickCandidate
    boneClickCandidate = null
    if (Math.hypot(event.clientX - click.x, event.clientY - click.y) <= 5) {
      emit('bone-select', { bone: click.bone, part: click.part })
    }
  }
}

function onBonePointerLeave(): void {
  if (boneDrag) return
  boneClickCandidate = null
  if (hoveredBone) {
    hoveredBone = null
    boneOverlay?.setHovered(null)
    scheduleRender()
  }
  if (renderer && !props.weightBrush) renderer.domElement.style.cursor = ''
}

function trackNodeName(track: THREE.KeyframeTrack): string {
  try {
    return THREE.PropertyBinding.parseTrackName(track.name).nodeName || ''
  } catch {
    return ''
  }
}

function clipMotionSummary(clip: THREE.AnimationClip | null | undefined): ClipMotionSummary {
  const roots = new Set(rootBoneNames)
  let rootTranslationTracks = 0
  let rootRotationTracks = 0
  let nonRootRotationTracks = 0
  let maxHorizontal = 0
  let maxVertical = 0
  let supported = true
  let reason = ''
  if (clip) {
    for (const track of clip.tracks) {
      const nodeName = trackNodeName(track)
      const isRoot = roots.has(nodeName)
      const isPosition = track.name.endsWith('.position')
      const isRotation = track.name.endsWith('.quaternion') || track.name.endsWith('.rotation')
      if (isRoot && isPosition) {
        rootTranslationTracks += 1
        const values = (track as THREE.VectorKeyframeTrack).values as ArrayLike<number> | undefined
        if (!values || values.length < 3 || values.length % 3 !== 0) {
          supported = false
          reason = '根骨骼位移轨道格式无法安全处理'
          continue
        }
        const baseX = Number(values[0])
        const baseY = Number(values[1])
        const baseZ = Number(values[2])
        for (let index = 0; index < values.length; index += 3) {
          const x = Number(values[index])
          const y = Number(values[index + 1])
          const z = Number(values[index + 2])
          if (![x, y, z].every(Number.isFinite)) {
            supported = false
            reason = '根骨骼位移包含非有限数值'
            break
          }
          maxHorizontal = Math.max(maxHorizontal, Math.hypot(x - baseX, z - baseZ))
          maxVertical = Math.max(maxVertical, Math.abs(y - baseY))
        }
      } else if (isRoot && isRotation) {
        rootRotationTracks += 1
      } else if (!isRoot && isRotation) {
        nonRootRotationTracks += 1
      }
    }
  }
  if (!supported && !reason) reason = '根骨骼位移动画无法安全去除'
  return {
    hasHorizontalRootMotion: supported && maxHorizontal > 1e-6,
    maxHorizontalDisplacement: Number(maxHorizontal.toFixed(6)),
    maxVerticalDisplacement: Number(maxVertical.toFixed(6)),
    supported,
    reason,
    rootBones: [...rootBoneNames],
    rootTranslationTracks,
    rootRotationTracks,
    nonRootRotationTracks,
  }
}

function collectRigBones(root: THREE.Object3D): void {
  const bones: THREE.Bone[] = []
  root.traverse((obj) => {
    if ((obj as THREE.Bone).isBone) bones.push(obj as THREE.Bone)
  })
  bonesList = bones
  rootBoneNames = bones
    .filter((bone) => !bone.parent || !(bone.parent as THREE.Bone).isBone)
    .map((bone) => bone.name)
  rootBonesByName = new Map()
  rootRestPositions = new Map()
  restBoneQuaternions = new Map()
  for (const bone of bones) {
    restBoneQuaternions.set(bone.name, bone.quaternion.clone())
    if (rootBoneNames.includes(bone.name)) {
      rootBonesByName.set(bone.name, bone)
      rootRestPositions.set(bone.name, bone.position.clone())
    }
  }
}

function publishClipMotion(): void {
  const summary: Record<string, ClipMotionSummary> = {}
  for (const clip of rawClipList) summary[clip.name] = clipMotionSummary(clip)
  clipMotionSummaries = summary
  emit('clip-motion', summary)
}

function buildPreviewClip(clip: THREE.AnimationClip): THREE.AnimationClip {
  if (!props.inPlace) return clip
  const summary = clipMotionSummaries[clip.name] || clipMotionSummary(clip)
  if (!summary.supported || !summary.hasHorizontalRootMotion) return clip
  const roots = new Set(rootBoneNames)
  const tracks = clip.tracks.map((track) => {
    if (!track.name.endsWith('.position') || !roots.has(trackNodeName(track))) return track
    const source = track as THREE.VectorKeyframeTrack
    const values = Array.from(source.values as ArrayLike<number>)
    if (values.length < 3 || values.length % 3 !== 0) return track
    const baseX = Number(values[0])
    const baseZ = Number(values[2])
    for (let index = 0; index < values.length; index += 3) {
      values[index] = baseX
      values[index + 2] = baseZ
    }
    return new THREE.VectorKeyframeTrack(
      source.name,
      Array.from(source.times as ArrayLike<number>),
      values,
      source.getInterpolation(),
    )
  })
  return new THREE.AnimationClip(clip.name, clip.duration, tracks, clip.blendMode)
}

function rebuildClipActions(preserveName?: string | null, preserveTime?: number): void {
  if (!mixer || !model) return
  const previousName = preserveName ?? (activeAction?.getClip().name || props.clipName || clipNames.value[0] || null)
  const previousTime = preserveTime ?? (activeAction ? activeAction.time : props.time)
  for (const action of actions.values()) action.stop()
  for (const clip of activeClipList) mixer.uncacheClip(clip)
  actions.clear()
  activeClipList = []
  activeAction = null
  for (const raw of rawClipList) {
    const effective = buildPreviewClip(raw)
    activeClipList.push(effective)
    actions.set(raw.name, mixer.clipAction(effective, model))
  }
  if (previousName) setClip(previousName, previousTime)
  updateAnimationDiagnostics()
}

function updateAnimationDiagnostics(): void {
  const root = host.value?.closest('.glb-viewer') as HTMLElement | null
  if (!root) return
  const activeName = activeAction?.getClip().name || props.clipName || ''
  const rawClip = rawClipList.find((clip) => clip.name === activeName)
  const rawSummary = rawClip ? clipMotionSummary(rawClip) : null
  const effectiveSummary = activeAction ? clipMotionSummary(activeAction.getClip()) : null
  root.dataset.animationClip = activeName
  root.dataset.animationInPlace = props.inPlace ? 'true' : 'false'
  root.dataset.animationInPlaceApplied = props.inPlace && Boolean(rawSummary?.supported) && Boolean(rawSummary?.hasHorizontalRootMotion) ? 'true' : 'false'
  root.dataset.animationRootHorizontalMax = String(rawSummary?.maxHorizontalDisplacement ?? 0)
  root.dataset.animationRootHorizontalEffective = String(effectiveSummary?.maxHorizontalDisplacement ?? 0)
  root.dataset.animationRootBones = (rawSummary?.rootBones || []).join(',')
  root.dataset.animationRootTranslationTracks = String(rawSummary?.rootTranslationTracks ?? 0)
  root.dataset.animationRootRotationTracks = String(rawSummary?.rootRotationTracks ?? 0)
  root.dataset.animationNonRootRotationTracks = String(rawSummary?.nonRootRotationTracks ?? 0)
  if (activeAction) root.dataset.animationTime = activeAction.time.toFixed(4)
  let rootHorizontalDelta = 0
  let rootVerticalDelta = 0
  let rootRotationDeg = 0
  for (const name of rootBoneNames) {
    const bone = rootBonesByName.get(name)
    if (!bone) continue
    const restPosition = rootRestPositions.get(name)
    if (restPosition) {
      rootHorizontalDelta = Math.max(rootHorizontalDelta, Math.hypot(bone.position.x - restPosition.x, bone.position.z - restPosition.z))
      rootVerticalDelta = Math.max(rootVerticalDelta, Math.abs(bone.position.y - restPosition.y))
    }
    const restQuaternion = restBoneQuaternions.get(name)
    if (restQuaternion) rootRotationDeg = Math.max(rootRotationDeg, THREE.MathUtils.radToDeg(bone.quaternion.angleTo(restQuaternion)))
  }
  let nonRootRotationDeg = 0
  const rootSet = new Set(rootBoneNames)
  for (const bone of bonesList) {
    if (rootSet.has(bone.name)) continue
    const restQuaternion = restBoneQuaternions.get(bone.name)
    if (restQuaternion) {
      nonRootRotationDeg = Math.max(nonRootRotationDeg, THREE.MathUtils.radToDeg(bone.quaternion.angleTo(restQuaternion)))
    }
  }
  const firstRootBone = rootBoneNames.length ? rootBonesByName.get(rootBoneNames[0]) : null
  if (firstRootBone) {
    firstRootBone.updateWorldMatrix(true, false)
    const rootWorld = new THREE.Vector3()
    firstRootBone.getWorldPosition(rootWorld)
    root.dataset.animationRootWorldY = rootWorld.y.toFixed(6)
  }
  root.dataset.animationRootHorizontalDelta = rootHorizontalDelta.toFixed(6)
  root.dataset.animationRootVerticalDelta = rootVerticalDelta.toFixed(6)
  root.dataset.animationRootRotationDeg = rootRotationDeg.toFixed(4)
  root.dataset.animationNonRootRotationDeg = nonRootRotationDeg.toFixed(4)
}

async function loadModel(url: string, reuseExistingLease = false): Promise<void> {
  if (!componentActive || !scene || !url) return
  const generation = ++loadGeneration
  const switchingModel = Boolean(leasedBlobPath && leasedBlobPath !== url)
  if (switchingModel) savedCameraState = null
  if (reuseExistingLease && leasedBlobPath === url && leasedBlobUrl) {
    // Keep the existing Blob URL lease when a model was suspended by the
    // viewer cache.  Reactivation must not re-fetch or create duplicate URLs.
  } else {
    releaseBlobLease()
  }
  clearModel()
  syncRenderLoop()
  loading.value = true
  errorText.value = ''
  leasedBlobPath = url
  try {
    const reuseUrl = reuseExistingLease && leasedBlobUrl ? leasedBlobUrl : null
    const blobUrl = reuseUrl ?? await acquireCachedBlobUrl(url)
    leasedBlobUrl = blobUrl
    if (!isCurrent(generation) || !componentActive) {
      releaseBlobLease(generation)
      return
    }
    const loader = new GLTFLoader()
    const gltf = await loader.loadAsync(blobUrl)
    if (!isCurrent(generation) || !componentActive) {
      disposeObjectTree(gltf.scene)
      markStaleModelDisposed()
      releaseBlobLease(generation)
      return
    }
    model = gltf.scene
    model.name = 'WAS_Model'
    scene.add(model)
    const measured = measureModelResources(model)
    modelEstimatedBytes = measured.bytes
    modelGeometryCount = measured.geometries
    modelTextureCount = measured.textures
    modelLoadedAt.value = performance.now()
    firstFrameAt.value = 0
    updateModelViewCache(viewerCacheId, {
      active: componentActive,
      resident: true,
      suspended: false,
      estimatedBytes: modelEstimatedBytes,
      geometries: modelGeometryCount,
      textures: modelTextureCount,
    })
    captureModelMaterials()
    applyModelOpacity()
    const box = boxFor(model)
    modelCenter = box.getCenter(new THREE.Vector3())
    const size = box.getSize(new THREE.Vector3())
    modelRadius = Math.max(size.length() * 0.5, 0.75)
    modelMinY = box.min.y
    const worldBoundsHost = host.value?.closest('.glb-viewer') as HTMLElement | null
    if (worldBoundsHost) {
      worldBoundsHost.dataset.modelWorldHeight = (box.max.y - box.min.y).toFixed(4)
      worldBoundsHost.dataset.modelWorldMinY = box.min.y.toFixed(4)
      worldBoundsHost.dataset.modelWorldMaxY = box.max.y.toFixed(4)
    }

    mixer = new THREE.AnimationMixer(model)
    rawClipList = gltf.animations.map((clip, index) => {
      if (!clip.name) clip.name = `clip_${index + 1}`
      return clip
    })
    clipNames.value = rawClipList.map((clip) => clip.name)
    collectRigBones(model)
    publishClipMotion()
    actions.clear()
    activeClipList = []
    for (const rawClip of rawClipList) {
      const effectiveClip = buildPreviewClip(rawClip)
      activeClipList.push(effectiveClip)
      actions.set(rawClip.name, mixer.clipAction(effectiveClip, model))
    }
    updateGrid()
    rebuildAxes()
    buildBoneOverlay()
    applyWireframe()
    applyModelOpacity()
    if (props.posePreview) applyPosePreview()
    else setClip(props.clipName, props.time)
    const counts = triangleCount(model)
    let bones = 0
    let binds = 0
    model.traverse((obj) => {
      const skinned = obj as THREE.SkinnedMesh
      if (skinned.isSkinnedMesh && skinned.skeleton) {
        bones = Math.max(bones, skinned.skeleton.bones.length)
        binds = Math.max(binds, skinned.skeleton.boneInverses.length)
      }
    })
    const duration = activeAction?.getClip().duration ?? 0
    loadedUrl = url
    emit('ready', { clips: clipNames.value, duration, bones, binds, ...counts })
    hasModel.value = true
    loading.value = false
    if (!restoreCameraState()) applyCameraView(props.viewDirection)
    scheduleRender()
    syncRenderLoop()
  } catch (error) {
    if (!isCurrent(generation) || !componentActive) {
      releaseBlobLease(generation)
      return
    }
    if (isAbortError(error)) return
    clearModel()
    updateModelViewCache(viewerCacheId, {
      active: componentActive,
      resident: false,
      suspended: false,
      estimatedBytes: 0,
      geometries: 0,
      textures: 0,
    })
    syncRenderLoop()
    releaseBlobLease()
    loading.value = false
    errorText.value = error instanceof Error ? error.message : String(error)
    emit('error', errorText.value)
  }
}

function applyWireframe(): void {
  if (!model) return
  model.traverse((obj) => {
    const mesh = obj as THREE.Mesh
    if (!mesh.isMesh) return
    const materials = Array.isArray(mesh.material) ? mesh.material : mesh.material ? [mesh.material] : []
    for (const material of materials) {
      const mat = material as THREE.MeshStandardMaterial
      if ('wireframe' in mat) mat.wireframe = props.wireframe
    }
  })
  scheduleRender()
}

function resize(): void {
  if (!renderer || !camera || !host.value) return
  const rect = host.value.getBoundingClientRect()
  const width = Math.max(1, Math.floor(rect.width))
  const height = Math.max(1, Math.floor(rect.height))
  renderer.setSize(width, height, false)
  camera.aspect = width / height
  camera.updateProjectionMatrix()
  scheduleRender()
}

function initScene(): void {
  if (!host.value || renderer) return
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: props.compact })
  markRendererCreated()
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.02
  renderer.setClearColor(0x000000, 0)
  renderer.domElement.style.width = '100%'
  renderer.domElement.style.height = '100%'
  renderer.domElement.style.display = 'block'
  host.value.appendChild(renderer.domElement)
  renderer.domElement.addEventListener('pointerdown', onBrushPointerDown)
  renderer.domElement.addEventListener('pointermove', onBrushPointerMove)
  renderer.domElement.addEventListener('pointerup', onBrushPointerUp)
  renderer.domElement.addEventListener('pointercancel', onBrushPointerUp)
  renderer.domElement.addEventListener('pointerleave', onBrushPointerLeave)
  renderer.domElement.addEventListener('pointerdown', onBonePointerDown)
  renderer.domElement.addEventListener('pointermove', onBonePointerMove)
  renderer.domElement.addEventListener('pointerup', onBonePointerUp)
  renderer.domElement.addEventListener('pointercancel', onBonePointerCancel)
  renderer.domElement.addEventListener('pointerleave', onBonePointerLeave)
  window.addEventListener('keydown', onBoneKeyDown)

  scene = new THREE.Scene()
  camera = new THREE.PerspectiveCamera(38, 1, 0.02, 200)
  camera.position.set(2.4, 1.8, 2.7)
  controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true
  controls.dampingFactor = 0.08
  controls.enablePan = props.interactive && !props.weightBrush
  controls.enableRotate = props.interactive && !props.weightBrush
  controls.enableZoom = props.interactive && !props.weightBrush
  controls.enabled = props.interactive && !props.weightBrush
  controls.minDistance = 0.4
  controls.maxDistance = 50
  controls.addEventListener('change', () => {
    scheduleRender()
    if (!applyingExternalCamera) captureCameraState()
    if (!applyingExternalCamera && controls && camera && props.cameraYaw != null && props.cameraElevation != null) {
      const offset = camera.position.clone().sub(controls.target)
      const distance = Math.max(0.001, offset.length())
      const yaw = Math.atan2(offset.x, offset.z)
      const elevation = Math.asin(Math.max(-1, Math.min(1, offset.y / distance)))
      emit('camera', { yaw, elevation, distance, target: controls.target.toArray() })
    }
  })
  brushCursor = new THREE.Mesh(
    new THREE.SphereGeometry(1, 18, 12),
    new THREE.MeshBasicMaterial({
      color: 0x65f0a6,
      wireframe: true,
      transparent: true,
      opacity: 0.72,
      depthTest: false,
    }),
  )
  brushCursor.name = 'WAS_WeightBrushCursor'
  brushCursor.renderOrder = 30
  brushCursor.visible = false
  scene.add(brushCursor)

  const hemi = new THREE.HemisphereLight(0xe5f0ff, 0x20252d, 2.15)
  scene.add(hemi)
  const key = new THREE.DirectionalLight(0xfff3dc, 2.6)
  key.position.set(4.5, 6.5, 5.2)
  scene.add(key)
  const fill = new THREE.DirectionalLight(0x85bfff, 1.25)
  fill.position.set(-5.0, 2.0, -4.0)
  scene.add(fill)
  const rim = new THREE.DirectionalLight(0xffffff, 1.0)
  rim.position.set(0.0, 4.0, -6.0)
  scene.add(rim)

  resizeObserver = new ResizeObserver(resize)
  resizeObserver.observe(host.value)
  resize()
  const animate = (now: number) => {
    raf = 0
    if (!loopAllowed()) {
      stopRenderLoop()
      return
    }
    const delta = Math.min(0.1, Math.max(0, (now - lastFrame) / 1000))
    lastFrame = now
    const controlsChanged = controls ? controls.update() : false
    if (controlsChanged) scheduleRender()
    if (boneOverlay && camera && renderer) {
      boneOverlay.setSpatialView(camera, Math.max(1, renderer.domElement.clientHeight))
    }
    if (mixer && activeAction && props.playing && !activeAction.paused) {
      const clip = activeAction.getClip()
      const before = activeAction.time
      mixer.update(delta * (props.speed || 1))
      markAnimationUpdate()
      if (!props.loop && activeAction.time >= clip.duration - 0.001) {
        if (before < clip.duration - 0.001) emit('ended')
        activeAction.paused = true
      }
      emit('time', Math.min(activeAction.time, clip.duration))
      updateAnimationDiagnostics()
      needsRender = true
    }
    if (boneOverlay && props.showSkeleton) boneOverlay.update(props.boneEdit)
    if (boneOverlay && props.showSkeleton && camera && renderer) {
      boneOverlay.updateSelectedCallout(
        camera,
        modelCenter,
        Math.max(1, renderer.domElement.clientWidth),
        Math.max(1, renderer.domElement.clientHeight),
      )
    }
    if (props.selectedBone) updateSelectedBoneScreenDiagnostics()
    if (renderer && scene && camera && needsRender) {
      renderer.render(scene, camera)
      markRenderFrame()
      if (!firstFrameAt.value) firstFrameAt.value = performance.now()
      needsRender = false
    }
    if (loopAllowed()) raf = requestAnimationFrame(animate)
    else stopRenderLoop()
  }
  animateFrame = animate
  updateLifecycleState()
}

function disposeScene(preserveBlobLease = false): void {
  loadGeneration += 1
  componentActive = false
  stopRenderLoop()
  detachVisibilityListener()
  detachIntersectionObserver()
  animateFrame = null
  resizeObserver?.disconnect()
  resizeObserver = null
  if (!preserveBlobLease) releaseBlobLease()
  clearModel()
  if (gridHelper && scene) {
    scene.remove(gridHelper)
    gridHelper.dispose()
    gridHelper = null
  }
  if (axesHelper && scene) {
    scene.remove(axesHelper)
    axesHelper.dispose()
    axesHelper = null
  }
  controls?.dispose()
  controls = null
  brushCursor?.geometry.dispose()
  const cursorMaterial = brushCursor?.material as THREE.Material | undefined
  brushCursor?.removeFromParent()
  cursorMaterial?.dispose()
  brushCursor = null
  renderer?.renderLists.dispose()
  renderer?.domElement.removeEventListener('pointerdown', onBrushPointerDown)
  renderer?.domElement.removeEventListener('pointermove', onBrushPointerMove)
  renderer?.domElement.removeEventListener('pointerup', onBrushPointerUp)
  renderer?.domElement.removeEventListener('pointercancel', onBrushPointerUp)
  renderer?.domElement.removeEventListener('pointerleave', onBrushPointerLeave)
  renderer?.domElement.removeEventListener('pointerdown', onBonePointerDown)
  renderer?.domElement.removeEventListener('pointermove', onBonePointerMove)
  renderer?.domElement.removeEventListener('pointerup', onBonePointerUp)
  renderer?.domElement.removeEventListener('pointercancel', onBonePointerCancel)
  renderer?.domElement.removeEventListener('pointerleave', onBonePointerLeave)
  window.removeEventListener('keydown', onBoneKeyDown)
  const hadRenderer = Boolean(renderer)
  renderer?.dispose()
  renderer?.forceContextLoss()
  renderer?.domElement.remove()
  renderer = null
  if (hadRenderer) markRendererDisposed()
  scene = null
  camera = null
  updateLifecycleState()
}

function suspendViewerForCache(_reason: string): void {
  captureCameraState()
  sceneSuspended = true
  disposeScene(true)
}

async function activateViewer(): Promise<void> {
  const serial = ++activationSerial
  componentActive = true
  pageVisible = !document.hidden
  updateModelViewCache(viewerCacheId, { active: true })
  if (!renderer) {
    await nextTick()
    if (!componentActive || serial !== activationSerial) return
    initScene()
  }
  if (!renderer || !host.value) return
  if (sceneSuspended) {
    sceneSuspended = false
    updateModelViewCache(viewerCacheId, { suspended: false })
    attachVisibilityListener()
    attachIntersectionObserver()
    if (props.glbUrl) await loadModel(props.glbUrl, true)
    else syncRenderLoop()
    return
  }
  attachVisibilityListener()
  attachIntersectionObserver()
  if (!props.glbUrl) {
    if (loadedUrl || model) {
      releaseBlobLease()
      clearModel()
    }
    loading.value = false
  } else if (loadedUrl !== props.glbUrl) {
    if (!loading.value || !model) void loadModel(props.glbUrl)
  } else if (model) {
    updateGrid()
    rebuildAxes()
    applyBoneOverlayAppearance()
    applyModelOpacity()
    if (props.posePreview) applyPosePreview()
    else if (props.boneEdit) syncBoneOverlayRest()
    else restoreBoneOverlayAnimation()
    applyWireframe()
    applyInteractionMode()
    if (!props.posePreview) setClip(props.clipName, props.time)
    if (!restoreCameraState()) applyCameraView(props.viewDirection)
  }
  scheduleRender()
  syncRenderLoop()
}

watch(() => props.glbUrl, (url) => {
  if (!renderer) return
  if (!componentActive) {
    cancelPendingLoad()
    return
  }
  if (url) {
    void loadModel(url)
  } else {
    cancelPendingLoad()
    releaseBlobLease()
    clearModel()
    loading.value = false
    syncRenderLoop()
  }
})
watch(() => props.clipName, (name) => {
  if (!componentActive) return
  setClip(name, props.time)
})
watch(() => props.playing, (playing) => {
  if (!componentActive || !activeAction) return
  if (playing) {
    const clip = activeAction.getClip()
    if (!props.loop && activeAction.time >= clip.duration - 0.001) activeAction.time = 0
    activeAction.paused = false
    activeAction.play()
  } else {
    activeAction.paused = true
  }
  scheduleRender()
})
watch(() => props.loop, () => {
  if (componentActive) setClip(props.clipName, activeAction?.time ?? props.time)
})
watch(() => props.speed, (speed) => {
  if (componentActive) activeAction?.setEffectiveTimeScale(speed || 1)
})
watch(() => props.inPlace, () => {
  if (!componentActive || !mixer || !rawClipList.length) return
  rebuildClipActions()
  scheduleRender()
})
watch(() => props.time, (value) => {
  if (!componentActive || !activeAction) return
  const target = Math.max(0, Math.min(Number(value) || 0, activeAction.getClip().duration))
  if (Math.abs(activeAction.time - target) > 0.025) {
    activeAction.time = target
    mixer?.update(0)
    emit('time', target)
    updateAnimationDiagnostics()
    scheduleRender()
  }
})
watch(() => props.showGrid, () => { if (componentActive) updateGrid() })
watch(() => props.showAxes, () => { if (componentActive) rebuildAxes() })
watch(() => [props.showSkeleton, props.skeletonXray, props.skeletonOpacity, props.showBoneLabels], () => {
  if (componentActive) applyBoneOverlayAppearance()
})
watch(() => props.selectedBone, () => {
  if (!componentActive || !boneOverlay) return
  boneOverlay.setSelected(props.selectedBone || null)
  if (props.boneIsolate && props.boneEdit) boneOverlay.setIsolation(props.selectedBone || null)
  scheduleRender()
})
watch(() => props.boneIsolate, (isolate) => {
  if (!componentActive || !boneOverlay) return
  boneOverlay.setIsolation(isolate && props.boneEdit ? (props.selectedBone || null) : null)
  scheduleRender()
})
watch(
  () => [
    props.posePreview,
    props.poseMode,
    props.poseBone,
    props.poseFkRotation?.[0] || 0,
    props.poseFkRotation?.[1] || 0,
    props.poseFkRotation?.[2] || 0,
    props.poseIkChain?.[0] || '',
    props.poseIkChain?.[1] || '',
    props.poseIkChain?.[2] || '',
    props.poseIkTarget?.[0] ?? '',
    props.poseIkTarget?.[1] ?? '',
    props.poseIkTarget?.[2] ?? '',
    props.poseIkPole?.[0] ?? '',
    props.poseIkPole?.[1] ?? '',
    props.poseIkPole?.[2] ?? '',
  ],
  () => {
    if (!componentActive || !boneOverlay || !model) return
    if (props.posePreview) {
      if (activeAction) activeAction.paused = true
      applyPosePreview()
    } else {
      boneOverlay.restoreBaseSkeleton()
      boneOverlay.setRestMode(Boolean(props.boneEdit))
      clearPoseDiagnostics()
      if (!props.boneEdit) {
        restoreBoneOverlayAnimation()
        setClip(props.clipName, props.time)
      }
      scheduleRender()
    }
  },
)
watch(() => props.boneEdit, (editing) => {
  if (!componentActive || !boneOverlay) return
  if (editing) {
    if (activeAction) activeAction.paused = true
    syncBoneOverlayRest()
    // Re-open starts a fresh edit session; deliver a clean base/history seed
    // and the armature-local topology frame to RiggingView.
    emit('bones-ready', {
      base: boneOverlay.getBaseRestMap(),
      current: boneOverlay.getRestMap(),
      frame: boneOverlay.getTopologyFrame(),
    })
  } else {
    boneDrag = null
    poseDrag = null
    if (props.posePreview) {
      applyPosePreview()
    } else {
      restoreBoneOverlayAnimation()
      setClip(props.clipName, Math.max(0, Number(props.time) || 0))
    }
  }
  applyInteractionMode()
  applyBoneOverlayAppearance()
  scheduleRender()
})
watch(() => props.boneRest, () => {
  if (!componentActive || !boneOverlay) return
  if (props.boneEdit) syncBoneOverlayRest()
  else {
    boneOverlay.setRestMode(false)
    boneOverlay.setRestOverride(props.boneRest, false)
    scheduleRender()
  }
})
watch(() => props.wireframe, () => { if (componentActive) applyWireframe() })
watch(() => props.modelOpacity, () => { if (componentActive) applyModelOpacity() })
watch(() => props.viewDirection, (dir) => { if (componentActive) applyCameraView(dir) })
watch(() => [props.focusNonce, props.focusBone] as const, ([nonce, bone], previous) => {
  if (!componentActive || !camera || !controls) return
  if (!previous || nonce !== previous[0]) applyBoneFocus(bone)
})
watch(() => [props.cameraDistance, props.cameraYaw, props.cameraElevation, props.alignFeet], () => {
  if (componentActive) applyCameraView(props.viewDirection)
})
watch(() => [props.interactive, props.weightBrush, props.boneEdit], () => { if (componentActive) applyInteractionMode() })
watch(() => [props.brushRadius, props.brushMode], () => {
  if (componentActive && brushCursor?.visible) updateBrushCursor(brushCursor.position.clone())
})

onActivated(() => {
  if (mountedReady) void activateViewer()
})

onDeactivated(() => {
  activationSerial += 1
  captureCameraState()
  componentActive = false
  stopRenderLoop()
  pausePlaybackForInactive()
  detachVisibilityListener()
  detachIntersectionObserver()
  if (loading.value) {
    // Abort an in-flight download when the tab is hidden; a fully loaded model keeps
    // its shared blob lease so reactivation can reuse the cached viewer without re-fetch.
    cancelPendingLoad()
    if (!model) {
      // A cancelled half-load must not leave an idle WebGL context/renderer behind.
      sceneSuspended = true
      updateModelViewCache(viewerCacheId, {
        active: false,
        resident: false,
        suspended: true,
        estimatedBytes: 0,
        geometries: 0,
        textures: 0,
      })
      disposeScene(true)
      updateLifecycleState()
      return
    }
  }
  const resident = Boolean(model && renderer) && !sceneSuspended
  if (!props.cacheWhenInactive) {
    sceneSuspended = true
    updateModelViewCache(viewerCacheId, {
      active: false,
      resident: false,
      suspended: true,
      estimatedBytes: 0,
      geometries: 0,
      textures: 0,
    })
    disposeScene(true)
    updateLifecycleState()
    return
  }
  updateModelViewCache(viewerCacheId, {
    active: false,
    resident,
    estimatedBytes: resident ? modelEstimatedBytes : 0,
    geometries: resident ? modelGeometryCount : 0,
    textures: resident ? modelTextureCount : 0,
  })
  updateLifecycleState()
})

onMounted(async () => {
  componentActive = true
  pageVisible = !document.hidden
  registerModelView(viewerCacheId, suspendViewerForCache)
  updateModelViewCache(viewerCacheId, { active: true })
  attachVisibilityListener()
  await nextTick()
  if (!componentActive) {
    mountedReady = true
    return
  }
  initScene()
  mountedReady = true
  attachIntersectionObserver()
  if (props.glbUrl) await loadModel(props.glbUrl)
  else syncRenderLoop()
})

onBeforeUnmount(() => {
  activationSerial += 1
  componentActive = false
  disposeScene()
  detachVisibilityListener()
  detachIntersectionObserver()
  unregisterModelView(viewerCacheId)
})
</script>

<template>
  <div class="glb-viewer" :class="{ 'is-compact': compact, 'is-checker': checker, 'is-loading': loading, 'is-brush': weightBrush, 'is-bone-edit': boneEdit }" :data-has-model="hasModel ? 'true' : 'false'" :data-model-loaded-at="modelLoadedAt ? modelLoadedAt.toFixed(2) : ''" :data-first-frame-at="firstFrameAt ? firstFrameAt.toFixed(2) : ''" :data-raf-active="rafActive ? 'true' : 'false'" :data-lifecycle="lifecycleState" :data-camera-distance="activeCameraDistance.toFixed(4)" :data-camera-yaw-deg="cameraYawDeg.toFixed(3)" :data-camera-elevation-deg="cameraElevationDeg.toFixed(3)" :data-align-feet="alignFeet ? 'true' : 'false'" :data-weight-brush="weightBrush ? 'true' : 'false'" :data-bone-edit="boneEdit ? 'true' : 'false'" :data-skeleton-xray="skeletonXray ? 'true' : 'false'" :data-model-opacity="Number(modelOpacity).toFixed(2)">
    <div ref="host" class="glb-canvas-host" />
    <div v-if="showAxes && !compact" class="axis-gizmo" aria-hidden="true">
      <svg viewBox="0 0 72 60">
        <line x1="34" y1="34" x2="60" y2="34" stroke="#ff6969" stroke-width="2" />
        <polygon points="60,34 54,30 54,38" fill="#ff6969" />
        <text x="63" y="38" fill="#ff9a9a" font-size="9">X</text>
        <line x1="34" y1="34" x2="34" y2="8" stroke="#65f0a6" stroke-width="2" />
        <polygon points="34,8 30,14 38,14" fill="#65f0a6" />
        <text x="38" y="10" fill="#8ff5bf" font-size="9">Y</text>
        <line x1="34" y1="34" x2="14" y2="45" stroke="#7099ff" stroke-width="2" />
        <polygon points="14,45 20,45 18,40" fill="#7099ff" />
        <text x="8" y="56" fill="#9ab6ff" font-size="9">Z</text>
        <circle cx="34" cy="34" r="2.4" fill="#d7e0ea" />
      </svg>
    </div>
    <div v-if="loading" class="glb-overlay"><span class="spinner" />正在加载 GLB…</div>
    <div v-else-if="errorText" class="glb-overlay is-error">预览加载失败：{{ errorText }}</div>
    <div v-else-if="!hasModel && glbUrl" class="glb-overlay">等待模型…</div>
  </div>
</template>

<style scoped>
.glb-viewer {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 120px;
  overflow: hidden;
  background: var(--viewer-gradient);
  border-radius: inherit;
}
.glb-viewer.is-checker {
  background-color: var(--checker-bg);
  background-image:
    linear-gradient(45deg, var(--checker-cell) 25%, transparent 25%),
    linear-gradient(-45deg, var(--checker-cell) 25%, transparent 25%),
    linear-gradient(45deg, transparent 75%, var(--checker-cell) 75%),
    linear-gradient(-45deg, transparent 75%, var(--checker-cell) 75%);
  background-size: 18px 18px;
  background-position: 0 0, 0 9px, 9px -9px, -9px 0;
}
.glb-canvas-host {
  position: absolute;
  inset: 0;
}
.glb-canvas-host :deep(canvas) {
  width: 100% !important;
  height: 100% !important;
  outline: none;
}
.glb-viewer.is-brush .glb-canvas-host :deep(canvas) { cursor: crosshair; }
.glb-viewer.is-bone-edit .glb-canvas-host :deep(canvas) { cursor: grab; touch-action: none; }
.glb-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  color: var(--text-secondary);
  background: var(--viewer-overlay);
  font-size: 13px;
  letter-spacing: 0.02em;
  text-align: center;
  padding: 14px;
}
.glb-overlay.is-error {
  color: var(--danger);
}
.axis-gizmo {
  position: absolute;
  top: 10px;
  right: 10px;
  width: 54px;
  height: 46px;
  pointer-events: none;
  opacity: 0.95;
}
.axis-gizmo svg {
  width: 100%;
  height: 100%;
  overflow: visible;
}
.spinner {
  width: 13px;
  height: 13px;
  border: 2px solid var(--accent-soft);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }
.is-compact .axis-gizmo { display: none; }
</style>
