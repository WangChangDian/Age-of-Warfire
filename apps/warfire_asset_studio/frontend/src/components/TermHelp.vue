<script setup lang="ts">
import { nextTick, onBeforeUnmount, onDeactivated, ref, useId } from 'vue'
import { activateTermHelp, deactivateTermHelp } from '../termHelpRegistry'
import { terms } from '../terms'

defineProps<{ term: string }>()
const id = useId()
const anchor = ref<HTMLElement>()
const tip = ref<HTMLElement>()
const open = ref(false)
const openedByFocus = ref(false)

function removeListeners(): void {
  document.removeEventListener('pointerdown', outsidePointer, true)
  window.removeEventListener('resize', onViewportChange)
  window.removeEventListener('scroll', onViewportChange, true)
  window.removeEventListener('keydown', escape, true)
}

function hide(restoreFocus = false) {
  if (!open.value) return
  open.value = false
  removeListeners()
  deactivateTermHelp(closeFromRegistry)
  const restore = restoreFocus || (openedByFocus.value && document.activeElement === anchor.value)
  openedByFocus.value = false
  if (restore) void nextTick().then(() => anchor.value?.focus({ preventScroll: true }))
}

function closeFromRegistry() {
  hide(false)
}

function positionTip(): boolean {
  if (!open.value || !anchor.value || !tip.value) return false
  const box = anchor.value.getBoundingClientRect()
  if (box.bottom < 0 || box.top > innerHeight || box.right < 0 || box.left > innerWidth) return false
  const { offsetWidth: w, offsetHeight: h, style } = tip.value
  const x = Math.max(8, Math.min(innerWidth - w - 8, box.left + (box.width - w) / 2))
  const y = box.bottom + h + 16 <= innerHeight ? box.bottom + 8 : Math.max(8, box.top - h - 8)
  style.left = x + 'px'
  style.top = y + 'px'
  return true
}

function onViewportChange() {
  if (!positionTip()) hide(false)
}

function outsidePointer(event: PointerEvent) {
  const target = event.target
  if (target instanceof Node && (anchor.value?.contains(target) || tip.value?.contains(target))) return
  hide(false)
}

function escape(event: KeyboardEvent) {
  if (event.key !== 'Escape' || !open.value) return
  event.preventDefault()
  event.stopImmediatePropagation()
  hide(true)
}

async function show(source: 'hover' | 'focus' | 'keyboard' | 'click' = 'hover') {
  if (open.value) return
  activateTermHelp(closeFromRegistry)
  open.value = true
  openedByFocus.value = source !== 'hover'
  await nextTick()
  if (!positionTip()) return
  document.addEventListener('pointerdown', outsidePointer, true)
  window.addEventListener('resize', onViewportChange)
  window.addEventListener('scroll', onViewportChange, true)
  window.addEventListener('keydown', escape, true)
}
onDeactivated(() => hide(false))
onBeforeUnmount(() => hide(false))
</script>

<template>
  <span v-if="terms[term]" ref="anchor" class="term-help" tabindex="0" role="button" :aria-describedby="open ? id : undefined"
    :aria-expanded="open" :aria-controls="open ? id : undefined"
    @mouseenter="show('hover')" @mouseleave="hide(false)" @focus="show('focus')" @blur="hide(false)"
    @keydown.enter.stop.prevent="show('keyboard')" @keydown.space.stop.prevent="show('keyboard')" @click.stop="show('click')">
    {{ term }}<Teleport to="body"><span v-if="open" :id="id" ref="tip" class="term-popup" role="tooltip">{{ terms[term] }}</span></Teleport>
  </span>
  <span v-else>{{ term }}</span>
</template>

<style scoped>
.term-help { cursor: help; text-decoration: underline dotted var(--text-muted); text-underline-offset: 3px; }
.term-help:is(:hover, :focus-visible) { color: var(--accent); }
.term-popup { position: fixed; z-index: 1100; pointer-events: none; width: max-content; max-width: min(288px, calc(100vw - 16px)); padding: 10px 13px; font-size: 13px; line-height: 1.6; color: var(--text); background: var(--panel); border: 1px solid var(--stroke-strong); border-radius: 8px; box-shadow: var(--shadow); overflow-wrap: anywhere; }
</style>
