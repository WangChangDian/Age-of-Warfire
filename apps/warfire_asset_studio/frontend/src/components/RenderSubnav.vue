<script setup lang="ts">
import { useRoute } from 'vue-router'
const route = useRoute()
const tabs = [
  { label: '阵营颜色', to: '/render/team-color' },
  { label: '多方向渲染', to: '/render/export' },
  { label: '图集导出', to: '/render/export?panel=atlas' },
]
</script>

<template>
  <nav class="subnav" aria-label="渲染导出子导航">
    <RouterLink
      v-for="tab in tabs"
      :key="tab.to"
      :to="tab.to"
      :class="{ active: tab.label === '多方向渲染' ? route.fullPath === '/render/export' : route.fullPath === tab.to }"
    >
      {{ tab.label }}
    </RouterLink>
  </nav>
</template>
