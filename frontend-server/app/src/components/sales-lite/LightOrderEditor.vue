<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { createLightOrder, updateLightOrder } from '../../api/salesLite.js'
import { orderEditableFields, salesLiteWriteHeaders } from '../../utils/salesLite.js'
import { canSell, currentUser } from '../../stores/auth.js'
import { getSales } from '../../composables/useSalesFlow.js'
import { useEditProtection } from '../../composables/useEditProtection.js'
import { useNumberReservation } from '../../composables/useNumberReservation.js'
import { vFieldFeedback } from '../../utils/fieldFeedback.js'
import { quantityError, quantityRules } from '../../utils/orderQuantity.js'
import { quantityText } from '../../utils/display.js'
import { addDays } from '../../utils/quoteDocument.js'
import { quoteAmounts } from '../../utils/quotation.js'
import CustomerPicker from '../CustomerPicker.vue'
import ProductPicker from '../ProductPicker.vue'
import EditorDraftNotice from '../EditorDraftNotice.vue'
import CompactForm from '../common/CompactForm.vue'
import FormField from '../common/FormField.vue'
import DocumentHeader from '../common/DocumentHeader.vue'
import DocumentSummary from '../common/DocumentSummary.vue'
import DocumentFooter from '../common/DocumentFooter.vue'
import EditableDocumentTable from '../common/EditableDocumentTable.vue'
import '../../assets/styles/sales-workspace.css'
import '../../assets/styles/business-document.css'

const props = defineProps({ order: Object, customer: Object, leadDays: Number })
const emit = defineEmits(['saved', 'close'])
const { order, customer, leadDays } = props
const title = order ? '编辑销售订单' : '新增销售订单'
const legacy = order?.pricing_mode === 'legacy'
const editable = order ? orderEditableFields(order.source_quotation_id, order.status) : null
const allows = field => !editable || editable.includes(field)
const direct = allows('items')
const fixedRows = !direct || legacy
const original = new Map(order?.items.map(row => [row.line_id || row.order_id, row]))
const numbering = useNumberReservation('orders', Boolean(order), () => emit('close'), {
  headers: salesLiteWriteHeaders(),
})
const busy = ref(false)
const error = ref('')
const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date())
const defaultDue = ref(order?.due_date || (leadDays ? addDays(today, leadDays) : ''))
const form = ref({
  customer_id: order?.customer_id ?? customer?.customer_id ?? null,
  owner_name: order ? order.owner_name : currentUser.value?.username || '',
  order_date: order?.order_date || today,
  payment_terms: order?.payment_terms ?? customer?.payment_terms ?? '',
  delivery_address: order?.delivery_address ?? (customer?.shipping_address || customer?.address || ''),
  shipping_fee: legacy ? null : String(order?.shipping_fee ?? '0'),
  remark: order?.remark ?? '',
  price_reason: '',
  commitment_reason: '',
})

// Keep the write model separate from the fulfillment fields returned on reads.
function line(row = {}) {
  return {
    line_id: row.line_id || row.order_id || null,
    product_id: row.product_id ?? null, product: row.product || '', product_model: row.product_model ?? null,
    quantity: row.quantity ?? '1', unit: row.unit || '',
    line_unit_price: (legacy ? row.unit_price : row.line_unit_price) ?? null,
    discount_percent: row.discount_percent ?? '0', tax_percent: row.tax_percent ?? null,
    due_date: row.due_date || defaultDue.value, estimated_delivery_date: row.estimated_delivery_date ?? null,
    priority: row.priority ?? 3, remark: row.remark ?? null,
  }
}
const items = ref(order ? order.items.map(line) : [line()])
const guard = useEditProtection({
  numbering, busy, close: () => emit('close'),
  key: 'sales-lite:order:' + (order?.order_id || 'new:' + (customer?.customer_id || '')),
  version: order ? [order.version, order.status].join(':') : '',
  state: () => ({ form: form.value, items: items.value, defaultDue: defaultDue.value }),
  restore(saved) {
    form.value = saved.form
    items.value = saved.items
    defaultDue.value = saved.defaultDue
  },
})
const totals = computed(() => quoteAmounts(items.value.map(row => ({
  quantity: row.quantity, unit_price: row.line_unit_price,
  discount_percent: legacy ? '0' : row.discount_percent, tax_percent: legacy ? '0' : row.tax_percent,
})), legacy ? '0' : form.value.shipping_fee))
const dueChanged = computed(() => items.value.some(row =>
  row.line_id && row.due_date !== original.get(row.line_id)?.due_date))
