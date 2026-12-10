import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { init } from 'echarts/core'
import { useWorkspace } from '../stores/workspace.js'

// Canvas 无法直接使用 CSS 自定义属性；在主题切换后读取最终颜色。
function readPalette() {
  const css = getComputedStyle(document.documentElement)
  const token = key => css.getPropertyValue('--' + key).trim()
  return Object.fromEntries(['text','muted','surface','edge','soft','accent','info','success','warning','danger','plot-muted','font-ui'].map(key => [key, token(key)]))
}
export function useChart(build) {
  const root = ref(null)
  const workspace = useWorkspace()
  const palette = ref(null)
  const options = computed(() => {
    const p = palette.value
    if (!p) return null
    const base = { animation:false, textStyle:{fontFamily:p['font-ui'], color:p.text, fontSize:12},
      tooltip:{trigger:'axis', renderMode:'richText', confine:true, backgroundColor:p.surface, borderColor:p.edge, borderWidth:1, textStyle:{color:p.text}} }
    const axis = {axisLabel:{color:p.muted}, axisTick:{show:false}, axisLine:{lineStyle:{color:p.edge}}}
    const result = build(p)
    return { ...base, ...result, xAxis:{...axis, ...result.xAxis, axisLabel:{...axis.axisLabel,...result.xAxis.axisLabel}},
      yAxis:{...axis, splitLine:{lineStyle:{color:p.edge,type:'dashed'}}, ...result.yAxis, axisLabel:{...axis.axisLabel,...result.yAxis.axisLabel}} }
  })
  let chart, observer
  function resize() {
    if (!options.value || !root.value?.clientWidth || !root.value.clientHeight) return
    if (!chart) {
      chart = init(root.value)
      chart.setOption(options.value)
    } else chart.resize()
  }
  watch(options, value => {
    if (chart && value) chart.setOption(value, {notMerge:true})
    else resize()
  }, {flush:'post'})
  watch(() => workspace.dark, () => { palette.value = readPalette() }, {flush:'post'})
  onMounted(() => {
    palette.value = readPalette()
    observer = new ResizeObserver(resize)
    observer.observe(root.value)
    resize()
  })
  onBeforeUnmount(() => { observer?.disconnect(); chart?.dispose() })
  return root
}
