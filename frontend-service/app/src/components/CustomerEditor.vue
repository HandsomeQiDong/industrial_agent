<script setup>
import { ref } from 'vue'
import axios from 'axios'
import { customerGroups, customerStatuses } from '../config/customers.js'
const props = defineProps({ customer: Object })
const emit = defineEmits(['close', 'saved'])
const fields = customerGroups.flatMap(group => group.fields)
const form = ref(Object.fromEntries(fields.map(f => [f.key, props.customer?.[f.key] ?? (f.key === 'status' ? '潜在客户' : '')])))
const busy = ref(false)
const error = ref('')
async function save() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const body = { ...form.value }
    if (props.customer) {
      await axios.put('/api/customers', { ...body, customer_id: props.customer.customer_id, version: props.customer.version })
    } else await axios.post('/api/customers', body)
    emit('saved')
  } catch (cause) {
    error.value = cause.response?.data?.error || '保存失败，请检查网络连接'
  } finally { busy.value = false }
}
</script>
<template>
  <el-dialog :model-value="true" :title="customer ? '编辑客户' : '新增客户'" width="min(760px, 95vw)"
    :before-close="() => { if (!busy) $emit('close') }">
    <form class="customer-editor" @submit.prevent="save">
      <div class="customer-form-scroll">
        <fieldset v-for="group in customerGroups" :key="group.title">
          <legend>{{ group.title }}</legend>
          <label v-for="field in group.fields" :key="field.key" :for="'customer-' + field.key" :class="{wide: field.type === 'textarea'}">
            <span>{{ field.label }}<span v-if="field.required" class="required-mark" aria-hidden="true"> *</span></span>
            <select v-if="field.type === 'status'" :id="'customer-' + field.key" aria-label="客户阶段" v-model="form[field.key]">
              <option v-for="status in customerStatuses" :key="status">{{ status }}</option>
            </select>
            <textarea v-else-if="field.type === 'textarea'" :id="'customer-' + field.key" v-model="form[field.key]" rows="2" />
            <input v-else :id="'customer-' + field.key" v-model="form[field.key]" :type="field.type === 'number' ? 'number' : field.type === 'money' ? 'text' : field.type || 'text'"
              :required="field.required" :maxlength="field.max" :min="field.type === 'number' ? 0 : undefined"
              :max="field.type === 'number' ? 2147483647 : undefined" :step="field.type === 'number' ? 1 : undefined"
              :inputmode="field.type === 'money' ? 'decimal' : undefined" />
          </label>
        </fieldset>
      </div>
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <div class="customer-form-actions"><el-button :disabled="busy" @click="$emit('close')">取消</el-button>
        <el-button type="primary" native-type="submit" :loading="busy">保存客户</el-button></div>
    </form>
  </el-dialog>
</template>
<style scoped>
.customer-form-scroll { max-height: 60vh; overflow: auto; padding: 2px; }
fieldset { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 12px; border: 0; padding: 12px 0 20px; margin: 0; }
legend { font-weight: 650; padding: 0; }
label { display: grid; gap: 5px; }
.required-mark { color: var(--danger); }
input, textarea, select { width: 100%; box-sizing: border-box; padding: 8px; color: var(--text); background: var(--surface); border: 1px solid var(--edge); border-radius: 4px; font: inherit; min-width: 0; }
.wide { grid-column: 1 / -1; }
.customer-form-actions { display: flex; justify-content: flex-end; margin-top: 16px; }
@media(max-width: 540px) { fieldset { grid-template-columns: 1fr; } }
</style>
