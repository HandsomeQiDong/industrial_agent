<script setup>
import { ref } from 'vue'
defineProps({ active: Boolean })
const root = ref(null), ratio = ref(40)
function resize(value) { ratio.value = Math.max(36, Math.min(52, value)) }
function drag(event) {
  if (!event.currentTarget.hasPointerCapture(event.pointerId)) return
  const bounds = root.value.getBoundingClientRect()
  resize((event.clientX - bounds.left) / bounds.width * 100)
}
</script>
<template>
  <div ref="root" class="split-pane">
    <div class="split-pane-layout" :class="{ 'has-detail': active }" :style="{ '--split-ratio': ratio + '%' }">
      <div class="split-primary"><slot /></div>
      <template v-if="active">
        <div class="split-handle" role="separator" tabindex="0" aria-label="调整列表与详情宽度" aria-orientation="vertical" :aria-valuenow="ratio" :aria-valuemin="36" :aria-valuemax="52"
          @pointerdown.prevent="$event.currentTarget.setPointerCapture($event.pointerId)" @pointermove="drag" @pointerup="$event.currentTarget.releasePointerCapture($event.pointerId)"
          @keydown.left.prevent="resize(ratio - 2)" @keydown.right.prevent="resize(ratio + 2)" @keydown.home.prevent="resize(36)" @keydown.end.prevent="resize(52)" />
        <div class="split-detail"><slot name="detail" /></div>
      </template>
    </div>
  </div>
</template>
<style scoped>
.split-pane { container-type:inline-size; min-width:0; }
.split-pane-layout { display:grid; grid-template-columns:minmax(0,1fr); align-items:start; }
.split-primary, .split-detail { min-width:0; }
.split-detail { border-top:1px solid var(--edge); padding-top:var(--s4); margin-top:var(--s4); }
.split-handle { display:none; }
@container (min-width:1180px) {
  .has-detail { grid-template-columns:minmax(0,var(--split-ratio)) 9px minmax(0,1fr); }
  .split-handle { display:block; align-self:stretch; cursor:col-resize; touch-action:none; position:relative; }
  .split-handle::after { content:''; position:absolute; inset:0 auto 0 4px; width:1px; background:var(--edge); }
  .split-handle:hover, .split-handle:focus-visible { background:var(--nav-selected); }
  .split-detail { border:0; padding:0 0 0 var(--s3); margin:0; }
  .split-primary { padding-right:var(--s3); }
}
</style>
