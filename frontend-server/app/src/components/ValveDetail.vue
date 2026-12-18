<script setup>
import { computed, ref, watch } from 'vue'
import { plantApi } from '../api/index.js'
import { useResource } from '../composables/useResource.js'
import { number } from '../utils/display.js'
import RequestState from './RequestState.vue'
import DiagnosisSummary from './DiagnosisSummary.vue'
import MetricTable from './MetricTable.vue'
import TrendPanel from './TrendPanel.vue'
import TrendChart from './TrendChart.vue'
import AdvicePanel from './AdvicePanel.vue'
import AskPanel from './AskPanel.vue'
const props = defineProps({ tag: String })
defineEmits(['locate'])
const tab = ref('diagnosis')
const { data, loading, error, load } = useResource(plantApi.detail)
watch(() => props.tag, tag => { tab.value = 'diagnosis'; load(tag) }, { immediate: true })
const states = computed(() => [...(data.value?.diagnosis.states || [])].sort((a,b) => (b.severity ?? -1) - (a.severity ?? -1)))
</script>
<template>
  <RequestState :loading="loading" :error="error" @retry="load(tag)">
    <template v-if="data">
      <div class="toolbar"><div><h2>{{ data.name }}</h2><small>{{ data.loop_name }} · {{ data.location }} · {{ data.kind }} · {{ data.spec }}</small></div>
        <el-button @click="$emit('locate', tag)">流程图定位</el-button></div>
      <p>{{ data.health.grade }} · {{ data.health.score }} 分　剩余寿命 {{ data.rul.label }}</p>
      <el-tabs v-model="tab">
        <el-tab-pane label="AI 诊断" name="diagnosis"><DiagnosisSummary :detail="data" /></el-tab-pane>
        <el-tab-pane label="健康指标" name="metrics" lazy><MetricTable :rows="states" /><TrendPanel :detail="data" matrix /></el-tab-pane>
        <el-tab-pane label="趋势预测" name="trend" lazy><TrendPanel :detail="data" /></el-tab-pane>
        <el-tab-pane label="剩余寿命" name="rul" lazy>
          <div class="reading-grid">
            <div><small>预计剩余寿命</small><b>{{ data.rul.label }}</b></div><div><small>置信度</small><b>{{ data.rul.confidence }}</b></div>
            <div><small>退化指数 D</small><b>{{ number(data.rul.degrade, 3) }}</b></div><div><small>退化速率 / 月</small><b>{{ number(data.rul.slope, 4) }}</b></div>
            <div><small>拟合 R²</small><b>{{ number(data.rul.r2, 3) }}</b></div><div><small>历史阶段</small><b>{{ data.stage_count }} 期</b></div>
          </div>
          <p>{{ data.rul.note }}</p><TrendChart label="退化指数" :values="data.rul.series" :stages="data.stages" :rule="{warn: 0.35, alarm: 0.60}" large degradation />
          <h3>检修窗口</h3><p>{{ data.advice.at(-1)?.action || data.rul.label }}</p>
        </el-tab-pane>
        <el-tab-pane label="维护建议" name="advice" lazy><AdvicePanel :detail="data" /></el-tab-pane>
        <el-tab-pane label="AI 追问" name="ask" lazy><AskPanel :tag="tag" :suggestions="data.suggestions" /></el-tab-pane>
      </el-tabs>
    </template>
  </RequestState>
</template>
