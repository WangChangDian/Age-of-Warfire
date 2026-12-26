<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{ name: string; size?: number; strokeWidth?: number }>(), {
  size: 20,
  strokeWidth: 1.7,
})

const icons: Record<string, string> = {
  library: '<path d="M3.5 7.5h6l1.8 2H20v9.2a1.8 1.8 0 0 1-1.8 1.8H5.3A1.8 1.8 0 0 1 3.5 18.7V7.5Z"/><path d="M3.5 7.5V5.3A1.8 1.8 0 0 1 5.3 3.5h4.9l2.1 2.2h6a1.7 1.7 0 0 1 1.7 1.8v2"/>',
  ai: '<path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Z"/><path d="m4.3 7.7 7.7 4.4 7.7-4.4M12 12.1V21"/><path d="m8 5.1 8 4.6"/>',
  model: '<path d="M12 3.2 4.8 7.3v9.4l7.2 4.1 7.2-4.1V7.3L12 3.2Z"/><path d="m4.8 7.3 7.2 4.2 7.2-4.2M12 11.5v9.3"/><path d="M8.2 15.8 12 13.6l3.8 2.2"/>',
  animation: '<circle cx="13.2" cy="5.2" r="1.8"/><path d="m9.3 21 2.1-5.3-3.1-2.8 1.1-5.1 4.2 1 1.9 3.2 3.2.8"/><path d="m11.4 15.7 3.5 1.8 3.3 3.5"/><path d="m6.3 11.5-2 2.5 2.4 2"/>',
  render: '<path d="M4 8.2h16v11.3H4z"/><path d="M4 8.2 19.7 3.8l.8 4.4"/><path d="M4 12h16M9 8.2v11.3"/><path d="m12.5 12.3 3 2-3 2v-4Z"/>',
  tasks: '<rect x="4" y="4" width="16" height="16" rx="2.5"/><path d="m8 12.1 2.6 2.7 5.5-5.7"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 13.5v-3l-2-.6a6 6 0 0 0-.6-1.4l1-1.8-2.1-2.1-1.8 1a6 6 0 0 0-1.4-.6l-.6-2h-3l-.6 2a6 6 0 0 0-1.4.6l-1.8-1-2.1 2.1 1 1.8a6 6 0 0 0-.6 1.4l-2 .6v3l2 .6a6 6 0 0 0 .6 1.4l-1 1.8 2.1 2.1 1.8-1a6 6 0 0 0 1.4.6l.6 2h3l.6-2a6 6 0 0 0 1.4-.6l1.8 1 2.1-2.1-1-1.8a6 6 0 0 0 .6-1.4l2-.6Z"/>',
  undo: '<path d="M9 7 4 12l5 5"/><path d="M4 12h9.5a5.5 5.5 0 0 1 0 11H10"/>',
  redo: '<path d="m15 7 5 5-5 5"/><path d="M20 12h-9.5a5.5 5.5 0 0 0 0 11H14"/>',
  save: '<path d="M5 4h11l3 3v13H5z"/><path d="M8 4v6h8V4M8 20v-6h8v6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.2"/><path d="m15.2 15.2 4.5 4.5"/>',
  filter: '<path d="M4 6h16l-6.2 7v5l-3.6 1.6V13L4 6Z"/>',
  grid: '<rect x="4" y="4" width="6.5" height="6.5" rx="1"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1"/>',
  list: '<path d="M8 6h12M8 12h12M8 18h12"/><circle cx="4.4" cy="6" r=".8"/><circle cx="4.4" cy="12" r=".8"/><circle cx="4.4" cy="18" r=".8"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  fullscreen: '<path d="M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5"/>',
  eye: '<path d="M2.8 12s3.3-6 9.2-6 9.2 6 9.2 6-3.3 6-9.2 6-9.2-6-9.2-6Z"/><circle cx="12" cy="12" r="2.5"/>',
  play: '<path d="m8 5 11 7-11 7V5Z"/>',
  pause: '<path d="M8 5v14M16 5v14"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="1"/>',
  back: '<path d="M6 5v14M18 6l-9 6 9 6V6Z"/>',
  forward: '<path d="M18 5v14M6 6l9 6-9 6V6Z"/>',
  loop: '<path d="M17 2.8 21 7l-4 4.2"/><path d="M3 11V9a2 2 0 0 1 2-2h16"/><path d="m7 21-4-4.2 4-4.2"/><path d="M21 13v2a2 2 0 0 1-2 2H3"/>',
  lock: '<rect x="5" y="10" width="14" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
  arrowDown: '<path d="m6 9 6 6 6-6"/>',
  arrowLeft: '<path d="M19 12H5M11 6l-6 6 6 6"/>',
  terminal: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="m7.5 9 3 3-3 3M12.5 15H17"/>',
  sliders: '<path d="M4 6h7M15 6h5M4 12h2M10 12h10M4 18h8M16 18h4"/><circle cx="13" cy="6" r="2"/><circle cx="8" cy="12" r="2"/><circle cx="14" cy="18" r="2"/>',
  database: '<ellipse cx="12" cy="5" rx="7.5" ry="3"/><path d="M4.5 5v7c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3V5M4.5 12v7c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3v-7"/>',
  keyboard: '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M6.5 10h.1M9.5 10h.1M12.5 10h.1M15.5 10h.1M18 10h.1M7 14h10"/>',
  image: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="m4.5 17 4.8-4.8 3.2 3.2 2.2-2.2 4.8 4.8"/>',
  arrowRight: '<path d="m9 6 6 6-6 6"/>',
  bone: '<circle cx="6.5" cy="6.5" r="2.2"/><circle cx="17.5" cy="17.5" r="2.2"/><path d="m8.2 8.2 7.6 7.6"/><circle cx="17.5" cy="6.5" r="2.2"/><circle cx="6.5" cy="17.5" r="2.2"/><path d="m15.7 8.3-7.4 7.4"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.2 5.5M20 5v6h-6"/>',
  upload: '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/>',
  download: '<path d="M12 4v12M7 11l5 5 5-5"/><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/>',
  warning: '<path d="M12 3 2.8 19h18.4L12 3Z"/><path d="M12 9v4.2M12 16.5v.1"/>',
  check: '<path d="m5 12.5 4.3 4.3L19 7"/>',
  x: '<path d="m6 6 12 12M18 6 6 18"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 10.8V17M12 7.5v.1"/>',
  minus: '<path d="M5 12h14"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5M3 16l9 5 9-5"/>',
  sound: '<path d="M5 10v4h3l4 3V7l-4 3H5Z"/><path d="M15 9.5c1 1.5 1 3.5 0 5M17.5 7c2.3 2.8 2.3 7.2 0 10"/>',
  link: '<path d="M10 13.8a4 4 0 0 0 5.7 0l2.6-2.6a4 4 0 0 0-5.7-5.7L11.4 6.7"/><path d="M14 10.2a4 4 0 0 0-5.7 0l-2.6 2.6a4 4 0 0 0 5.7 5.7l1.2-1.2"/>',
  move: '<path d="M12 3v18M3 12h18"/><path d="m9 6 3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3"/>',
  rotate: '<path d="M4.5 12a7.5 7.5 0 0 1 12.8-5.3L20 9"/><path d="M20 4v5h-5"/><path d="M19.5 12a7.5 7.5 0 0 1-12.8 5.3L4 15"/><path d="M4 20v-5h5"/>',
  focus: '<path d="M8 4H4v4M16 4h4v4M8 20H4v-4M16 20h4v-4"/><circle cx="12" cy="12" r="2.5"/>',
  cube: '<path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Z"/><path d="m4.3 7.7 7.7 4.4 7.7-4.4M12 12.1V21"/>',
  shield: '<path d="M12 3 5 6v5.5c0 4 2.8 7.3 7 9.5 4.2-2.2 7-5.5 7-9.5V6l-7-3Z"/><path d="M12 6v11"/>',
  helmet: '<path d="M5 13a7 7 0 0 1 14 0v2H5v-2Z"/><path d="M4 15h16M9 10v5M15 10v5"/>',
  sword: '<path d="m19 3-7.5 7.5M14 5l5 5M11 13l-7 7M7 10l7 7M4 18l2 2"/>',
  folder: '<path d="M3.5 7.5h6l1.8 2H20v9.2a1.8 1.8 0 0 1-1.8 1.8H5.3A1.8 1.8 0 0 1 3.5 18.7V7.5Z"/><path d="M3.5 7.5V5.3A1.8 1.8 0 0 1 5.3 3.5h4.9l2.1 2.2h6a1.7 1.7 0 0 1 1.7 1.8v2"/>',
  star: '<path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.3 6.4 20.2 7.5 14 3 9.6l6.2-.9L12 3Z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
  compare: '<rect x="3" y="4" width="8" height="16" rx="1.5"/><rect x="13" y="4" width="8" height="16" rx="1.5"/><path d="M7 15V9M17 15V9"/>',
  batch: '<path d="M4 6h16M4 12h16M4 18h16"/><path d="M8 4v16M16 4v16"/>',
  soundWave: '<path d="M4 12h1M8 8v8M12 5v14M16 8v8M20 12h-1"/>',
  diamond: '<path d="m12 4 8 8-8 8-8-8 8-8Z"/>',
}
const body = computed(() => icons[props.name] ?? icons.info)
</script>

<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    :stroke-width="strokeWidth"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
    v-html="body"
  />
</template>
