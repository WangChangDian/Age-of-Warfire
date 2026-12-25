import { createRouter, createWebHashHistory } from 'vue-router'

const routes = [
  { path: '/', redirect: '/library' },
  { path: '/library', component: () => import('./views/LibraryView.vue'), meta: { title: '资产库', eyebrow: 'ASSETS' } },
  { path: '/generation', component: () => import('./views/GenerationView.vue'), meta: { title: 'AI 建模', eyebrow: 'GENERATION' } },
  { path: '/model/inspect', component: () => import('./views/InspectView.vue'), meta: { title: '模型预处理与质量检测', eyebrow: 'MODEL' } },
  { path: '/model/rigging', component: () => import('./views/RiggingView.vue'), meta: { title: '骨骼绑定与蒙皮', eyebrow: 'MODEL' } },
  { path: '/model/equipment', component: () => import('./views/EquipmentView.vue'), meta: { title: '装备挂点', eyebrow: 'MODEL' } },
  { path: '/model/mounts', component: () => import('./views/MountsView.vue'), meta: { title: '骑乘与载具装配', eyebrow: 'MODEL' } },
  { path: '/compare', component: () => import('./views/CompareView.vue'), meta: { title: '多模型对比预览', eyebrow: 'MODEL' } },
  { path: '/animation', component: () => import('./views/AnimationView.vue'), meta: { title: '动画制作', eyebrow: 'ANIMATION' } },
  { path: '/render/team-color', component: () => import('./views/TeamColorView.vue'), meta: { title: '阵营色编辑', eyebrow: 'RENDER' } },
  { path: '/render/export', component: () => import('./views/ExportView.vue'), meta: { title: '多方向渲染与图集导出', eyebrow: 'RENDER' } },
  { path: '/batch', component: () => import('./views/BatchView.vue'), meta: { title: '批量制作', eyebrow: 'BATCH' } },
  { path: '/tasks', component: () => import('./views/TasksView.vue'), meta: { title: '任务中心', eyebrow: 'TASKS' } },
  { path: '/settings', component: () => import('./views/SettingsView.vue'), meta: { title: '系统设置', eyebrow: 'SETTINGS' } },
  { path: '/:pathMatch(.*)*', redirect: '/library' },
]

export const router = createRouter({
  history: createWebHashHistory(),
  routes,
})
