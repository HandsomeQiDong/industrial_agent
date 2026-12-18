<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { Plus } from '@element-plus/icons-vue'
import { canWrite } from '../../stores/auth.js'
defineProps({ label: { type: String, default: '新增记录' }, disabled: Boolean })
defineEmits(['create'])
const button = ref(null)

function shortcut(event) {
  if (event.key !== 'Insert' || !event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
      event.repeat || event.isComposing || event.defaultPrevented) return
  const row = button.value
  if (!row || row.disabled || !row.getClientRects().length) return
  // 独立单据会保留隐藏的列表，编辑器、筛选浮层与 AI 工作区也有各自的键盘操作。
  const target = event.target
  if (!(target instanceof Element)) return
  if (target !== document.body && !row.closest('.crm-register')?.contains(target)) return
  if (target.isContentEditable || target.closest('input, textarea, select, [role="dialog"], [role="combobox"]')) return
  if ([...document.querySelectorAll('.el-overlay, [aria-modal="true"]')].some(el => el.getClientRects().length)) return
  event.preventDefault()
  row.click()
}
onMounted(() => window.addEventListener('keydown', shortcut))
onBeforeUnmount(() => window.removeEventListener('keydown', shortcut))
</script>
<template>
  <button v-if="canWrite" ref="button" type="button" class="add-record-row" :disabled="disabled"
    aria-keyshortcuts="Alt+Insert" :title="label + '（Alt + Insert）'" @click="$emit('create')">
    <el-icon aria-hidden="true"><Plus /></el-icon>{{ label }}
  </button>
</template>
<style scoped>
.add-record-row {
  position:sticky;
  bottom:0;
  z-index:3;
  display:flex;
  align-items:center;
  justify-content:center;
  gap:var(--s2);
  width:100%;
  min-height:max(40px, var(--table-row-height));
  padding:var(--s2);
  border:0;
  border-radius:0;
  box-shadow:0 -1px var(--edge);
  background:var(--surface);
  color:var(--muted);
  font:inherit;
  cursor:pointer;
}
.add-record-row:enabled:is(:hover,:focus-visible) { color:var(--accent); background:var(--nav-selected); }
.add-record-row:focus-visible { outline:2px solid var(--accent); outline-offset:-2px; }
.add-record-row:disabled { cursor:not-allowed; color:var(--el-disabled-text-color); }
@media (pointer:coarse) { .add-record-row { min-height:44px; } }
</style>
