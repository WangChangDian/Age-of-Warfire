<script setup lang="ts">
import { nextTick, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { acquireCachedBlobUrl, isAbortError, releaseCachedBlobUrl } from '../api'
import {
  markModelDisposed,
  markRenderLoopStarted,
  markRenderLoopStopped,
  markStaleModelDisposed,
} from '../lifecycle'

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
  viewDirection?: string
  cameraDistance?: number
  cameraYaw?: number | null
  cameraElevation?: number | null
  alignFeet?: boolean
  weightBrush?: boolean
  brushRadius?: number
  brushStrength?: number
  brushMode?: 'add' | 'subtract' | 'smooth'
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
  viewDirection: 'SE',
  cameraDistance: 0,
  cameraYaw: null,
  cameraElevation: null,
  alignFeet: false,
  weightBrush: false,
  brushRadius: 0.2,
  brushStrength: 0.5,
  brushMode: 'add',
})

const emit = defineEmits<{
  (e: 'ready', info: { clips: string[]; duration: number; bones: number; binds: number; triangles: number; meshes: number }): void
  (e: 'time', value: number): void
  (e: 'duration', value: number): void
  (e: 'error', message: string): void
  (e: 'ended'): void
  (e: 'camera', value: { yaw: number; elevation: number; distance: number; target: number[] }): void
  (e: 'brush', value: { center: number[]; radius: number; strength: number; mode: string; mesh: string }): void
}>()

const host = ref<HTMLDivElement | null>(null)
const loading = ref(false)
const errorText = ref('')
const hasModel = ref(false)
const activeCameraDistance = ref(0)
const clipNames = ref<string[]>([])
const rafActive = ref(false)
const lifecycleState = ref<'deactivated' | 'hidden' | 'offscreen' | 'idle' | 'running'>('idle')

let renderer: THREE.WebGLRenderer | null = null
let scene: THREE.Scene | null = null
let camera: THREE.PerspectiveCamera | null = null
let controls: OrbitControls | null = null
let mixer: THREE.AnimationMixer | null = null
let activeAction: THREE.AnimationAction | null = null
let actions = new Map<string, THREE.AnimationAction>()
let model: THREE.Object3D | null = null
let skeletonHelper: THREE.SkeletonHelper | null = null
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
let loadedUrl: string | null = null
let playbackPausedByInactive = false
let brushCursor: THREE.Mesh | null = null
let brushPainting = false
let lastBrushAt = 0
let lastBrushPoint: THREE.Vector3 | null = null
const brushRaycaster = new THREE.Raycaster()
const brushPointer = new THREE.Vector2()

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

function disposeSkeletonHelper(): void {
  const helper = skeletonHelper
  if (!helper) return
  helper.removeFromParent()
  helper.geometry?.dispose()
  const material = helper.material
  const materials = Array.isArray(material) ? material : material ? [material] : []
  for (const item of materials) item.dispose()
  skeletonHelper = null
}

function clearModel(): void {
  if (mixer) {
    mixer.stopAllAction()
    if (model) mixer.uncacheRoot(model)
    mixer = null
  }
  activeAction = null
  actions.clear()
  clipNames.value = []
  disposeSkeletonHelper()
  if (model) {
    if (scene) scene.remove(model)
    disposeObjectTree(model)
    markModelDisposed()
  }
  model = null
  loadedUrl = null
  playbackPausedByInactive = false
  brushPainting = false
  lastBrushPoint = null
  if (brushCursor) brushCursor.visible = false
  hasModel.value = false
  needsRender = true
}

function brushCursorRadius(): number {
  const radius = Number(props.brushRadius)
  return Number.isFinite(radius) ? Math.max(0.005, Math.min(10, radius)) : 0.2
}

function updateBrushCursor(point: THREE.Vector3 | null): void {
  if (!brushCursor) return
  if (!point || !props.weightBrush) {
    brushCursor.visible = false
    needsRender = true
    return
  }
  brushCursor.position.copy(point)
  brushCursor.scale.setScalar(brushCursorRadius())
  brushCursor.visible = true
  const material = brushCursor.material as THREE.MeshBasicMaterial
  material.color.set(props.brushMode === 'subtract' ? 0xff8c55 : props.brushMode === 'smooth' ? 0x67d9ff : 0x65f0a6)
  needsRender = true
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
  if (!props.weightBrush) return
  const hit = raycastBrush(event)
  updateBrushCursor(hit?.point ?? null)
  if (!hit || !brushPainting) return
  const now = performance.now()
  const moved = lastBrushPoint ? hit.point.distanceTo(lastBrushPoint) : Infinity
  if (now - lastBrushAt < 35 && moved < brushCursorRadius() * 0.12) return
  emitBrushStroke(hit)
}

