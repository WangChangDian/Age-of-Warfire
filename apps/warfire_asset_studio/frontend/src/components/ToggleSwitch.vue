<script setup lang="ts">
withDefaults(defineProps<{ modelValue: boolean; disabled?: boolean; label?: string; title?: string }>(), {
  disabled: false,
  label: '',
  title: '',
})
const emit = defineEmits<{ (e: 'update:modelValue', value: boolean): void }>()
</script>

<template>
  <label class="toggle-wrap" :title="title">
    <button
      class="toggle"
      :class="{ 'is-on': modelValue }"
      type="button"
      role="switch"
      :aria-checked="modelValue"
      :aria-label="label || title || '开关'"
      :disabled="disabled"
      @click="emit('update:modelValue', !modelValue)"
    />
  </label>
</template>

<style scoped>
.toggle-wrap { display: inline-flex; align-items: center; }
</style>
