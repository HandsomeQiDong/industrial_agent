<script setup>
import { computed, ref } from 'vue'
import TrendChart from './TrendChart.vue'
const props = defineProps({ detail: Object, matrix: Boolean })
const selected = ref(props.detail.indicators[0]?.key)
const indicator = computed(() => props.detail.indicators.find(item => item.key === selected.value))
const rules = computed(() => Object.fromEntries(props.detail.diagnosis.states.map(s => [s.key, s])))
</script>
<template>
  <p v-if="detail.stages.length" class="muted">历史阶段 · {{ detail.stages[0] }} 至 {{ detail.stages.at(-1) }}</p>
  <div class="chart-legend" aria-label="趋势图例">
    <span>历史实测</span><span>线性外推</span><span>关注阈值</span><span>报警阈值</span><span>健康基准</span>
  </div>
  <template v-if="matrix">
    <div class="toolbar"><h3>全指标趋势矩阵</h3><small>实线为实测，蓝色虚线为未来六期外推</small></div>
    <div class="chart-grid">
      <article v-for="i in detail.indicators" :key="i.key" class="panel">
        <h3>{{ i.key }} · {{ i.name }}</h3>
        <small>{{ rules[i.key]?.display || '—' }} · 严重度 {{ rules[i.key]?.severity ?? '—' }}</small>
        <TrendChart :values="i.series" :stages="detail.stages" :rule="rules[i.key]" :label="i.name" :unit="i.unit" />
      </article>
    </div>
  </template>
  <template v-else>
    <el-select v-model="selected" aria-label="预测指标" class="selector">
      <el-option v-for="i in detail.indicators" :key="i.key" :value="i.key" :label="i.key + ' · ' + i.name" />
    </el-select>
    <TrendChart v-if="indicator" :values="indicator.series" :stages="detail.stages" :rule="rules[selected]" :label="indicator.name" :unit="indicator.unit" large />
  </template>
</template>
