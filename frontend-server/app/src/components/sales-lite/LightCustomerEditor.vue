<script setup>
import { ref } from 'vue'
import { createLightCustomer, updateLightCustomer } from '../../api/salesLite.js'
import { useEditProtection } from '../../composables/useEditProtection.js'
import { useNumberReservation } from '../../composables/useNumberReservation.js'
import { customerGroups } from '../../config/customers.js'
import { canSell } from '../../stores/auth.js'
import { vFieldFeedback } from '../../utils/fieldFeedback.js'
import { salesLiteWriteHeaders } from '../../utils/salesLite.js'
import AutoNumberField from '../AutoNumberField.vue'
import EditorDraftNotice from '../EditorDraftNotice.vue'

const props = defineProps({ customer: Object, focusField: { type: String, default: 'customer_name' } })
const emit = defineEmits(['close', 'saved'])
const original = props.customer
const close = () => emit('close')
const numbering = useNumberReservation('customers', Boolean(original), close, { headers: salesLiteWriteHeaders() })
const keys = ['customer_name', 'contact_name', 'phone', 'email', 'address', 'shipping_address', 'payment_terms', 'remark']
const fields = customerGroups.flatMap(group => group.fields).filter(field => keys.includes(field.key))
// Only restore and submit fields that this form actually displays.
const project = source => Object.fromEntries(keys.map(key => [key, source?.[key] ?? '']))
const form = ref(project(original))
const busy = ref(false)
const error = ref('')
const guard = useEditProtection({
  key: 'sales-lite:customer:' + (original?.customer_id || 'new'),
  version: original?.version, numbering, busy, close,
  state: () => form.value,
  restore: saved => { form.value = project(saved) }
})

function focusInput() {
  document.getElementById('lite-customer-' + props.focusField)?.focus()
}

async function save() {
  if (!canSell.value || busy.value || !numbering.ready.value) return
  busy.value = true
  error.value = ''
  try {
    const body = project(form.value)
    const { data } = original
      ? await updateLightCustomer({ ...body, customer_id: original.customer_id, version: original.version })
      : await createLightCustomer(body, { headers: { 'X-Number-Reservation': numbering.snapshot().token } })
    guard.markSaved()
    emit('saved', data.customer_id)
  } catch (cause) {
    error.value = cause.response?.data?.error || '客户保存失败，请检查网络连接后重试'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <el-dialog v-if="numbering.ready.value" class="crm-editor-dialog" :model-value="true"
    :title="original ? '编辑客户' : '新增客户'" width="min(720px, 95vw)" top="6vh"
    :before-close="guard.requestClose" @opened="focusInput">
    <form v-field-feedback @submit.prevent="save">
      <EditorDraftNotice :guard="guard" />
      <p class="crm-form-intro">带 <span class="required-mark" aria-hidden="true">*</span> 为必填项。</p>
      <div class="customer-form-scroll">
        <fieldset :disabled="busy || !canSell">
          <legend>客户资料</legend>
          <AutoNumberField label="客户编号" :value="original?.customer_code" />
          <label v-for="field in fields" :key="field.key" :for="'lite-customer-' + field.key"
            :class="{ wide: field.type === 'textarea' || field.key === 'payment_terms' }">
            <span>{{ field.label }}<span v-if="field.required" class="required-mark" aria-hidden="true"> *</span></span>
            <textarea v-if="field.type === 'textarea'" :id="'lite-customer-' + field.key" v-model="form[field.key]" rows="2" />
            <input v-else :id="'lite-customer-' + field.key" v-model="form[field.key]" :type="field.type || 'text'"
              :required="field.required" :maxlength="field.max" />
          </label>
        </fieldset>
      </div>
      <el-alert v-if="error" type="error" :title="error" :closable="false" role="alert" />
      <div class="customer-form-actions">
        <el-button :disabled="busy" @click="guard.requestClose">取消</el-button>
        <el-button v-if="canSell" type="primary" native-type="submit" :loading="busy">保存客户</el-button>
      </div>
    </form>
  </el-dialog>
</template>