function onBrushPointerDown(event: PointerEvent): void {
  if (!props.weightBrush || event.button !== 0) return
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
  const enabled = Boolean(props.interactive) && !props.weightBrush
  controls.enabled = enabled
  controls.enablePan = enabled
  controls.enableRotate = enabled
  controls.enableZoom = enabled
  if (!props.weightBrush) updateBrushCursor(null)
  needsRender = true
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
  needsRender = true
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
  needsRender = true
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
  needsRender = true
}

function updateSkeletonHelper(): void {
  if (!scene || !model) return
  disposeSkeletonHelper()
  if (props.showSkeleton) {
    const helper = new THREE.SkeletonHelper(model)
    const mat = helper.material as THREE.LineBasicMaterial
    mat.depthTest = false
    helper.renderOrder = 20
    scene.add(helper)
    skeletonHelper = helper
  }
  needsRender = true
}

function setClip(name: string | null | undefined, seekTime = props.time): void {
  if (!mixer || !actions.size) return
  const nextName = name && actions.has(name) ? name : clipNames.value[0]
  if (!nextName) return
  const next = actions.get(nextName)
  if (!next) return
  if (activeAction && activeAction !== next) activeAction.stop()
  activeAction = next
  activeAction.reset()
  activeAction.enabled = true
  activeAction.setEffectiveTimeScale(props.speed || 1)
  activeAction.setEffectiveWeight(1)
  activeAction.setLoop(props.loop ? THREE.LoopRepeat : THREE.LoopOnce, props.loop ? Infinity : 1)
  activeAction.clampWhenFinished = !props.loop
  activeAction.time = Math.max(0, Math.min(seekTime || 0, next.getClip().duration))
  activeAction.paused = !props.playing
  activeAction.play()
  emit('duration', next.getClip().duration)
  emit('time', activeAction.time)
  needsRender = true
}

async function loadModel(url: string): Promise<void> {
  if (!componentActive || !scene || !url) return
  const generation = ++loadGeneration
  releaseBlobLease()
  clearModel()
  syncRenderLoop()
  loading.value = true
  errorText.value = ''
  leasedBlobPath = url
  try {
    const blobUrl = await acquireCachedBlobUrl(url)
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
    const box = boxFor(model)
    modelCenter = box.getCenter(new THREE.Vector3())
    const size = box.getSize(new THREE.Vector3())
    modelRadius = Math.max(size.length() * 0.5, 0.75)
    modelMinY = box.min.y

    mixer = new THREE.AnimationMixer(model)
    clipNames.value = gltf.animations.map((clip, index) => clip.name || `clip_${index + 1}`)
    actions.clear()
    gltf.animations.forEach((clip, index) => {
      const name = clip.name || `clip_${index + 1}`
      actions.set(name, mixer!.clipAction(clip, model!))
    })
    updateGrid()
    rebuildAxes()
    updateSkeletonHelper()
    applyWireframe()
    setClip(props.clipName, props.time)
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
    applyCameraView(props.viewDirection)
    needsRender = true
    syncRenderLoop()
  } catch (error) {
    if (!isCurrent(generation) || !componentActive) {
      releaseBlobLease(generation)
      return
    }
    if (isAbortError(error)) return
    clearModel()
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
  needsRender = true
}

function resize(): void {
  if (!renderer || !camera || !host.value) return
  const rect = host.value.getBoundingClientRect()
  const width = Math.max(1, Math.floor(rect.width))
  const height = Math.max(1, Math.floor(rect.height))
  renderer.setSize(width, height, false)
  camera.aspect = width / height
  camera.updateProjectionMatrix()
  needsRender = true
}

function initScene(): void {
  if (!host.value) return
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: props.compact })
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
    needsRender = true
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
    if (controls) controls.update()
    if (mixer && activeAction && props.playing) {
      const clip = activeAction.getClip()
      const before = activeAction.time
      mixer.update(delta * (props.speed || 1))
      if (!props.loop && activeAction.time >= clip.duration - 0.001) {
        if (before < clip.duration - 0.001) emit('ended')
        activeAction.paused = true
      }
      emit('time', Math.min(activeAction.time, clip.duration))
      needsRender = true
    }
    if (renderer && scene && camera && (needsRender || props.playing || props.interactive && controls?.enableDamping)) {
      renderer.render(scene, camera)
      needsRender = false
    }
    if (loopAllowed()) raf = requestAnimationFrame(animate)
    else stopRenderLoop()
  }
  animateFrame = animate
  updateLifecycleState()
}

