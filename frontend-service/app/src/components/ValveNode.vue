<script setup>
import { computed } from 'vue'
import { levelColor, number } from '../utils/display.js'
const props = defineProps({ valve: Object, faceplate: Boolean })
defineEmits(['select'])
const readings = computed(() => {
  const p = props.valve.process
  return ['pv', 'sv', 'mv'].map(key => key.toUpperCase() + ' ' + number(p[key], 1) + '%')
})
</script>
<template>
  <g class="valve-node" text-anchor="middle" tabindex="0" role="button" :aria-label="valve.tag + ' ' + valve.name"
    :transform="'translate(' + valve.x + ' ' + valve.y + ')'" :style="{color: levelColor[valve.health.level]}"
    @click="$emit('select', valve.tag)" @keydown.enter.stop="$emit('select', valve.tag)" @keydown.space.prevent="$emit('select', valve.tag)">
    <title>{{ valve.tag }} · {{ valve.name }} · {{ valve.health.grade }} {{ number(valve.health.score, 1) }} 分
{{ valve.kind }} · {{ readings.join(' / ') }}
压力 {{ number(valve.process.pressure, 1) }} kPa · 流量 {{ number(valve.process.flow, 1) }} {{ valve.process.flow_unit || 'm³/h' }}
{{ valve.headline }}</title>
    <rect x="-62" y="-62" width="124" height="104" fill="transparent" />
    <path d="M-22 -13 L22 13 V-13 L-22 13 Z M0 0 V-32" fill="var(--surface)" stroke="currentColor" stroke-width="4" />
    <circle cy="-40" r="11" fill="currentColor" />
    <text x="20" y="-30" fill="currentColor" v-if="valve.alarm_count">▲ {{ valve.alarm_count }}</text>
    <text y="33" class="valve-tag">{{ valve.tag }}</text>
    <g v-if="faceplate">
      <rect x="-87" y="41" width="174" height="78" rx="8" class="instrument" />
      <text y="59" fill="currentColor">{{ valve.health.grade }} · {{ number(valve.health.score, 1) }}</text>
      <text y="79" font-size="12">{{ readings.slice(0,2).join(' / ') }}</text>
      <text y="96" font-size="12">{{ readings[2] }} · {{ number(valve.process.pressure, 1) }} kPa</text>
      <text y="111" font-size="11">流量 {{ number(valve.process.flow, 1) }} {{ valve.process.flow_unit || 'm³/h' }}</text>
    </g>
  </g>
</template>
