const FOCUSABLE_SELECTOR = [
  'a[href]',
  'area[href]',
  'button',
  'input:not([type="hidden"])',
  'select',
  'textarea',
  'summary',
  'iframe',
  'object',
  'embed',
  '[contenteditable="true"]',
  '[tabindex]',
].join(',')

const DIALOG_SELECTOR = '[role="dialog"][aria-modal="true"]'
const NON_RETURN_TAGS = new Set(['SCRIPT', 'STYLE', 'LINK', 'TEMPLATE', 'NOSCRIPT'])
const FORM_FIELD_TAGS = new Set(['INPUT', 'TEXTAREA', 'SELECT'])
const NON_TEXT_INPUT_TYPES = new Set(['button', 'checkbox', 'color', 'file', 'hidden', 'image', 'radio', 'range', 'reset', 'submit'])
const INTERACTIVE_SELECTOR = [
  'a[href]',
  'button',
  'input',
  'select',
  'textarea',
  'summary',
  '[contenteditable="true"]',
  '[role="button"]',
  '[role="link"]',
  '[role="switch"]',
  '[role="slider"]',
  '[tabindex]:not([tabindex="-1"])',
].join(',')

interface InertRecord {
  element: HTMLElement
  wasInert: boolean
  previousAriaHidden: string | null
}

export interface ModalFocusController {
  start(): void
  stop(): void
  refresh(): void
  trapTab(event: KeyboardEvent): boolean
  dismissTopDialog(): boolean
  hasOpenDialog(): boolean
  setNextReturnFocus(target: HTMLElement | null): void
}

export function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof Element)) return false
  if (target.closest('[contenteditable="true"]')) return true
  if (!FORM_FIELD_TAGS.has(target.tagName)) return false
  if (target instanceof HTMLInputElement && NON_TEXT_INPUT_TYPES.has(target.type)) return false
  return true
}

export function isInteractiveTarget(target: EventTarget | null): boolean {
  return target instanceof Element && Boolean(target.closest(INTERACTIVE_SELECTOR))
}

function isElementVisible(element: HTMLElement): boolean {
  if (element.hidden || element.getAttribute('aria-hidden') === 'true') return false
  const style = window.getComputedStyle(element)
  if (style.display === 'none' || style.visibility === 'hidden' || Number(style.opacity) === 0) return false
  return element.getClientRects().length > 0
}

function isFocusable(element: HTMLElement): boolean {
  if (!isElementVisible(element)) return false
  if (element.matches(':disabled') || element.closest('[inert]')) return false
  return element.tabIndex >= 0
}

export function getFocusableElements(container: ParentNode): HTMLElement[] {
  return Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(isFocusable)
}

export function focusModalInitial(dialog: HTMLElement, preferred?: HTMLElement | null): void {
  const explicit = dialog.querySelector<HTMLElement>('[data-modal-autofocus], [autofocus]')
  const candidates = [preferred, explicit, ...getFocusableElements(dialog)]
  for (const candidate of candidates) {
    if (candidate && dialog.contains(candidate) && isFocusable(candidate)) {
      candidate.focus({ preventScroll: true })
      return
    }
  }
  if (!dialog.hasAttribute('tabindex')) dialog.setAttribute('tabindex', '-1')
  dialog.focus({ preventScroll: true })
}

export function trapModalTab(event: KeyboardEvent, dialog: HTMLElement): boolean {
  if (event.key !== 'Tab' || event.altKey || event.ctrlKey || event.metaKey) return false
  const focusable = getFocusableElements(dialog)
  event.preventDefault()
  if (!focusable.length) {
    if (!dialog.hasAttribute('tabindex')) dialog.setAttribute('tabindex', '-1')
    dialog.focus({ preventScroll: true })
    return true
  }
  const active = document.activeElement instanceof HTMLElement ? document.activeElement : null
  const index = active ? focusable.indexOf(active) : -1
  const targetIndex = event.shiftKey
    ? (index <= 0 ? focusable.length - 1 : index - 1)
    : (index < 0 || index >= focusable.length - 1 ? 0 : index + 1)
  focusable[targetIndex].focus({ preventScroll: true })
  return true
}

