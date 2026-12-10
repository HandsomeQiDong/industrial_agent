<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Grid, ShoppingCart, Calendar, OfficeBuilding, Van, Box, CircleCheck, Connection, Monitor, Bell, Cpu, ChatDotRound, Setting, Fold, Expand } from '@element-plus/icons-vue'
import { navigationGroups } from '../config/platform.js'
import { useWorkspace } from '../stores/workspace.js'
const icons = { Grid, ShoppingCart, Calendar, OfficeBuilding, Van, Box, CircleCheck, Connection, Monitor, Bell, Cpu, ChatDotRound, Setting }
const route = useRoute()
const router = useRouter()
const workspace = useWorkspace()
const menu = ref(null)
const activeGroup = computed(() => route.meta.section)
watch(activeGroup, group => { if (!workspace.compactNav && group) menu.value?.open(group) })
</script>
<template>
  <aside class="business-nav" :class="{compact:workspace.compactNav}"><div class="nav-heading"><b v-if="!workspace.compactNav">业务工作台</b>
    <el-button text circle :icon="workspace.compactNav ? Expand : Fold" aria-label="折叠或展开导航" @click="workspace.compactNav = !workspace.compactNav" /></div>
    <el-menu ref="menu" :collapse="workspace.compactNav" :collapse-transition="false" unique-opened :default-active="String(route.name)"
      :default-openeds="[activeGroup]" @select="id => router.push({ name:id })">
      <template v-for="section in navigationGroups" :key="section.label">
      <li v-if="!workspace.compactNav" role="presentation" class="nav-section">{{ section.label }}</li>
      <el-sub-menu v-for="group in section.items" :key="group.id" :index="group.id">
        <template #title><el-icon><component :is="icons[group.icon]" /></el-icon><span>{{ group.title }}</span></template>
        <el-menu-item v-for="page in group.pages" :key="page.id" :index="page.id">{{ page.title }}</el-menu-item>
      </el-sub-menu>
      </template>
    </el-menu>
  </aside>
</template>
