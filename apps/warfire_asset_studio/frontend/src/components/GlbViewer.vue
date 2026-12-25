<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { getCachedBlobUrl } from '../api'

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
})

const emit = defineEmits<{
  (e: 'ready', info: { clips: string[]; duration: number; bones: number; binds: number; triangles: number; meshes: number }): void
  (e: 'time', value: number): void
  (e: 'duration', value: number): void
  (e: 'error', message: string): void
  (e: 'ended'): void
}>()

const host = ref<HTMLDivElement | null>(null)
const loading = ref(false)
const errorText = ref('')
const hasModel = ref(false)
const clipNames = ref<string[]>([])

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
let raf = 0
let lastFrame = 0
let needsRender = true
let loadGeneration = 0
let modelRadius = 1.5
let modelCenter = new THREE.Vector3()
let modelMinY = 0

function isCurrent(generation: number): boolean {
  return generation === loadGeneration
}

function clearModel(): void {
  if (mixer) {
    mixer.stopAllAction()
    mixer = null
  }
  activeAction = null
  actions.clear()
  clipNames.value = []
  if (skeletonHelper && scene) {
    scene.remove(skeletonHelper)
    skeletonHelper = null
  }
  if (model && scene) {
    scene.remove(model)
    model.traverse((obj) => {
      const mesh = obj as THREE.Mesh
      if (mesh.geometry) mesh.geometry.dispose()
      const materials = Array.isArray(mesh.material) ? mesh.material : mesh.material ? [mesh.material] : []
      for (const material of materials) {
        const mat = material as THREE.MeshStandardMaterial
        if (mat.map) mat.map.dispose()
        mat.dispose()
      }
    })
  }
  model = null
  hasModel.value = false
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
  const az = DIRECTIONS[String(direction).toUpperCase()] ?? DIRECTIONS.SE
  const elevation = props.compact ? 0.16 : 0.28
  const verticalFov = THREE.MathUtils.degToRad(camera.fov)
  const aspect = Math.max(0.3, camera.aspect || 1)
  const horizontalFov = 2 * Math.atan(Math.tan(verticalFov * 0.5) * aspect)
  const limitingFov = Math.min(verticalFov, horizontalFov)
  const fitDistance = modelRadius / Math.max(0.12, Math.sin(limitingFov * 0.5)) * (props.compact ? 1.0 : 1.12)
  const distance = props.cameraDistance > 0 ? props.cameraDistance : Math.max(2.0, fitDistance)
  const cosE = Math.cos(elevation)
  camera.position.set(
    modelCenter.x + Math.sin(az) * cosE * distance,
    modelCenter.y + Math.sin(elevation) * distance,
    modelCenter.z + Math.cos(az) * cosE * distance,
  )
  camera.near = Math.max(0.01, distance / 80)
  camera.far = Math.max(100, distance * 40)
  camera.updateProjectionMatrix()
  controls.target.copy(modelCenter)
  controls.update()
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
}

function rebuildAxes(): void {
  if (!scene) return
  if (axesHelper) {
    scene.remove(axesHelper)
    axesHelper = null
  }
  if (props.showAxes && !props.compact) {
    const size = Math.max(0.3, Math.min(1.2, modelRadius * 0.35))
    axesHelper = new THREE.AxesHelper(size)
    axesHelper.position.set(modelCenter.x, modelMinY, modelCenter.z)
    scene.add(axesHelper)
  }
}

