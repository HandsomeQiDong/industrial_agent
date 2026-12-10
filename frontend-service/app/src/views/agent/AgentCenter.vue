<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useAgent } from '../../stores/agent.js'
import { useWorkspace } from '../../stores/workspace.js'
import { agentAdapter } from '../../agent/adapter.js'
import DshWorkspaceLink from '../../components/agent/DshWorkspaceLink.vue'
const agent = useAgent()
const workspace = useWorkspace()
const route = useRoute()
const records = computed(() => agent.sessions.filter(s => s.messages.length))
function activate(id) { agent.activeId = id; workspace.agentOpen = true }
</script>
<template>
  <div class="view-heading"><h1>{{ route.meta.title }}</h1><el-button v-if="agentAdapter" @click="workspace.agentOpen = true">展开 AI 工作区</el-button></div>
  <section v-if="!agentAdapter" class="panel">
    <p>在 DSH 原生工作区使用{{ route.meta.title }}。</p>
    <DshWorkspaceLink />
  </section>
  <section v-else class="panel">
    <template v-if="route.name === 'agent.history'">
      <button v-for="s in agent.sessions" :key="s.id" class="history-row" @click="activate(s.id)">{{ s.title }}<small>{{ s.messages.length }} 条消息</small></button>
    </template>
    <template v-else-if="route.name === 'agent.tools'">
      <el-table :data="agent.sessions.flatMap(s => s.tools.map(tool => ({...tool, session:s.title})))" empty-text="暂无工具调用记录">
        <el-table-column prop="session" label="会话" /><el-table-column prop="name" label="工具" /><el-table-column prop="status" label="状态" /></el-table>
    </template>
    <template v-else-if="route.name === 'agent.tasks'">
      <el-table :data="records" empty-text="暂无任务记录"><el-table-column prop="title" label="会话" /><el-table-column prop="status" label="执行状态" /></el-table>
    </template>
    <div v-else><h2>{{ agent.current.title }}</h2><p>在 AI 工作区编写业务问题，或新建独立会话。</p>
      <el-button type="primary" @click="agent.create(); workspace.agentOpen = true">新建会话</el-button></div>
  </section>
</template>
