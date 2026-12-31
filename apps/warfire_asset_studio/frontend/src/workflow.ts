import type {
  ActionDefinition,
  AssetRecord,
  PreconditionResult,
  RecoveryAction,
} from './types'

const LOADING_PRECONDITION: PreconditionResult = {
  ok: false,
  code: 'precondition_loading',
  message: '正在读取服务端前置条件，请稍候',
  recovery: null,
}

export function operationPrecondition(
  asset: AssetRecord | null | undefined,
  operation: string,
  version?: string | null,
): PreconditionResult {
  const bundle = asset?.preconditions
  if (!bundle || (version && bundle.version && version !== bundle.version)) return { ...LOADING_PRECONDITION }
  const key = operation === 'action' ? 'actions' : operation
  return bundle.operations?.[key] || { ...LOADING_PRECONDITION }
}

export function actionPrecondition(
  asset: AssetRecord | null | undefined,
  actionId: string,
  version?: string | null,
): PreconditionResult {
  const bundle = asset?.preconditions
  if (!bundle || (version && bundle.version && version !== bundle.version)) return { ...LOADING_PRECONDITION }
  return bundle.actions?.[actionId] || {
    ok: false,
    code: 'precondition_loading',
    message: '服务端尚未返回该动作的前置条件',
    recovery: null,
  }
}

export function preconditionIssue(result?: PreconditionResult | null): string {
  if (!result || result.ok) return ''
  return result.message || result.code || '前置条件未满足'
}

export function preconditionRecovery(result?: PreconditionResult | null): RecoveryAction | null {
  return !result?.ok && result?.recovery ? result.recovery : null
}

export function rigBlocker(asset: AssetRecord | null | undefined, operation = 'equip'): string {
  return preconditionIssue(operationPrecondition(asset, operation))
}

export function templateBlocker(
  action: ActionDefinition,
  asset: AssetRecord | null | undefined,
): string {
  return preconditionIssue(actionPrecondition(asset, action.id))
}
