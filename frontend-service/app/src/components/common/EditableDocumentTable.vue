<script setup>
import { nextTick, ref, toRaw, useId } from 'vue'
import { ArrowRight, CopyDocument, Delete, Plus } from '@element-plus/icons-vue'

const props = defineProps({
  rows: { type: Array, required: true }, columns: { type: Array, required: true },
  newRow: { type: Function, required: true }, disabled: Boolean,
  minRows: { type: Number, default: 1 }, maxRows: { type: Number, default: 100 },
  label: { type: String, default: '产品明细' }, addLabel: { type: String, default: '添加产品' },
  detailStatus: Function
})
const emit = defineEmits(['update:rows'])
const root = ref(null), addButton = ref(null), expanded = ref(new Set())
const keys = new WeakMap()
const tableId = useId()
let serial = 0
function rowKey(row) { if (!keys.has(row)) keys.set(row, tableId + '-line-' + ++serial); return keys.get(row) }
function toggle(row) {
  const next = new Set(expanded.value), key = rowKey(row)
  if (next.has(key)) next.delete(key); else next.add(key)
  expanded.value = next
}
async function focusRow(index, column = 0) {
  await nextTick()
  const row = root.value?.querySelectorAll('.editable-line-row')[index]
  const controls = row?.querySelectorAll('td[data-column-key] input:not([readonly]):not([disabled]):not([type="hidden"]), td[data-column-key] select:not([disabled])')
  controls?.[Math.min(column, controls.length - 1)]?.focus()
}
async function add() {
  if (props.disabled || props.rows.length >= props.maxRows) return
  const index = props.rows.length
  emit('update:rows', [...props.rows, props.newRow()])
  await focusRow(index)
}
async function copy(index) {
  if (props.disabled || props.rows.length >= props.maxRows) return
  const rows = [...props.rows]
  rows.splice(index + 1, 0, structuredClone(toRaw(rows[index])))
  emit('update:rows', rows)
  await focusRow(index + 1)
}
async function remove(index) {
  if (props.disabled || props.rows.length <= props.minRows) return
  const key = rowKey(props.rows[index])
  expanded.value.delete(key)
  emit('update:rows', props.rows.filter((_, i) => i !== index))
  await focusRow(Math.min(index, props.rows.length - 2))
}
function keydown(event, index) {
  if (event.isComposing || props.disabled || !event.target.matches('input,select')) return
  if (event.key !== 'Enter' && !(event.altKey && ['ArrowUp', 'ArrowDown'].includes(event.key))) return
  // Autocomplete owns Enter while a product choice is open.
  if (event.key === 'Enter' && event.target.getAttribute('aria-expanded') === 'true') return
  event.preventDefault()
  const controls = [...event.currentTarget.querySelectorAll('td[data-column-key] input:not([readonly]):not([disabled]):not([type="hidden"]), td[data-column-key] select:not([disabled])')]
  const column = controls.indexOf(event.target)
  if (column < 0) return
  if (event.altKey) {
    const next = index + (event.key === 'ArrowUp' ? -1 : 1)
    if (next >= 0 && next < props.rows.length) focusRow(next, column)
  } else {
    const next = column + (event.shiftKey ? -1 : 1)
    if (controls[next]) controls[next].focus()
    else if (next >= controls.length && index + 1 < props.rows.length) focusRow(index + 1)
    else if (next < 0 && index > 0) focusRow(index - 1, controls.length - 1)
    else addButton.value?.focus()
  }
}
function detailKeydown(event) {
  if (event.key !== 'Enter' || event.isComposing || event.target.matches('textarea,button')) return
  const controls = [...event.currentTarget.querySelectorAll('input:not([disabled]),select:not([disabled]),textarea:not([disabled])')]
  const index = controls.indexOf(event.target)
  if (index < 0) return
  event.preventDefault()
  controls[index + (event.shiftKey ? -1 : 1)]?.focus()
}
</script>

