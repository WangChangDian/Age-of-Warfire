import * as THREE from 'three'
import { cloneBoneRestMap, ensureBoneRestTopology } from './boneTopology'
import type { BoneRestMap, BoneRestNode, BoneTopologyFrame, RestMetadataInfo, Vec3 } from './types'
import { boneLabel } from './utils'

export { boneRestFingerprint, cloneBoneRestMap } from './boneTopology'

export type BonePickPart = 'joint' | 'segment' | 'tail'

export interface BonePickHit {
  bone: string
  part: BonePickPart
  point: THREE.Vector3
  distance: number
}

export interface BoneOverlayAppearance {
  xray: boolean
  opacity: number
  showLabels: boolean
}

interface BoneVisual {
  bone: string
  segment: THREE.Mesh<THREE.BufferGeometry, THREE.MeshStandardMaterial>
  outline: THREE.Mesh<THREE.BufferGeometry, THREE.MeshBasicMaterial>
  segmentPick: THREE.Mesh<THREE.BufferGeometry, THREE.MeshBasicMaterial>
  label: THREE.Sprite | null
  labelMaterial: THREE.SpriteMaterial | null
  labelTexture: THREE.CanvasTexture | null
  labelText: string
  labelWorldWidth: number
  labelWorldHeight: number
}

interface JointEndpointRef {
  bone: string
  endpoint: 'head' | 'tail'
}

interface JointVisual {
  id: string
  joint: THREE.Mesh<THREE.SphereGeometry, THREE.MeshStandardMaterial>
  outline: THREE.Mesh<THREE.SphereGeometry, THREE.MeshBasicMaterial>
  pickProxy: THREE.Mesh<THREE.SphereGeometry, THREE.MeshBasicMaterial>
  refs: JointEndpointRef[]
}

interface BoneLabelInfo {
  sprite: THREE.Sprite
  material: THREE.SpriteMaterial
  texture: THREE.CanvasTexture
  text: string
  worldWidth: number
  worldHeight: number
}

export interface BoneLabelMetrics {
  text: string
  worldWidth: number
  worldHeight: number
  position: THREE.Vector3
}

export interface BoneCalloutMetrics {
  active: boolean
  start: THREE.Vector3
  end: THREE.Vector3
}

interface OriginalBoneLocal {
  position: THREE.Vector3
  quaternion: THREE.Quaternion
  scale: THREE.Vector3
}

interface OriginalSkeletonState {
  inverses: THREE.Matrix4[]
}

const Y_AXIS = new THREE.Vector3(0, 1, 0)
const PRIMARY_CHILD: Record<string, string> = {
  hips: 'spine',
  spine: 'neck',
  neck: 'head',
  'clavicle.L': 'upper_arm.L',
  'upper_arm.L': 'forearm.L',
  'forearm.L': 'hand.L',
  'clavicle.R': 'upper_arm.R',
  'upper_arm.R': 'forearm.R',
  'forearm.R': 'hand.R',
  'thigh.L': 'shin.L',
  'shin.L': 'foot.L',
  'thigh.R': 'shin.R',
  'shin.R': 'foot.R',
}

function transformBoneRestMap(source: BoneRestMap, matrix: THREE.Matrix4): BoneRestMap {
  const result = cloneBoneRestMap(source)
  for (const node of Object.values(result)) {
    const head = new THREE.Vector3(...node.head).applyMatrix4(matrix)
    const tail = new THREE.Vector3(...node.tail).applyMatrix4(matrix)
    node.head = [head.x, head.y, head.z]
    node.tail = [tail.x, tail.y, tail.z]
  }
  return result
}

function transformRestAxes(axes: unknown, matrix: THREE.Matrix4): [Vec3, Vec3, Vec3] | undefined {
  if (!Array.isArray(axes) || axes.length !== 3) return undefined
  const result: Vec3[] = []
  for (const raw of axes) {
    if (!Array.isArray(raw) || raw.length !== 3 || !raw.every((value) => Number.isFinite(Number(value)))) return undefined
    const axis = new THREE.Vector3(Number(raw[0]), Number(raw[1]), Number(raw[2])).transformDirection(matrix)
    result.push([axis.x, axis.y, axis.z])
  }
  return [result[0], result[1], result[2]]
}

function findCommonNonBoneAncestor(bones: THREE.Bone[], fallback: THREE.Object3D): THREE.Object3D {
  if (!bones.length) return fallback
  const isAncestor = (ancestor: THREE.Object3D, node: THREE.Object3D): boolean => {
    let cursor: THREE.Object3D | null = node
    while (cursor) {
      if (cursor === ancestor) return true
      cursor = cursor.parent
    }
    return false
  }
  // Topology coordinates belong to the armature/common non-bone space.  Using
  // the root bone (e.g. hips) would invert root-bone scale and change the
  // 0.1 mm connection distance relative to the backend contract.
  let candidate: THREE.Object3D | null = bones[0]?.parent || fallback
  while (candidate) {
    if (!(candidate as THREE.Bone).isBone && bones.every((bone) => isAncestor(candidate as THREE.Object3D, bone))) return candidate
    candidate = candidate.parent
  }
  return fallback
}

function colorForBone(name: string): number {
  const lower = name.toLowerCase()
  if (lower.endsWith('.l') || lower.endsWith('_l') || lower.includes('.left')) return 0x45a9ff
  if (lower.endsWith('.r') || lower.endsWith('_r') || lower.includes('.right')) return 0xff8a4d
  return 0x75d992
}

function createOctahedronGeometry(): THREE.BufferGeometry {
  const positions = new Float32Array([
    0, 0, 0,
    1, 0.20, 0,
    0, 0.20, 1,
    -1, 0.20, 0,
    0, 0.20, -1,
    0, 1, 0,
  ])
  const indices = [
    0, 1, 2,
    0, 2, 3,
    0, 3, 4,
    0, 4, 1,
    5, 2, 1,
    5, 3, 2,
    5, 4, 3,
    5, 1, 4,
  ]
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  geometry.setIndex(indices)
  geometry.computeVertexNormals()
  geometry.computeBoundingSphere()
  return geometry
}

function createSegmentPickGeometry(): THREE.BufferGeometry {
  const geometry = new THREE.CylinderGeometry(1, 1, 1, 10, 1, false)
  geometry.translate(0, 0.5, 0)
  return geometry
}

function roundedRectPath(context: CanvasRenderingContext2D, x: number, y: number, width: number, height: number, radius: number): void {
  const r = Math.min(radius, width / 2, height / 2)
  context.beginPath()
  context.moveTo(x + r, y)
  context.lineTo(x + width - r, y)
  context.quadraticCurveTo(x + width, y, x + width, y + r)
  context.lineTo(x + width, y + height - r)
  context.quadraticCurveTo(x + width, y + height, x + width - r, y + height)
  context.lineTo(x + r, y + height)
  context.quadraticCurveTo(x, y + height, x, y + height - r)
  context.lineTo(x, y + r)
  context.quadraticCurveTo(x, y, x + r, y)
  context.closePath()
}

function createBoneLabel(text: string, worldHeight: number): BoneLabelInfo | null {
  if (typeof document === 'undefined') return null
  const displayText = text.length > 18 ? `${text.slice(0, 17)}…` : text
  const fontSize = 36
  const logicalHeight = 78
  const fontFamily = '"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif'
  const font = `700 ${fontSize}px ${fontFamily}`

  const metricsCanvas = document.createElement('canvas')
  const metricsContext = metricsCanvas.getContext('2d')
  if (!metricsContext) return null
  metricsContext.font = font
  const textWidth = Math.ceil(metricsContext.measureText(displayText).width)
  const logicalWidth = Math.max(104, textWidth + 56)
  const pixelRatio = typeof window !== 'undefined' ? Math.min(2, Math.max(1, window.devicePixelRatio || 1)) : 1

  const canvas = document.createElement('canvas')
  canvas.width = Math.round(logicalWidth * pixelRatio)
  canvas.height = Math.round(logicalHeight * pixelRatio)
  const context = canvas.getContext('2d')
  if (!context) return null
  context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0)
  context.clearRect(0, 0, logicalWidth, logicalHeight)
  roundedRectPath(context, 3, 4, logicalWidth - 6, logicalHeight - 8, 17)
  context.fillStyle = 'rgba(8, 13, 20, 0.90)'
  context.fill()
  context.lineWidth = 2
  context.strokeStyle = 'rgba(255, 255, 255, 0.38)'
  context.stroke()
  context.font = font
  context.textAlign = 'center'
  context.textBaseline = 'middle'
  context.fillStyle = '#f4f8fc'
  context.fillText(displayText, logicalWidth / 2, logicalHeight / 2 + 1)
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  texture.minFilter = THREE.LinearFilter
  texture.magFilter = THREE.LinearFilter
  texture.generateMipmaps = false
  const material = new THREE.SpriteMaterial({
    map: texture,
    transparent: true,
    depthTest: false,
    depthWrite: false,
    opacity: 0.82,
    sizeAttenuation: true,
  })
  const sprite = new THREE.Sprite(material)
  const worldWidth = worldHeight * (logicalWidth / logicalHeight)
  sprite.scale.set(worldWidth, worldHeight, 1)
  sprite.renderOrder = 40
  sprite.userData.wasBoneLabel = true
  sprite.userData.wasBoneLabelText = displayText
  return { sprite, material, texture, text: displayText, worldWidth, worldHeight }
}

