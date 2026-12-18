<script setup>
defineProps({ loop: { type: Object, required: true }, width: Number })
</script>
<template>
  <g class="process-loop">
    <rect x="12" :y="loop.band[0]" :width="width - 24" :height="loop.band[1] - loop.band[0]" rx="12" class="loop-bg" />
    <text x="32" :y="loop.band[0] + 30" class="loop-heading">{{ loop.name }}</text>
    <text :x="width - 38" :y="loop.band[0] + 30" text-anchor="end">{{ loop.medium }} · {{ loop.valves.length }} 台</text>
    <path :d="'M40 ' + loop.line_y + ' H' + (width - 40)" :stroke="loop.color" stroke-width="6" />
    <path v-for="n in 10" :key="n" :d="'M' + (n * 143) + ' ' + (loop.line_y - 7) + ' l10 7 -10 7'" fill="none" :stroke="loop.color" stroke-width="3" />
    <text x="36" :y="loop.line_y - 18">{{ loop.inlet }}</text>
    <text :x="width - 36" :y="loop.line_y - 18" text-anchor="end">{{ loop.outlet }}</text>
    <g v-for="item in loop.equipment" :key="item.label" :transform="'translate(' + item.x + ' ' + item.y + ')'" text-anchor="middle">
      <g v-if="item.type === 'pump'" class="equipment">
        <circle r="25" /><path d="M-8 -12 L12 0 -8 12 Z" />
      </g>
      <g v-else class="equipment">
        <rect :x="-item.w / 2" :width="item.w" :height="item.h" rx="15" />
        <ellipse v-if="item.type === 'vessel'" :rx="item.w / 2" ry="13" />
        <path v-if="item.type === 'exchanger'" d="M-56 85 l28 -34 28 34 28 -34 28 34" fill="none" />
      </g>
      <text :y="(item.h || 25) + 21">{{ item.label }} · {{ item.note }}</text>
    </g>
    <g v-for="tap in loop.taps" :key="tap.tag" :transform="'translate(' + tap.x + ' ' + tap.y + ')'" text-anchor="middle">
      <path :d="'M0 18 V' + (loop.line_y - tap.y)" class="instrument" />
      <rect x="-38" y="-21" width="76" height="40" rx="9" class="instrument" />
      <text y="-4" font-size="12">{{ tap.tag }}</text><text y="12" font-size="12">{{ tap.value }} {{ tap.unit }}</text>
    </g>
  </g>
</template>
