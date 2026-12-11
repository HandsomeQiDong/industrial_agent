<script setup>
import { ref } from 'vue'
import axios from 'axios'
import '../assets/styles/sales-workspace.css'

const props = defineProps({ order: Object })
const emit = defineEmits(['close', 'saved'])
const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date())
const defaults = { order_id: '', customer: '', product: '', product_model: '', quantity: 1, unit: '台',
  unit_price: '', status: '待生产', order_date: today, due_date: '', actual_delivery_date: '', priority: 3, remark: '',
  owner_name: '', estimated_delivery_date: '' }
const form = ref(Object.fromEntries(Object.entries(defaults).map(([key, value]) => [key, props.order?.[key] ?? value])))
const busy = ref(false)
const error = ref('')
async function save() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  const body = { ...form.value }
  for (const key of ['unit_price','product_model','actual_delivery_date','remark','owner_name','estimated_delivery_date']) {
    if (body[key] === '') body[key] = null
  }
  try {
    if (props.order) await axios.put('/api/orders', { ...body, version: props.order.version })
    else await axios.post('/api/orders', body)
    emit('saved')
  } catch (cause) {
    error.value = cause.response?.data?.error || '保存失败，请检查连接并刷新订单'
  } finally { busy.value = false }
}
</script>
<template>
  <el-dialog class="crm-editor-dialog order-editor-dialog" :model-value="true" :title="order ? '编辑销售订单' : '新增销售订单'" width="min(800px, 95vw)" top="6vh"
    :before-close="() => { if (!busy) $emit('close') }">
    <form class="order-editor" @submit.prevent="save">
      <p class="crm-form-intro">维护订单与交付资料，带 <span class="required-mark" aria-hidden="true">*</span> 为必填项。</p>
      <div class="sales-form-scroll">
      <fieldset :disabled="busy"><legend>订单资料</legend>
      <label><span>订单号 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.order_id" required maxlength="50" :disabled="Boolean(order)" /></label>
      <label><span>客户 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.customer" required maxlength="200" /></label>
      <label><span>产品 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.product" required maxlength="100" /></label>
      <label>规格型号<input v-model="form.product_model" maxlength="100" /></label>
      <label><span>数量 <span class="required-mark" aria-hidden="true">*</span></span><input v-model.number="form.quantity" required type="number" min="1" max="2147483647" step="1" /></label>
      <label><span>单位 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.unit" required maxlength="20" /></label>
      <label>单价（元）<input :value="form.unit_price" @input="form.unit_price = $event.target.value"
        inputmode="decimal" pattern="[0-9]{1,12}(\.[0-9]{1,4})?" placeholder="留空表示未报价" /></label>
      <label><span>订单状态 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.status" required maxlength="50" list="sales-status-list" /></label>
      <datalist id="sales-status-list"><option v-for="s in ['待生产','生产中','待发运','已交付','已取消']" :key="s">{{ s }}</option></datalist>
      </fieldset>
      <fieldset :disabled="busy"><legend>交付与负责信息</legend>
      <label><span>下单日期 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.order_date" required type="date" /></label>
      <label><span>计划交付 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.due_date" required type="date" /></label>
      <label>实际交付<input v-model="form.actual_delivery_date" type="date" /></label>
      <label>销售负责人<input v-model="form.owner_name" maxlength="100" /></label>
      <label>预计交付<input v-model="form.estimated_delivery_date" type="date" /></label>
      <label><span>优先级 <span class="required-mark" aria-hidden="true">*</span></span><input v-model.number="form.priority" required type="number" min="1" max="5" step="1" /></label>
      <label class="wide">备注<textarea v-model="form.remark" rows="2" /></label>
      </fieldset>
      </div>
      <el-alert v-if="error" :title="error" type="error" :closable="false" role="alert" />
      <div class="sales-editor-actions"><el-button :disabled="busy" @click="$emit('close')">取消</el-button>
        <el-button type="primary" native-type="submit" :loading="busy">保存订单</el-button></div>
    </form>
  </el-dialog>
</template>
