<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
const props = defineProps({ alarms: Array })
defineEmits(['select'])
const index = ref(0)
const paused = ref(window.matchMedia('(prefers-reduced-motion: reduce)').matches)
const hovered = ref(false)
const focused = ref(false)
const current = computed(() => props.alarms[index.value % props.alarms.length])
let timer
function advance(step) {
  const count = props.alarms.length
  if (count) index.value = (index.value + step + count) % count
}
onMounted(() => {
  timer = setInterval(() => {
    if (!paused.value && !hovered.value && !focused.value) advance(1)
  }, 5000)
})
onBeforeUnmount(() => clearInterval(timer))
</script>
<template>
  <section class="alarm-strip" aria-label="当前越限报警" @mouseenter="hovered = true" @mouseleave="hovered = false"
    @focusin="focused = true" @focusout="focused = false">
    <b>越限报警</b>
    <div class="alarm-track">
      <button v-if="current" @click="$emit('select', current.tag)">{{ current.tag }} · {{ current.text }}</button>
      <span v-else>当前无越限报警</span>
    </div>
    <div v-if="alarms.length > 1" class="ticker-controls">
      <button aria-label="上一条报警" @click="advance(-1)">‹</button>
      <span>{{ index % alarms.length + 1 }} / {{ alarms.length }}</span>
      <button aria-label="下一条报警" @click="advance(1)">›</button>
      <button @click="paused = !paused">{{ paused ? '轮播' : '暂停' }}</button>
    </div>
  </section>
</template>