function updateSkeletonHelper(): void {
  if (!scene || !model) return
  if (skeletonHelper) {
    scene.remove(skeletonHelper)
    skeletonHelper = null
  }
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
  let nextName = name && actions.has(name) ? name : clipNames.value[0]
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
  if (!scene) return
  const generation = ++loadGeneration
  loading.value = true
  errorText.value = ''
  clearModel()
  try {
    const blobUrl = await getCachedBlobUrl(url)
    if (!isCurrent(generation)) return
    const loader = new GLTFLoader()
    const gltf = await loader.loadAsync(blobUrl)
    if (!isCurrent(generation)) return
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
    emit('ready', { clips: clipNames.value, duration, bones, binds, ...counts })
    hasModel.value = true
    loading.value = false
    applyCameraView(props.viewDirection)
  } catch (error) {
    if (!isCurrent(generation)) return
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

  scene = new THREE.Scene()
  camera = new THREE.PerspectiveCamera(38, 1, 0.02, 200)
  camera.position.set(2.4, 1.8, 2.7)
  controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true
  controls.dampingFactor = 0.08
  controls.enablePan = props.interactive
  controls.enableRotate = props.interactive
  controls.enableZoom = props.interactive
  controls.enabled = props.interactive
  controls.minDistance = 0.4
  controls.maxDistance = 50
  controls.addEventListener('change', () => { needsRender = true })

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
  lastFrame = performance.now()
  const animate = (now: number) => {
    raf = requestAnimationFrame(animate)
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
  }
  raf = requestAnimationFrame(animate)
}

function disposeScene(): void {
  loadGeneration += 1
  cancelAnimationFrame(raf)
  resizeObserver?.disconnect()
  resizeObserver = null
  clearModel()
  if (gridHelper && scene) {
    scene.remove(gridHelper)
    gridHelper.dispose()
    gridHelper = null
  }
  if (axesHelper && scene) {
    scene.remove(axesHelper)
    axesHelper = null
  }
  controls?.dispose()
  controls = null
  renderer?.dispose()
  renderer?.domElement.remove()
  renderer = null
  scene = null
  camera = null
}

watch(() => props.glbUrl, (url) => {
  if (!renderer) return
  if (url) loadModel(url)
  else clearModel()
})
watch(() => props.clipName, (name) => {
  setClip(name, props.time)
})
watch(() => props.playing, (playing) => {
  if (!activeAction) return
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
watch(() => props.loop, () => setClip(props.clipName, activeAction?.time ?? props.time))
watch(() => props.speed, (speed) => {
  activeAction?.setEffectiveTimeScale(speed || 1)
})
watch(() => props.time, (value) => {
  if (!activeAction) return
  const target = Math.max(0, Math.min(Number(value) || 0, activeAction.getClip().duration))
  if (Math.abs(activeAction.time - target) > 0.025) {
    activeAction.time = target
    mixer?.update(0)
    emit('time', target)
    needsRender = true
  }
})
watch(() => props.showGrid, updateGrid)
watch(() => props.showAxes, rebuildAxes)
watch(() => props.showSkeleton, updateSkeletonHelper)
watch(() => props.wireframe, applyWireframe)
watch(() => props.viewDirection, (dir) => applyCameraView(dir))
watch(() => props.interactive, (value) => {
  if (!controls) return
  controls.enabled = value
  controls.enablePan = value
  controls.enableRotate = value
  controls.enableZoom = value
})

onMounted(async () => {
  await nextTick()
  initScene()
  if (props.glbUrl) await loadModel(props.glbUrl)
})
onBeforeUnmount(disposeScene)
</script>

<template>
  <div class="glb-viewer" :class="{ 'is-compact': compact, 'is-checker': checker, 'is-loading': loading }">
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
  background: radial-gradient(circle at 52% 36%, #202733 0%, #171d26 46%, #11151d 100%);
  border-radius: inherit;
}
.glb-viewer.is-checker {
  background-color: #1b2129;
  background-image:
    linear-gradient(45deg, rgba(255, 255, 255, 0.035) 25%, transparent 25%),
    linear-gradient(-45deg, rgba(255, 255, 255, 0.035) 25%, transparent 25%),
    linear-gradient(45deg, transparent 75%, rgba(255, 255, 255, 0.035) 75%),
    linear-gradient(-45deg, transparent 75%, rgba(255, 255, 255, 0.035) 75%);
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
.glb-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  color: var(--text-secondary);
  background: rgba(16, 21, 29, 0.68);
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
  border: 2px solid rgba(97, 234, 195, 0.25);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }
.is-compact .axis-gizmo { display: none; }
</style>
