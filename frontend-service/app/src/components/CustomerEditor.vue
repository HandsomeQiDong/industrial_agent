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
  <el-dialog class="crm-editor-dialog" :model-value="true" :title="customer ? '编辑客户' : '新增客户'" width="min(800px, 95vw)" top="6vh"
    :before-close="() => { if (!busy) $emit('close') }">
    <form class="customer-editor" @submit.prevent="save">
      <p class="crm-form-intro">填写客户资料，带 <span class="required-mark" aria-hidden="true">*</span> 为必填项。</p>
      <div class="customer-form-scroll">
        <fieldset v-for="group in customerGroups" :key="group.title" :disabled="busy">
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
      <el-alert v-if="error" :title="error" type="error" :closable="false" role="alert" />
      <div class="customer-form-actions"><el-button :disabled="busy" @click="$emit('close')">取消</el-button>
        <el-button type="primary" native-type="submit" :loading="busy">保存客户</el-button></div>
    </form>
  </el-dialog>
</template>
