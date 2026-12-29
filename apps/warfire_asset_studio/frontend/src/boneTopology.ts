import type { BoneRestMap, BoneRestNode, Vec3 } from './types'

export const BONE_CONNECTION_EPSILON_M = 0.0001

type Endpoint = 'head' | 'tail'
type Quat = [number, number, number, number]

interface EndpointRef {
  bone: string
  endpoint: Endpoint
}

export interface MirrorBoneSubtreeResult {
  map: BoneRestMap
  changed: boolean
  reason: string
  targetRoot: string | null
}

export interface BoneEditOptions {
  subtree?: boolean
}

function vecCopy(value: Vec3): Vec3 {
  return [Number(value[0]) || 0, Number(value[1]) || 0, Number(value[2]) || 0]
}

function vecSub(a: Vec3, b: Vec3): Vec3 {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}

function vecAdd(a: Vec3, b: Vec3): Vec3 {
  return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
}

function vecScale(value: Vec3, factor: number): Vec3 {
  return [value[0] * factor, value[1] * factor, value[2] * factor]
}

function vecDot(a: Vec3, b: Vec3): number {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

function vecCross(a: Vec3, b: Vec3): Vec3 {
  return [
    a[1] * b[2] - a[2] * b[1],
    a[2] * b[0] - a[0] * b[2],
    a[0] * b[1] - a[1] * b[0],
  ]
}

function vecLength(value: Vec3): number {
  return Math.sqrt(Math.max(0, vecDot(value, value)))
}

function vecNormalize(value: Vec3, fallback: Vec3 = [0, 1, 0]): Vec3 {
  const length = vecLength(value)
  if (length <= 1e-12) return [...fallback] as Vec3
  return [value[0] / length, value[1] / length, value[2] / length]
}

function vecDistance(a: Vec3, b: Vec3): number {
  return vecLength(vecSub(a, b))
}

function quatFromUnitVectors(from: Vec3, to: Vec3): Quat {
  const a = vecNormalize(from)
  const b = vecNormalize(to)
  const cosine = Math.max(-1, Math.min(1, vecDot(a, b)))
  if (cosine >= 1 - 1e-12) return [0, 0, 0, 1]
  if (cosine <= -1 + 1e-12) {
    const candidate: Vec3 = Math.abs(a[0]) < 0.8 ? [1, 0, 0] : [0, 1, 0]
    const axis = vecNormalize(vecCross(a, candidate))
    return [axis[0], axis[1], axis[2], 0]
  }
  const cross = vecCross(a, b)
  const w = 1 + cosine
  const length = Math.sqrt(cross[0] * cross[0] + cross[1] * cross[1] + cross[2] * cross[2] + w * w)
  return [cross[0] / length, cross[1] / length, cross[2] / length, w / length]
}

function rotateByQuat(value: Vec3, quat: Quat): Vec3 {
  const [qx, qy, qz, qw] = quat
  const [vx, vy, vz] = value
  const tx = 2 * (qy * vz - qz * vy)
  const ty = 2 * (qz * vx - qx * vz)
  const tz = 2 * (qx * vy - qy * vx)
  return [
    vx + qw * tx + (qy * tz - qz * ty),
    vy + qw * ty + (qz * tx - qx * tz),
    vz + qw * tz + (qx * ty - qy * tx),
  ]
}

function cloneConnection(connection: BoneRestNode['parent_connection']): BoneRestNode['parent_connection'] {
  if (!connection) return undefined
  return {
    ...connection,
    ...(Array.isArray(connection.local_offset) ? { local_offset: vecCopy(connection.local_offset as Vec3) } : {}),
  }
}

export function cloneBoneRestMap(source: BoneRestMap | null | undefined): BoneRestMap {
  const copy: BoneRestMap = {}
  for (const [name, node] of Object.entries(source || {})) {
    copy[name] = {
      parent: node.parent ?? null,
      head: vecCopy(node.head),
      tail: vecCopy(node.tail),
      ...(node.head_joint ? { head_joint: node.head_joint } : {}),
      ...(node.tail_joint ? { tail_joint: node.tail_joint } : {}),
      ...(node.parent_connection ? { parent_connection: cloneConnection(node.parent_connection) } : {}),
      ...(Array.isArray(node.axes) && node.axes.length === 3 ? { axes: node.axes.map((axis) => vecCopy(axis as Vec3)) as [Vec3, Vec3, Vec3] } : {}),
      ...(node.tail_source ? { tail_source: node.tail_source } : {}),
    }
  }
  return copy
}

export function transformBoneRestMapFrame(source: BoneRestMap, matrixValues: readonly number[]): BoneRestMap {
  if (!Array.isArray(matrixValues) || matrixValues.length !== 16 || !matrixValues.every((value) => Number.isFinite(Number(value)))) {
    return cloneBoneRestMap(source)
  }
  const m = matrixValues.map(Number)
  const transformPoint = (value: Vec3): Vec3 => {
    const x = Number(value[0]) || 0
    const y = Number(value[1]) || 0
    const z = Number(value[2]) || 0
    const w = m[3] * x + m[7] * y + m[11] * z + m[15]
    const divisor = Math.abs(w) > 1e-12 ? w : 1
    return [
      (m[0] * x + m[4] * y + m[8] * z + m[12]) / divisor,
      (m[1] * x + m[5] * y + m[9] * z + m[13]) / divisor,
      (m[2] * x + m[6] * y + m[10] * z + m[14]) / divisor,
    ]
  }
  const transformAxis = (value: Vec3): Vec3 => {
    const x = Number(value[0]) || 0
    const y = Number(value[1]) || 0
    const z = Number(value[2]) || 0
    return vecNormalize([
      m[0] * x + m[4] * y + m[8] * z,
      m[1] * x + m[5] * y + m[9] * z,
      m[2] * x + m[6] * y + m[10] * z,
    ])
  }
  const result = cloneBoneRestMap(source)
  for (const node of Object.values(result)) {
    node.head = transformPoint(node.head)
    node.tail = transformPoint(node.tail)
    if (node.axes) {
      node.axes = [transformAxis(node.axes[0]), transformAxis(node.axes[1]), transformAxis(node.axes[2])]
    }
  }
  return result
}

export function boneRestFingerprint(source: BoneRestMap | null | undefined): string {
  const quantize = (values: Vec3) => values.map((value) => Math.round(value * 100000) / 100000)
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

function endpointKey(bone: string, endpoint: Endpoint): string {
  return `${bone}:${endpoint}`
}

function endpointNode(map: BoneRestMap, ref: EndpointRef): BoneRestNode | null {
  return map[ref.bone] || null
}

function endpointPosition(map: BoneRestMap, ref: EndpointRef): Vec3 | null {
  const node = endpointNode(map, ref)
  if (!node) return null
  return vecCopy(ref.endpoint === 'head' ? node.head : node.tail)
}

function endpointJoint(map: BoneRestMap, ref: EndpointRef): string | null {
  const node = endpointNode(map, ref)
  if (!node) return null
  return (ref.endpoint === 'head' ? node.head_joint : node.tail_joint) || null
}

function setEndpointPosition(node: BoneRestNode, endpoint: Endpoint, position: Vec3): void {
  node[endpoint] = vecCopy(position)
}

export function boneDepth(map: BoneRestMap, name: string): number {
  let depth = 0
  const visited = new Set<string>()
  let cursor: string | null = name
  while (cursor && map[cursor] && !visited.has(cursor)) {
    visited.add(cursor)
    cursor = map[cursor].parent
    if (cursor) depth += 1
  }
  return depth
}

/**
 * Build deterministic joint IDs and connection types for legacy maps and
 * preserve explicit v2 metadata when it is already present.
 */
export function ensureBoneRestTopology(source: BoneRestMap): BoneRestMap {
  const map = cloneBoneRestMap(source)
  const names = Object.keys(map).sort()
  const endpointUnion = new Map<string, string>()
  const find = (key: string): string => {
    const current = endpointUnion.get(key)
    if (!current) {
      endpointUnion.set(key, key)
      return key
    }
    if (current === key) return key
    const root = find(current)
    endpointUnion.set(key, root)
    return root
  }
  const union = (left: string, right: string): void => {
    const a = find(left)
    const b = find(right)
    if (a === b) return
    if (a < b) endpointUnion.set(b, a)
    else endpointUnion.set(a, b)
  }
  for (const name of names) {
    const node = map[name]
    for (const endpoint of ['head', 'tail'] as const) {
      find(endpointKey(name, endpoint))
    }
  }
  // Existing explicit joint IDs are authoritative.
  const byExistingJoint = new Map<string, string[]>()
  for (const name of names) {
    const node = map[name]
    if (node.head_joint) {
      const list = byExistingJoint.get(node.head_joint) || []
      list.push(endpointKey(name, 'head'))
      byExistingJoint.set(node.head_joint, list)
    }
    if (node.tail_joint) {
      const list = byExistingJoint.get(node.tail_joint) || []
      list.push(endpointKey(name, 'tail'))
      byExistingJoint.set(node.tail_joint, list)
    }
  }
  for (const keys of byExistingJoint.values()) {
    for (let index = 1; index < keys.length; index += 1) union(keys[0], keys[index])
  }
  // Fill missing connection metadata using the shared 0.1 mm topology rule.
  for (const name of names) {
    const node = map[name]
    if (!node.parent || !map[node.parent]) {
      node.parent_connection = node.parent_connection || { type: 'root' }
      continue
    }
    const parent = map[node.parent]
    const connection = node.parent_connection
    if (connection?.type === 'shared') {
      union(endpointKey(node.parent, 'tail'), endpointKey(name, 'head'))
    } else if (connection?.type === 'offset' || connection?.type === 'detached') {
      continue
    } else if (vecDistance(parent.tail, node.head) <= BONE_CONNECTION_EPSILON_M) {
      union(endpointKey(node.parent, 'tail'), endpointKey(name, 'head'))
      node.parent_connection = { type: 'shared' }
    } else {
      node.parent_connection = { type: 'detached' }
    }
  }
  const groups = new Map<string, string[]>()
  for (const name of names) {
    for (const endpoint of ['head', 'tail'] as const) {
      const key = endpointKey(name, endpoint)
      const root = find(key)
      const group = groups.get(root) || []
      group.push(key)
      groups.set(root, group)
    }
  }
  const depths = Object.fromEntries(names.map((name) => [name, boneDepth(map, name)]))
  for (const membersInput of groups.values()) {
    const members = membersInput.slice().sort()
    const existing = new Set<string>()
    for (const member of members) {
      const [bone, rawEndpoint] = member.split(':') as [string, Endpoint]
      const id = endpointJoint(map, { bone, endpoint: rawEndpoint })
      if (id) existing.add(id)
    }
    let jointId = existing.size === 1 ? [...existing][0] : ''
    if (!jointId) {
      const anchor = members.slice().sort((left, right) => {
        const [leftBone, leftEndpoint] = left.split(':') as [string, Endpoint]
        const [rightBone, rightEndpoint] = right.split(':') as [string, Endpoint]
        return (depths[leftBone] - depths[rightBone])
          || ((leftEndpoint === 'tail' ? 0 : 1) - (rightEndpoint === 'tail' ? 0 : 1))
          || left.localeCompare(right)
      })[0]
      const [anchorBone, anchorEndpoint] = anchor.split(':') as [string, Endpoint]
      jointId = `joint.${anchorBone}.${anchorEndpoint}`
    }
    for (const member of members) {
      const [bone, endpoint] = member.split(':') as [string, Endpoint]
      const node = map[bone]
      if (node) {
        if (endpoint === 'head') node.head_joint = jointId
        else node.tail_joint = jointId
      }
    }
  }
  for (const name of names) {
    const node = map[name]
    if (!node.parent || !map[node.parent]) {
      node.parent_connection = { type: 'root' }
    } else if (node.head_joint === map[node.parent].tail_joint) {
      node.parent_connection = { ...(node.parent_connection || {}), type: 'shared' }
      delete (node.parent_connection as Record<string, unknown>).anchor
      delete (node.parent_connection as Record<string, unknown>).anchor_joint
      delete (node.parent_connection as Record<string, unknown>).local_offset
    } else if (node.parent_connection?.type === 'offset') {
      // Preserve explicit offset relation.
    } else {
      node.parent_connection = { type: 'detached' }
    }
  }
  return refreshOffsetMetadata(map)
}

export function refreshOffsetMetadata(map: BoneRestMap): BoneRestMap {
  for (const node of Object.values(map)) {
    const connection = node.parent_connection
    if (!connection || connection.type !== 'offset' || !node.parent) continue
    const parent = map[node.parent]
    if (!parent) continue
    const anchorEndpoint: Endpoint = connection.anchor === 'tail' ? 'tail' : 'head'
    const anchorJoint = parent[anchorEndpoint === 'head' ? 'head_joint' : 'tail_joint']
    if (anchorJoint) connection.anchor_joint = anchorJoint
    const anchorPosition = anchorJoint
      ? getJointPosition(map, anchorJoint)
      : parent[anchorEndpoint]
    if (!anchorPosition) continue
    const worldOffset = vecSub(node.head, anchorPosition)
    connection.local_offset = parent.axes && parent.axes.length === 3
      ? [
          vecDot(worldOffset, parent.axes[0]),
          vecDot(worldOffset, parent.axes[1]),
          vecDot(worldOffset, parent.axes[2]),
        ]
      : worldOffset
  }
  return map
}

function endpointsForJoint(map: BoneRestMap, jointId: string): EndpointRef[] {
  const refs: EndpointRef[] = []
  for (const [bone, node] of Object.entries(map)) {
    if (node.head_joint === jointId) refs.push({ bone, endpoint: 'head' })
    if (node.tail_joint === jointId) refs.push({ bone, endpoint: 'tail' })
  }
  return refs
}

function getJointPosition(map: BoneRestMap, jointId: string): Vec3 | null {
  for (const ref of endpointsForJoint(map, jointId)) {
    const position = endpointPosition(map, ref)
    if (position) return position
  }
  return null
}

function setJointPosition(map: BoneRestMap, jointId: string, position: Vec3): void {
  for (const ref of endpointsForJoint(map, jointId)) {
    const node = map[ref.bone]
    if (node) setEndpointPosition(node, ref.endpoint, position)
  }
}

function subtreeBoneNames(map: BoneRestMap, root: string): string[] {
  const result = new Set<string>([root])
  let changed = true
  while (changed) {
    changed = false
    for (const [name, node] of Object.entries(map)) {
      if (result.has(name)) continue
      if (node.parent && result.has(node.parent)) {
        result.add(name)
        changed = true
      }
    }
  }
  return [...result].sort()
}

function subtreeJointIds(map: BoneRestMap, root: string): Set<string> {
  const ids = new Set<string>()
  for (const name of subtreeBoneNames(map, root)) {
    const node = map[name]
    if (node?.head_joint) ids.add(node.head_joint)
    if (node?.tail_joint) ids.add(node.tail_joint)
  }
  return ids
}

function rotatePointAroundFrame(
  point: Vec3,
  oldHead: Vec3,
  oldTail: Vec3,
  newHead: Vec3,
  newTail: Vec3,
): Vec3 {
  const rotation = quatFromUnitVectors(vecSub(oldTail, oldHead), vecSub(newTail, newHead))
  return vecAdd(newHead, rotateByQuat(vecSub(point, oldHead), rotation))
}

function propagateOffsetBranches(
  work: BoneRestMap,
  before: BoneRestMap,
  directJointIds: Set<string>,
): void {
  const depths = Object.fromEntries(Object.keys(work).map((name) => [name, boneDepth(work, name)]))
  let queue = Object.keys(work).sort((a, b) => (depths[a] - depths[b]) || a.localeCompare(b))
  const processed = new Set<string>()
  let iterations = 0
  while (queue.length && iterations <= Math.max(8, Object.keys(work).length * 2)) {
    iterations += 1
    const next: string[] = []
    for (const parentName of queue) {
      if (processed.has(parentName)) continue
      processed.add(parentName)
      const parentBefore = before[parentName]
      const parentNow = work[parentName]
      if (!parentBefore || !parentNow || !parentNow.head_joint || !parentNow.tail_joint) continue
      const oldHead = parentBefore.head
      const oldTail = parentBefore.tail
      const newHead = parentNow.head
      const newTail = parentNow.tail
      if (vecDistance(oldHead, newHead) <= 1e-9 && vecDistance(oldTail, newTail) <= 1e-9) continue
      const offsetChildren = Object.entries(work)
        .filter(([, node]) => node.parent === parentName && node.parent_connection?.type === 'offset')
        .map(([name]) => name)
        .sort()
      for (const childName of offsetChildren) {
        const childJointIds = subtreeJointIds(work, childName)
        if ([...childJointIds].some((jointId) => directJointIds.has(jointId))) continue
        for (const jointId of childJointIds) {
          const point = getJointPosition(work, jointId)
          if (!point) continue
          setJointPosition(work, jointId, rotatePointAroundFrame(point, oldHead, oldTail, newHead, newTail))
        }
        next.push(childName)
      }
    }
    queue = [...new Set(next)].sort((a, b) => (depths[a] - depths[b]) || a.localeCompare(b))
  }
}

export function applyBoneEdit(
  source: BoneRestMap,
  bone: string,
  part: 'joint' | 'segment' | 'tail',
  delta: Vec3,
  options: BoneEditOptions = {},
): BoneRestMap {
  const work = ensureBoneRestTopology(source)
  const before = cloneBoneRestMap(work)
  const node = work[bone]
  if (!node) return work
  const jointIds = new Set<string>()
  if (options.subtree) {
    for (const jointId of subtreeJointIds(work, bone)) jointIds.add(jointId)
  } else if (part === 'joint') {
    if (node.head_joint) jointIds.add(node.head_joint)
  } else if (part === 'tail') {
    if (node.tail_joint) jointIds.add(node.tail_joint)
  } else {
    if (node.head_joint) jointIds.add(node.head_joint)
    if (node.tail_joint) jointIds.add(node.tail_joint)
  }
  if (!jointIds.size) return work
  for (const jointId of [...jointIds].sort()) {
    const current = getJointPosition(work, jointId)
    if (!current) continue
    setJointPosition(work, jointId, vecAdd(current, delta))
  }
  if (!options.subtree) propagateOffsetBranches(work, before, jointIds)
  return refreshOffsetMetadata(work)
}

export function setBoneEndpointCoordinate(
  source: BoneRestMap,
  bone: string,
  endpoint: Endpoint,
  axis: number,
  value: number,
): BoneRestMap {
  if (!Number.isFinite(value) || axis < 0 || axis > 2) return cloneBoneRestMap(source)
  const work = ensureBoneRestTopology(source)
  const node = work[bone]
  if (!node) return work
  const old = node[endpoint]
  const delta: Vec3 = [0, 0, 0]
  delta[axis] = Math.round((value - old[axis]) * 1000000) / 1000000
  if (Math.abs(delta[axis]) <= 1e-9) return work
  return applyBoneEdit(work, bone, endpoint === 'head' ? 'joint' : 'tail', delta)
}

export function setBoneLength(
  source: BoneRestMap,
  bone: string,
  nextLength: number,
): BoneRestMap {
  if (!Number.isFinite(nextLength) || nextLength <= 0.001) return cloneBoneRestMap(source)
  const work = ensureBoneRestTopology(source)
  const node = work[bone]
  if (!node) return work
  const direction = vecSub(node.tail, node.head)
  const unit = vecNormalize(direction)
  const nextTail = vecAdd(node.head, vecScale(unit, nextLength))
  const delta = vecSub(nextTail, node.tail)
  if (vecLength(delta) <= 1e-9) return work
  return applyBoneEdit(work, bone, 'tail', delta)
}

function mirrorPartnerName(name: string): string | null {
  if (name.endsWith('.L')) return `${name.slice(0, -2)}.R`
  if (name.endsWith('.R')) return `${name.slice(0, -2)}.L`
  if (name.endsWith('_L')) return `${name.slice(0, -2)}_R`
  if (name.endsWith('_R')) return `${name.slice(0, -2)}_L`
  return null
}

export function skeletonSymmetryAxisX(map: BoneRestMap, excludeNames: Set<string> = new Set()): number {
  const values: number[] = []
  for (const [name, node] of Object.entries(map)) {
    if (excludeNames.has(name) || (!name.endsWith('.L') && !name.endsWith('_L'))) continue
    const partnerName = mirrorPartnerName(name)
    if (!partnerName || excludeNames.has(partnerName) || !map[partnerName]) continue
    const partner = map[partnerName]
    values.push((node.head[0] + partner.head[0]) * 0.5)
    values.push((node.tail[0] + partner.tail[0]) * 0.5)
  }
  if (values.length) {
    const sorted = values.slice().sort((a, b) => a - b)
    return sorted[Math.floor(sorted.length / 2)]
  }
  const central: number[] = []
  for (const name of ['hips', 'spine', 'neck', 'head']) {
    const node = map[name]
    if (!node) continue
    central.push(node.head[0], node.tail[0])
  }
  if (!central.length) return 0
  central.sort((a, b) => a - b)
  return central[Math.floor(central.length / 2)]
}

export function mirrorBoneSubtree(
  source: BoneRestMap,
  bone: string,
  axisOverride?: number,
  axisSource?: BoneRestMap,
): MirrorBoneSubtreeResult {
  const map = ensureBoneRestTopology(source)
  const partnerRoot = mirrorPartnerName(bone)
  if (!partnerRoot || !map[partnerRoot]) {
    return { map, changed: false, reason: 'mirror_no_partner', targetRoot: null }
  }
  const sourceBones = subtreeBoneNames(map, bone)
  const targetBones = subtreeBoneNames(map, partnerRoot)
  if (sourceBones.length !== targetBones.length) {
    return { map, changed: false, reason: 'mirror_subtree_mismatch', targetRoot: partnerRoot }
  }
  const pairs: Array<[string, string]> = []
  for (const sourceName of sourceBones) {
    const targetName = mirrorPartnerName(sourceName)
    if (!targetName || !map[targetName] || !targetBones.includes(targetName)) {
      return { map, changed: false, reason: 'mirror_subtree_mismatch', targetRoot: partnerRoot }
    }
    pairs.push([sourceName, targetName])
  }
  const excluded = new Set([...sourceBones, ...targetBones])
  const axisX = Number.isFinite(Number(axisOverride))
    ? Number(axisOverride)
    : skeletonSymmetryAxisX(axisSource ? cloneBoneRestMap(axisSource) : map, excluded)
  const jointTargets = new Map<string, Vec3>()
  for (const [sourceName, targetName] of pairs) {
    const sourceNode = map[sourceName]
    const targetNode = map[targetName]
    // The target's joint IDs are authoritative: writing the source joint ID
    // would mirror the limb onto itself instead of updating the opposite side.
    const endpoints: Array<[Endpoint, string]> = [
      ['head', targetNode.head_joint || sourceNode.head_joint || ''],
      ['tail', targetNode.tail_joint || sourceNode.tail_joint || ''],
    ]
    for (const [endpoint, targetJoint] of endpoints) {
      if (!targetJoint) continue
      const mirrored: Vec3 = [
        axisX * 2 - sourceNode[endpoint][0],
        sourceNode[endpoint][1],
        sourceNode[endpoint][2],
      ]
      const existing = jointTargets.get(targetJoint)
      if (existing && vecDistance(existing, mirrored) > BONE_CONNECTION_EPSILON_M) {
        return { map, changed: false, reason: 'mirror_joint_conflict', targetRoot: partnerRoot }
      }
      jointTargets.set(targetJoint, mirrored)
    }
  }
  for (const [jointId, position] of jointTargets) {
    setJointPosition(map, jointId, position)
  }
  return { map: ensureBoneRestTopology(refreshOffsetMetadata(map)), changed: true, reason: 'mirrored', targetRoot: partnerRoot }
}