function visibleDialogs(): HTMLElement[] {
  return Array.from(document.querySelectorAll<HTMLElement>(DIALOG_SELECTOR)).filter(isElementVisible)
}

export function hasOpenModalDialog(): boolean {
  return typeof document !== 'undefined' && visibleDialogs().length > 0
}

function backgroundSiblingsFor(dialog: HTMLElement): HTMLElement[] {
  const targets: HTMLElement[] = []
  let branch: HTMLElement | null = dialog
  while (branch && branch !== document.body) {
    const parent: HTMLElement | null = branch.parentElement
    if (!parent) break
    for (const sibling of Array.from(parent.children)) {
      if (!(sibling instanceof HTMLElement) || sibling === branch || sibling.matches('.toast-stack')) continue
      if (NON_RETURN_TAGS.has(sibling.tagName)) continue
      targets.push(sibling)
    }
    branch = parent
  }
  return targets
}

function normalizedText(element: Element): string {
  return (element.textContent || '').replace(/\s+/g, ' ').trim()
}

function tryDismissDialog(dialog: HTMLElement): boolean {
  const direct = dialog.querySelector<HTMLButtonElement>('[data-modal-close]:not(:disabled)')
  if (direct) {
    direct.click()
    return true
  }
  const inlineConfirm = dialog.querySelector<HTMLElement>('.version-confirm')
  if (inlineConfirm) {
    const cancelConfirm = Array.from(inlineConfirm.querySelectorAll<HTMLButtonElement>('button:not(:disabled)'))
      .find((button) => normalizedText(button) === '取消')
    if (cancelConfirm) {
      cancelConfirm.click()
      return true
    }
  }
  const headerClose = dialog.querySelector<HTMLButtonElement>('.modal-head button.btn-icon:not(:disabled)')
  if (headerClose) {
    headerClose.click()
    return true
  }
  const footerButtons = Array.from(
    dialog.querySelectorAll<HTMLButtonElement>('.modal-actions button:not(:disabled), .version-confirm-actions button:not(:disabled)'),
  )
  const cancel = footerButtons.find((button) => ['取消', '关闭', '返回'].includes(normalizedText(button)))
  if (cancel) {
    cancel.click()
    return true
  }
  return false
}

