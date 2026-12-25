<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Grid, ShoppingCart, Calendar, OfficeBuilding, Van, Box, CircleCheck, Connection, Monitor, Bell, Cpu, ChatDotRound, Setting, Fold, Expand } from '@element-plus/icons-vue'
import { navigationGroups } from '../config/platform.js'
import { useWorkspace } from '../stores/workspace.js'
import { pageAllowed } from '../stores/auth.js'
const visibleGroups=computed(()=>navigationGroups.map(section=>({...section,items:section.items.map(group=>({...group,pages:group.pages.filter(page=>!page.hidden&&pageAllowed(page))})).filter(group=>group.pages.length)})).filter(section=>section.items.length))
const icons = { Grid, ShoppingCart, Calendar, OfficeBuilding, Van, Box, CircleCheck, Connection, Monitor, Bell, Cpu, ChatDotRound, Setting }
const route = useRoute()
const router = useRouter()
const workspace = useWorkspace()
const menu = ref(null)
const activeGroup = computed(() => route.meta.section)
const initialGroups = workspace.navExpanded === null ? null : [...workspace.navExpanded]
let restoring = true
async function restoreGroups(groups) {
  restoring = true
  await nextTick()
  if (!workspace.compactNav) {
    const expandedGroups=groups??[activeGroup.value]
    for (const group of navigationGroups.flatMap(section => section.items)) {
      if (expandedGroups.includes(group.id)) menu.value?.open(group.id)
      else menu.value?.close(group.id)
    }
  }
  restoring = false
}
function rememberOpen(id) { if (!restoring && !workspace.compactNav) workspace.navExpanded = [id] }
function rememberClose(id) { if (!restoring && !workspace.compactNav) workspace.navExpanded = (workspace.navExpanded || []).filter(item => item !== id) }
onMounted(() => restoreGroups(initialGroups))
watch(() => workspace.compactNav, compact => { if (!compact) restoreGroups(workspace.navExpanded) })
watch(() => workspace.navExpanded, groups => { if(!restoring)restoreGroups(groups) })
watch(activeGroup, group => { if (!workspace.compactNav && group) menu.value?.open(group) })
</script>
<template>
  <aside class="business-nav" :class="{compact:workspace.compactNav}"><div class="nav-heading"><b v-if="!workspace.compactNav">业务工作台</b>
    <el-button text circle :icon="workspace.compactNav ? Expand : Fold" aria-label="折叠或展开导航" @click="workspace.compactNav = !workspace.compactNav" /></div>
    <el-menu ref="menu" :collapse="workspace.compactNav" :collapse-transition="false" unique-opened :default-active="String(route.name)"
      :default-openeds="initialGroups ?? [activeGroup]" @open="rememberOpen" @close="rememberClose" @select="id => router.push({ name:id })">
      <template v-for="section in visibleGroups" :key="section.label">
      <li v-if="!workspace.compactNav" role="presentation" class="nav-section">{{ section.label }}</li>
      <el-sub-menu v-for="group in section.items" :key="group.id" :index="group.id">
        <template #title><el-icon><component :is="icons[group.icon]" /></el-icon><span>{{ group.title }}</span></template>
        <el-menu-item v-for="page in group.pages" :key="page.id" :index="page.id">{{ page.title }}</el-menu-item>
      </el-sub-menu>
      </template>
    </el-menu>
  </aside>
</template>