<template>
  <div ref="root" class="editable-document-table">
    <div class="document-table-scroll" tabindex="0" :aria-label="label + '，可横向滚动'">
      <table :aria-label="label">
        <colgroup><col style="width:48px" /><col v-for="column in columns" :key="column.key" :style="{width:column.width+'px'}" /><col style="width:84px" /></colgroup>
        <thead><tr><th scope="col">序号</th><th v-for="column in columns" :key="column.key" scope="col" :class="{'numeric-cell':column.numeric}">{{column.label}}<span v-if="column.required" class="required-mark" aria-hidden="true"> *</span></th><th scope="col">操作</th></tr></thead>
        <tbody>
          <template v-for="(row,index) in rows" :key="rowKey(row)">
            <tr class="editable-line-row" :data-line-key="rowKey(row)" @keydown="keydown($event,index)">
              <td class="line-number">{{index+1}}</td>
              <td v-for="column in columns" :key="column.key" :data-column-key="column.key" :class="{'numeric-cell':column.numeric}">
                <div class="document-cell-content">
                  <button v-if="column.expand && $slots.details" type="button" class="line-icon line-expand" :aria-label="(expanded.has(rowKey(row))?'收起':'展开')+'产品 '+(index+1)+' 技术规格'" :aria-expanded="expanded.has(rowKey(row))" :aria-controls="rowKey(row)+'-details'" :disabled="disabled" @click="toggle(row)"><el-icon :class="{'is-expanded':expanded.has(rowKey(row))}" aria-hidden="true"><ArrowRight /></el-icon></button>
                  <div class="document-cell-editor">
                    <slot :name="'cell-'+column.key" :row="row" :index="index" :disabled="disabled" :column="column">
                      <span v-if="column.readonly" class="line-amount">{{row[column.key] ?? '—'}}</span>
                      <input v-else v-model="row[column.key]" :type="column.type || 'text'" :required="column.required" :min="column.min" :max="column.max" :step="column.step" :maxlength="column.maxlength" :inputmode="column.inputmode" :disabled="disabled" :aria-label="column.label+' '+(index+1)" autocomplete="off" />
                    </slot>
                  </div>
                  <button v-if="column.expand && detailStatus && !expanded.has(rowKey(row))" type="button" class="line-detail-indicator" :disabled="disabled" :aria-label="'编辑产品 '+(index+1)+' 技术规格：'+detailStatus(row)" @click="toggle(row)">{{detailStatus(row)}}</button>
                </div>
              </td>
              <td><div class="line-actions">
                <el-tooltip content="复制产品" placement="top"><button type="button" class="line-icon" :aria-label="'复制产品 '+(index+1)" :disabled="disabled || rows.length >= maxRows" @click="copy(index)"><el-icon aria-hidden="true"><CopyDocument /></el-icon></button></el-tooltip>
                <el-tooltip :content="rows.length <= minRows ? '至少保留一项产品' : '移除产品'" placement="top"><span><button type="button" class="line-icon line-delete" :aria-label="'移除产品 '+(index+1)" :disabled="disabled || rows.length <= minRows" @click="remove(index)"><el-icon aria-hidden="true"><Delete /></el-icon></button></span></el-tooltip>
              </div></td>
            </tr>
            <tr v-if="$slots.details && expanded.has(rowKey(row))" class="line-details" @keydown="detailKeydown"><td :colspan="columns.length+2"><section :id="rowKey(row)+'-details'" :aria-label="'产品 '+(index+1)+' 技术规格'"><slot name="details" :row="row" :index="index" :disabled="disabled" /></section></td></tr>
          </template>
        </tbody>
      </table>
    </div>
    <button ref="addButton" type="button" class="document-add-line" :disabled="disabled || rows.length >= maxRows" @click="add"><el-icon aria-hidden="true"><Plus /></el-icon>{{rows.length >= maxRows ? '最多 '+maxRows+' 项产品' : addLabel}}</button>
  </div>
</template>

<style scoped>
.editable-document-table { min-width: 0; border-block: 1px solid var(--edge); }
.document-table-scroll { overflow: auto; max-height: min(46dvh, 480px); scrollbar-width: thin; }
table { width: 100%; min-width: 1120px; border-collapse: separate; border-spacing: 0; table-layout: fixed; font-size: 13px; }
th { position: sticky; top: 0; z-index: 2; height: 36px; padding: 6px 8px; background: var(--canvas); color: var(--muted); text-align: left; font-size: 12px; font-weight: 550; border-bottom: 1px solid var(--edge); }
.editable-line-row { height: 44px; }
td { padding: 5px 8px; vertical-align: middle; }
.editable-line-row:hover td { background: var(--hover); }
.line-number { color: var(--muted); font-variant-numeric: tabular-nums; }
.document-cell-content { display: flex; align-items: center; gap: 4px; min-width: 0; }
.document-cell-editor { flex: 1; min-width: 0; }
.document-cell-editor > input { width: 100%; min-width: 0; min-height: 32px; height: 32px; padding: 4px 8px; border: 1px solid var(--edge); border-radius: 4px; background: var(--surface); color: var(--text); font: inherit; }
.numeric-cell, .numeric-cell :deep(input) { text-align: right; font-variant-numeric: tabular-nums; }
.line-amount { display: block; padding-inline: 4px; font-weight: 550; font-variant-numeric: tabular-nums; }
.line-actions { display: flex; gap: 4px; align-items: center; }
button.line-icon { display: inline-flex; align-items: center; justify-content: center; width: 30px; height: 30px; flex: 0 0 30px; border: 0; border-radius: 4px; padding: 0; background: transparent; color: var(--muted); }
.line-icon .el-icon { font-size: 16px; }
button.line-icon:hover:not(:disabled) { color: var(--accent); background: var(--soft); }
button.line-delete:hover:not(:disabled) { color: var(--danger); background: color-mix(in srgb, var(--danger) 8%, var(--surface)); }
button.line-icon:disabled, .document-add-line:disabled { opacity: .45; cursor: not-allowed; }
button.line-expand { width: 22px; flex-basis: 22px; }
.line-expand .is-expanded { transform: rotate(90deg); }
.editable-line-row td { border-bottom: 1px solid var(--edge); }
.line-detail-indicator { color: var(--muted); background: transparent; border: 0; padding: 0; font-size: 11px; white-space: nowrap; }
.line-detail-indicator:hover { color: var(--accent); }
.line-details td { padding: 12px 16px; border-bottom: 1px solid var(--edge); background: var(--canvas); }
.document-add-line { display: flex; justify-content: center; align-items: center; gap: 6px; width: 100%; min-height: 36px; padding: 6px; color: var(--accent); background: transparent; border: 0; font: inherit; }
.document-add-line:hover:not(:disabled) { background: var(--hover); }
.required-mark { color: var(--danger); }
</style>