export function createModalFocusController(): ModalFocusController {
  let observer: MutationObserver | null = null
  let started = false
  let activeTop: HTMLElement | null = null
  let pendingReturnFocus: HTMLElement | null = null
  let inertRecords: InertRecord[] = []
  const returnFocusByDialog = new Map<HTMLElement, HTMLElement | null>()

  function restoreBackground(): void {
    for (const record of inertRecords.reverse()) {
      record.element.inert = record.wasInert
      if (record.previousAriaHidden === null) record.element.removeAttribute('aria-hidden')
      else record.element.setAttribute('aria-hidden', record.previousAriaHidden)
    }
    inertRecords = []
  }

  function applyBackground(dialog: HTMLElement): void {
    restoreBackground()
    const seen = new Set<HTMLElement>()
    for (const element of backgroundSiblingsFor(dialog)) {
      if (seen.has(element)) continue
      seen.add(element)
      inertRecords.push({
        element,
        wasInert: element.inert,
        previousAriaHidden: element.getAttribute('aria-hidden'),
      })
      element.inert = true
      element.setAttribute('aria-hidden', 'true')
    }
  }

  function ensureBackground(dialog: HTMLElement): void {
    for (const record of inertRecords) {
      if (record.element.isConnected) continue
      record.element.inert = record.wasInert
      if (record.previousAriaHidden === null) record.element.removeAttribute('aria-hidden')
      else record.element.setAttribute('aria-hidden', record.previousAriaHidden)
    }
    const connected = inertRecords.filter((record) => record.element.isConnected)
    inertRecords = connected
    const seen = new Set(connected.map((record) => record.element))
    for (const element of backgroundSiblingsFor(dialog)) {
      if (seen.has(element)) continue
      seen.add(element)
      inertRecords.push({
        element,
        wasInert: element.inert,
        previousAriaHidden: element.getAttribute('aria-hidden'),
      })
      element.inert = true
      element.setAttribute('aria-hidden', 'true')
    }
  }

  function restoreFocus(target: HTMLElement | null): void {
    if (target && target.isConnected && !target.closest('[inert]') && isElementVisible(target)) {
      target.focus({ preventScroll: true })
      return
    }
    const fallback = [
      document.querySelector<HTMLElement>('.app-tab.active .tab-activate'),
      document.querySelector<HTMLElement>('.app-tab .tab-activate'),
      document.querySelector<HTMLElement>('.help-button'),
      document.querySelector<HTMLElement>('.workspace-scroll'),
    ]
    for (const candidate of fallback) {
      if (candidate && candidate.isConnected && !candidate.closest('[inert]') && isElementVisible(candidate)) {
        candidate.focus({ preventScroll: true })
        return
      }
    }
  }

  function syncDialogs(refreshBackground = false): void {
    const dialogs = visibleDialogs()
    const current = new Set(dialogs)
    let removedActiveReturn: HTMLElement | null = null
    for (const [dialog, target] of Array.from(returnFocusByDialog.entries())) {
      if (!current.has(dialog)) {
        if (dialog === activeTop) removedActiveReturn = target
        returnFocusByDialog.delete(dialog)
      }
    }

    const top = dialogs.length ? dialogs[dialogs.length - 1] : null
    if (top === activeTop) {
      if (top && refreshBackground) ensureBackground(top)
      return
    }

    if (!top) {
      restoreBackground()
      activeTop = null
      restoreFocus(removedActiveReturn)
      return
    }

    if (!returnFocusByDialog.has(top)) {
      let target = pendingReturnFocus
      pendingReturnFocus = null
      if (!target || !target.isConnected || target === document.body || top.contains(target)) {
        const active = document.activeElement
        target = active instanceof HTMLElement && active !== document.body && !top.contains(active) ? active : null
      }
      returnFocusByDialog.set(top, target)
    }

    restoreBackground()
    activeTop = top
    if (!top.contains(document.activeElement) || document.activeElement === document.body) {
      const preferred = removedActiveReturn && top.contains(removedActiveReturn) && isFocusable(removedActiveReturn)
        ? removedActiveReturn
        : null
      focusModalInitial(top, preferred)
    }
    if (document.activeElement instanceof HTMLElement && !top.contains(document.activeElement)) {
      document.activeElement.blur()
    }
    applyBackground(top)
  }

  return {
    start(): void {
      if (started) return
      started = true
      observer = new MutationObserver((records) => {
        const contentChanged = records.some((record) => record.type === 'childList' && (record.addedNodes.length > 0 || record.removedNodes.length > 0))
        syncDialogs(contentChanged)
      })
      observer.observe(document.body, {
        subtree: true,
        childList: true,
        attributes: true,
        attributeFilter: ['class', 'style', 'hidden'],
      })
      syncDialogs(false)
    },
    stop(): void {
      if (!started) return
      observer?.disconnect()
      observer = null
      started = false
      restoreBackground()
      returnFocusByDialog.clear()
      pendingReturnFocus = null
      activeTop = null
    },
    refresh(): void {
      syncDialogs(true)
    },
    trapTab(event: KeyboardEvent): boolean {
      syncDialogs(false)
      return activeTop ? trapModalTab(event, activeTop) : false
    },
    dismissTopDialog(): boolean {
      syncDialogs(false)
      return activeTop ? tryDismissDialog(activeTop) : false
    },
    hasOpenDialog(): boolean {
      syncDialogs(false)
      return Boolean(activeTop)
    },
    setNextReturnFocus(target: HTMLElement | null): void {
      pendingReturnFocus = target && target.isConnected && target !== document.body ? target : null
    },
  }
}