export class BoneOverlay {
  readonly group = new THREE.Group()

  private readonly scene: THREE.Scene
  private readonly octahedronGeometry = createOctahedronGeometry()
  private readonly segmentPickGeometry = createSegmentPickGeometry()
  private readonly jointGeometry = new THREE.SphereGeometry(1, 18, 12)
  private readonly invisiblePickMaterial = new THREE.MeshBasicMaterial({
    color: 0xffffff,
    transparent: true,
    opacity: 0,
    depthTest: false,
    depthWrite: false,
    colorWrite: false,
  })
  private readonly branchLineGeometry = new THREE.BufferGeometry()
  private readonly branchLines = new THREE.LineSegments(
    this.branchLineGeometry,
    new THREE.LineBasicMaterial({
      color: 0x8aa8c5,
      transparent: true,
      opacity: 0.42,
      depthTest: false,
      depthWrite: false,
    }),
  )
  private readonly calloutArrow = new THREE.ArrowHelper(new THREE.Vector3(1, 0, 0), new THREE.Vector3(), 0.1, 0xffdf70, 0.04, 0.022)
  private readonly calloutStart = new THREE.Vector3()
  private readonly calloutEnd = new THREE.Vector3()
  private readonly visuals = new Map<string, BoneVisual>()
  private readonly jointVisuals = new Map<string, JointVisual>()
  private readonly pickTargets: THREE.Mesh[] = []
  private readonly boneObjects = new Map<string, THREE.Bone>()
  private readonly primaryChildren = new Map<string, string>()
  private readonly childrenByName = new Map<string, string[]>()
  private readonly originalBoneLocals = new Map<THREE.Bone, OriginalBoneLocal>()
  private readonly originalBoneWorldQuats = new Map<string, THREE.Quaternion>()
  private readonly originalSkeletons = new Map<THREE.Skeleton, OriginalSkeletonState>()
  private readonly topologyRootWorld = new THREE.Matrix4()
  private readonly bindWorldInverses = new Map<string, THREE.Matrix4>()
  private readonly leafOffsets = new Map<string, THREE.Vector3>()

  private model: THREE.Object3D | null = null
  private occluder: THREE.Object3D | null = null
  private primarySkeleton: THREE.Skeleton | null = null
  private skeletons: THREE.Skeleton[] = []
  private baseRest: BoneRestMap = {}
  private rest: BoneRestMap = {}
  private modelRadius = 1.5
  private labelWorldHeight = 0.07
  private segmentRadius = 0.02
  private jointRadius = 0.03
  private viewCamera: THREE.PerspectiveCamera | null = null
  private viewportHeight = 0
  private selectedBone: string | null = null
  private hoveredBone: string | null = null
  private appearance: BoneOverlayAppearance = { xray: true, opacity: 0.82, showLabels: true }
  private restMode = false
  private isolateBone: string | null = null
  private calloutActive = false
  private restMetadata: RestMetadataInfo = { status: 'missing', errors: [], warnings: [] }

  constructor(scene: THREE.Scene) {
    this.scene = scene
    this.group.name = 'WAS_EntityBoneOverlay'
    this.group.renderOrder = 18
    this.calloutArrow.name = 'WAS_BoneLabelCallout'
    this.calloutArrow.visible = false
    this.branchLines.name = 'WAS_BoneOffsetBranches'
    this.branchLines.renderOrder = 17
    this.branchLines.frustumCulled = false
    this.branchLines.visible = false
    this.group.add(this.branchLines)
    this.calloutArrow.line.renderOrder = 39
    this.calloutArrow.cone.renderOrder = 39
    const lineMaterials = Array.isArray(this.calloutArrow.line.material) ? this.calloutArrow.line.material : [this.calloutArrow.line.material]
    const coneMaterials = Array.isArray(this.calloutArrow.cone.material) ? this.calloutArrow.cone.material : [this.calloutArrow.cone.material]
    for (const material of [...lineMaterials, ...coneMaterials]) {
      material.transparent = true
      material.opacity = 0.96
      material.depthTest = false
      material.depthWrite = false
    }
    this.group.add(this.calloutArrow)
    this.scene.add(this.group)
  }

  build(model: THREE.Object3D, modelRadius: number, restOverride?: BoneRestMap | null): { base: BoneRestMap; current: BoneRestMap } {
    this.clearVisuals()
    this.model = model
    this.modelRadius = Math.max(0.5, modelRadius)
    this.labelWorldHeight = THREE.MathUtils.clamp(this.modelRadius * 0.115, 0.055, 0.16)
    // Keep the anatomical overlay readable without overpowering the mesh.
    this.segmentRadius = THREE.MathUtils.clamp(this.modelRadius * 0.022, 0.010, 0.046)
    this.jointRadius = THREE.MathUtils.clamp(this.modelRadius * 0.031, 0.014, 0.060)
    this.boneObjects.clear()
    this.primaryChildren.clear()
    this.childrenByName.clear()
    this.originalBoneLocals.clear()
    this.originalBoneWorldQuats.clear()
    this.originalSkeletons.clear()
    this.bindWorldInverses.clear()
    this.leafOffsets.clear()
    this.primarySkeleton = null
    this.skeletons = []

    const skeletonSet = new Set<THREE.Skeleton>()
    model.traverse((object) => {
      const skinned = object as THREE.SkinnedMesh
      if (skinned.isSkinnedMesh && skinned.skeleton) skeletonSet.add(skinned.skeleton)
    })
    this.skeletons = [...skeletonSet]
    this.primarySkeleton = this.skeletons.reduce<THREE.Skeleton | null>((best, candidate) => {
      return !best || candidate.bones.length > best.bones.length ? candidate : best
    }, null)
    if (!this.primarySkeleton) {
      this.baseRest = {}
      this.rest = {}
      this.group.visible = false
      return { base: {}, current: {} }
    }

    for (const skeleton of this.skeletons) {
      this.originalSkeletons.set(skeleton, { inverses: skeleton.boneInverses.map((matrix) => matrix.clone()) })
    }
    // The freshly loaded GLB is in bind pose. Reset explicitly so inverse-bind
    // rest transforms are the source of truth before any clip is applied.
    for (const skeleton of this.skeletons) {
      if (typeof skeleton.pose === 'function') skeleton.pose()
      skeleton.update()
    }
    model.updateMatrixWorld(true)

    const bones = this.primarySkeleton.bones.slice()
    for (const skeleton of this.skeletons) {
      for (const bone of skeleton.bones) {
        if (this.originalBoneLocals.has(bone)) continue
        this.originalBoneLocals.set(bone, {
          position: bone.position.clone(),
          quaternion: bone.quaternion.clone(),
          scale: bone.scale.clone(),
        })
      }
    }
    for (const bone of bones) {
      const canonicalName = this.canonicalBoneName(bone)
      this.boneObjects.set(canonicalName, bone)
      this.bindWorldInverses.set(canonicalName, bone.matrixWorld.clone().invert())
      this.originalBoneWorldQuats.set(canonicalName, bone.getWorldQuaternion(new THREE.Quaternion()))
    }
    const boneNames = new Set(bones.map((bone) => this.canonicalBoneName(bone)))
    for (const bone of bones) {
      const canonicalName = this.canonicalBoneName(bone)
      const parentName = bone.parent && bone.parent instanceof THREE.Bone && boneNames.has(this.canonicalBoneName(bone.parent))
        ? this.canonicalBoneName(bone.parent)
        : null
      if (parentName) {
        const list = this.childrenByName.get(parentName) || []
        list.push(canonicalName)
        this.childrenByName.set(parentName, list)
      }
    }
    for (const name of boneNames) {
      const children = this.childrenByName.get(name) || []
      if (!children.length) continue
      const preferred = PRIMARY_CHILD[name]
      this.primaryChildren.set(name, preferred && children.includes(preferred) ? preferred : children[0])
    }

    const base: BoneRestMap = {}
    const ordered = this.topoSortNames(bones)
    for (const name of ordered) {
      const bone = this.boneObjects.get(name)
      if (!bone) continue
      const head = bone.getWorldPosition(new THREE.Vector3())
      const parentName = bone.parent && bone.parent instanceof THREE.Bone && boneNames.has(this.canonicalBoneName(bone.parent))
        ? this.canonicalBoneName(bone.parent)
        : null
      const primaryChild = this.primaryChildren.get(name)
      let tail: THREE.Vector3
      if (primaryChild) {
        tail = this.boneObjects.get(primaryChild)?.getWorldPosition(new THREE.Vector3()) || head.clone().add(new THREE.Vector3(0, 0.1, 0))
      } else {
        tail = this.estimateLeafTail(name, parentName, head, base, bone)
      }
      base[name] = {
        parent: parentName,
        head: [head.x, head.y, head.z],
        tail: [tail.x, tail.y, tail.z],
      }
    }

    // Build implicit topology in armature-local coordinates (not world
    // coordinates) so a 0.1 mm contract is invariant under parent scale,
    // rotation and nested transforms. Explicit v2 joint IDs are unaffected.
    const topologyRoot = findCommonNonBoneAncestor(bones, model)
    topologyRoot.updateWorldMatrix(true, false)
    const topologyRootWorld = topologyRoot.matrixWorld.clone()
    this.topologyRootWorld.copy(topologyRootWorld)
    const topologyRootInverse = topologyRootWorld.clone().invert()
    const localBase = transformBoneRestMap(base, topologyRootInverse)
    const localTopology = ensureBoneRestTopology(localBase)
    const baseTopology = transformBoneRestMap(localTopology, topologyRootWorld)
    const extras = this.readExtrasRest(model, this.boneObjects, boneNames)
    this.restMetadata = extras.meta
    const merged = cloneBoneRestMap(baseTopology)
    for (const [name, node] of Object.entries(extras.map)) {
      if (merged[name]) merged[name] = { ...node, parent: merged[name].parent }
    }
    this.baseRest = cloneBoneRestMap(ensureBoneRestTopology(merged))
    this.rest = cloneBoneRestMap(this.baseRest)
    for (const [name, node] of Object.entries(restOverride || {})) {
      if (this.rest[name]) this.rest[name] = { ...node, parent: node.parent ?? this.rest[name].parent }
    }
    this.rest = ensureBoneRestTopology(this.rest)
    if (this.isolateBone && !this.rest[this.isolateBone]) this.isolateBone = null
    this.refreshBindOffsets()
    this.buildVisuals()
    this.applyAppearance()
    this.group.visible = true
    this.update(this.restMode)
    return { base: cloneBoneRestMap(this.baseRest), current: cloneBoneRestMap(this.rest) }
  }

