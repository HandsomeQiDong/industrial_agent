<script setup>
import { ref } from 'vue'
const props=defineProps({ active: Boolean, initialRatio:{type:Number,default:40}, detailOnly:Boolean })
const root = ref(null), ratio = ref(props.initialRatio)
function resize(value) { ratio.value = Math.max(36, Math.min(52, value)) }
function drag(event) {
  if (!event.currentTarget.hasPointerCapture(event.pointerId)) return
  const bounds = root.value.getBoundingClientRect()
  resize((event.clientX - bounds.left) / bounds.width * 100)
}
</script>
<template>
  <div ref="root" class="split-pane">
    <div class="split-pane-layout" :class="{ 'has-detail': active && !detailOnly }" :style="{ '--split-ratio': ratio + '%' }">
      <div v-show="!active || !detailOnly" class="split-primary"><slot /></div>
      <template v-if="active">
        <div v-if="!detailOnly" class="split-handle" role="separator" tabindex="0" aria-label="调整列表与详情宽度" aria-orientation="vertical" :aria-valuenow="ratio" :aria-valuemin="36" :aria-valuemax="52"
          @pointerdown.prevent="$event.currentTarget.setPointerCapture($event.pointerId)" @pointermove="drag" @pointerup="$event.currentTarget.releasePointerCapture($event.pointerId)"
          @keydown.left.prevent="resize(ratio - 2)" @keydown.right.prevent="resize(ratio + 2)" @keydown.home.prevent="resize(36)" @keydown.end.prevent="resize(52)" />
        <div class="split-detail" :class="{expanded:detailOnly}"><slot name="detail" /></div>
      </template>
    </div>
  </div>
</template>
<style scoped>
.split-pane { container-type:inline-size; min-width:0; }
.split-pane-layout { display:grid; grid-template-columns:minmax(0,1fr); align-items:start; }
.split-primary, .split-detail { min-width:0; }
.split-detail { margin-top:var(--workspace-spacing, var(--s4)); }
.split-detail.expanded { margin:0; }
.split-handle { display:none; }
@container (min-width:1180px) {
  .has-detail { grid-template-columns:minmax(0,var(--split-ratio)) var(--workspace-spacing, var(--s4)) minmax(0,1fr); }
  .split-handle { display:block; align-self:stretch; cursor:col-resize; touch-action:none; position:relative; }
  .split-handle::after { content:''; position:absolute; top:min(50%, 30vh); left:50%; transform:translate(-50%,-50%); width:3px; height:36px; border-radius:2px; background:var(--edge); }
  .split-handle:hover, .split-handle:focus-visible { background:var(--nav-selected); }
  .split-handle:hover::after, .split-handle:focus-visible::after { background:var(--accent); }
  .split-detail { margin:0; }
}
</style>