const priceChanged = computed(() => !legacy && direct && items.value.some(row => {
  const base = row.line_id ? original.get(row.line_id)?.line_unit_price : row._suggested
  return base != null && quantityText(base) !== quantityText(row.line_unit_price)
}))

function changeDefaultDue(date) {
  for (const row of items.value) {
    if (!row.line_id && (!row.due_date || row.due_date === defaultDue.value)) row.due_date = date
  }
  defaultDue.value = date
}
function changeOrderDate(date) {
  if (!order && leadDays && (!defaultDue.value || defaultDue.value === addDays(form.value.order_date, leadDays))) {
    changeDefaultDue(addDays(date, leadDays))
  }
  form.value.order_date = date
}
const requests = new Map()
onBeforeUnmount(() => requests.forEach(controller => controller.abort()))
async function suggest(row) {
  requests.get(row)?.abort()
  const controller = new AbortController()
  requests.set(row, controller)
  const price = row.line_unit_price, tax = row.tax_percent
  const replacePrice = price == null || price === '' || quantityText(price) === quantityText(row._suggested)
  const replaceTax = tax == null || tax === '' || quantityText(tax) === quantityText(row._suggestedTax)
  try {
    const data = await getSales('product', {
      product_id: row.product_id, customer_id: form.value.customer_id || '', currency: 'CNY',
    }, controller.signal)
    if (controller.signal.aborted || busy.value) return
    row._suggested = data.price
    row._suggestedTax = data.tax
    if (replacePrice && row.line_unit_price === price) row.line_unit_price = data.price ?? null
    if (replaceTax && row.tax_percent === tax) row.tax_percent = data.tax ?? null
  } catch {
    if (!controller.signal.aborted && items.value.includes(row)) error.value = '建议价读取失败，请手动核对单价和税率'
  } finally {
    if (requests.get(row) === controller) requests.delete(row)
  }
}
function selectCustomer(value) {
  if (!direct || !value) return
  form.value.payment_terms = value.payment_terms || ''
  form.value.delivery_address = value.shipping_address || value.address || ''
  for (const row of items.value) {
    if (!legacy && row.product_id && !row.line_id) suggest(row)
  }
}
function selectProduct(row, product) {
  if (!direct) return
  requests.get(row)?.abort()
  Object.assign(row, {
    product_id: product?.product_id ?? null, product: product?.product_name || '',
    product_model: product?.product_model ?? null, unit: product?.unit || '',
    line_unit_price: null, tax_percent: null, _suggested: null, _suggestedTax: null,
  })
  if (product && !legacy) suggest(row)
}

