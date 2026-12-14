import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', redirect: '/knowledge' },
  { path: '/knowledge', name: 'knowledge', component: () => import('./views/KnowledgeBase.vue'), meta: { title: '知识库管理' } },
  { path: '/cases', name: 'cases', component: () => import('./views/CaseWorkbench.vue'), meta: { title: '案件工作台' } },
  { path: '/docs', name: 'docs', component: () => import('./views/DocGen.vue'), meta: { title: '文书生成' } },
  { path: '/assistant', name: 'assistant', component: () => import('./views/Assistant.vue'), meta: { title: '调解助手' } },
]

export default createRouter({ history: createWebHistory(), routes })