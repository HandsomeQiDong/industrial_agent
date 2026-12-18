<script setup>
import { computed, ref } from 'vue'
import { Download, Refresh } from '@element-plus/icons-vue'

const props = defineProps({
  kind: { type: String, default: 'refresh' },
  action: { type: Function, required: true },
  loading: Boolean,
  disabled: Boolean
})
const pending = ref(false)
const busy = computed(() => props.loading || pending.value)
const label = computed(() => props.kind === 'export' ? '导出数据' : '刷新数据')
async function run() {
  if (props.disabled || busy.value) return
  pending.value = true
  try { await props.action() } finally { pending.value = false }
}
</script>

<template>
  <el-tooltip :content="label" placement="top" :show-after="250">
    <span class="data-action-trigger">
      <button type="button" class="data-action-button" :aria-label="label" :aria-busy="busy"
        :disabled="disabled || busy" @click="run">
        <el-icon :size="16" :class="{ 'data-action-spinning': kind === 'refresh' && busy }" aria-hidden="true">
          <component :is="kind === 'export' ? Download : Refresh" />
        </el-icon>
      </button>
    </span>
  </el-tooltip>
</template>

<style scoped>
.data-action-trigger { display: inline-flex; flex: 0 0 32px; width: 32px; height: 32px; vertical-align: middle; }
button.data-action-button { display: inline-flex; align-items: center; justify-content: center; flex: 0 0 32px; width: 32px; min-width: 32px; height: 32px; min-height: 32px; padding: 0; margin: 0; border: 1px solid var(--edge); border-radius: 4px; background: var(--surface); color: var(--muted); cursor: pointer; transition: background-color .15s ease; }
button.data-action-button:hover:not(:disabled) { background: var(--hover); color: var(--text); }
button.data-action-button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
button.data-action-button:disabled { cursor: not-allowed; opacity: .6; }
.data-action-button .el-icon { flex: 0 0 16px; width: 16px; height: 16px; font-size: 16px; }
.data-action-spinning { animation: data-action-spin 1s linear infinite; }
@keyframes data-action-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .data-action-spinning { animation: none; } button.data-action-button { transition: none; } }
</style>
