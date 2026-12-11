<script setup>
import { use } from 'echarts/core'
import { LineChart, BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { useChart } from '../../composables/useChart.js'
import { productionTrend } from '../../config/preview.js'
use([LineChart, BarChart, GridComponent, TooltipComponent, CanvasRenderer])
const props = defineProps({ kind: String, range: String, distribution: Array })
const root = useChart(p => {
  if (props.kind === 'status') {
    const distribution = props.distribution
    return { grid:{left:60,right:44,top:16,bottom:32},
      xAxis:{type:'value', name:'笔', minInterval:1, splitNumber:3, splitLine:{lineStyle:{color:p.edge,type:'dashed'}}},
      yAxis:{type:'category',inverse:true,data:distribution.map(d => d.name),splitLine:{show:false},axisLine:{show:false}},
      series:[{type:'bar',name:'订单数（笔）',barMaxWidth:18,label:{show:true,position:'right',color:p.text},
        data:distribution.map((d,i) => ({value:d.value,itemStyle:{color:[p['plot-muted'],p.accent,p.info][i % 3],borderRadius:[0,3,3,0]}}))}] }
  }
  const trend = productionTrend[props.range] || productionTrend.week
  return { grid:{left:44,right:16,top:26,bottom:28},
    xAxis:{type:'category',data:trend.labels,boundaryGap:false},
    yAxis:{type:'value',name:'件',splitNumber:3},
    series:[{type:'line',name:'产量（件）',data:trend.values,symbolSize:5,lineStyle:{width:2.5},itemStyle:{color:p.accent},areaStyle:{color:p.accent,opacity:.07}}] }
})
</script>
<template><div ref="root" class="operations-chart" role="img" :aria-label="kind === 'status' ? '待交付订单按数据库状态统计，单位笔' : '示例数据，非实时生产数据：' + (range === 'month' ? '按周统计的月产量' : '按日统计的周产量') + '，单位件'" /></template>