function disposeScene(): void {
  loadGeneration += 1
  componentActive = false
  stopRenderLoop()
  detachVisibilityListener()
  detachIntersectionObserver()
  animateFrame = null
  resizeObserver?.disconnect()
  resizeObserver = null
  releaseBlobLease()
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
  renderer?.dispose()
  renderer?.forceContextLoss()
  renderer?.domElement.remove()
  renderer = null
  scene = null
  camera = null
  updateLifecycleState()
}

function activateViewer(): void {
  if (!renderer || !host.value) return
  componentActive = true
  pageVisible = !document.hidden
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
    updateSkeletonHelper()
    applyWireframe()
    applyInteractionMode()
    setClip(props.clipName, props.time)
    applyCameraView(props.viewDirection)
  }
  needsRender = true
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
  needsRender = true
})
watch(() => props.loop, () => {
  if (componentActive) setClip(props.clipName, activeAction?.time ?? props.time)
})
watch(() => props.speed, (speed) => {
  if (componentActive) activeAction?.setEffectiveTimeScale(speed || 1)
})
watch(() => props.time, (value) => {
  if (!componentActive || !activeAction) return
  const target = Math.max(0, Math.min(Number(value) || 0, activeAction.getClip().duration))
  if (Math.abs(activeAction.time - target) > 0.025) {
    activeAction.time = target
    mixer?.update(0)
    emit('time', target)
    needsRender = true
  }
})
watch(() => props.showGrid, () => { if (componentActive) updateGrid() })
watch(() => props.showAxes, () => { if (componentActive) rebuildAxes() })
watch(() => props.showSkeleton, () => { if (componentActive) updateSkeletonHelper() })
watch(() => props.wireframe, () => { if (componentActive) applyWireframe() })
watch(() => props.viewDirection, (dir) => { if (componentActive) applyCameraView(dir) })
watch(() => [props.cameraDistance, props.cameraYaw, props.cameraElevation, props.alignFeet], () => {
  if (componentActive) applyCameraView(props.viewDirection)
})
watch(() => [props.interactive, props.weightBrush], () => { if (componentActive) applyInteractionMode() })
watch(() => [props.brushRadius, props.brushMode], () => {
  if (componentActive && brushCursor?.visible) updateBrushCursor(brushCursor.position.clone())
})

onActivated(() => {
  activateViewer()
})

onDeactivated(() => {
  componentActive = false
  stopRenderLoop()
  pausePlaybackForInactive()
  detachVisibilityListener()
  detachIntersectionObserver()
  if (loading.value) {
    // Abort an in-flight download when the tab is hidden; a fully loaded model keeps
    // its shared blob lease so reactivation can reuse the cached viewer without re-fetch.
    cancelPendingLoad()
  }
  updateLifecycleState()
})

onMounted(async () => {
  componentActive = true
  pageVisible = !document.hidden
  attachVisibilityListener()
  await nextTick()
  initScene()
  attachIntersectionObserver()
  if (props.glbUrl) await loadModel(props.glbUrl)
  else syncRenderLoop()
})

onBeforeUnmount(() => {
  componentActive = false
  disposeScene()
  detachVisibilityListener()
  detachIntersectionObserver()
})
</script>

<template>
  <div class="glb-viewer" :class="{ 'is-compact': compact, 'is-checker': checker, 'is-loading': loading, 'is-brush': weightBrush }" :data-raf-active="rafActive ? 'true' : 'false'" :data-lifecycle="lifecycleState" :data-camera-distance="activeCameraDistance.toFixed(4)" :data-align-feet="alignFeet ? 'true' : 'false'" :data-weight-brush="weightBrush ? 'true' : 'false'">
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