  setRestOverride(restOverride: BoneRestMap | null | undefined, applyToSkeleton = false): void {
    if (!this.primarySkeleton) return
    this.rest = ensureBoneRestTopology(restOverride || this.baseRest)
    if (applyToSkeleton) this.applyRestToSkeleton(this.rest)
    else this.refreshBindOffsets()
    this.update(this.restMode)
  }

  getRestMap(): BoneRestMap {
    return cloneBoneRestMap(this.rest)
  }

  getBaseRestMap(): BoneRestMap {
    return cloneBoneRestMap(this.baseRest)
  }

  getTopologyFrame(): BoneTopologyFrame {
    const localToWorld = this.topologyRootWorld.clone()
    const worldToLocal = localToWorld.clone().invert()
    return {
      local_to_world: localToWorld.toArray(),
      world_to_local: worldToLocal.toArray(),
    }
  }

  getRestMetadataInfo(): RestMetadataInfo {
    return {
      ...this.restMetadata,
      errors: [...(this.restMetadata.errors || [])],
      warnings: [...(this.restMetadata.warnings || [])],
    }
  }

  getSkeleton(): THREE.Skeleton | null {
    return this.primarySkeleton
  }

  getBoneObject(name: string | null | undefined): THREE.Bone | null {
    if (!name) return null
    return this.boneObjects.get(name) || null
  }

  getBoneObjects(): Map<string, THREE.Bone> {
    return new Map(this.boneObjects)
  }

  getDisplayedBoneEndpoints(name: string): { head: THREE.Vector3; tail: THREE.Vector3 } | null {
    const bone = this.boneObjects.get(name)
    const restNode = this.rest[name]
    if (!bone || !restNode) return null
    if (this.restMode) {
      return {
        head: new THREE.Vector3(...restNode.head),
        tail: new THREE.Vector3(...restNode.tail),
      }
    }
    const head = bone.getWorldPosition(new THREE.Vector3())
    const tail = this.animatedBoneEndpoint({ bone: name, endpoint: 'tail' })
    return tail ? { head, tail } : null
  }

  setIsolation(bone: string | null): void {
    const next = bone && this.rest[bone] ? bone : null
    if (this.isolateBone === next) return
    this.isolateBone = next
    this.applyAppearance()
  }

  getIsolatedBone(): string | null {
    return this.isolateBone
  }

  private boneVisibleInIsolation(name: string): boolean {
    if (!this.isolateBone) return true
    let cursor: string | null = name
    const visited = new Set<string>()
    while (cursor && !visited.has(cursor)) {
      if (cursor === this.isolateBone) return true
      visited.add(cursor)
      const node: BoneRestNode | undefined = this.rest[cursor] || this.baseRest[cursor]
      cursor = node?.parent || null
    }
    return false
  }

  setRestMode(restMode: boolean): void {
    this.restMode = restMode
    this.update(restMode)
  }

  setSelected(name: string | null): void {
    this.selectedBone = name
    this.applyAppearance()
    this.update(this.restMode)
  }

  setHovered(name: string | null): void {
    if (this.hoveredBone === name) return
    this.hoveredBone = name
    this.applyAppearance()
    this.update(this.restMode)
  }

  setAppearance(appearance: Partial<BoneOverlayAppearance>): void {
    this.appearance = { ...this.appearance, ...appearance }
    this.applyAppearance()
  }

  setOccluder(model: THREE.Object3D | null): void {
    this.occluder = model
  }

  applyRestToSkeleton(rest: BoneRestMap): void {
    if (!this.primarySkeleton || !this.model) return
    const targetRest = ensureBoneRestTopology(rest)
    for (const skeleton of this.skeletons) {
      for (const bone of skeleton.bones) {
        const original = this.originalBoneLocals.get(bone)
        if (!original) continue
        bone.position.copy(original.position)
        bone.quaternion.copy(original.quaternion)
        bone.scale.copy(original.scale)
      }
    }
    this.model.updateMatrixWorld(true)
    const orderedBones = this.topoSortBones(this.primarySkeleton.bones)
    for (const bone of orderedBones) {
      const name = this.canonicalBoneName(bone)
      const target = targetRest[name]
      if (!target) continue
      const parent = bone.parent || this.model
      parent.updateWorldMatrix(true, false)
      const worldHead = new THREE.Vector3(...target.head)
      bone.position.copy(worldHead.applyMatrix4(parent.matrixWorld.clone().invert()))
      const base = this.baseRest[name]
      const baseDirection = base
        ? new THREE.Vector3(base.tail[0] - base.head[0], base.tail[1] - base.head[1], base.tail[2] - base.head[2])
        : new THREE.Vector3()
      const targetDirection = new THREE.Vector3(target.tail[0] - target.head[0], target.tail[1] - target.head[1], target.tail[2] - target.head[2])
      const originalWorldQuat = this.originalBoneWorldQuats.get(name)
      if (originalWorldQuat && baseDirection.lengthSq() > 1e-12 && targetDirection.lengthSq() > 1e-12) {
        const delta = new THREE.Quaternion().setFromUnitVectors(baseDirection.normalize(), targetDirection.normalize())
        const desiredWorldQuat = delta.multiply(originalWorldQuat.clone())
        const parentWorldQuat = parent.getWorldQuaternion(new THREE.Quaternion())
        bone.quaternion.copy(parentWorldQuat.invert().multiply(desiredWorldQuat))
      }
      bone.updateWorldMatrix(false, false)
    }
    this.model.updateMatrixWorld(true)
    for (const skeleton of this.skeletons) {
      skeleton.calculateInverses()
      skeleton.update()
    }
    this.model.updateMatrixWorld(true)
    for (const bone of this.primarySkeleton.bones) {
      this.bindWorldInverses.set(this.canonicalBoneName(bone), bone.matrixWorld.clone().invert())
    }
    this.refreshBindOffsets()
    this.update(true)
  }

