<script setup>
import { computed, onMounted } from 'vue'
import { plantApi } from '../api/index.js'
import { useResource } from '../composables/useResource.js'
import { number, levelColor } from '../utils/display.js'
import MetricTable from './MetricTable.vue'
const props = defineProps({ detail: Object })
const { data, loading, error, load } = useResource(plantApi.diagnose)
onMounted(() => load(props.detail.tag))
const readings = computed(() => {
  const p = props.detail.process
  return [['阀位 PV', number(p.pv) + ' %'], ['给定 SV', number(p.sv) + ' %'], ['定位器输出 MV', number(p.mv, 1) + ' %'],
    ['气源压力', number(p.pressure, 1) + ' kPa'], ['流量', number(p.flow, 1) + ' ' + (p.flow_unit || 'm³/h')], ['样本时间', p.sampled_at || '—']]
})
</script>
<template>
  <div class="diagnosis-summary">
    <div class="score" :style="{color: levelColor[detail.health.level]}"><strong>{{ detail.health.score }}</strong>{{ detail.health.grade }} · 健康评分</div>
    <div><small>{{ data ? data.model : '规则诊断' }}</small><h2>{{ data?.headline || detail.diagnosis.headline }}</h2><p>{{ detail.diagnosis.summary }}</p></div>
  </div>
  <div class="reading-grid"><div v-for="[name,value] in readings" :key="name"><small>{{ name }}</small><b>{{ value }}</b></div></div>
  <h3>现象与可能成因</h3>
  <p v-if="loading" class="muted">正在生成大模型诊断…</p>
  <el-alert v-if="error" type="warning" :closable="false" :title="'大模型诊断失败 · ' + error"><el-button size="small" @click="load(detail.tag)">重试</el-button></el-alert>
  <template v-if="data"><p v-for="(f,i) in data.findings" :key="i"><b>{{ f.phenomenon }}</b><br>{{ f.cause }}</p></template>
  <ul v-else><li v-for="c in detail.diagnosis.causes" :key="c">{{ c }}</li></ul>
  <h3>部件健康分解</h3>
  <div v-for="c in detail.diagnosis.components" :key="c.name" class="component-health">
    <span>{{ c.name }}</span><el-progress :percentage="c.health" :color="levelColor[c.level]" />
  </div>
  <h3>关键指标证据</h3><MetricTable :rows="detail.diagnosis.evidence.slice(0,5)" compact />
</template>
