<script setup>
import { onMounted } from 'vue'
import { plantApi } from '../api/index.js'
import { useResource } from '../composables/useResource.js'
const props = defineProps({ detail: Object })
const { data, loading, error, load } = useResource(plantApi.advice)
// 无越限指标时，后端只提供常规维护与检修窗口，无需调用大模型。
onMounted(() => { if (props.detail.advice.some(item => item.key)) load(props.detail.tag) })
</script>
<template>
  <p class="muted">{{ loading ? '正在生成针对性维护建议…' : data ? '模型 ' + data.model + ' · 已更新匹配指标的动作' : '规则维护建议' }}</p>
  <el-alert v-if="error" :title="'当前显示规则建议 · ' + error" type="warning" :closable="false"><el-button size="small" @click="load(detail.tag)">重试</el-button></el-alert>
  <el-table :data="detail.advice" stripe>
    <el-table-column prop="priority" label="优先级" width="84" />
    <el-table-column prop="component" label="部件" /><el-table-column prop="indicator" label="指标" />
    <el-table-column label="处置动作" min-width="200"><template #default="{ row }">{{ data?.actions?.[row.key] || row.action }}</template></el-table-column>
    <el-table-column prop="reason" label="依据" min-width="150" />
  </el-table>
</template>
