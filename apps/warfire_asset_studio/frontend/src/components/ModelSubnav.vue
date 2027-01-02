<script setup lang="ts">
import { useRoute } from 'vue-router'
const route = useRoute()
const tabs = [
  { label: '模型处理', to: '/model/inspect' },
  { label: '骨骼蒙皮', to: '/model/rigging' },
  { label: '装备挂点', to: '/model/equipment' },
  { label: '骑乘装配', to: '/model/mounts' },
  { label: '模型对比', to: '/compare' },
]
</script>

<template>
  <nav class="subnav" aria-label="模型制作子导航">
    <RouterLink v-for="tab in tabs" :key="tab.to" :to="tab.to" :class="{ active: route.path === tab.to }">
      {{ tab.label }}
    </RouterLink>
  </nav>
</template>