const columns = [
  { key: 'product', label: '产品', width: 226, expand: true, required: direct },
  { key: 'quantity', label: '数量', width: 108, numeric: true, required: direct },
  { key: 'unit', label: '单位', width: 64, readonly: true },
  { key: 'line_unit_price', label: legacy ? '历史单价' : '未税单价', width: 110, numeric: true, required: direct && !legacy },
  ...(legacy ? [] : [
    { key: 'discount_percent', label: '折扣 %', width: 92, numeric: true, required: direct },
    { key: 'tax_percent', label: '税率 %', width: 88, numeric: true, required: direct },
  ]),
  { key: 'net', label: '货款', width: 108, numeric: true },
  { key: 'due_date', label: '承诺交付', width: 156, required: allows('due_date') },
]
const prices = columns.filter(column => ['line_unit_price', 'discount_percent', 'tax_percent'].includes(column.key))
const historicalNote = row => legacy && row.remark?.includes('"报价单"') && row.remark.includes('"报价单运费"')
async function save() {
  if (!canSell.value || !allows('remark') || busy.value || !numbering.ready.value) return
  if (!order && !form.value.customer_id) return error.value = '请选择客户档案'
  for (const [i, row] of items.value.entries()) {
    if (!row.product) return error.value = '请选择第 ' + (i + 1) + ' 行产品'
    const issue = quantityError(row.quantity, row.unit)
    if (issue) return error.value = '第 ' + (i + 1) + ' 行：' + issue
  }
  if (!legacy && direct && !totals.value) return error.value = '请核对单价、折扣、税率和运费，百分比应在 0 至 100 之间'
  if (dueChanged.value && !form.value.commitment_reason.trim()) return error.value = '请填写承诺交期变更原因'
  if (priceChanged.value && !form.value.price_reason.trim()) return error.value = '请填写调价原因'
  busy.value = true
  error.value = ''
  try {
    const body = { ...form.value, items: items.value.map(row => ({
      ...line(row), line_unit_price: row.line_unit_price === '' ? null : row.line_unit_price,
      estimated_delivery_date: row.estimated_delivery_date || null,
    })) }
    const { data } = order
      ? await updateLightOrder({ ...body, order_id: order.order_id, version: order.version })
      : await createLightOrder(body, { headers: { 'X-Number-Reservation': numbering.snapshot().token } })
    guard.markSaved()
    emit('saved', data.order_id)
  } catch (cause) {
    error.value = cause.response?.data?.error || '订单保存失败，输入已保留，请重试'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <el-dialog v-if="numbering.ready.value" append-to-body class="crm-editor-dialog business-document light-order"
    data-density="compact" :model-value="true" :title="title" width="min(1360px,96vw)" top="3vh"
    :before-close="guard.requestClose">
    <template #header="{ titleId }">
      <DocumentHeader :title-id="titleId" :title="title" :identity="'订单编号：' + (order?.order_id || numbering.number.value)">
        <template #status><span v-if="order" class="crm-status">{{ order.status }}</span></template>
      </DocumentHeader>
    </template>
    <form v-field-feedback @submit.prevent="save">
      <div class="order-body">
        <EditorDraftNotice :guard="guard" />
        <section>
          <p v-if="!order && leadDays === undefined" role="alert">未能读取默认交付天数，请手动确认交期。</p>
          <p v-if="!allows('due_date')">当前阶段仅可修改订单和明细备注。</p>
          <p v-else-if="!direct">此单由报价转入，可调整交付日期、交货地址和备注。</p>
          <CompactForm title="基础信息" :disabled="busy">
            <FormField label="客户档案" :required="direct">
              <CustomerPicker v-if="direct" v-model="form.customer_id" :snapshot="order?.customer_snapshot || customer"
                :disabled="busy" @select="selectCustomer" />
              <span v-else>{{ order.customer }}</span>
            </FormField>
            <FormField label="销售负责人">
              <input v-model="form.owner_name" :readonly="!allows('owner_name')" maxlength="100" aria-label="销售负责人" />
            </FormField>
            <FormField label="下单日期" :required="direct">
              <input :value="form.order_date" type="date" required :readonly="!allows('order_date')"
                aria-label="下单日期" @change="changeOrderDate($event.target.value)" />
            </FormField>
            <FormField v-if="!order" label="默认交期" required>
              <input :value="defaultDue" type="date" required :min="form.order_date" aria-label="默认承诺交付日期"
                @change="changeDefaultDue($event.target.value)" />
            </FormField>
          </CompactForm>
        </section>
        <section>
          <h3>产品明细</h3>
          <p v-if="legacy">历史订单按原单价计价，不另计税额和运费。</p>
          <EditableDocumentTable v-model:rows="items" :columns="columns" :new-row="line"
            :copy-row="row => ({ ...row, line_id: null })" :disabled="busy"
            :min-rows="fixedRows ? items.length : 1" :max-rows="fixedRows ? items.length : 100"
            :class="{ fixed: fixedRows }" label="订单产品明细" details-label="交付与备注"
            :detail-filled="row => Boolean(row.estimated_delivery_date || row.remark)">
            <template #cell-product="{ row, index }">
              <ProductPicker v-if="direct" :model-value="row.product_id" usage="sell"
                :snapshot="original.get(row.line_id)?.product_snapshot" :disabled="busy"
                :label="'产品 ' + (index + 1)" @select="selectProduct(row, $event)" />
              <span v-if="!direct || (!row.product_id && row.product)">{{ row.product }}</span>
              <span v-if="row.product_model" class="crm-secondary">{{ row.product_model }}</span>
            </template>
            <template #cell-quantity="{ row, index }">
              <input v-model="row.quantity" required :disabled="busy" :readonly="!allows('quantity')"
                :inputmode="quantityRules(row.unit).step === '1' ? 'numeric' : 'decimal'" :aria-label="'数量 ' + (index + 1)" />
            </template>
            <template v-for="column in prices" :key="column.key" #[('cell-'+column.key)]="{ row, index }">
              <input v-model="row[column.key]" :readonly="!allows(column.key)" :disabled="busy" inputmode="decimal"
                :required="column.required" :aria-label="column.label + ' ' + (index + 1)"
                :pattern="column.key === 'line_unit_price' ? '[0-9]{1,12}([.][0-9]{1,4})?' : '[0-9]{1,3}([.][0-9]{1,2})?'" />
            </template>
            <template #cell-net="{ index }">{{ totals?.rows[index]?.net ?? '—' }}</template>
            <template #cell-due_date="{ row, index }">
              <input v-model="row.due_date" type="date" :min="form.order_date" required :disabled="busy"
                :readonly="!allows('due_date')" :aria-label="'承诺交付日期 ' + (index + 1)" />
            </template>
            <template #details="{ row, index }">
              <CompactForm title="交付与备注" :disabled="busy">
                <FormField label="预计交付">
                  <input v-model="row.estimated_delivery_date" :min="form.order_date" type="date"
                    :readonly="!allows('estimated_delivery_date')" :aria-label="'预计交付日期 ' + (index + 1)" />
                </FormField>
                <FormField v-if="allows('priority')" label="优先级">
                  <select v-model.number="row.priority" :aria-label="'优先级 ' + (index + 1)">
                    <option v-for="(name, i) in ['最低', '较低', '普通', '较高', '最高']" :key="i" :value="i + 1">{{ name }}</option>
                  </select>
                </FormField>
                <FormField v-if="!historicalNote(row)" label="明细备注" class="wide">
                  <textarea v-model="row.remark" rows="2" maxlength="10000" :readonly="!allows('remark')"
                    :aria-label="'明细备注 ' + (index + 1)" />
                </FormField>
              </CompactForm>
            </template>
          </EditableDocumentTable>
        </section>
        <section>
          <CompactForm title="商务与交付" :disabled="busy">
            <FormField label="付款条件">
              <input v-model="form.payment_terms" :readonly="!allows('payment_terms')" aria-label="付款条件" maxlength="10000" />
            </FormField>
            <FormField label="交货地址">
              <input v-model="form.delivery_address" :readonly="!allows('delivery_address')" aria-label="交货地址" maxlength="10000" />
            </FormField>
            <FormField v-if="!legacy" label="含税运费" :required="direct">
              <input v-model="form.shipping_fee" :readonly="!allows('shipping_fee')" aria-label="含税运费"
                inputmode="decimal" pattern="[0-9]{1,14}([.][0-9]{1,2})?" required />
            </FormField>
            <FormField v-if="direct && !legacy" label="调价原因" :required="priceChanged">
              <input v-model="form.price_reason" aria-label="调价原因" placeholder="修改单价时必填" :required="priceChanged" maxlength="500" />
            </FormField>
            <FormField v-if="dueChanged" label="改期原因" class="wide" required>
              <input v-model="form.commitment_reason" aria-label="承诺交期变更原因" required maxlength="500" />
            </FormField>
            <FormField label="订单备注" class="wide">
              <textarea v-model="form.remark" :readonly="!allows('remark')" rows="2" aria-label="订单备注" maxlength="10000" />
            </FormField>
          </CompactForm>
        </section>
      </div>
      <DocumentFooter>
        <template #notice><el-alert v-if="error" :title="error" type="error" :closable="false" role="alert" /></template>
        <template #state>{{ items.length }} 项产品</template>
        <template #summary>
          <span v-if="legacy">历史货款 {{ totals?.net ?? '—' }} 元</span>
          <DocumentSummary v-else :net="totals?.net" :tax="totals?.tax" :shipping="form.shipping_fee"
            :total="totals?.total" currency="CNY" />
        </template>
        <el-button :disabled="busy" @click="guard.requestClose">取消</el-button>
        <el-button v-if="canSell" type="primary" native-type="submit" :loading="busy">保存订单</el-button>
      </DocumentFooter>
    </form>
  </el-dialog>
</template>

<style scoped>
.order-body { display:grid; grid-template-columns:minmax(0,1fr); gap:var(--document-gap); overflow:auto;
  padding:var(--document-pad); background:var(--canvas); container:document-content / inline-size }
.order-body > section { min-width:0; padding:16px; background:var(--surface); border:1px solid var(--edge); border-radius:var(--radius-workspace) }
.order-body h3, .order-body p { margin:0 0 12px; font-size:13px }
.order-body p { color:var(--muted) }
.order-body input[readonly] { color:var(--muted); background:var(--canvas) }
.fixed :deep(.document-add-line), .fixed :deep(col:last-child),
.fixed :deep(th:last-child), .fixed :deep(.editable-line-row td:last-child) { display:none }
</style>
<style>
.crm-editor-dialog.light-order, .light-order .el-dialog__body, .light-order form { display:flex; flex-direction:column; min-height:0 }
.crm-editor-dialog.light-order { max-height:94dvh; margin-block:3dvh; padding:0 }
.light-order .el-dialog__header { padding:0 18px; border-bottom:1px solid var(--edge) }
.light-order .el-dialog__headerbtn { top:2px; right:4px }
</style>
