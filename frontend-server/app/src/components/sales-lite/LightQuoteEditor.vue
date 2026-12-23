<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { createLightQuote, lightQuoteAction, updateLightQuote } from '../../api/salesLite.js'
import { canSell } from '../../stores/auth.js'
import { quantityText } from '../../utils/display.js'
import { printQuotation } from '../../utils/quotation.js'
import { quotationCustomer } from '../../utils/quotationCustomer.js'
import { quoteActionsFor, salesLiteWriteHeaders } from '../../utils/salesLite.js'
import QuotationEditor from '../QuotationEditor.vue'
import DocumentHeader from '../common/DocumentHeader.vue'
import DocumentFooter from '../common/DocumentFooter.vue'
import DocumentSummary from '../common/DocumentSummary.vue'
import DocumentSpecs from '../common/DocumentSpecs.vue'
import StatusLabel from '../common/StatusLabel.vue'

const props = defineProps({ customer: { type: Object, required: true }, quote: Object })
const emit = defineEmits(['close', 'saved'])
const router = useRouter()
const mode = ref('view')
const pending = ref('')
const error = ref('')
const converted = computed(() => Boolean(props.quote?.converted_order_id || props.quote?.converted_at))
const canEdit = computed(() => canSell.value && !converted.value && props.quote?.status === '草稿')
const canCopy = computed(() => canSell.value && !converted.value && ['已报价', '已拒绝'].includes(props.quote?.status))
const editing = computed(() => (!props.quote && canSell.value) ||
  (mode.value === 'edit' && canEdit.value) || (mode.value === 'copy' && canCopy.value))
const actions = computed(() => canSell.value && props.quote ? quoteActionsFor(props.quote.status, converted.value) : [])
const labels = { publish: '标记已报价', accept: '记录接受', reject: '记录拒绝', convert: '生成订单' }
const orderRoute = id => ({ name: 'sales-lite.orders', query: { selected: id } })
const foreign = computed(() => Boolean(props.quote?.currency && props.quote.currency !== 'CNY'))
const contact = computed(() => quotationCustomer(props.quote))
const terms = computed(() => Object.entries({
  付款条件: props.quote?.payment_terms, 交货地点: props.quote?.delivery_address,
  报价备注: props.quote?.remark, 客户反馈: props.quote?.feedback
}).filter(([, value]) => value))

// Retain the editor's number reservation and route draft writes through the light API.
const draftClient = {
  reservationConfig: { headers: salesLiteWriteHeaders() },
  post: (_, body, config) => createLightQuote(body, config),
  put: (_, body, config) => updateLightQuote(body, config)
}
let generation = 0
watch([() => props.quote, () => props.customer.customer_id], () => {
  generation++
  mode.value = 'view'
  pending.value = error.value = ''
})
onBeforeUnmount(() => { generation++ })

function close() {
  if (pending.value) return
  if (editing.value && props.quote) mode.value = 'view'
  else emit('close')
}
function saved(id) {
  ElMessage.success('报价草稿已保存')
  emit('saved', id)
}
function print() {
  try { printQuotation(props.quote) } catch (cause) { ElMessage.error(cause.message) }
}
function unavailable(action) {
  return Boolean(pending.value) || (action === 'convert' && foreign.value) ||
    (props.quote.expired && ['publish', 'accept'].includes(action))
}
async function act(action) {
  if (!actions.value.includes(action) || unavailable(action)) return
  const current = generation
  const { quotation_id, version } = props.quote
  const body = { quotation_id, version, action }
  const options = { confirmButtonText: '确认', cancelButtonText: '取消' }
  pending.value = action
  error.value = ''
  try {
    if (['accept', 'reject'].includes(action)) {
      const { value } = await ElMessageBox.prompt('客户反馈（选填）', labels[action], options)
      body.feedback = value || ''
    } else {
      await ElMessageBox.confirm(action === 'publish'
        ? '标记后本报价将只读。此操作不会自动发送给客户。'
        : '确认按本报价的全部明细、金额和商务条款生成一张销售订单？', labels[action], options)
    }
    if (generation !== current || !actions.value.includes(action)) return
    const { data } = await lightQuoteAction(body)
    if (generation !== current) return
    if (action === 'convert' && data.order_id) {
      ElMessage.success('已生成销售订单')
      return router.push(orderRoute(data.order_id))
    }
    ElMessage.success('报价已更新')
    emit('saved', data.quotation_id)
  } catch (cause) {
    if (generation !== current || cause === 'cancel' || cause === 'close') return
    const data = cause.response?.data
    if (action === 'convert' && data?.order_id) {
      ElMessage.info('报价已转单，正在打开已有订单')
      return router.push(orderRoute(data.order_id))
    }
    error.value = data?.error || '报价操作失败，请稍后重试'
  } finally {
    if (generation === current) pending.value = ''
  }
}
</script>

