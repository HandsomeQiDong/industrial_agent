<script setup>
import { computed, onMounted, ref } from 'vue'
import axios from 'axios'
import { brand } from '../config/platform.js'
import { currentUser } from '../stores/auth.js'
import { quoteAmounts } from '../utils/quotation.js'
const props = defineProps({ quote: Object })
const emit = defineEmits(['close','saved'])
const today = new Intl.DateTimeFormat('sv-SE', {timeZone:'Asia/Shanghai'}).format(new Date())
const defaults = { title:'', customer_id:'', seller_name:brand.company, owner_name:currentUser.value?.username || '',
  quote_date:today, valid_until:today, delivery_date:today, delivery_address:'', payment_terms:'', shipping_fee:'0', remark:'' }
const form = ref(Object.fromEntries(Object.keys(defaults).map(k => [k, props.quote?.[k] ?? defaults[k]])))
const newItem = () => ({product:'',product_model:'',dn:'',pressure:'',material:'',connection:'',actuator:'',
  technical_requirements:'',quantity:1,unit:'台',unit_price:'0',discount_percent:'0',tax_percent:'0'})
const items = ref(props.quote ? props.quote.items.map(i => Object.fromEntries(Object.keys(newItem()).map(k => [k,i[k] ?? '']))) : [newItem()])
const totals = computed(() => quoteAmounts(items.value, form.value.shipping_fee))
const customers = ref([])
const busy = ref(false)
const error = ref('')
let searchId = 0
async function searchCustomers(keyword = '') {
  const id = ++searchId
  try {
    const {data} = await axios.get('/api/customers',{params:{keyword}})
    if(id !== searchId) return
    customers.value = data.items
    if(props.quote && !data.items.some(c => c.customer_id === props.quote.customer_id)) {
      customers.value.unshift({ ...props.quote.customer_snapshot, customer_id:props.quote.customer_id })
    }
  } catch { error.value = '客户列表读取失败，请重试' }
}
function chooseCustomer(id) {
  const customer = customers.value.find(c => c.customer_id === id)
  if(customer) {
    form.value.delivery_address = customer.shipping_address || customer.address || ''
    form.value.payment_terms = customer.payment_terms || ''
  }
}
onMounted(() => searchCustomers())
async function save() {
  if(busy.value) return
  busy.value = true
  error.value = ''
  try {
    const body = {...form.value,items:items.value}
    let result
    if(props.quote) result = await axios.put('/api/quotations',{...body,quotation_id:props.quote.quotation_id,version:props.quote.version})
    else result = await axios.post('/api/quotations',body)
    emit('saved',result.data.quotation_id)
  } catch(cause) { error.value = cause.response?.data?.error || '报价保存失败' }
  finally { busy.value = false }
}
const headerFields = [
  ['title','报价主题','text'],['seller_name','报价企业','text'],['owner_name','销售负责人','text'],
  ['quote_date','报价日期','date'],['valid_until','有效期至','date'],['delivery_date','计划交付','date'],
]
const technicalFields = [['dn','DN'],['pressure','公称压力'],['material','阀体材质'],['connection','连接方式'],['actuator','驱动方式'],['technical_requirements','技术要求']]
</script>
<template>
  <el-dialog :model-value="true" :title="quote ? '编辑报价草稿' : '新建报价'" width="min(1150px,96vw)" :before-close="() => {if(!busy) $emit('close')}">
    <form @submit.prevent="save" class="quote-editor">
      <div class="quote-scroll">
        <div class="quote-head-fields">
          <label>客户 <span class="required">*</span>
            <el-select v-model="form.customer_id" filterable remote :remote-method="searchCustomers" aria-label="报价客户" @change="chooseCustomer">
              <el-option v-for="c in customers" :key="c.customer_id" :value="c.customer_id" :label="c.customer_name" />
            </el-select>
          </label>
          <label v-for="[key,label,type] in headerFields" :key="key">{{ label }} <span class="required">*</span>
            <input v-model="form[key]" :aria-label="label" :type="type" required :maxlength="key === 'owner_name' ? 100 : 200" />
          </label>
          <label>币种<input value="CNY 人民币" disabled /></label>
        </div>
        <div class="toolbar"><h3>产品明细 · 未税单价</h3><el-button :disabled="items.length >= 100" @click="items.push(newItem())">添加产品</el-button></div>
        <article v-for="(item,index) in items" :key="index" class="quote-item">
          <div class="quote-item-fields">
            <label>产品 <span class="required">*</span><input v-model="item.product" required maxlength="100" :aria-label="'产品 ' + (index+1)" /></label>
            <label>型号<input v-model="item.product_model" maxlength="100" /></label>
            <label>数量<input v-model.number="item.quantity" type="number" min="1" max="2147483647" step="1" required :aria-label="'数量 ' + (index+1)" /></label>
            <label>单位<input v-model="item.unit" required maxlength="20" /></label>
            <label>未税单价<input v-model="item.unit_price" inputmode="decimal" required :aria-label="'单价 ' + (index+1)" /></label>
            <label>折扣 %<input v-model="item.discount_percent" inputmode="decimal" required :aria-label="'折扣 ' + (index+1)" /></label>
            <label>税率 %<input v-model="item.tax_percent" inputmode="decimal" required :aria-label="'税率 ' + (index+1)" /></label>
          </div>
          <details><summary>技术规格</summary><div class="quote-head-fields">
            <label v-for="[key,label] in technicalFields" :key="key">{{ label }}<input v-model="item[key]" /></label>
          </div></details>
          <div class="toolbar"><small>未税金额 {{ totals?.rows[index]?.net ?? '—' }} 元　税额 {{ totals?.rows[index]?.tax ?? '—' }} 元</small>
            <el-button type="danger" text :disabled="items.length === 1" @click="items.splice(index,1)">移除产品</el-button></div>
        </article>
        <div class="quote-head-fields">
          <label>运费（含税，元）<input v-model="form.shipping_fee" inputmode="decimal" required /></label>
          <label>付款条件<input v-model="form.payment_terms" /></label>
          <label>交货地点<input v-model="form.delivery_address" /></label>
          <label>备注<textarea v-model="form.remark" rows="2" /></label>
        </div>
        <p>未税金额 {{ totals?.net ?? '—' }}　税额 {{ totals?.tax ?? '—' }}　含税总额 <b>{{ totals?.total ?? '—' }} 元</b></p>
      </div>
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <div class="quote-editor-actions"><el-button :disabled="busy" @click="$emit('close')">取消</el-button>
        <el-button type="primary" native-type="submit" :loading="busy" :disabled="!totals || !form.customer_id">保存草稿</el-button></div>
    </form>
  </el-dialog>
</template>
<style scoped>
.quote-scroll {max-height:65vh;overflow:auto;padding:2px;}
.quote-head-fields {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:12px 0;}
.quote-item-fields {display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:8px;}
.quote-item {border:1px solid var(--edge);padding:12px;margin-bottom:12px;border-radius:6px;}
label {display:flex;flex-wrap:wrap;align-content:flex-start;gap:5px;min-width:0;}
label :is(input,textarea,.el-select) {width:100%;box-sizing:border-box;min-width:0;}
input,textarea {padding:8px;border:1px solid var(--edge);border-radius:4px;color:var(--text);background:var(--surface);font:inherit;}
.required {color:var(--danger);}
details {margin-top:10px;}
.quote-editor-actions {display:flex;justify-content:flex-end;margin-top:16px;}
@media(max-width:700px){.quote-item-fields{grid-template-columns:repeat(2,minmax(0,1fr));}.quote-head-fields{grid-template-columns:1fr;}}
</style>
