<script setup>
import { computed, watch } from 'vue'
import { useResource } from '../../composables/useResource.js'
import { apiEnabled, plantApi } from '../../api/index.js'
import RequestState from '../../components/RequestState.vue'
import TrendPanel from '../../components/TrendPanel.vue'
const props = defineProps({ valves: Array, selected: String })
const emit = defineEmits(['select', 'diagnose'])
const online = computed(() => props.valves.filter(v => v.online))
const tag = computed(() => online.value.find(v => v.tag === props.selected)?.tag || online.value[0]?.tag)
const { data, error, loading, load } = useResource(plantApi.detail)
watch(tag, value => { if (value) { emit('select', value); load(value) } }, { immediate: true })
</script>
<template>
  <div class="view-heading"><h1>历史趋势</h1>
    <el-select :model-value="tag" :disabled="!online.length" filterable class="selector" aria-label="趋势阀门" @update:model-value="emit('select', $event)">
      <el-option v-for="v in online" :key="v.tag" :label="v.tag + ' · ' + v.name" :value="v.tag" />
    </el-select>
  </div>
  <el-empty v-if="!tag" :description="apiEnabled ? '暂无在线阀门' : '接入历史采样数据后显示指标趋势和寿命预测'" />
  <RequestState v-else :error="error" :loading="loading" @retry="load(tag)">
    <template v-if="data">
      <div class="panel"><div class="toolbar"><h3>{{ data.name }} · {{ data.health.grade }} {{ data.health.score }} 分</h3>
        <el-button @click="emit('diagnose', tag)">打开诊断</el-button></div>
        <p>{{ data.diagnosis.summary }}</p><small>{{ data.stages[0] }} 至 {{ data.stages.at(-1) }} · 共 {{ data.stage_count }} 期 · 剩余寿命 {{ data.rul.label }}</small>
      </div>
      <TrendPanel :key="tag" :detail="data" matrix />
    </template>
  </RequestState>
</template>
