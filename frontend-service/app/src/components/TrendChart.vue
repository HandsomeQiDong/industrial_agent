<script setup>
import { computed } from 'vue'
import { useChart } from '../composables/useChart.js'
import { use } from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, MarkLineComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { project, thresholdLines } from '../utils/trend.js'
import { number } from '../utils/display.js'

use([LineChart, GridComponent, TooltipComponent, MarkLineComponent, CanvasRenderer])
const props = defineProps({ values: Array, stages: Array, rule: Object, large: Boolean, degradation: Boolean, label: String, unit: String })
const fit = computed(() => project(props.values, props.degradation ? 12 : 8, props.degradation))
const root = useChart(p => {
  const trend = fit.value
  const axis = [...props.stages]
  const series = [{
    name: props.unit && props.unit !== '-' ? '历史实测（' + props.unit + '）' : '历史实测', type: 'line', data: props.values, symbolSize: 4, showSymbol: props.large,
    lineStyle: { width: 2 }, itemStyle: { color: p.accent },
    markLine: { symbol: 'none', label: { show: props.large, formatter: '{b}', position: 'insideEndTop' },
      data: thresholdLines(props.rule, p) }
  }]
  if (trend) {
    const { anchor, future } = trend
    const length = anchor + 1 + future.length
    while (axis.length < length) axis.push('外推 +' + (axis.length - anchor))
    const prefix = Array(anchor).fill(null)
    series.push({ name: '线性外推', type: 'line', showSymbol: false, itemStyle: { color: p.info },
      lineStyle: { type: 'dashed' }, data: [...prefix, props.values[anchor], ...future.map(p => p.mid)] })
    if (props.large) {
      // 对带宽与下界做同向堆叠，即使原始序列跨零也能正确绘制区间。
      const common = { type: 'line', stack: 'interval', stackStrategy: 'all', symbol: 'none',
        silent: true, lineStyle: { opacity: 0 }, tooltip: { show: false } }
      series.push({ ...common, data: [...prefix, props.values[anchor], ...future.map(p => p.low)] },
        { ...common, areaStyle: { color: p.info, opacity: .18 }, data: [...prefix, 0, ...future.map(p => p.high - p.low)] })
    }
  }
  return {
    grid: { left: 10, top: props.large ? 34 : 22, right: 18, bottom: 10, containLabel: true },
    xAxis: { type: 'category', data: axis, boundaryGap: false, axisLabel: { show: props.large, formatter: s => s.length > 14 ? s.slice(0, 13) + '…' : s } },
    yAxis: { type: 'value', name: props.large && props.unit !== '-' ? props.unit : '', scale: true, splitNumber: props.large ? 5 : 2 },
    series }
})
</script>
<template>
  <div ref="root" class="chart" :class="{large}" role="img" :aria-label="label"></div>
  <p v-if="!values.some(Number.isFinite)" class="muted">暂无有效读数</p>
  <p v-else-if="large" class="muted">{{ fit ? '斜率 ' + number(fit.slope, 4) + ' / 月 · R² ' + number(fit.r2, 3) + ' · 下一期 ' + number(fit.future[0].mid) + ' · 阴影为 95% 预测区间' : '有效读数少于三期，无法外推' }}</p>
</template>