<template>
  <QuotationEditor v-if="editing" light :draft-client="draftClient" :initial-customer="customer"
    :quote="mode === 'edit' ? quote : null" :copy-from="mode === 'copy' ? quote : null"
    @close="close" @saved="saved" />
  <el-dialog v-else-if="quote" class="business-document" data-density="compact" append-to-body align-center
    :model-value="true" width="min(1160px, 96vw)" :before-close="close" :show-close="!pending">
    <template #header="{ titleId }">
      <DocumentHeader :title-id="titleId" title="报价详情" :identity="quote.quotation_number" :version="'V' + quote.revision">
        <template #status>
          <StatusLabel :tone="converted || quote.status === '已接受' ? 'success' : quote.status === '已拒绝' ? 'warning' : 'neutral'">
            {{ converted ? '已转订单' : quote.status }}
          </StatusLabel>
        </template>
      </DocumentHeader>
    </template>
    <div class="quote-read">
      <h3>{{ quote.title }}</h3>
      <dl class="quote-fields">
        <div><dt>客户</dt><dd>{{ contact.customer_name || customer.customer_name }}</dd></div>
        <div><dt>联系人 / 电话</dt><dd>{{ [contact.contact_name, contact.phone].filter(Boolean).join(' / ') || '—' }}</dd></div>
        <div><dt>报价企业</dt><dd>{{ quote.seller_name }}</dd></div>
        <div><dt>销售负责人</dt><dd>{{ quote.owner_name }}</dd></div>
        <div><dt>报价日期</dt><dd>{{ quote.quote_date }}</dd></div>
        <div><dt>有效期至</dt><dd>{{ quote.valid_until }}<span v-if="quote.expired && ['草稿','已报价'].includes(quote.status)" class="sales-warning"> · 已过期</span></dd></div>
        <div><dt>计划交付</dt><dd>{{ quote.delivery_date }}</dd></div>
        <div v-if="quote.converted_order_id"><dt>销售订单</dt><dd><router-link :to="orderRoute(quote.converted_order_id)">{{ quote.converted_order_id }}</router-link></dd></div>
      </dl>
      <el-table :data="quote.items" aria-label="报价产品明细">
        <el-table-column label="产品 / 型号" min-width="200">
          <template #default="{ row }">{{ row.product }} {{ row.product_model }}<div><DocumentSpecs :item="row" /></div></template>
        </el-table-column>
        <el-table-column label="数量" min-width="130" align="right">
          <template #default="{ row }">{{ quantityText(row.quantity) }} {{ row.unit }}</template>
        </el-table-column>
        <el-table-column prop="unit_price" label="未税单价" min-width="115" align="right" />
        <el-table-column prop="discount_percent" label="折扣率 %" min-width="95" align="right" />
        <el-table-column prop="net_amount" label="未税金额" min-width="115" align="right" />
        <el-table-column prop="tax_percent" label="税率 %" align="right" />
        <el-table-column prop="tax_amount" label="税额" min-width="110" align="right" />
      </el-table>
      <dl v-if="terms.length" class="quote-fields">
        <div v-for="[label, value] in terms" :key="label"><dt>{{ label }}</dt><dd>{{ value }}</dd></div>
      </dl>
      <p v-if="foreign && actions.includes('convert')" class="muted">销售订单仅支持人民币，当前报价无法转单。</p>
    </div>
    <DocumentFooter>
      <template #notice><el-alert v-if="error" type="error" :title="error" :closable="false" role="alert" /></template>
      <template #summary>
        <DocumentSummary show-symbol :currency="quote.currency" :net="quote.net_total" :tax="quote.tax_total"
          :shipping="quote.shipping_fee" :total="quote.grand_total" />
      </template>
      <el-button :disabled="!!pending" title="在浏览器打印窗口中打印或另存为 PDF" @click="print">打印 / PDF</el-button>
      <el-button v-if="canEdit" :disabled="!!pending" @click="mode = 'edit'">编辑草稿</el-button>
      <el-button v-if="canCopy" :disabled="!!pending" @click="mode = 'copy'">复制为新报价</el-button>
      <el-button v-for="action in actions" :key="action" :type="action === 'reject' ? 'default' : 'primary'"
        :disabled="unavailable(action)" :loading="pending === action" @click="act(action)">{{ labels[action] }}</el-button>
    </DocumentFooter>
  </el-dialog>
</template>

<style scoped>
.quote-read { max-height: 56dvh; overflow: auto; overscroll-behavior: contain; overflow-wrap: anywhere; }
.quote-read h3 { margin: 0; font-size: 16px; color: var(--text); }
.quote-fields { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(220px,100%),1fr)); gap: 12px 16px; margin-block: 16px; }
.quote-fields dt { color: var(--muted); }
.quote-fields dd { margin: 4px 0 0; color: var(--text); white-space: pre-wrap; }
.quote-fields a { color: var(--accent); }
.document-footer :deep(.document-footer-actions) { flex-wrap: wrap; }
</style>
