<script setup>
import { reactive, ref } from 'vue'
import ProcessLoop from '../../components/ProcessLoop.vue'
import ValveNode from '../../components/ValveNode.vue'
const props = defineProps({ scene: Object, faceplate: Boolean })
const emit = defineEmits(['select', 'update:faceplate'])
const svg = ref(null)
const riskOnly = ref(false)
const view = reactive({ x: 0, y: 0, scale: 1 })
let drag = null
let moved = false
function reset() { Object.assign(view, { x: 0, y: 0, scale: 1 }) }
function point(event) {
  return new DOMPoint(event.clientX, event.clientY).matrixTransform(svg.value.getScreenCTM().inverse())
}
function zoom(factor, event) {
  const center = event ? point(event) : { x: props.scene.canvas.width / 2, y: props.scene.canvas.height / 2 }
  const scale = Math.min(4, Math.max(0.4, view.scale * factor))
  view.x = center.x - (center.x - view.x) * scale / view.scale
  view.y = center.y - (center.y - view.y) * scale / view.scale
  view.scale = scale
}
function start(event) {
  if (event.button !== 0 || !event.isPrimary) return
  moved = false
  drag = { start: point(event), id: event.pointerId, x: view.x, y: view.y }
}
function move(event) {
  if (!drag || drag.id !== event.pointerId) return
  const current = point(event)
  const dx = current.x - drag.start.x
  const dy = current.y - drag.start.y
  if (!moved && Math.hypot(dx, dy) < 5) return
  moved = true
  svg.value.setPointerCapture(event.pointerId)
  view.x = drag.x + dx
  view.y = drag.y + dy
}
function focus(valve) {
  // 从报警或诊断定位到正常阀门时，临时解除会隐藏该阀门的筛选。
  if (!valve.alarm_count) riskOnly.value = false
  view.scale = 1.6
  view.x = props.scene.canvas.width / 2 - valve.x * view.scale
  view.y = props.scene.canvas.height / 2 - valve.y * view.scale
}
defineExpose({ focus })
</script>
<template>
  <section class="panel flow-panel">
    <div class="toolbar"><h2>工艺流程图</h2><div class="actions">
      <el-checkbox :model-value="faceplate" @update:model-value="emit('update:faceplate', $event)">控制分组</el-checkbox>
      <el-checkbox v-model="riskOnly">仅风险阀</el-checkbox>
      <el-button-group>
        <el-button aria-label="缩小" @click="zoom(1/1.2)">−</el-button>
        <el-button title="复位" @click="reset">{{ Math.round(view.scale * 100) }}%</el-button>
        <el-button aria-label="放大" @click="zoom(1.2)">＋</el-button>
      </el-button-group>
    </div></div>
    <svg ref="svg" class="plant-canvas" :viewBox="'0 0 ' + scene.canvas.width + ' ' + scene.canvas.height" aria-label="装置工艺流程图"
      @wheel.prevent="zoom($event.deltaY < 0 ? 1.12 : 1/1.12, $event)" @dblclick="reset" @pointerdown="start" @pointermove="move"
      @pointerup="drag = null" @pointercancel="drag = null" @pointerleave="!moved && (drag = null)"
      @click.capture="moved && $event.stopPropagation()">
      <g :transform="'translate(' + view.x + ' ' + view.y + ') scale(' + view.scale + ')'">
        <ProcessLoop v-for="loop in scene.loops" :key="loop.id" :loop="loop" :width="scene.canvas.width" />
        <ValveNode v-for="valve in scene.valves" v-show="!riskOnly || valve.alarm_count" :key="valve.tag"
          :valve="valve" :faceplate="faceplate" @select="emit('select', $event)" />
      </g>
    </svg>
    <footer>滚轮缩放 · 拖动平移 · 双击复位 · 选择阀门查看诊断</footer>
  </section>
</template>
