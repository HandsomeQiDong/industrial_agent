<script setup>
import { computed } from 'vue'
import { apiEnabled } from '../../api/index.js'
import { agentAdapter } from '../../agent/adapter.js'
const services = computed(() => [
  {name:'node-dev', role:'Vue 前端工作台', state:'当前页面已加载'},
  {name:'python-dev', role:'制造业务、MCP 与工业算法', state:'制造业务待接入'},
  {name:'DSH', role:'智能体任务与工具调用', state:agentAdapter.value ? '已配置适配器' : '已配置原生 Web 入口'},
  {name:'PostgreSQL', role:'由后端管理的业务数据库', state:'连接状态由后端提供'},
  {name:'设备诊断 API', role:'在役控制阀专业功能', state:apiEnabled ? '接口已启用，连通性以页面响应为准' : '接口未启用'}
])
</script>
<template><h1>服务连接状态</h1><div class="panel"><el-table :data="services">
  <el-table-column prop="name" label="服务" /><el-table-column prop="role" label="职责" min-width="150" />
  <el-table-column prop="state" label="状态" min-width="180" /></el-table></div></template>
