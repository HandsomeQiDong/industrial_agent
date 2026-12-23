<script setup>
import axios from 'axios'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import LightOrderList from '../../components/sales-lite/LightOrderList.vue'
import LightOrderEditor from '../../components/sales-lite/LightOrderEditor.vue'
import StatusLabel from '../../components/common/StatusLabel.vue'
import RequestState from '../../components/RequestState.vue'
import { canSell } from '../../stores/auth.js'
import { formatAmount } from '../../stores/baseData.js'
import { quantityText } from '../../utils/display.js'
import { orderCanEdit } from '../../utils/salesLite.js'
import { useResource } from '../../composables/useResource.js'
import { getSales } from '../../composables/useSalesFlow.js'
import { SALES_STAGES } from '../../config/salesStages.js'

const router = useRouter()
const route = useRoute()
const list = ref(null)
const editing = ref(null)
const creating = computed(() => canSell.value && route.query.new === '1' && !route.query.selected)
const customerId = computed(() => typeof route.query.customer === 'string' ? route.query.customer : '')
const stages = SALES_STAGES.slice(0, 6)
const { data: defaults, loading, error, load, reset } = useResource(async (customer, signal) => {
  const [settings, response] = await Promise.all([
    getSales('settings', {}, signal).catch(() => null),
    customer ? axios.get('/api/customers', { params: { selected: customer }, signal, timeout: 15000 }) : null,
  ])
  const selected = response?.data?.selected
  if (customer && selected?.customer_id !== customer) throw Error('未找到指定的客户档案，请核对客户信息')
  return { customer: selected, leadDays: settings?.lead_days }
})
watch([creating, customerId], ([create, customer]) => {
  if (create) load(customer)
  else reset()
}, { immediate: true })
watch(() => route.query.selected, () => { editing.value = null })

function create() {
  if (canSell.value) router.replace({ query: { ...route.query, new: '1' } })
}
function close(selected) {
  editing.value = null
  if (creating.value) router.replace({ query: { ...route.query, new: undefined, customer: undefined, selected } })
}
function saved(id) {
  if (editing.value) list.value.refresh()
  close(id)
  ElMessage.success('订单已保存：' + id)
}
</script>

<template>
  <LightOrderList ref="list" :create-label="canSell ? '新增订单' : undefined"
    :busy="creating || Boolean(editing)" @create="create">
    <template #document="{ order, disabled }">
      <header class="document-title">
        <h2>{{ order.order_id }}</h2>
        <StatusLabel :tone="order.status === '已签收' ? 'success' : 'neutral'">{{ order.status }}</StatusLabel>
        <div class="workspace-actions">
          <el-button v-if="canSell && orderCanEdit(order.status, order.source_quotation_id)"
            type="primary" :disabled="disabled" @click="editing = order">编辑订单</el-button>
        </div>
      </header>
      <div v-if="stages.includes(order.status)" class="progress">
        <el-steps simple :active="order.status === '已签收' ? stages.length : stages.indexOf(order.status)" finish-status="success">
          <el-step v-for="stage in stages" :key="stage" :title="stage" />
        </el-steps>
      </div>
      <dl class="document-facts">
        <div><dt>客户</dt><dd>{{ order.customer }}</dd></div>
        <div><dt>订单来源</dt><dd>{{ order.source_quotation_id ? '报价转单' : '直接建单' }}</dd></div>
        <div><dt>销售负责人</dt><dd>{{ order.owner_name || '未分配' }}</dd></div>
        <div><dt>下单日期</dt><dd>{{ order.order_date }}</dd></div>
        <div><dt>承诺交付</dt><dd>{{ order.due_date }}</dd></div>
        <div><dt>预计交付</dt><dd>{{ order.estimated_delivery_date || '—' }}</dd></div>
        <div><dt>实际交付</dt><dd>{{ order.actual_delivery_date || '—' }}</dd></div>
      </dl>
      <el-table :data="order.items" row-key="line_id" aria-label="订单明细">
        <el-table-column label="产品 / 规格" min-width="155">
          <template #default="{ row }">{{ row.product }}<span class="crm-secondary">{{ row.product_model }}</span></template>
        </el-table-column>
        <el-table-column label="数量" min-width="104" align="right">
          <template #default="{ row }">{{ quantityText(row.quantity) }} {{ row.unit }}</template>
        </el-table-column>
        <el-table-column v-if="order.pricing_mode === 'legacy'" prop="unit_price" label="历史单价" min-width="110" align="right" />
        <template v-else>
          <el-table-column prop="line_unit_price" label="未税单价" min-width="110" align="right" />
          <el-table-column label="折扣 / 税率" min-width="126" align="right">
            <template #default="{ row }">{{ row.discount_percent }}% / {{ row.tax_percent }}%</template>
          </el-table-column>
        </template>
        <el-table-column prop="status" label="状态" min-width="96" />
        <el-table-column prop="due_date" label="承诺交付" min-width="124" />
        <el-table-column prop="estimated_delivery_date" label="预计交付" min-width="124" />
        <el-table-column prop="remark" label="明细备注" min-width="140" />
      </el-table>
      <dl class="document-facts">
        <div><dt>付款条件</dt><dd>{{ order.payment_terms || '—' }}</dd></div>
        <div><dt>交货地址</dt><dd>{{ order.delivery_address || '—' }}</dd></div>
        <div v-if="order.remark" class="wide"><dt>订单备注</dt><dd>{{ order.remark }}</dd></div>
      </dl>
      <dl class="sales-totals">
        <div><dt>{{ order.pricing_mode === 'legacy' ? '历史货款' : '未税货款' }}</dt><dd>{{ formatAmount(order.amount) }}</dd></div>
        <template v-if="order.pricing_mode !== 'legacy'">
          <div><dt>税额</dt><dd>{{ formatAmount(order.tax_total) }}</dd></div>
          <div><dt>含税运费</dt><dd>{{ formatAmount(order.shipping_fee) }}</dd></div>
          <div class="sales-total-final"><dt>含税总额（元）</dt><dd>{{ formatAmount(order.grand_total) }}</dd></div>
        </template>
      </dl>
    </template>
  </LightOrderList>
  <el-dialog v-if="creating && !defaults" :model-value="true" title="新增销售订单" append-to-body
    width="min(450px,94vw)" @close="close()">
    <RequestState :loading="loading" :error="error" @retry="load(customerId)" />
  </el-dialog>
  <LightOrderEditor v-if="canSell && (editing || (creating && defaults))" :order="editing"
    :customer="defaults?.customer" :lead-days="defaults?.leadDays" @saved="saved" @close="close()" />
</template>

<style scoped>
.progress { overflow-x:auto }
.progress .el-steps { min-width:660px }
</style>
