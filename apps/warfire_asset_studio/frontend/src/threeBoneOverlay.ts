import * as THREE from 'three'
import type { BoneRestMap, BoneRestNode } from './types'
import { boneLabel } from './utils'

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
  joint: THREE.Mesh<THREE.SphereGeometry, THREE.MeshStandardMaterial>
  tailHandle: THREE.Mesh<THREE.SphereGeometry, THREE.MeshStandardMaterial>
  label: THREE.Sprite | null
  labelMaterial: THREE.SpriteMaterial | null
  labelTexture: THREE.CanvasTexture | null
  labelText: string
  labelWorldWidth: number
  labelWorldHeight: number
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

export function cloneBoneRestMap(source: BoneRestMap | null | undefined): BoneRestMap {
  const copy: BoneRestMap = {}
  for (const [name, node] of Object.entries(source || {})) {
    copy[name] = {
      parent: node.parent ?? null,
      head: [...node.head] as [number, number, number],
      tail: [...node.tail] as [number, number, number],
    }
  }
  return copy
}

export function boneRestFingerprint(source: BoneRestMap | null | undefined): string {
  const quantize = (values: [number, number, number]) => values.map((value) => Math.round(value * 100000) / 100000)
  const normalized: Record<string, { parent: string | null; head: number[]; tail: number[] }> = {}
  for (const [name, node] of Object.entries(source || {})) {
    normalized[name] = {
      parent: node.parent ?? null,
      head: quantize(node.head),
      tail: quantize(node.tail),
    }
  }
  return JSON.stringify(normalized)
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
  private readonly jointGeometry = new THREE.SphereGeometry(1, 18, 12)
  private readonly calloutArrow = new THREE.ArrowHelper(new THREE.Vector3(1, 0, 0), new THREE.Vector3(), 0.1, 0xffdf70, 0.04, 0.022)
  private readonly calloutStart = new THREE.Vector3()
  private readonly calloutEnd = new THREE.Vector3()
  private readonly visuals = new Map<string, BoneVisual>()
  private readonly pickTargets: THREE.Mesh[] = []
  private readonly boneObjects = new Map<string, THREE.Bone>()
  private readonly primaryChildren = new Map<string, string>()
  private readonly childrenByName = new Map<string, string[]>()
  private readonly originalBoneLocals = new Map<THREE.Bone, OriginalBoneLocal>()
  private readonly originalSkeletons = new Map<THREE.Skeleton, OriginalSkeletonState>()
  private readonly bindWorldInverses = new Map<string, THREE.Matrix4>()
  private readonly leafOffsets = new Map<string, THREE.Vector3>()

  private model: THREE.Object3D | null = null
  private primarySkeleton: THREE.Skeleton | null = null
  private skeletons: THREE.Skeleton[] = []
  private baseRest: BoneRestMap = {}
  private rest: BoneRestMap = {}
  private modelRadius = 1.5
  private labelWorldHeight = 0.07
  private segmentRadius = 0.035
  private jointRadius = 0.048
  private selectedBone: string | null = null
  private hoveredBone: string | null = null
  private appearance: BoneOverlayAppearance = { xray: true, opacity: 0.82, showLabels: true }
  private restMode = false
  private calloutActive = false

  constructor(scene: THREE.Scene) {
    this.scene = scene
    this.group.name = 'WAS_EntityBoneOverlay'
    this.group.renderOrder = 18
    this.calloutArrow.name = 'WAS_BoneLabelCallout'
    this.calloutArrow.visible = false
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
        tail = this.estimateLeafTail(name, parentName, head, base)
      }
      base[name] = {
        parent: parentName,
        head: [head.x, head.y, head.z],
        tail: [tail.x, tail.y, tail.z],
      }
    }

    const extrasRest = this.readExtrasRest(model)
    const merged = cloneBoneRestMap(base)
    for (const [name, node] of Object.entries(extrasRest)) {
      if (merged[name]) merged[name] = { ...node, parent: merged[name].parent }
    }
    for (const [name, node] of Object.entries(restOverride || {})) {
      if (merged[name]) merged[name] = { ...node, parent: node.parent ?? merged[name].parent }
    }
    this.baseRest = cloneBoneRestMap(base)
    this.rest = cloneBoneRestMap(merged)
    this.refreshBindOffsets()
    this.buildVisuals()
    this.applyAppearance()
    this.group.visible = true
    this.update(this.restMode)
    return { base: cloneBoneRestMap(this.baseRest), current: cloneBoneRestMap(this.rest) }
  }

  setRestOverride(restOverride: BoneRestMap | null | undefined, applyToSkeleton = false): void {
    if (!this.primarySkeleton) return
    this.rest = cloneBoneRestMap(restOverride || this.baseRest)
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

  getSkeleton(): THREE.Skeleton | null {
    return this.primarySkeleton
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

  applyRestToSkeleton(rest: BoneRestMap): void {
    if (!this.primarySkeleton || !this.model) return
    const orderedBones = this.topoSortBones(this.primarySkeleton.bones)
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
    for (const bone of orderedBones) {
      const target = rest[this.canonicalBoneName(bone)]
      if (!target) continue
      const worldHead = new THREE.Vector3(...target.head)
      const parent = bone.parent || this.model
      parent.updateWorldMatrix(true, false)
      const local = worldHead.clone().applyMatrix4(parent.matrixWorld.clone().invert())
      bone.position.copy(local)
      bone.updateWorldMatrix(false, true)
    }
    this.model.updateMatrixWorld(true)
    for (const skeleton of this.skeletons) {
      for (const bone of skeleton.bones) {
        const target = rest[this.canonicalBoneName(bone)]
        if (!target) continue
        const worldHead = new THREE.Vector3(...target.head)
        const parent = bone.parent || this.model
        parent.updateWorldMatrix(true, false)
        bone.position.copy(worldHead.applyMatrix4(parent.matrixWorld.clone().invert()))
      }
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
      visual.segment.position.copy(head)
      visual.segment.quaternion.copy(quaternion)
      visual.segment.scale.set(this.segmentRadius, length, this.segmentRadius)
      visual.outline.position.copy(head)
      visual.outline.quaternion.copy(quaternion)
      visual.outline.scale.set(this.segmentRadius * 1.16, length * 1.015, this.segmentRadius * 1.16)
      const highlighted = this.selectedBone === name || this.hoveredBone === name
      const hasPrimaryChild = this.primaryChildren.has(name)
      const parentName = restNode.parent
      const emphasizedParent = Boolean(parentName && (this.selectedBone === parentName || this.hoveredBone === parentName) && this.primaryChildren.get(parentName) === name)
      visual.joint.position.copy(head)
      visual.joint.scale.setScalar(this.jointRadius * (this.selectedBone === name ? 1.28 : highlighted ? 1.16 : 1))
      visual.joint.visible = !emphasizedParent
      visual.tailHandle.position.copy(tail)
      visual.tailHandle.visible = !hasPrimaryChild || highlighted
      visual.tailHandle.scale.setScalar(this.jointRadius * (highlighted ? 1.28 : !hasPrimaryChild ? 0.86 : 1))
      if (visual.label) {
        const midpoint = head.clone().lerp(tail, 0.54)
        const labelLift = Math.max(this.segmentRadius * 3.1, this.labelWorldHeight * 0.72)
        visual.label.position.copy(midpoint).add(new THREE.Vector3(0, labelLift, 0))
      }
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
    for (const hit of hits) {
      const bone = String(hit.object.userData.boneName || '')
      const part = String(hit.object.userData.bonePart || '') as BonePickPart
      if (!bone || (part !== 'joint' && part !== 'segment' && part !== 'tail')) continue
      return { bone, part, point: hit.point.clone(), distance: hit.distance }
    }
    return null
  }

  dispose(): void {
    this.clearVisuals()
    this.octahedronGeometry.dispose()
    this.jointGeometry.dispose()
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

  private estimateLeafTail(name: string, parentName: string | null, head: THREE.Vector3, base: BoneRestMap): THREE.Vector3 {
    if (parentName && base[parentName]) {
      const parentHead = new THREE.Vector3(...base[parentName].head)
      const direction = head.clone().sub(parentHead)
      const parentLength = direction.length()
      if (parentLength > 1e-5) {
        const length = THREE.MathUtils.clamp(parentLength * 0.85, 0.06, Math.max(0.12, this.modelRadius * 0.48))
        return head.clone().add(direction.normalize().multiplyScalar(length))
      }
    }
    return head.clone().add(new THREE.Vector3(0, Math.max(0.08, this.modelRadius * 0.12), 0))
  }

  private readExtrasRest(model: THREE.Object3D): BoneRestMap {
    let meta: Record<string, any> | null = null
    let metaNode: THREE.Object3D | null = null
    model.traverse((object) => {
      if (meta) return
      const raw = object.userData?.was_bone_rest
      if (!raw) return
      try {
        const parsed = typeof raw === 'string' ? JSON.parse(raw) : raw
        if (parsed && typeof parsed === 'object' && parsed.bones && typeof parsed.bones === 'object') {
          meta = parsed as Record<string, any>
          metaNode = object
        }
      } catch {
        // Ignore malformed optional display metadata; the skeleton itself remains authoritative.
      }
    })
    if (!meta || !metaNode) return {}
    const sourceNode = metaNode as THREE.Object3D
    sourceNode.updateWorldMatrix(true, false)
    const result: BoneRestMap = {}
    const bones = (meta as Record<string, any>).bones as Record<string, any>
    for (const [name, item] of Object.entries(bones)) {
      if (!item || !Array.isArray(item.head) || !Array.isArray(item.tail)) continue
      if (item.head.length !== 3 || item.tail.length !== 3) continue
      const head = new THREE.Vector3(Number(item.head[0]), Number(item.head[1]), Number(item.head[2])).applyMatrix4(sourceNode.matrixWorld)
      const tail = new THREE.Vector3(Number(item.tail[0]), Number(item.tail[1]), Number(item.tail[2])).applyMatrix4(sourceNode.matrixWorld)
      if (![head.x, head.y, head.z, tail.x, tail.y, tail.z].every(Number.isFinite)) continue
      result[name] = {
        parent: null,
        head: [head.x, head.y, head.z],
        tail: [tail.x, tail.y, tail.z],
      }
    }
    return result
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
      const jointMaterial = segmentMaterial.clone()
      const tailMaterial = segmentMaterial.clone()
      const segment = new THREE.Mesh(this.octahedronGeometry, segmentMaterial)
      segment.name = `WAS_BoneSegment_${name}`
      segment.userData.boneName = name
      segment.userData.bonePart = 'segment'
      segment.renderOrder = 20
      segment.frustumCulled = false
      const outline = new THREE.Mesh(this.octahedronGeometry, outlineMaterial)
      outline.renderOrder = 19
      outline.frustumCulled = false
      const joint = new THREE.Mesh(this.jointGeometry, jointMaterial)
      joint.name = `WAS_BoneJoint_${name}`
      joint.userData.boneName = name
      joint.userData.bonePart = 'joint'
      joint.renderOrder = 21
      joint.frustumCulled = false
      const tailHandle = new THREE.Mesh(this.jointGeometry, tailMaterial)
      tailHandle.name = `WAS_BoneTail_${name}`
      tailHandle.userData.boneName = name
      tailHandle.userData.bonePart = 'tail'
      tailHandle.renderOrder = 21
      tailHandle.frustumCulled = false
      tailHandle.visible = false
      this.group.add(outline, segment, joint, tailHandle)
      this.pickTargets.push(segment, joint, tailHandle)

      const labelInfo = createBoneLabel(boneLabel(name), this.labelWorldHeight)
      if (labelInfo) this.group.add(labelInfo.sprite)
      const visual: BoneVisual = {
        bone: name,
        segment,
        outline,
        joint,
        tailHandle,
        label: labelInfo?.sprite || null,
        labelMaterial: labelInfo?.material || null,
        labelTexture: labelInfo?.texture || null,
        labelText: labelInfo?.text || '',
        labelWorldWidth: labelInfo?.worldWidth || 0,
        labelWorldHeight: labelInfo?.worldHeight || 0,
      }
      this.visuals.set(name, visual)
    }
  }

  private applyAppearance(): void {
    const xray = this.appearance.xray
    const opacity = THREE.MathUtils.clamp(this.appearance.opacity, 0.15, 1)
    for (const [name, visual] of this.visuals) {
      const selected = this.selectedBone === name
      const hovered = this.hoveredBone === name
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

      for (const handleMaterial of [visual.joint.material, visual.tailHandle.material]) {
        handleMaterial.color.copy(visual.segment.material.color)
        handleMaterial.emissive.copy(highlight)
        handleMaterial.emissiveIntensity = visual.segment.material.emissiveIntensity
        handleMaterial.opacity = Math.min(1, opacity + (selected ? 0.18 : hovered ? 0.10 : 0.02))
        handleMaterial.transparent = xray || handleMaterial.opacity < 0.999
        handleMaterial.depthTest = !xray
        handleMaterial.depthWrite = !xray && handleMaterial.opacity >= 0.999
        handleMaterial.needsUpdate = true
      }

      visual.outline.material.color.set(selected ? 0xfff2b8 : hovered ? 0xffffff : 0x081018)
      visual.outline.material.opacity = selected ? 0.94 : hovered ? 0.78 : 0.56
      visual.outline.material.depthTest = !xray
      visual.outline.material.depthWrite = false
      visual.outline.material.needsUpdate = true

      const showLabel = Boolean(visual.label) && (this.appearance.showLabels || selected || hovered)
      if (visual.label) visual.label.visible = showLabel
      if (visual.labelMaterial) {
        visual.labelMaterial.opacity = selected ? 1 : hovered ? 0.98 : 0.82
        visual.labelMaterial.depthTest = false
        visual.labelMaterial.needsUpdate = true
      }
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
      visual.joint.material.dispose()
      visual.tailHandle.material.dispose()
      if (visual.labelMaterial) visual.labelMaterial.dispose()
      if (visual.labelTexture) visual.labelTexture.dispose()
      if (visual.label) visual.label.removeFromParent()
      visual.segment.removeFromParent()
      visual.outline.removeFromParent()
      visual.joint.removeFromParent()
      visual.tailHandle.removeFromParent()
    }
    this.visuals.clear()
    this.pickTargets.length = 0
  }
}