  restoreBaseSkeleton(): void {
    if (!this.primarySkeleton || !this.model) return
    for (const skeleton of this.skeletons) {
      const original = this.originalSkeletons.get(skeleton)
      for (const bone of skeleton.bones) {
        const local = this.originalBoneLocals.get(bone)
        if (!local) continue
        bone.position.copy(local.position)
        bone.quaternion.copy(local.quaternion)
        bone.scale.copy(local.scale)
      }
      if (original) skeleton.boneInverses = original.inverses.map((matrix) => matrix.clone())
      skeleton.update()
    }
    this.model.updateMatrixWorld(true)
    for (const bone of this.primarySkeleton.bones) {
      this.bindWorldInverses.set(this.canonicalBoneName(bone), bone.matrixWorld.clone().invert())
    }
    this.refreshBindOffsets()
    this.update(this.restMode)
  }

  setSpatialView(camera: THREE.PerspectiveCamera, viewportHeight: number): void {
    this.viewCamera = camera
    this.viewportHeight = Math.max(1, viewportHeight)
  }

  private worldPerPixelAt(point: THREE.Vector3): number {
    if (!this.viewCamera || this.viewportHeight <= 0) return this.modelRadius / 360
    const forward = new THREE.Vector3(0, 0, -1).applyQuaternion(this.viewCamera.quaternion)
    const depth = Math.max(0.05, point.clone().sub(this.viewCamera.position).dot(forward))
    const tanHalfFov = Math.tan(THREE.MathUtils.degToRad(this.viewCamera.fov) * 0.5)
    return (2 * depth * tanHalfFov) / this.viewportHeight
  }

  private jointRefsFromRest(): Map<string, JointEndpointRef[]> {
    const result = new Map<string, JointEndpointRef[]>()
    for (const name of Object.keys(this.rest).sort()) {
      const node = this.rest[name]
      const headJoint = node.head_joint || `joint.${name}.head`
      const tailJoint = node.tail_joint || `joint.${name}.tail`
      const heads = result.get(headJoint) || []
      heads.push({ bone: name, endpoint: 'head' })
      result.set(headJoint, heads)
      const tails = result.get(tailJoint) || []
      tails.push({ bone: name, endpoint: 'tail' })
      result.set(tailJoint, tails)
    }
    return result
  }

  private restJointPosition(jointId: string): THREE.Vector3 | null {
    for (const node of Object.values(this.rest)) {
      if (node.head_joint === jointId) return new THREE.Vector3(...node.head)
      if (node.tail_joint === jointId) return new THREE.Vector3(...node.tail)
    }
    return null
  }

  private animatedBoneEndpoint(ref: JointEndpointRef): THREE.Vector3 | null {
    const bone = this.boneObjects.get(ref.bone)
    if (!bone) return null
    if (ref.endpoint === 'head') return bone.getWorldPosition(new THREE.Vector3())
    const childName = this.primaryChildren.get(ref.bone)
    if (childName) return this.boneObjects.get(childName)?.getWorldPosition(new THREE.Vector3()) || null
    const offset = this.leafOffsets.get(ref.bone)
    return offset ? offset.clone().applyMatrix4(bone.matrixWorld) : null
  }

  update(_animatedMode = false): void {
    if (!this.primarySkeleton || !this.visuals.size) return
    const useRestMap = this.restMode
    for (const [name, visual] of this.visuals) {
      const restNode = this.rest[name]
      const bone = this.boneObjects.get(name)
      if (!restNode || !bone) continue
      let head: THREE.Vector3
      let tail: THREE.Vector3
      if (useRestMap) {
        head = new THREE.Vector3(...restNode.head)
        tail = new THREE.Vector3(...restNode.tail)
      } else {
        head = bone.getWorldPosition(new THREE.Vector3())
        const childName = this.primaryChildren.get(name)
        if (childName) {
          tail = this.boneObjects.get(childName)?.getWorldPosition(new THREE.Vector3()) || new THREE.Vector3(...restNode.tail)
        } else {
          const offset = this.leafOffsets.get(name)
          if (offset) {
            tail = offset.clone().applyMatrix4(bone.matrixWorld)
          } else {
            const baseInverse = this.bindWorldInverses.get(name)
            const localTail = baseInverse
              ? new THREE.Vector3(...restNode.tail).applyMatrix4(baseInverse)
              : new THREE.Vector3(0, 0.1, 0)
            tail = localTail.applyMatrix4(bone.matrixWorld)
          }
        }
      }
      const direction = tail.clone().sub(head)
      const length = Math.max(0.0001, direction.length())
      const unit = direction.clone().normalize()
      const quaternion = new THREE.Quaternion().setFromUnitVectors(Y_AXIS, unit)
      const midpoint = head.clone().lerp(tail, 0.54)
      const worldPerPixel = this.worldPerPixelAt(midpoint)
      const highlighted = this.selectedBone === name || this.hoveredBone === name
      const segmentRadius = Math.min(
        Math.max(worldPerPixel * (highlighted ? 3.0 : 2.4), this.modelRadius * 0.0018),
        Math.max(0.001, length * 0.15),
        this.modelRadius * 0.045,
      )
      visual.segment.position.copy(head)
      visual.segment.quaternion.copy(quaternion)
      visual.segment.scale.set(segmentRadius, length, segmentRadius)
      visual.outline.position.copy(head)
      visual.outline.quaternion.copy(quaternion)
      visual.outline.scale.set(segmentRadius * 1.20, length * 1.012, segmentRadius * 1.20)
      const pickRadius = Math.min(
        Math.max(worldPerPixel * 5.0, segmentRadius * 2.0),
        Math.max(0.002, length * 0.20),
        this.modelRadius * 0.08,
      )
      visual.segmentPick.position.copy(head)
      visual.segmentPick.quaternion.copy(quaternion)
      visual.segmentPick.scale.set(pickRadius, length, pickRadius)
      if (visual.label) {
        const labelLift = Math.max(segmentRadius * 3.5, this.labelWorldHeight * 0.72)
        visual.label.position.copy(midpoint).add(new THREE.Vector3(0, labelLift, 0))
      }
    }

    const jointPositions = new Map<string, THREE.Vector3>()
    for (const [jointId, jointVisual] of this.jointVisuals) {
      let position: THREE.Vector3 | null = null
      if (useRestMap) {
        position = this.restJointPosition(jointId)
      } else {
        for (const ref of jointVisual.refs) {
          position = this.animatedBoneEndpoint(ref)
          if (position) break
        }
      }
      if (!position) continue
      jointPositions.set(jointId, position)
      const depthPoint = position
      const worldPerPixel = this.worldPerPixelAt(depthPoint)
      const selectedInGroup = jointVisual.refs.some((ref) => ref.bone === this.selectedBone)
      const hoveredInGroup = jointVisual.refs.some((ref) => ref.bone === this.hoveredBone)
      const adjacentLengths = jointVisual.refs.map((ref) => {
        const bone = this.boneObjects.get(ref.bone)
        const restNode = this.rest[ref.bone]
        if (bone && restNode) {
          return new THREE.Vector3(...restNode.head).distanceTo(new THREE.Vector3(...restNode.tail))
        }
        return this.modelRadius * 0.2
      })
      const shortest = Math.max(0.001, Math.min(...adjacentLengths))
      const fine = jointVisual.refs.some((ref) => /(thumb|index|middle|ring|pinky|finger|toe)/i.test(ref.bone))
        || shortest < this.modelRadius * 0.065
      const diameterPx = fine ? (selectedInGroup ? 6.0 : 4.5) : (selectedInGroup ? 11.0 : hoveredInGroup ? 9.5 : 8.0)
      const jointRadius = Math.min(
        Math.max(worldPerPixel * diameterPx * 0.5, this.modelRadius * 0.0015),
        shortest * 0.18,
        this.modelRadius * 0.05,
      )
      const pickRadius = Math.min(
        Math.max(worldPerPixel * (fine ? 9.0 : 10.0), jointRadius * 1.8),
        shortest * 0.85,
        this.modelRadius * 0.11,
      )
      jointVisual.joint.position.copy(position)
      jointVisual.joint.scale.setScalar(jointRadius)
      jointVisual.outline.position.copy(position)
      jointVisual.outline.scale.setScalar(jointRadius * 1.22)
      jointVisual.pickProxy.position.copy(position)
      jointVisual.pickProxy.scale.setScalar(pickRadius)
      jointVisual.joint.userData.radius = jointRadius
    }

    const branchPoints: number[] = []
    for (const [name, node] of Object.entries(this.rest)) {
      const connection = node.parent_connection
      if (connection?.type !== 'offset' || !node.parent) continue
      const parent = this.rest[node.parent]
      if (!parent) continue
      const anchorJoint = connection.anchor_joint
        || (connection.anchor === 'tail' ? parent.tail_joint : parent.head_joint)
        || parent.tail_joint
        || ''
      const anchorPosition = jointPositions.get(anchorJoint)
      const childPosition = jointPositions.get(node.head_joint || `joint.${name}.head`)
      if (!anchorPosition || !childPosition) continue
      branchPoints.push(anchorPosition.x, anchorPosition.y, anchorPosition.z, childPosition.x, childPosition.y, childPosition.z)
    }
    if (branchPoints.length) {
      this.branchLineGeometry.setAttribute('position', new THREE.Float32BufferAttribute(branchPoints, 3))
      this.branchLineGeometry.computeBoundingSphere()
      this.branchLines.visible = true
    } else {
      this.branchLines.visible = false
      this.branchLineGeometry.deleteAttribute('position')
    }
  }

