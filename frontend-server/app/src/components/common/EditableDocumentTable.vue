<script setup>
import { nextTick, ref, toRaw, useId } from 'vue'
import IconButton from './IconButton.vue'
import { ArrowRight, CopyDocument, Delete, Plus } from '@element-plus/icons-vue'

const props = defineProps({
  rows: { type: Array, required: true }, columns: { type: Array, required: true },
  newRow: { type: Function, required: true }, disabled: Boolean, addAtTop:Boolean,
  minRows: { type: Number, default: 1 }, maxRows: { type: Number, default: 100 },
  label: { type: String, default: '产品明细' }, addLabel: { type: String, default: '添加产品' },
  detailStatus: Function, detailFilled: Function
  ,copyRow:Function,rowNoun:{type:String,default:'产品'},detailsLabel:{type:String,default:'技术规格'}
})
const emit = defineEmits(['update:rows'])
const root = ref(null), addButton = ref(null), expanded = ref(new Set())
const keys = new WeakMap()
const tableId = useId()
const editorSelector='td[data-column-key] input:not([readonly]):not([disabled]):not([type="hidden"]),td[data-column-key] [role="combobox"][tabindex="0"]:not([disabled]),td[data-column-key] select:not([disabled])'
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
  const controls = row?.querySelectorAll(editorSelector)
  const control = controls?.[Math.min(column, controls.length - 1)]
  if (props.addAtTop && control) {
    // Reveal only actual scrolling regions; scrollIntoView also moves overflow:hidden
    // dialog shells, which would displace the fixed header and footer.
    for (let parent = control.parentElement; parent && parent !== document.body; parent = parent.parentElement) {
      const style = getComputedStyle(parent), bounds = parent.getBoundingClientRect(), target = control.getBoundingClientRect()
      if (/auto|scroll/.test(style.overflowY) && parent.scrollHeight > parent.clientHeight) {
        if (target.bottom > bounds.bottom) parent.scrollTop += target.bottom - bounds.bottom + 4
        else if (target.top < bounds.top) parent.scrollTop += target.top - bounds.top - 4
      }
      if (/auto|scroll/.test(style.overflowX) && parent.scrollWidth > parent.clientWidth) {
        if (target.right > bounds.right) parent.scrollLeft += target.right - bounds.right + 4
        else if (target.left < bounds.left) parent.scrollLeft += target.left - bounds.left - 4
      }
    }
    control.focus({preventScroll:true})
  } else control?.focus()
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
  rows.splice(index + 1, 0, props.copyRow ? props.copyRow(toRaw(rows[index])) : structuredClone(toRaw(rows[index])))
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
  if (event.isComposing || props.disabled || event.defaultPrevented || !event.target.matches('input,select,[role=combobox]')) return
  if (event.key !== 'Enter' && !(event.altKey && ['ArrowUp', 'ArrowDown'].includes(event.key))) return
  // Open choice lists own their selection and navigation keys.
  if (event.target.getAttribute('aria-expanded') === 'true') return
  event.preventDefault()
  const controls = [...event.currentTarget.querySelectorAll(editorSelector)]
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
function captureKeydown(event,index) {
  if(event.altKey && ['ArrowUp','ArrowDown'].includes(event.key) && event.target.matches('input,select,[role=combobox]') && event.target.getAttribute('aria-expanded')!=='true') {
    keydown(event,index)
    event.stopPropagation()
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
  <div ref="root" class="editable-document-table" :class="{'document-table-top-add':addAtTop}">
    <div v-if="addAtTop" class="document-table-toolbar">
      <slot name="heading"/>
      <div class="document-table-tools"><slot name="tools"/>
        <button ref="addButton" type="button" class="document-add-button" :disabled="disabled || rows.length>=maxRows" @click="add"><el-icon aria-hidden="true"><Plus/></el-icon>{{rows.length>=maxRows?'最多 '+maxRows+' 行'+rowNoun:addLabel}}</button>
      </div>
    </div>
    <div class="document-table-scroll" tabindex="0" :aria-label="label + '，可横向滚动'">
      <table :aria-label="label">
        <colgroup><col style="width:48px" /><col v-for="column in columns" :key="column.key" :style="{width:column.width+'px'}" /><col style="width:84px" /></colgroup>
        <thead><tr><th scope="col">序号</th><th v-for="column in columns" :key="column.key" scope="col" :class="{'numeric-cell':column.numeric}">{{column.label}}<span v-if="column.required" class="required-mark" aria-hidden="true"> *</span></th><th scope="col">操作</th></tr></thead>
        <tbody>
          <template v-for="(row,index) in rows" :key="rowKey(row)">
            <tr class="editable-line-row" :data-line-key="rowKey(row)" @keydown="keydown($event,index)" @keydown.capture="captureKeydown($event,index)">
              <td class="line-number">{{index+1}}</td>
              <td v-for="column in columns" :key="column.key" :data-column-key="column.key" :class="{'numeric-cell':column.numeric}">
                <div class="document-cell-content">
                  <el-tooltip v-if="column.expand && $slots.details" :content="detailsLabel+'：'+(detailStatus?.(row)||'展开编辑')" placement="top"><button type="button" class="line-icon line-expand" :class="{'has-details':detailFilled?.(row)}" :aria-label="(expanded.has(rowKey(row))?'收起':'展开')+rowNoun+' '+(index+1)+' '+detailsLabel+'，'+(detailStatus?.(row)||'')" :aria-expanded="expanded.has(rowKey(row))" :aria-controls="rowKey(row)+'-details'" :disabled="disabled" @click="toggle(row)"><el-icon :class="{'is-expanded':expanded.has(rowKey(row))}" aria-hidden="true"><ArrowRight /></el-icon></button></el-tooltip>
                  <div class="document-cell-editor">
                    <slot :name="'cell-'+column.key" :row="row" :index="index" :disabled="disabled" :column="column">
                      <span v-if="column.readonly" class="line-amount">{{row[column.key] ?? '—'}}</span>
                      <input v-else v-model="row[column.key]" :type="column.type || 'text'" :required="column.required" :min="column.min" :max="column.max" :step="column.step" :maxlength="column.maxlength" :inputmode="column.inputmode" :disabled="disabled" :aria-label="column.label+' '+(index+1)" autocomplete="off" />
                    </slot>
                  </div>

                </div>
              </td>
              <td><div class="line-actions">
                <IconButton :label="'复制'+rowNoun+' '+(index+1)" :disabled="disabled || rows.length >= maxRows" @click="copy(index)"><el-icon aria-hidden="true"><CopyDocument /></el-icon></IconButton>
                <IconButton :label="'移除'+rowNoun+' '+(index+1)" danger :disabled="disabled || rows.length <= minRows" @click="remove(index)"><el-icon aria-hidden="true"><Delete /></el-icon></IconButton>
              </div></td>
            </tr>
            <tr v-if="$slots.details && expanded.has(rowKey(row))" class="line-details" @keydown="detailKeydown"><td :colspan="columns.length+2"><section :id="rowKey(row)+'-details'" :aria-label="rowNoun+' '+(index+1)+' '+detailsLabel"><slot name="details" :row="row" :index="index" :disabled="disabled" /></section></td></tr>
          </template>
        </tbody>
      </table>
    </div>
    <button v-if="!addAtTop" ref="addButton" type="button" class="document-add-line" :disabled="disabled || rows.length >= maxRows" @click="add"><el-icon aria-hidden="true"><Plus /></el-icon>{{rows.length >= maxRows ? '最多 '+maxRows+' 行'+rowNoun : addLabel}}</button>
  </div>
</template>

<style scoped>
.document-table-toolbar{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-bottom:14px}
.document-table-tools{display:flex;align-items:center;gap:8px;margin-left:auto}
button.document-add-button{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:32px;padding:5px 12px;background:var(--surface);border:1px solid var(--accent);border-radius:5px;font:inherit;font-size:13px;font-weight:500;line-height:20px;color:var(--accent);cursor:pointer}
button.document-add-button:hover:not(:disabled){background:var(--nav-selected)}
button.document-add-button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
button.document-add-button:disabled{opacity:.45;cursor:not-allowed}
.editable-document-table.document-table-top-add{border:0}
.editable-document-table { min-width: 0; border-block: 1px solid var(--edge); }
.document-table-scroll { overflow: auto; max-height: min(46dvh, 480px); scrollbar-width: thin; }
table { width: 100%; min-width: 1060px; border-collapse: separate; border-spacing: 0; table-layout: fixed; font-size: 13px; }
th { position: sticky; top: 0; z-index: 2; height: 32px; padding: 3px 6px; background: var(--canvas); color: var(--muted); text-align: left; font-size: 12px; font-weight: 550; border-bottom: 1px solid var(--edge); }
.editable-line-row { height: var(--document-row,44px); }
td { padding: 3px 6px; vertical-align: middle; }
.editable-line-row:hover td { background: var(--hover); }
.line-number { color: var(--muted); font-variant-numeric: tabular-nums; }
.document-cell-content { display: flex; align-items: center; gap: 4px; min-width: 0; }
.document-cell-editor { flex: 1; min-width: 0; }
.document-cell-editor > input { width: 100%; min-width: 0; min-height: var(--document-cell,32px); height: var(--document-cell,32px); padding: 2px 6px; border: 1px solid transparent; border-radius: 4px; background: transparent; color: var(--text); font: inherit; }
.numeric-cell, .numeric-cell :deep(input) { text-align: right; font-variant-numeric: tabular-nums; }
.document-cell-editor :deep(.el-input__wrapper), .document-cell-editor :deep(.el-select__wrapper) { height:var(--document-cell,32px);min-height:var(--document-cell,32px);background:transparent;box-shadow:none;border:1px solid transparent;padding:2px 6px; }
.document-cell-editor :deep(.el-input__inner) { border:0;background:transparent;height:22px;min-height:0;padding:0;font-size:13px; }
.document-cell-editor :deep(.el-input__wrapper:hover), .document-cell-editor :deep(.el-select__wrapper:hover), .document-cell-editor > input:hover { background:var(--hover);border-color:var(--edge); }
.document-cell-editor :deep(.el-input__wrapper.is-focus), .document-cell-editor :deep(.el-select__wrapper.is-focused), .document-cell-editor > input:focus-visible { border-color:var(--accent);outline:1px solid var(--accent);outline-offset:-1px;box-shadow:none; }
.document-cell-editor :deep(.el-input__inner:focus-visible) { outline:0; }
.line-expand.has-details { color:var(--accent); }
.line-amount { display: block; padding-inline: 4px; font-weight: 550; font-variant-numeric: tabular-nums; }
.line-actions { display: flex; gap: 4px; align-items: center; }
button.line-icon { display: inline-flex; align-items: center; justify-content: center; width: 26px; height: 26px; flex: 0 0 26px; border: 0; border-radius: 4px; padding: 0; background: transparent; color: var(--muted); }
.line-icon .el-icon { font-size: 16px; }
button.line-icon:hover:not(:disabled) { color: var(--accent); background: var(--soft); }
button.line-icon:disabled, .document-add-line:disabled { opacity: .45; cursor: not-allowed; }
button.line-expand { width: 22px; flex-basis: 22px; }
.line-expand .is-expanded { transform: rotate(90deg); }
.editable-line-row td { border-bottom: 1px solid var(--edge); }
.line-details td { padding: 10px 12px; border-bottom: 1px solid var(--edge); background: var(--canvas); }
.document-add-line { display: flex; justify-content: center; align-items: center; gap: 6px; width: 100%; min-height: 28px; padding: 3px; color: var(--accent); background: transparent; border: 0; font: inherit; }
.document-add-line:hover:not(:disabled) { background: var(--hover); }
.required-mark { color: var(--danger); }
</style>
