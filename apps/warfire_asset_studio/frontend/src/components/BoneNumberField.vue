<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'

const props = withDefaults(defineProps<{
  modelValue: number
  step?: number
  min?: number
  max?: number
  disabled?: boolean
  ariaLabel?: string
}>(), {
  step: 0.01,
  min: undefined,
  max: undefined,
  disabled: false,
  ariaLabel: '骨骼参数',
})

const emit = defineEmits<{
  (e: 'commit', value: number): void
  (e: 'step', direction: 1 | -1): void
}>()

const input = ref<HTMLInputElement | null>(null)
const displayValue = computed(() => {
  if (!Number.isFinite(props.modelValue)) return '0'
  return String(Math.round(props.modelValue * 10000) / 10000)
})

function clamp(value: number): number {
  let next = value
  if (props.min != null && Number.isFinite(props.min)) next = Math.max(props.min, next)
  if (props.max != null && Number.isFinite(props.max)) next = Math.min(props.max, next)
  return Math.round(next * 1000000) / 1000000
}

async function syncAfterCommit(): Promise<void> {
  await nextTick()
  if (input.value) input.value.value = displayValue.value
}

function commitInput(event: Event): void {
  if (props.disabled) return
  const target = event.target as HTMLInputElement
  const raw = target.value.trim()
  const parsed = Number(raw)
  if (!raw || !Number.isFinite(parsed)) {
    target.value = displayValue.value
    return
  }
  emit('commit', clamp(parsed))
  void syncAfterCommit()
}

function onKeydown(event: KeyboardEvent): void {
  if (props.disabled) return
  if (event.key === 'ArrowUp') {
    event.preventDefault()
    emit('step', 1)
  } else if (event.key === 'ArrowDown') {
    event.preventDefault()
    emit('step', -1)
  } else if (event.key === 'Enter') {
    event.preventDefault()
    ;(event.target as HTMLInputElement).blur()
  }
}

function stepOnce(direction: 1 | -1): void {
  if (props.disabled) return
  emit('step', direction)
}
</script>

<template>
  <span class="bone-number-field" :class="{ 'is-disabled': disabled }">
    <input
      ref="input"
      :value="displayValue"
      type="text"
      inputmode="decimal"
      autocomplete="off"
      :disabled="disabled"
      :aria-label="ariaLabel"
      @change="commitInput"
      @keydown="onKeydown"
    />
    <span class="bone-number-stepper">
      <button
        class="bone-step-up"
        type="button"
        tabindex="-1"
        :disabled="disabled"
        :aria-label="`${ariaLabel} 增加`"
        @mousedown.prevent
        @click.stop="stepOnce(1)"
      >▲</button>
      <button
        class="bone-step-down"
        type="button"
        tabindex="-1"
        :disabled="disabled"
        :aria-label="`${ariaLabel} 减少`"
        @mousedown.prevent
        @click.stop="stepOnce(-1)"
      >▼</button>
    </span>
  </span>
</template>

<style scoped>
.bone-number-field { position: relative; display: block; width: 100%; min-width: 0; }
.bone-number-field input { width: 100%; min-width: 0; padding-right: 19px; font-variant-numeric: tabular-nums; }
.bone-number-stepper { position: absolute; top: 1px; right: 1px; bottom: 1px; width: 17px; display: flex; flex-direction: column; overflow: hidden; border-left: 1px solid var(--stroke-soft); border-radius: 0 3px 3px 0; }
.bone-number-stepper button { flex: 1; display: flex; align-items: center; justify-content: center; min-height: 0; padding: 0; border: 0; background: transparent; color: var(--text-muted); font-size: 6px; line-height: 1; cursor: pointer; }
.bone-number-stepper button:hover:not(:disabled) { background: var(--accent-soft); color: var(--accent); }
.bone-number-stepper button:active:not(:disabled) { background: var(--accent); color: var(--on-accent); }
.bone-number-stepper button:disabled { cursor: not-allowed; opacity: 0.45; }
.bone-number-field.is-disabled { opacity: 0.58; }
</style>
