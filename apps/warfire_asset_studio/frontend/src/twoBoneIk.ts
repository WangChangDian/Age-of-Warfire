import type { Vec3 } from './types'

export interface TwoBoneIkOptions {
  root: Vec3
  mid: Vec3
  end: Vec3
  target: Vec3
  pole: Vec3
  minBendDeg?: number
  maxBendDeg?: number
}

export type TwoBoneIkReason =
  | 'ok'
  | 'clamped_too_far'
  | 'clamped_too_close'
  | 'degenerate'
  | 'invalid_input'
  | 'geometry_error'

export interface TwoBoneIkResult {
  ok: boolean
  reachable: boolean
  clamped: boolean
  root: Vec3
  mid: Vec3
  end: Vec3
  requestedTarget: Vec3
  adjustedTarget: Vec3
  pole: Vec3
  upperLength: number
  lowerLength: number
  bendAngleDeg: number
  minBendDeg: number
  maxBendDeg: number
  lengthError: number
  targetError: number
  reason: TwoBoneIkReason
}

const EPSILON = 1e-9

function sub(a: Vec3, b: Vec3): Vec3 {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}

function add(a: Vec3, b: Vec3): Vec3 {
  return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
}

function scale(a: Vec3, value: number): Vec3 {
  return [a[0] * value, a[1] * value, a[2] * value]
}

