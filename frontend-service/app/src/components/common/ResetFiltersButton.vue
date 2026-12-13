<script setup>
import { ref } from 'vue'
import { Close, Filter } from '@element-plus/icons-vue'

const props = defineProps({ active: Boolean, disabled: Boolean, action: { type: Function, required: true } })
const pending = ref(false)
async function reset() {
  if (!props.active || props.disabled || pending.value) return
  pending.value = true
  try { await props.action() } finally { pending.value = false }
}
</script>

<template>
  <button type="button" class="reset-filter-button" aria-label="重置筛选" :disabled="!active || disabled || pending" :aria-busy="pending" @click="reset">
    <span class="reset-filter-icon" aria-hidden="true"><Filter /><Close /></span>
    <span>重置筛选</span>
  </button>
</template>

<style scoped>
button.reset-filter-button { display: inline-flex; flex: 0 0 auto; align-items: center; justify-content: center; gap: 6px; height: 32px; min-height: 32px; padding: 0 8px; margin: 0; border: 0; border-radius: 4px; background: transparent; box-shadow: none; color: var(--muted); font: 400 13px/20px var(--font-ui); white-space: nowrap; cursor: pointer; }
button.reset-filter-button:hover:not(:disabled) { background: var(--hover); color: var(--text); }
button.reset-filter-button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
button.reset-filter-button:disabled { opacity: .45; cursor: not-allowed; }
.reset-filter-icon { display: grid; flex: 0 0 16px; width: 16px; height: 16px; }
.reset-filter-icon > svg:first-child { grid-area: 1 / 1; width: 15px; height: 15px; align-self: start; justify-self: start; fill: currentColor; }
.reset-filter-icon > svg:last-child { grid-area: 1 / 1; width: 8px; height: 8px; align-self: end; justify-self: end; fill: currentColor; }
</style>
