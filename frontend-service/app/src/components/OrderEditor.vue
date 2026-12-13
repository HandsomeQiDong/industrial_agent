<script setup>
import AutoNumberField from './AutoNumberField.vue'
import { ref, watch } from 'vue'
import axios from 'axios'
import CustomerPicker from './CustomerPicker.vue'
import ProductPicker from './ProductPicker.vue'
import EditorDraftNotice from './EditorDraftNotice.vue'
import { useEditProtection } from '../composables/useEditProtection.js'
import '../assets/styles/sales-workspace.css'

const props = defineProps({ order: Object })
const emit = defineEmits(['close', 'saved'])
const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date())
const defaults = { product_id:null, customer: '', customer_id: null, product: '', product_model: '', quantity: 1, unit: '台',
  unit_price: '', status: '待生产', order_date: today, due_date: '', actual_delivery_date: '', priority: 3, remark: '',
  owner_name: '', estimated_delivery_date: '' }
const form = ref(Object.fromEntries(Object.entries(defaults).map(([key, value]) => [key, props.order?.[key] ?? value])))
const busy = ref(false)
const error = ref('')
const guard = useEditProtection({ key: 'order:' + (props.order?.order_id || 'new'), version: props.order?.version || '',
  state: () => form.value, restore: saved => { form.value = { ...form.value, ...Object.fromEntries(Object.keys(defaults).filter(key => key in saved).map(key => [key, saved[key]])) } }, busy, close: () => emit('close') })
const statuses = ['待生产','生产中','待发运','已交付','已取消']
watch(() => form.value.status, status => { if (status !== '已交付') form.value.actual_delivery_date = '' })
async function save() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  if (!form.value.customer_id && !props.order) { error.value = '请先选择客户档案'; busy.value = false; return }
  const body = { ...form.value }
  for (const key of ['unit_price','product_model','actual_delivery_date','remark','owner_name','estimated_delivery_date']) {
    if (body[key] === '') body[key] = null
  }
  try {
    const response = props.order
      ? await axios.put('/api/orders', { ...body, order_id: props.order.order_id, version: props.order.version })
      : await axios.post('/api/orders', body)
    guard.markSaved()
    emit('saved', response.data.order_id)
  } catch (cause) {
    error.value = cause.response?.data?.error || '保存失败，请检查连接并刷新订单'
  } finally { busy.value = false }
}
</script>
<template>
  <el-dialog class="crm-editor-dialog order-editor-dialog" :model-value="true" :title="order ? '编辑销售订单' : '新增销售订单'" width="min(800px, 95vw)" top="6vh"
    :before-close="guard.requestClose">
    <form class="order-editor" @submit.prevent="save">
      <EditorDraftNotice :guard="guard" />
      <p class="crm-form-intro">维护订单与交付资料，带 <span class="required-mark" aria-hidden="true">*</span> 为必填项。</p>
      <div class="sales-form-scroll">
      <fieldset :disabled="busy"><legend>订单资料</legend>
      <AutoNumberField label="订单编号" :value="order?.order_id" />
      <label><span>客户档案 <span v-if="!order" class="required-mark" aria-hidden="true">*</span></span>
        <CustomerPicker v-model="form.customer_id" :snapshot="order?.customer_snapshot" :disabled="busy || Boolean(order?.source_quotation_item_id)" @select="row => { if (row) form.customer = row.customer_name }" />
        <small v-if="order">历史客户名称：{{ order.customer }}{{ !order.customer_id ? ' · 尚未关联客户档案' : '' }}</small>
        <small v-if="order?.source_quotation_item_id">客户沿用来源报价，历史快照保持不变。</small>
      </label>
      <label class="wide">产品档案（临时产品可留空）<ProductPicker usage="sell" v-model="form.product_id" :snapshot="order?.product_snapshot" :disabled="busy || Boolean(order?.source_quotation_item_id&&order?.product_id) || ['已交付','已取消'].includes(order?.status)" @select="row=>{if(row){form.product=row.product_name;form.product_model=row.product_model||'';form.unit=row.unit}}"/><small v-if="order?.source_quotation_item_id">{{order.product_id?'已关联产品和历史资料保持不变。':'来源报价为临时产品，可核对同名、同型号、同单位的档案后关联；不修改原报价。'}}</small></label>
      <label><span>产品 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.product" :readonly="Boolean(form.product_id)" required maxlength="100" /></label>
      <label>规格型号<input v-model="form.product_model" :readonly="Boolean(form.product_id)" maxlength="100" /></label>
      <label><span>数量 <span class="required-mark" aria-hidden="true">*</span></span><input v-model.number="form.quantity" required type="number" min="1" max="2147483647" step="1" /></label>
      <label><span>单位 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.unit" :readonly="Boolean(form.product_id)" required maxlength="20" /></label>
      <label>单价（元）<input :value="form.unit_price" @input="form.unit_price = $event.target.value"
        inputmode="decimal" pattern="[0-9]{1,12}(\.[0-9]{1,4})?" placeholder="留空表示未报价" /></label>
      <label><span>订单状态 <span class="required-mark" aria-hidden="true">*</span></span><select v-model="form.status" required aria-label="订单状态">
        <option v-for="status in statuses" :key="status" :disabled="['已交付','已取消'].includes(order?.status) && ![order.status,'待生产'].includes(status)">{{ status }}</option>
      </select><small v-if="['已交付','已取消'].includes(order?.status)">如需恢复订单，请先保存为待生产。</small></label>
      </fieldset>
      <fieldset :disabled="busy"><legend>交付与负责信息</legend>
      <label><span>下单日期 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.order_date" required type="date" /></label>
      <label><span>计划交付 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.due_date" :min="form.order_date" required type="date" /></label>
      <label v-if="form.status === '已交付'"><span>实际交付 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.actual_delivery_date" :min="form.order_date" required type="date" /></label>
      <label>销售负责人<input v-model="form.owner_name" maxlength="100" /></label>
      <label>预计交付<input v-model="form.estimated_delivery_date" :min="form.order_date" type="date" /></label>
      <label><span>优先级 <span class="required-mark" aria-hidden="true">*</span></span><input v-model.number="form.priority" required type="number" min="1" max="5" step="1" /></label>
      <label class="wide">备注<textarea v-model="form.remark" rows="2" /></label>
      </fieldset>
      </div>
      <el-alert v-if="error" :title="error" type="error" :closable="false" role="alert" />
      <div class="sales-editor-actions"><el-button :disabled="busy" @click="guard.requestClose">取消</el-button>
        <el-button type="primary" native-type="submit" :loading="busy">保存订单</el-button></div>
    </form>
  </el-dialog>
</template>
