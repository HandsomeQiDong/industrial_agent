<script setup>
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { Search, Sunny, Moon, User, OfficeBuilding, ChatDotRound } from '@element-plus/icons-vue'
import NotificationCenter from '../components/NotificationCenter.vue'
import { useRouter } from 'vue-router'
import { pages, brand } from '../config/platform.js'
import { useWorkspace } from '../stores/workspace.js'
import { currentUser, logout, roleNames, canUseAI, pageAllowed } from '../stores/auth.js'
import { ElMessage } from 'element-plus'
import { confirmPendingEdits } from '../composables/useEditProtection.js'
const router = useRouter()
const workspace = useWorkspace()
async function signOut() {
  if (!await confirmPendingEdits()) return
  try { await logout(); await router.replace({name:'login'}) }
  catch { ElMessage.error('退出失败，请重试') }
}
const searchOpen = ref(false)
const query = ref('')
const settings = ref(false)
const results = computed(() => pages.filter(p => pageAllowed(p) && (p.moduleTitle + p.title).toLowerCase().includes(query.value.trim().toLowerCase())))
const searchInput = ref(null)
const header = ref(null)
function openSearch() {
  query.value = ''
  searchOpen.value = true
}
function shortcut(event) {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k' && header.value?.offsetWidth) {
    event.preventDefault()
    openSearch()
  }
}
onMounted(() => window.addEventListener('keydown', shortcut))
onBeforeUnmount(() => window.removeEventListener('keydown', shortcut))
function go(page) { if (page) { router.push({name:page.id}); searchOpen.value = false } }
</script>
<template>
  <header ref="header" class="platform-header"><router-link class="platform-brand" :to="{name:'overview.cockpit'}">
    <el-icon><OfficeBuilding /></el-icon><span><b>{{ brand.company }}</b><small>{{ brand.platform }}</small></span></router-link>
    <nav aria-label="全局工具"><button class="global-search" title="搜索业务模块与页面" aria-label="全局搜索" @click="openSearch"><el-icon><Search /></el-icon><span>搜索工作台</span><kbd>⌘ / Ctrl K</kbd></button>
      <NotificationCenter />
      <button v-if="canUseAI" title="AI 工作区" aria-label="切换 AI 工作区" aria-controls="agent-panel" :aria-expanded="workspace.agentOpen"
        @click="workspace.agentOpen = !workspace.agentOpen"><el-icon><ChatDotRound /></el-icon><span class="ai-trigger-label">AI 工作区</span></button>
      <button title="切换主题" aria-label="切换主题" @click="workspace.theme(!workspace.dark)"><el-icon><component :is="workspace.dark ? Sunny : Moon" /></el-icon></button>
      <button title="用户设置" aria-label="用户设置" @click="settings = true"><el-icon><User /></el-icon></button>
    </nav>
  </header>
  <el-dialog v-model="searchOpen" title="全局搜索" @opened="searchInput?.focus()" width="min(540px, 95vw)">
    <el-input ref="searchInput" v-model="query" placeholder="搜索业务模块或功能" clearable @keydown.enter="go(results[0])" />
    <div class="search-results"><button v-for="page in results" :key="page.id" class="history-row" @click="go(page)">{{ page.title }}<small>{{ page.moduleTitle }}</small></button>
      <el-empty v-if="!results.length" description="未找到匹配的功能" /></div>
  </el-dialog>
  <el-dialog v-model="settings" title="用户设置" width="min(400px, 95vw)">
    <p>当前账号 · {{ currentUser?.username }}</p>
    <p>{{ currentUser?.display_name }} · {{ roleNames[currentUser?.role] }}</p>
    <el-button @click="settings=false;router.push({name:'account.password'})">修改登录密码</el-button>
    <el-button @click="signOut">退出登录</el-button>
    <el-form label-width="110px"><el-form-item label="深色主题"><el-switch :model-value="workspace.dark" @update:model-value="workspace.theme" /></el-form-item>
      <el-form-item label="紧凑导航"><el-switch v-model="workspace.compactNav" /></el-form-item><el-form-item v-if="canUseAI" label="展开 AI 工作区"><el-switch v-model="workspace.agentOpen" /></el-form-item></el-form>
  </el-dialog>
</template>