  updateSelectedCallout(
    camera: THREE.PerspectiveCamera,
    modelCenter: THREE.Vector3,
    viewportWidth: number,
    viewportHeight: number,
  ): void {
    const name = this.selectedBone
    const visual = name ? this.visuals.get(name) : null
    if (!name || !visual?.label || !visual.label.visible || viewportWidth <= 0 || viewportHeight <= 0) {
      this.calloutArrow.visible = false
      this.calloutActive = false
      return
    }

    const cameraRight = new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion).normalize()
    const cameraUp = new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion).normalize()
    const cameraForward = new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion).normalize()
    const project = (world: THREE.Vector3): THREE.Vector2 => {
      const ndc = world.clone().project(camera)
      return new THREE.Vector2((ndc.x + 1) * 0.5 * viewportWidth, (1 - ndc.y) * 0.5 * viewportHeight)
    }

    const boneDirection = Y_AXIS.clone().applyQuaternion(visual.segment.quaternion)
    const midpoint = visual.segment.position.clone().addScaledVector(boneDirection, visual.segment.scale.y * 0.54)
    const boneScreen = project(midpoint)
    const centerScreen = project(modelCenter)
    const radiusScreen = project(modelCenter.clone().addScaledVector(cameraRight, this.modelRadius))
    const radiusPx = Math.max(1, Math.abs(radiusScreen.x - centerScreen.x))
    const depth = Math.max(0.05, midpoint.clone().sub(camera.position).dot(cameraForward))
    const tanHalfFov = Math.tan(THREE.MathUtils.degToRad(camera.fov) * 0.5)
    const worldPerPixel = (2 * depth * tanHalfFov) / viewportHeight
    const labelWidthPx = visual.labelWorldWidth / Math.max(1e-6, worldPerPixel)
    const labelHeightPx = visual.labelWorldHeight / Math.max(1e-6, worldPerPixel)

    const lateralOffset = boneScreen.x - centerScreen.x
    const lateralThreshold = Math.max(14, radiusPx * 0.08)
    let side = Math.sign(lateralOffset)
    if (Math.abs(lateralOffset) <= lateralThreshold) {
      side = name.endsWith('.L') || name.endsWith('_l') ? 1 : -1
    }
    if (side === 0) side = -1

    const gapPx = Math.max(22, labelHeightPx * 0.7)
    const outerOffset = radiusPx * 0.78 + labelWidthPx * 0.5 + gapPx
    const boneOffset = Math.abs(lateralOffset) + labelWidthPx * 0.5 + gapPx
    const desiredX = centerScreen.x + side * Math.max(outerOffset, boneOffset)
    const edgePadX = Math.max(6, viewportWidth * 0.012)
    const minCenterX = labelWidthPx * 0.5 + edgePadX
    const maxCenterX = Math.max(minCenterX, viewportWidth - labelWidthPx * 0.5 - edgePadX)
    const labelX = THREE.MathUtils.clamp(desiredX, minCenterX, maxCenterX)
    const minCenterY = labelHeightPx * 0.5 + Math.max(6, viewportHeight * 0.02)
    const maxCenterY = Math.max(minCenterY, viewportHeight - labelHeightPx * 0.5 - Math.max(56, viewportHeight * 0.1))
    const labelY = THREE.MathUtils.clamp(boneScreen.y, minCenterY, maxCenterY)

    const ndcX = (labelX / viewportWidth) * 2 - 1
    const ndcY = 1 - (labelY / viewportHeight) * 2
    const halfHeightWorld = depth * tanHalfFov
    const halfWidthWorld = halfHeightWorld * camera.aspect
    const labelPosition = camera.position.clone()
      .addScaledVector(cameraForward, depth)
      .addScaledVector(cameraRight, ndcX * halfWidthWorld)
      .addScaledVector(cameraUp, ndcY * halfHeightWorld)
    visual.label.position.copy(labelPosition)

    const toLabel = labelPosition.clone().sub(midpoint)
    const distance = toLabel.length()
    if (distance <= 1e-4) {
      this.calloutArrow.visible = false
      this.calloutActive = false
      return
    }
    const direction = toLabel.clone().normalize()
    const dirRight = Math.abs(direction.dot(cameraRight))
    const dirUp = Math.abs(direction.dot(cameraUp))
    const edgeRight = dirRight > 1e-5 ? visual.labelWorldWidth * 0.5 / dirRight : Number.POSITIVE_INFINITY
    const edgeUp = dirUp > 1e-5 ? visual.labelWorldHeight * 0.5 / dirUp : Number.POSITIVE_INFINITY
    const edgeDistance = Math.min(edgeRight, edgeUp, distance * 0.92)
    const arrowEnd = labelPosition.clone().addScaledVector(direction, -edgeDistance)
    const arrowLength = midpoint.distanceTo(arrowEnd)
    if (arrowLength <= 0.01) {
      this.calloutArrow.visible = false
      this.calloutActive = false
      return
    }
    const headLength = Math.min(arrowLength * 0.42, Math.max(this.jointRadius * 1.5, visual.labelWorldHeight * 0.34))
    const headWidth = headLength * 0.62
    this.calloutStart.copy(midpoint)
    this.calloutEnd.copy(arrowEnd)
    this.calloutArrow.position.copy(midpoint)
    this.calloutArrow.setDirection(direction)
    this.calloutArrow.setLength(arrowLength, headLength, headWidth)
    this.calloutArrow.visible = true
    this.calloutArrow.updateMatrixWorld(true)
    this.calloutActive = true
  }

  getLabelMetrics(name: string): BoneLabelMetrics | null {
    const visual = this.visuals.get(name)
    if (!visual?.label) return null
    return {
      text: visual.labelText,
      worldWidth: visual.labelWorldWidth,
      worldHeight: visual.labelWorldHeight,
      position: visual.label.position.clone(),
    }
  }

  getCalloutMetrics(): BoneCalloutMetrics {
    return {
      active: this.calloutActive && this.calloutArrow.visible,
      start: this.calloutStart.clone(),
      end: this.calloutEnd.clone(),
    }
  }

  raycast(raycaster: THREE.Raycaster): BonePickHit | null {
    if (!this.group.visible || !this.pickTargets.length) return null
    const targets = this.pickTargets.filter((mesh) => mesh.visible && mesh.parent?.visible !== false)
    const hits = raycaster.intersectObjects(targets, false)
    let occluderDistance: number | null = null
    if (!this.appearance.xray && this.occluder) {
      const modelHits = raycaster.intersectObject(this.occluder, true).filter((hit) => {
        const mesh = hit.object as THREE.Mesh
        if (!mesh.isMesh || !mesh.visible) return false
        let cursor: THREE.Object3D | null = mesh.parent
        while (cursor) {
          if (!cursor.visible) return false
          cursor = cursor.parent
        }
        return true
      })
      if (modelHits.length) occluderDistance = modelHits[0].distance
    }
    interface Candidate {
      bone: string
      part: BonePickPart
      point: THREE.Vector3
      distance: number
      selectedPriority: number
      partPriority: number
    }
    const candidates: Candidate[] = []
    for (const hit of hits) {
      // X-ray off means the visible model is an occluder.  Allow only a small
      // proxy tolerance for joints lying on/just beneath the skin surface;
      // joints behind a torso or another limb must not be picked through it.
      if (occluderDistance !== null && hit.distance > occluderDistance + 0.035) continue
      const jointId = String(hit.object.userData.jointId || '')
      if (jointId) {
        const joint = this.jointVisuals.get(jointId)
        if (!joint) continue
        const selectedRef = this.selectedBone
          ? joint.refs.find((ref) => ref.bone === this.selectedBone)
          : undefined
        const ref = selectedRef
          || joint.refs.find((item) => item.endpoint === 'head')
          || joint.refs[0]
        if (!ref) continue
        candidates.push({
          bone: ref.bone,
          part: ref.endpoint === 'head' ? 'joint' : 'tail',
          point: hit.point.clone(),
          distance: hit.distance,
          selectedPriority: selectedRef ? 0 : 1,
          partPriority: 0,
        })
        continue
      }
      const bone = String(hit.object.userData.boneName || '')
      const part = String(hit.object.userData.bonePart || '') as BonePickPart
      if (!bone || (part !== 'joint' && part !== 'segment' && part !== 'tail')) continue
      candidates.push({
        bone,
        part,
        point: hit.point.clone(),
        distance: hit.distance,
        selectedPriority: bone === this.selectedBone ? 0 : 1,
        partPriority: part === 'segment' ? 1 : 0,
      })
    }
    candidates.sort((left, right) =>
      (left.selectedPriority - right.selectedPriority)
      || (left.partPriority - right.partPriority)
      || (left.distance - right.distance)
      || left.bone.localeCompare(right.bone),
    )
    const selected = candidates[0]
    return selected ? { bone: selected.bone, part: selected.part, point: selected.point, distance: selected.distance } : null
  }

  getTopologyMetrics(): {
    jointVisualCount: number
    endpointCount: number
    offsetBranchCount: number
    pickTargetCount: number
    isolatedBoneCount: number
    isolateBone: string | null
  } {
    return {
      isolatedBoneCount: this.isolateBone
        ? [...this.visuals.keys()].filter((name) => this.boneVisibleInIsolation(name)).length
        : this.visuals.size,
      isolateBone: this.isolateBone,
      jointVisualCount: this.jointVisuals.size,
      endpointCount: Object.keys(this.rest).length * 2,
      offsetBranchCount: Object.values(this.rest).filter((node) => node.parent_connection?.type === 'offset').length,
      pickTargetCount: this.pickTargets.length,
    }
  }

  getBoneVisualMetrics(name: string): {
    jointDiameterPx: number
    segmentDiameterPx: number
    pickDiameterPx: number
    jointId: string
  } | null {
    const node = this.rest[name]
    const visual = this.visuals.get(name)
    const jointVisual = node?.head_joint ? this.jointVisuals.get(node.head_joint) : null
    if (!node || !visual || !jointVisual) return null
    const worldPerPixel = this.worldPerPixelAt(jointVisual.joint.position)
    return {
      jointDiameterPx: (jointVisual.joint.scale.x * 2) / Math.max(1e-9, worldPerPixel),
      segmentDiameterPx: (visual.segment.scale.x * 2) / Math.max(1e-9, worldPerPixel),
      pickDiameterPx: (jointVisual.pickProxy.scale.x * 2) / Math.max(1e-9, worldPerPixel),
      jointId: jointVisual.id,
    }
  }

  dispose(): void {
    this.clearVisuals()
    this.octahedronGeometry.dispose()
    this.segmentPickGeometry.dispose()
    this.jointGeometry.dispose()
    this.invisiblePickMaterial.dispose()
    this.branchLineGeometry.dispose()
    ;(this.branchLines.material as THREE.Material).dispose()
    this.calloutArrow.line.geometry.dispose()
    const lineMaterials = Array.isArray(this.calloutArrow.line.material) ? this.calloutArrow.line.material : [this.calloutArrow.line.material]
    for (const material of lineMaterials) material.dispose()
    this.calloutArrow.cone.geometry.dispose()
    const coneMaterials = Array.isArray(this.calloutArrow.cone.material) ? this.calloutArrow.cone.material : [this.calloutArrow.cone.material]
    for (const material of coneMaterials) material.dispose()
    this.group.removeFromParent()
    this.model = null
    this.primarySkeleton = null
    this.skeletons = []
  }

  private estimateLeafTail(
    name: string,
    parentName: string | null,
    head: THREE.Vector3,
    base: BoneRestMap,
    bone: THREE.Bone,
  ): THREE.Vector3 {
    const worldQuat = bone.getWorldQuaternion(new THREE.Quaternion())
    const direction = new THREE.Vector3(0, 1, 0).applyQuaternion(worldQuat).normalize()
    let length = Math.max(0.04, this.modelRadius * 0.08)
    if (parentName && base[parentName]) {
      const parentHead = new THREE.Vector3(...base[parentName].head)
      const parentLength = head.distanceTo(parentHead)
      if (parentLength > 1e-5) {
        length = THREE.MathUtils.clamp(parentLength * 0.38, 0.03, Math.max(0.12, this.modelRadius * 0.2))
      }
    }
    return head.clone().addScaledVector(direction, length)
  }

  private readExtrasRest(
    model: THREE.Object3D,
    boneObjects: Map<string, THREE.Bone>,
    boneNames: Set<string>,
  ): { map: BoneRestMap; meta: RestMetadataInfo } {
    interface Candidate {
      map: BoneRestMap
      matched: number
      errors: string[]
      schema: number
      signature?: string
      armatureName?: string
      source: string
    }
    const candidates: Candidate[] = []
    const parseErrors: string[] = []
    let sawMetadata = false
    model.traverse((object) => {
      const raw = object.userData?.was_bone_rest
      if (!raw) return
      sawMetadata = true
      let parsed: Record<string, any>
      try {
        parsed = typeof raw === 'string' ? JSON.parse(raw) : raw
      } catch (error) {
        parseErrors.push(`was_bone_rest JSON 解析失败: ${String(error)}`)
        return
      }
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        parseErrors.push('was_bone_rest 必须为对象')
        return
      }
      const sourceNode = object
      sourceNode.updateWorldMatrix(true, false)
      const schema = Number(parsed.schema_version)
      if (schema === 2) {
        const errors: string[] = []
        if (parsed.coordinate_space !== 'armature_local_gltf') {
          errors.push(`coordinate_space 非法: ${String(parsed.coordinate_space)}`)
        }
        if (!parsed.joints || typeof parsed.joints !== 'object' || !parsed.bones || typeof parsed.bones !== 'object') {
          errors.push('joints/bones 缺失')
        }
        if (!parsed.signature || !parsed.topology_hash || !parsed.signature) {
          errors.push('signature/topology_hash 缺失')
        }
        if (errors.length) {
          candidates.push({ map: {}, matched: 0, errors, schema, signature: parsed.signature, armatureName: parsed.armature_name, source: 'was_bone_rest_v2' })
          return
        }
        const joints = parsed.joints as Record<string, number[]>
        const sourceBones = parsed.bones as Record<string, any>
        const matrix = sourceNode.matrixWorld.clone()
        const inverseMatrix = matrix.clone().invert()
        const worldScale = Math.max(
          1,
          matrix.elements[0] ** 2 + matrix.elements[1] ** 2 + matrix.elements[2] ** 2,
          matrix.elements[4] ** 2 + matrix.elements[5] ** 2 + matrix.elements[6] ** 2,
          matrix.elements[8] ** 2 + matrix.elements[9] ** 2 + matrix.elements[10] ** 2,
        ) ** 0.5
        const tolerance = Math.max(0.001, 0.001 * worldScale)
        const result: BoneRestMap = {}
        let matched = 0
        for (const name of [...boneNames].sort()) {
          const item = sourceBones[name]
          const bone = boneObjects.get(name)
          if (!item || !bone) continue
          if (!item.head_joint || !item.tail_joint || !Array.isArray(joints[item.head_joint]) || !Array.isArray(joints[item.tail_joint])) {
            errors.push(`${name}: joint 引用缺失`)
            continue
          }
          const headLocal = joints[item.head_joint]
          const tailLocal = joints[item.tail_joint]
          if (headLocal.length !== 3 || tailLocal.length !== 3 || ![...headLocal, ...tailLocal].every((value) => Number.isFinite(Number(value)))) {
            errors.push(`${name}: joint 坐标非法`)
            continue
          }
          const head = new THREE.Vector3(Number(headLocal[0]), Number(headLocal[1]), Number(headLocal[2])).applyMatrix4(matrix)
          const tail = new THREE.Vector3(Number(tailLocal[0]), Number(tailLocal[1]), Number(tailLocal[2])).applyMatrix4(matrix)
          const actualHead = bone.getWorldPosition(new THREE.Vector3())
          if (head.distanceTo(actualHead) > tolerance) {
            errors.push(`${name}: head 与实际节点偏差 ${head.distanceTo(actualHead).toFixed(6)}m`)
            continue
          }
          const parentBone = bone.parent instanceof THREE.Bone && boneNames.has(this.canonicalBoneName(bone.parent))
            ? this.canonicalBoneName(bone.parent)
            : null
          if (item.parent !== undefined && item.parent !== parentBone) {
            errors.push(`${name}: parent 与实际层级不一致`)
            continue
          }
          const connection = item.parent_connection && typeof item.parent_connection === 'object'
            ? JSON.parse(JSON.stringify(item.parent_connection)) as BoneRestNode['parent_connection']
            : undefined
          if (connection) {
            if (!['root', 'shared', 'offset', 'detached'].includes(String(connection.type))) {
              errors.push(`${name}: parent_connection.type 非法`)
              continue
            }
            if (connection.type === 'root' && parentBone !== null) {
              errors.push(`${name}: root connection 但实际存在父骨骼`)
              continue
            }
            if (connection.type === 'shared' && parentBone) {
              const parentItem = sourceBones[parentBone]
              if (!parentItem || parentItem.tail_joint !== item.head_joint) {
                errors.push(`${name}: shared 连接未引用父尾 joint`)
                continue
              }
            }
            if (connection.type === 'offset' && connection.anchor_joint && !joints[connection.anchor_joint]) {
              errors.push(`${name}: offset anchor_joint 缺失`)
              continue
            }
          }
          const axes = transformRestAxes(item.axes, matrix)
          result[name] = {
            parent: parentBone,
            head: [head.x, head.y, head.z],
            tail: [tail.x, tail.y, tail.z],
            head_joint: String(item.head_joint),
            tail_joint: String(item.tail_joint),
            ...(connection ? { parent_connection: connection } : {}),
            ...(axes ? { axes } : {}),
            ...(typeof item.tail_source === 'string' ? { tail_source: item.tail_source } : {}),
          }
          matched += 1
        }
        // A record for another armature in a multi-armature scene should not
        // be treated as an invalid record for this skeleton.
        if (matched === 0) {
          errors.push('record 与当前骨架没有可匹配的骨骼')
        }
        candidates.push({
          map: result,
          matched,
          errors,
          schema,
          signature: typeof parsed.signature === 'string' ? parsed.signature : undefined,
          armatureName: typeof parsed.armature_name === 'string' ? parsed.armature_name : undefined,
          source: 'was_bone_rest_v2',
        })
        return
      }
      if (schema === 1) {
        const errors: string[] = []
        const sourceBones = parsed.bones
        const localResult: BoneRestMap = {}
        let matched = 0
        if (!sourceBones || typeof sourceBones !== 'object') {
          parseErrors.push('was_bone_rest v1 缺少 bones')
          return
        }
        for (const name of [...boneNames].sort()) {
          const item = sourceBones[name]
          const bone = boneObjects.get(name)
          if (!item || !bone) continue
          if (!Array.isArray(item.head) || !Array.isArray(item.tail) || item.head.length !== 3 || item.tail.length !== 3) {
            errors.push(`${name}: v1 head/tail 非法`)
            continue
          }
          const head = new THREE.Vector3(Number(item.head[0]), Number(item.head[1]), Number(item.head[2]))
          const tail = new THREE.Vector3(Number(item.tail[0]), Number(item.tail[1]), Number(item.tail[2]))
          if (![...head.toArray(), ...tail.toArray()].every(Number.isFinite)) {
            errors.push(`${name}: v1 坐标包含非有限值`)
            continue
          }
          const parentBone = bone.parent instanceof THREE.Bone && boneNames.has(this.canonicalBoneName(bone.parent))
            ? this.canonicalBoneName(bone.parent)
            : null
          localResult[name] = {
            parent: parentBone,
            head: [head.x, head.y, head.z],
            tail: [tail.x, tail.y, tail.z],
          }
          matched += 1
        }
        // Legacy v1 missing explicit IDs must infer shared joints in local
        // armature space, then convert the resolved map back to view space.
        const result = transformBoneRestMap(ensureBoneRestTopology(localResult), sourceNode.matrixWorld)
        if (matched === 0) errors.push('v1 record 与当前骨架没有可匹配的骨骼')
        candidates.push({ map: result, matched, errors, schema: 1, source: 'was_bone_rest_v1' })
        return
      }
      parseErrors.push(`不支持的 was_bone_rest schema_version=${String(parsed.schema_version)}`)
    })
    if (!candidates.length) {
      return {
        map: {},
        meta: {
          status: sawMetadata ? 'invalid' : 'missing',
          errors: parseErrors,
          warnings: sawMetadata ? [] : ['GLB 缺少 was_bone_rest；当前骨尾显示为显式未验证回退'],
        },
      }
    }
    const ranked = candidates.slice().sort((left, right) => {
      const leftValid = left.errors.length === 0 ? 1 : 0
      const rightValid = right.errors.length === 0 ? 1 : 0
      if (leftValid !== rightValid) return rightValid - leftValid
      if (left.matched !== right.matched) return right.matched - left.matched
      return right.schema - left.schema
    })
    const best = ranked[0]
    if (best.errors.length) {
      return {
        map: {},
        meta: {
          status: 'invalid',
          schema_version: best.schema,
          errors: [...parseErrors, ...best.errors],
          warnings: [],
          armature_name: best.armatureName,
        },
      }
    }
    return {
      map: best.map,
      meta: {
        status: best.schema === 2 ? 'valid_v2' : 'legacy_v1',
        schema_version: best.schema,
        signature: best.signature,
        armature_name: best.armatureName,
        source: best.source,
        errors: [],
        warnings: best.schema === 1 ? ['旧版 was_bone_rest v1 仅作兼容预览，保存时由后端迁移为 v2'] : [],
      },
    }
  }

  private refreshBindOffsets(): void {
    this.leafOffsets.clear()
    for (const [name, node] of Object.entries(this.rest)) {
      if (this.primaryChildren.has(name)) continue
      const inverse = this.bindWorldInverses.get(name)
      if (!inverse) continue
      this.leafOffsets.set(name, new THREE.Vector3(...node.tail).applyMatrix4(inverse))
    }
  }

  private buildVisuals(): void {
    for (const name of Object.keys(this.rest)) {
      const color = colorForBone(name)
      const segmentMaterial = new THREE.MeshStandardMaterial({
        color,
        emissive: color,
        emissiveIntensity: 0.24,
        roughness: 0.44,
        metalness: 0.18,
        transparent: true,
        opacity: this.appearance.opacity,
        depthTest: !this.appearance.xray,
        depthWrite: false,
      })
      const outlineMaterial = new THREE.MeshBasicMaterial({
        color: 0x081018,
        side: THREE.BackSide,
        transparent: true,
        opacity: 0.58,
        depthTest: !this.appearance.xray,
        depthWrite: false,
      })
      const segment = new THREE.Mesh(this.octahedronGeometry, segmentMaterial)
      segment.name = `WAS_BoneSegment_${name}`
      segment.userData.boneName = name
      segment.userData.bonePart = 'segment'
      segment.renderOrder = 20
      segment.frustumCulled = false
      const outline = new THREE.Mesh(this.octahedronGeometry, outlineMaterial)
      outline.renderOrder = 19
      outline.frustumCulled = false
      const segmentPick = new THREE.Mesh(this.segmentPickGeometry, this.invisiblePickMaterial)
      segmentPick.name = `WAS_BoneSegmentPick_${name}`
      segmentPick.userData.boneName = name
      segmentPick.userData.bonePart = 'segment'
      segmentPick.renderOrder = -1
      segmentPick.frustumCulled = false
      this.group.add(outline, segment, segmentPick)
      this.pickTargets.push(segmentPick)

      const labelInfo = createBoneLabel(boneLabel(name), this.labelWorldHeight)
      if (labelInfo) this.group.add(labelInfo.sprite)
      const visual: BoneVisual = {
        bone: name,
        segment,
        outline,
        segmentPick,
        label: labelInfo?.sprite || null,
        labelMaterial: labelInfo?.material || null,
        labelTexture: labelInfo?.texture || null,
        labelText: labelInfo?.text || '',
        labelWorldWidth: labelInfo?.worldWidth || 0,
        labelWorldHeight: labelInfo?.worldHeight || 0,
      }
      this.visuals.set(name, visual)
    }

    for (const [jointId, refs] of this.jointRefsFromRest()) {
      const color = colorForBone(refs[0]?.bone || '')
      const jointMaterial = new THREE.MeshStandardMaterial({
        color,
        emissive: color,
        emissiveIntensity: 0.28,
        roughness: 0.4,
        metalness: 0.12,
        transparent: true,
        opacity: Math.min(1, this.appearance.opacity + 0.06),
        depthTest: !this.appearance.xray,
        depthWrite: false,
      })
      const outlineMaterial = new THREE.MeshBasicMaterial({
        color: 0x081018,
        side: THREE.BackSide,
        transparent: true,
        opacity: 0.62,
        depthTest: !this.appearance.xray,
        depthWrite: false,
      })
      const joint = new THREE.Mesh(this.jointGeometry, jointMaterial)
      joint.name = `WAS_BoneJoint_${jointId}`
      joint.userData.jointId = jointId
      joint.renderOrder = 22
      joint.frustumCulled = false
      const outline = new THREE.Mesh(this.jointGeometry, outlineMaterial)
      outline.renderOrder = 21
      outline.frustumCulled = false
      const pickProxy = new THREE.Mesh(this.jointGeometry, this.invisiblePickMaterial)
      pickProxy.name = `WAS_BoneJointPick_${jointId}`
      pickProxy.userData.jointId = jointId
      pickProxy.renderOrder = -1
      pickProxy.frustumCulled = false
      this.group.add(outline, joint, pickProxy)
      this.pickTargets.push(pickProxy)
      this.jointVisuals.set(jointId, { id: jointId, joint, outline, pickProxy, refs })
    }
  }

  private applyAppearance(): void {
    const xray = this.appearance.xray
    const opacity = THREE.MathUtils.clamp(this.appearance.opacity, 0.15, 1)
    for (const [name, visual] of this.visuals) {
      const isolated = this.boneVisibleInIsolation(name)
      const selected = this.selectedBone === name
      const hovered = this.hoveredBone === name
      visual.segment.visible = isolated
      visual.outline.visible = isolated
      visual.segmentPick.visible = isolated
      if (!isolated && visual.label) visual.label.visible = false
      const base = new THREE.Color(colorForBone(name))
      const highlight = new THREE.Color(selected ? 0xffdf70 : hovered ? 0xffffff : colorForBone(name))
      visual.segment.material.color.copy(base.lerp(highlight, selected ? 0.46 : hovered ? 0.30 : 0))
      visual.segment.material.emissive.copy(highlight)
      visual.segment.material.emissiveIntensity = selected ? 0.78 : hovered ? 0.56 : 0.22
      visual.segment.material.opacity = Math.min(1, opacity + (selected ? 0.14 : hovered ? 0.08 : 0))
      visual.segment.material.transparent = xray || visual.segment.material.opacity < 0.999
      visual.segment.material.depthTest = !xray
      visual.segment.material.depthWrite = !xray && visual.segment.material.opacity >= 0.999
      visual.segment.material.needsUpdate = true

      visual.outline.material.color.set(selected ? 0xfff2b8 : hovered ? 0xffffff : 0x081018)
      visual.outline.material.opacity = selected ? 0.94 : hovered ? 0.78 : 0.56
      visual.outline.material.depthTest = !xray
      visual.outline.material.depthWrite = false
      visual.outline.material.needsUpdate = true

      const showLabel = isolated && Boolean(visual.label) && (this.appearance.showLabels || selected || hovered)
      if (visual.label) visual.label.visible = showLabel
      if (visual.labelMaterial) {
        visual.labelMaterial.opacity = selected ? 1 : hovered ? 0.98 : 0.82
        visual.labelMaterial.depthTest = false
        visual.labelMaterial.needsUpdate = true
      }
    }

    for (const jointVisual of this.jointVisuals.values()) {
      const isolated = !this.isolateBone || jointVisual.refs.some((ref) => this.boneVisibleInIsolation(ref.bone))
      jointVisual.joint.visible = isolated
      jointVisual.outline.visible = isolated
      jointVisual.pickProxy.visible = isolated
      const selectedRef = this.selectedBone
        ? jointVisual.refs.find((ref) => ref.bone === this.selectedBone)
        : undefined
      const hoveredRef = this.hoveredBone
        ? jointVisual.refs.find((ref) => ref.bone === this.hoveredBone)
        : undefined
      const selected = Boolean(selectedRef)
      const hovered = Boolean(hoveredRef)
      const representative = selectedRef
        || hoveredRef
        || jointVisual.refs.find((ref) => ref.endpoint === 'tail')
        || jointVisual.refs[0]
      if (!representative) continue
      const base = new THREE.Color(colorForBone(representative.bone))
      const highlight = new THREE.Color(selected ? 0xffdf70 : hovered ? 0xffffff : colorForBone(representative.bone))
      jointVisual.joint.material.color.copy(base.lerp(highlight, selected ? 0.48 : hovered ? 0.32 : 0))
      jointVisual.joint.material.emissive.copy(highlight)
      jointVisual.joint.material.emissiveIntensity = selected ? 0.82 : hovered ? 0.60 : 0.26
      jointVisual.joint.material.opacity = Math.min(1, opacity + (selected ? 0.16 : hovered ? 0.10 : 0.04))
      jointVisual.joint.material.transparent = xray || jointVisual.joint.material.opacity < 0.999
      jointVisual.joint.material.depthTest = !xray
      jointVisual.joint.material.depthWrite = !xray && jointVisual.joint.material.opacity >= 0.999
      jointVisual.joint.material.needsUpdate = true
      jointVisual.outline.material.color.set(selected ? 0xfff2b8 : hovered ? 0xffffff : 0x081018)
      jointVisual.outline.material.opacity = selected ? 0.94 : hovered ? 0.78 : 0.58
      jointVisual.outline.material.depthTest = !xray
      jointVisual.outline.material.depthWrite = false
      jointVisual.outline.material.needsUpdate = true
    }
  }

  private topoSortNames(bones: THREE.Bone[]): string[] {
    return this.topoSortBones(bones).map((bone) => this.canonicalBoneName(bone))
  }

  private topoSortBones(bones: THREE.Bone[]): THREE.Bone[] {
    const byName = new Map(bones.map((bone) => [this.canonicalBoneName(bone), bone]))
    const depth = (bone: THREE.Bone): number => {
      let level = 0
      let cursor: THREE.Object3D = bone
      while (cursor.parent && cursor.parent instanceof THREE.Bone && byName.has(this.canonicalBoneName(cursor.parent))) {
        level += 1
        cursor = cursor.parent
      }
      return level
    }
    return bones.slice().sort((a, b) => depth(a) - depth(b))
  }

  private canonicalBoneName(bone: THREE.Bone): string {
    const original = (bone.userData as Record<string, unknown> | undefined)?.name
    return typeof original === 'string' && original ? original : bone.name
  }

  private clearVisuals(): void {
    this.calloutArrow.visible = false
    this.calloutActive = false
    for (const visual of this.visuals.values()) {
      visual.segment.material.dispose()
      visual.outline.material.dispose()
      if (visual.labelMaterial) visual.labelMaterial.dispose()
      if (visual.labelTexture) visual.labelTexture.dispose()
      if (visual.label) visual.label.removeFromParent()
      visual.segment.removeFromParent()
      visual.outline.removeFromParent()
      visual.segmentPick.removeFromParent()
    }
    this.visuals.clear()
    for (const jointVisual of this.jointVisuals.values()) {
      jointVisual.joint.material.dispose()
      jointVisual.outline.material.dispose()
      jointVisual.joint.removeFromParent()
      jointVisual.outline.removeFromParent()
      jointVisual.pickProxy.removeFromParent()
    }
    this.jointVisuals.clear()
    this.pickTargets.length = 0
    this.branchLines.visible = false
    this.branchLineGeometry.deleteAttribute('position')
  }

}