function dot(a: Vec3, b: Vec3): number {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

function cross(a: Vec3, b: Vec3): Vec3 {
  return [
    a[1] * b[2] - a[2] * b[1],
    a[2] * b[0] - a[0] * b[2],
    a[0] * b[1] - a[1] * b[0],
  ]
}

function length(value: Vec3): number {
  return Math.sqrt(Math.max(0, dot(value, value)))
}

function normalize(value: Vec3, fallback: Vec3 = [0, 1, 0]): Vec3 {
  const magnitude = length(value)
  if (magnitude <= EPSILON) return [...fallback] as Vec3
  return [value[0] / magnitude, value[1] / magnitude, value[2] / magnitude]
}

function clampNumber(value: number, minimum: number, maximum: number): number {
  return Math.max(minimum, Math.min(maximum, value))
}

function finiteVec3(value: Vec3 | null | undefined): value is Vec3 {
  return Array.isArray(value)
    && value.length === 3
    && value.every((component) => Number.isFinite(Number(component)))
}

/**
 * Deterministic two-bone IK solver shared by pose preview and browser tests.
 *
 * The returned bend angle is measured from a straight chain (0 degrees).
 * Targets outside the reachable annulus are clamped to the configured bend
 * limits and marked unreachable; the pole vector selects the bend plane and
 * therefore prevents knee/elbow inversion.
 */
export function solveTwoBoneIk(options: TwoBoneIkOptions): TwoBoneIkResult {
  const requestedRoot = finiteVec3(options.root) ? options.root : ([0, 0, 0] as Vec3)
  const requestedMid = finiteVec3(options.mid) ? options.mid : ([0, 0, 0] as Vec3)
  const requestedEnd = finiteVec3(options.end) ? options.end : ([0, 0, 0] as Vec3)
  const requestedTarget = finiteVec3(options.target) ? options.target : ([0, 0, 0] as Vec3)
  const requestedPole = finiteVec3(options.pole) ? options.pole : ([0, 0, 1] as Vec3)
  const root: Vec3 = [...requestedRoot] as Vec3
  const midRest: Vec3 = [...requestedMid] as Vec3
  const endRest: Vec3 = [...requestedEnd] as Vec3
  const target: Vec3 = [...requestedTarget] as Vec3
  const rawMinBend = Number(options.minBendDeg ?? 5)
  const rawMaxBend = Number(options.maxBendDeg ?? 150)
  const inputsValid = finiteVec3(options.root)
    && finiteVec3(options.mid)
    && finiteVec3(options.end)
    && finiteVec3(options.target)
    && finiteVec3(options.pole)
    && Number.isFinite(rawMinBend)
    && Number.isFinite(rawMaxBend)
    && rawMaxBend >= rawMinBend
  const minBendDeg = clampNumber(rawMinBend, 0, 170)
  const maxBendDeg = clampNumber(rawMaxBend, minBendDeg, 175)
  const upperLength = length(sub(midRest, root))
  const lowerLength = length(sub(endRest, midRest))
  const baseResult = {
    root,
    requestedTarget: target,
    upperLength,
    lowerLength,
    minBendDeg,
    maxBendDeg,
  }
  const failed = (reason: TwoBoneIkReason, lengthError = 0, targetError = 0): TwoBoneIkResult => ({
    ...baseResult,
    ok: false,
    reachable: false,
    clamped: false,
    mid: midRest,
    end: endRest,
    adjustedTarget: target,
    pole: requestedPole,
    bendAngleDeg: 0,
    lengthError,
    targetError,
    reason,
  })
  if (!inputsValid) return failed('invalid_input')
  if (!Number.isFinite(upperLength) || !Number.isFinite(lowerLength) || upperLength <= EPSILON || lowerLength <= EPSILON) {
    return failed('degenerate')
  }
  const restDirection = normalize(sub(endRest, root), [0, -1, 0])
  const requestedOffset = sub(target, root)
  const requestedDistance = length(requestedOffset)
  const direction = requestedDistance > EPSILON ? normalize(requestedOffset, restDirection) : restDirection
  const minCosine = Math.cos((minBendDeg * Math.PI) / 180)
  const maxCosine = Math.cos((maxBendDeg * Math.PI) / 180)
  const maxReachAtMinBend = Math.sqrt(Math.max(
    0,
    upperLength * upperLength + lowerLength * lowerLength + 2 * upperLength * lowerLength * minCosine,
  ))
  const minReachAtMaxBend = Math.sqrt(Math.max(
    0,
    upperLength * upperLength + lowerLength * lowerLength + 2 * upperLength * lowerLength * maxCosine,
  ))
  const absoluteMinReach = Math.abs(upperLength - lowerLength) + 1e-7
  const absoluteMaxReach = upperLength + lowerLength - 1e-7
  const safeMinReach = clampNumber(minReachAtMaxBend, absoluteMinReach, absoluteMaxReach)
  const safeMaxReach = clampNumber(maxReachAtMinBend, safeMinReach, absoluteMaxReach)
  if (!Number.isFinite(safeMinReach) || !Number.isFinite(safeMaxReach) || safeMaxReach <= 0) {
    return failed('geometry_error')
  }
  let distance = clampNumber(requestedDistance, safeMinReach, safeMaxReach)
  let reason: TwoBoneIkReason = 'ok'
  let reachable = true
  if (requestedDistance > safeMaxReach + 1e-7) {
    distance = safeMaxReach
    reason = 'clamped_too_far'
    reachable = false
  } else if (requestedDistance < safeMinReach - 1e-7) {
    distance = safeMinReach
    reason = 'clamped_too_close'
    reachable = false
  }
  if (!Number.isFinite(distance) || distance <= EPSILON) return failed('geometry_error')
  const adjustedTarget = add(root, scale(direction, distance))
  // Law-of-cosines projection may legitimately be negative when lower > upper.
  // Clamp only to the triangle's geometric interval [-L1, +L1].
  const rawAlong = (upperLength * upperLength - lowerLength * lowerLength + distance * distance) / (2 * distance)
  if (!Number.isFinite(rawAlong)) return failed('geometry_error')
  const alongDistance = clampNumber(rawAlong, -upperLength, upperLength)
  const height = Math.sqrt(Math.max(0, upperLength * upperLength - alongDistance * alongDistance))
  const alongPoint = add(root, scale(direction, alongDistance))
  const pole = normalize(requestedPole, [0, 0, 1])
  let projectedPole = sub(pole, scale(direction, dot(pole, direction)))
  if (length(projectedPole) <= 1e-6) {
    const restBend = sub(midRest, add(root, scale(direction, dot(sub(midRest, root), direction))))
    projectedPole = restBend
  }
  if (length(projectedPole) <= 1e-6) {
    const reference: Vec3 = Math.abs(direction[1]) < 0.85 ? [0, 1, 0] : [1, 0, 0]
    projectedPole = cross(cross(direction, reference), direction)
  }
  const perpendicular = normalize(projectedPole, [0, 0, 1])
  const solvedMid = add(alongPoint, scale(perpendicular, height))
  const solvedEnd = adjustedTarget
  const actualUpper = length(sub(solvedMid, root))
  const actualLower = length(sub(solvedEnd, solvedMid))
  const lengthError = Math.max(Math.abs(actualUpper - upperLength), Math.abs(actualLower - lowerLength))
  const targetError = length(sub(solvedEnd, adjustedTarget))
  const bendCosine = clampNumber(
    (distance * distance - upperLength * upperLength - lowerLength * lowerLength)
      / (2 * upperLength * lowerLength),
    -1,
    1,
  )
  const bendAngleDeg = Math.acos(bendCosine) * 180 / Math.PI
  const geometryOk = Number.isFinite(lengthError)
    && Number.isFinite(targetError)
    && Number.isFinite(bendAngleDeg)
    && lengthError <= 2e-4
    && targetError <= 2e-4
  if (!geometryOk) {
    return {
      ...failed('geometry_error', lengthError, targetError),
      mid: solvedMid,
      end: solvedEnd,
      adjustedTarget,
      pole: perpendicular,
      bendAngleDeg,
    }
  }
  return {
    ...baseResult,
    ok: true,
    reachable,
    clamped: !reachable,
    mid: solvedMid,
    end: solvedEnd,
    adjustedTarget,
    pole: perpendicular,
    bendAngleDeg,
    lengthError,
    targetError,
    reason,
  }
}

export function twoBoneLengthError(
  points: Pick<TwoBoneIkResult, 'root' | 'mid' | 'end'>,
  expectedUpper: number,
  expectedLower: number,
): { upper: number; lower: number; maxError: number } {
  const upper = length(sub(points.mid, points.root))
  const lower = length(sub(points.end, points.mid))
  return {
    upper,
    lower,
    maxError: Math.max(Math.abs(upper - expectedUpper), Math.abs(lower - expectedLower)),
  }
}
