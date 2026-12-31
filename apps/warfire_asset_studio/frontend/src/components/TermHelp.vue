<script setup lang="ts">
import { nextTick, onBeforeUnmount, onDeactivated, ref, useId } from 'vue'
import { terms } from '../terms'

defineProps<{ term: string }>()
const id = useId()
const anchor = ref<HTMLElement>()
const tip = ref<HTMLElement>()
const open = ref(false)

function hide() {
  open.value = false
  window.removeEventListener('resize', hide)
  window.removeEventListener('scroll', hide, true)
  window.removeEventListener('keydown', escape, true)
}
function escape(event: KeyboardEvent) {
  if (event.key !== 'Escape') return
  event.stopImmediatePropagation()
  hide()
}
async function show() {
  if (open.value) return
  open.value = true
  await nextTick()
  if (!open.value || !anchor.value || !tip.value) return
  const box = anchor.value.getBoundingClientRect()
  const { offsetWidth: w, offsetHeight: h, style } = tip.value
  const x = Math.max(8, Math.min(innerWidth - w - 8, box.left + (box.width - w) / 2))
  const y = box.bottom + h + 16 <= innerHeight ? box.bottom + 8 : Math.max(8, box.top - h - 8)
  style.left = x + 'px'
  style.top = y + 'px'
  window.addEventListener('resize', hide)
  window.addEventListener('scroll', hide, true)
  window.addEventListener('keydown', escape, true)
}
onDeactivated(hide)
onBeforeUnmount(hide)
</script>

<template>
  <span v-if="terms[term]" ref="anchor" class="term-help" tabindex="0" :aria-describedby="open ? id : undefined"
    @mouseenter="show" @mouseleave="hide" @focus="show" @blur="hide" @keydown.enter.stop.prevent="show" @click="show">
    {{ term }}<Teleport to="body"><span v-if="open" :id="id" ref="tip" class="term-popup" role="tooltip">{{ terms[term] }}</span></Teleport>
  </span>
  <span v-else>{{ term }}</span>
</template>

<style scoped>
.term-help { cursor: help; text-decoration: underline dotted var(--text-muted); text-underline-offset: 3px; }
.term-help:is(:hover, :focus-visible) { color: var(--accent); }
.term-popup { position: fixed; z-index: 1100; pointer-events: none; width: max-content; max-width: min(288px, calc(100vw - 16px)); padding: 10px 13px; font-size: 13px; line-height: 1.6; color: var(--text); background: var(--panel); border: 1px solid var(--stroke-strong); border-radius: 8px; box-shadow: var(--shadow); }
</style>
