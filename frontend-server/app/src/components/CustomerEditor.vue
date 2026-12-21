<script setup>
import {vFieldFeedback} from '../utils/fieldFeedback.js'
import {currentUser} from '../stores/auth.js'
import AutoNumberField from './AutoNumberField.vue'
import { ref,computed } from 'vue'
import {useSalesFlow} from '../composables/useSalesFlow.js'
const {data:settings}=useSalesFlow('settings',()=>({}))
const choices=computed(()=>({industry:settings.value?.industries,source:settings.value?.sources,owner_name:settings.value?.owners}))
import baseAxios from 'axios'
import {useNumberReservation} from '../composables/useNumberReservation.js'
import { customerGroups, customerStatuses } from '../config/customers.js'
import EditorDraftNotice from './EditorDraftNotice.vue'
import { useEditProtection } from '../composables/useEditProtection.js'
const props = defineProps({ customer: Object, focusField:String })
function focusRequestedField(){if(props.focusField){const field=document.getElementById('customer-'+props.focusField);field?.scrollIntoView({block:'center'});field?.focus({preventScroll:true})}}
const emit = defineEmits(['close', 'saved'])
const numbering=useNumberReservation('customers',Boolean(props.customer),()=>emit('close'))
const axios=numbering.client(baseAxios)
const fields = customerGroups.flatMap(group => group.fields).filter(field => !field.auto)
const form = ref(Object.fromEntries(fields.map(f => [f.key, props.customer?.[f.key] ?? (f.key === 'status' ? '潜在客户' : f.key==='owner_name'&&currentUser.value?.sales_job ? currentUser.value.username : '')])))
const busy = ref(false)
const error = ref('')
const guard = useEditProtection({numbering, key: 'customer:' + (props.customer?.customer_id || 'new'), version: props.customer?.version || '',
  state: () => form.value, restore: saved => { form.value = { ...form.value, ...Object.fromEntries(fields.filter(field => field.key in saved).map(field => [field.key, saved[field.key]])) } }, busy, close: () => emit('close') })
async function save() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const body = { ...form.value }
    if (props.customer) {
      await axios.put('/api/customers', { ...body, customer_id: props.customer.customer_id, version: props.customer.version })
    } else await axios.post('/api/customers', body)
    guard.markSaved()
    emit('saved')
  } catch (cause) {
    error.value = cause.response?.data?.error || '保存失败，请检查网络连接'
  } finally { busy.value = false }
}
</script>
<template>
  <el-dialog v-if="numbering.ready.value" class="crm-editor-dialog" :model-value="true" :title="customer ? '编辑客户' : '新增客户'" width="min(800px, 95vw)" top="6vh"
    :before-close="guard.requestClose" @opened="focusRequestedField">
    <form v-field-feedback class="customer-editor" @submit.prevent="save">
      <EditorDraftNotice :guard="guard" />
      <p class="crm-form-intro">填写客户资料，带 <span class="required-mark" aria-hidden="true">*</span> 为必填项。</p>
      <p v-if="settings?.has_sales_member===false" class="crm-form-intro">尚未分配销售岗位，请管理员在订单跟踪的销售规则中分配团队。</p>
      <div class="customer-form-scroll">
        <fieldset v-for="group in customerGroups" :key="group.title" :disabled="busy">
          <legend>{{ group.title }}</legend>
          <template v-for="field in group.fields" :key="field.key">
          <AutoNumberField v-if="field.auto" :label="field.label" :value="customer?.[field.key]" />
          <label v-else :for="'customer-' + field.key" :class="{wide: field.type === 'textarea'}">
            <span>{{ field.label }}<span v-if="field.required" class="required-mark" aria-hidden="true"> *</span></span>
            <select v-if="field.type === 'status'" :id="'customer-' + field.key" aria-label="客户阶段" v-model="form[field.key]">
              <option v-for="status in customerStatuses" :key="status">{{ status }}</option>
            </select>
            <select v-else-if="choices[field.key]?.length" :id="'customer-'+field.key" v-model="form[field.key]">
              <option value="">请选择</option><option v-for="s in new Set([...choices[field.key],form[field.key]].filter(Boolean))" :key="s" :value="s">{{s}}</option>
            </select>
            <textarea v-else-if="field.type === 'textarea'" :id="'customer-' + field.key" v-model="form[field.key]" rows="2" />
            <input v-else :readonly="field.key==='credit_limit'&&!!currentUser?.sales_job" :id="'customer-' + field.key" v-model="form[field.key]" :type="field.type === 'number' ? 'number' : field.type === 'money' ? 'text' : field.type || 'text'"
              :required="field.required" :maxlength="field.max" :min="field.type === 'number' ? 0 : undefined"
              :max="field.type === 'number' ? 2147483647 : undefined" :step="field.type === 'number' ? 1 : undefined"
              :inputmode="field.type === 'money' ? 'decimal' : undefined" />
            <el-button v-if="field.key==='shipping_address'&&form.billing_address" text type="primary" @click.prevent="form.shipping_address=form.billing_address">同账单地址</el-button>
            <el-button v-if="field.key==='billing_address'&&form.shipping_address" text type="primary" @click.prevent="form.billing_address=form.shipping_address">同收货地址</el-button>
          </label>
          </template>
        </fieldset>
      </div>
      <el-alert v-if="error" :title="error" type="error" :closable="false" role="alert" />
      <div class="customer-form-actions"><el-button :disabled="busy" @click="guard.requestClose">取消</el-button>
        <el-button type="primary" native-type="submit" :loading="busy">保存客户</el-button></div>
    </form>
  </el-dialog>
</template>
