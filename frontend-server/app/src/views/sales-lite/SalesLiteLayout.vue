<script setup>
import { OfficeBuilding, Back } from '@element-plus/icons-vue'
import { brand } from '../../config/platform.js'
import { currentUser } from '../../stores/auth.js'
import { useWorkspace } from '../../stores/workspace.js'
import '../../assets/styles/sales-workspace.css'

// Initialize the same saved theme when opening this route directly.
useWorkspace()
const sections = [
  ['sales-lite.customers', '客户关系'],
  ['sales-lite.orders', '销售订单'],
  ['sales-lite.tracking', '订单跟踪']
]
</script>

<template>
  <div class="platform lite">
    <header class="lite-header">
      <div class="identity">
        <img v-if="brand.logoUrl && !brand.logoFailed" :src="brand.logoUrl" alt="" @error="brand.logoFailed=true" />
        <el-icon v-else :size="22"><OfficeBuilding /></el-icon>
        <strong :title="brand.company">{{ brand.shortName || brand.company }}</strong>
        <span>销售工作台</span>
      </div>
      <nav aria-label="销售工作台">
        <router-link v-for="[name, title] in sections" :key="name" :to="{ name }">{{ title }}</router-link>
      </nav>
      <div class="account">
        <span>{{ currentUser?.display_name || currentUser?.username }}</span>
        <router-link :to="{ name: 'home' }"><el-icon><Back /></el-icon>返回完整 ERP</router-link>
      </div>
    </header>
    <main class="business-area" data-layout="list" :key="$route.name">
      <router-view />
    </main>
  </div>
</template>

<style scoped>
.lite-header,.identity,.account,nav,a { display:flex; align-items:center }
.lite-header { gap:clamp(20px,4vw,64px); padding:0 20px; background:var(--surface); border-bottom:1px solid var(--edge) }
.identity,.account { gap:10px; min-width:0; white-space:nowrap; color:var(--muted) }
.identity img { width:28px; height:28px; object-fit:contain }
.identity strong,.account span { overflow:hidden; text-overflow:ellipsis; max-width:20vw }
.identity strong { font-size:15px; color:var(--text) }
.identity .el-icon { color:var(--accent) }
.account { margin-left:auto }
.account span { max-width:12vw }
a { color:var(--text); text-decoration:none; gap:6px }
a:hover { color:var(--accent) }
nav { flex-shrink:0; gap:24px }
nav a { height:52px; border-bottom:3px solid transparent; padding:3px 4px 0; font-size:14px }
nav a.router-link-active { color:var(--accent); border-color:currentColor; font-weight:600 }
.lite .business-area { background:var(--canvas); min-height:0 }
@media(max-width:900px) {
  .lite-header { flex-wrap:wrap; padding:12px 12px 0; gap:6px }
  .identity { flex:1 }
  .identity strong { max-width:none }
  .account span { display:none }
  nav { order:3; width:100%; justify-content:space-around; gap:0 }
  nav a { height:42px }
}
@media(max-width:520px) { .identity span { display:none } }
</style>
