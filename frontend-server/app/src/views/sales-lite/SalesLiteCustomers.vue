<script setup>
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Plus, Search } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import axios from 'axios'
import { addLightFollowup } from '../../api/salesLite.js'
import RequestState from '../../components/RequestState.vue'
import CopyText from '../../components/common/CopyText.vue'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import RowActions from '../../components/common/RowActions.vue'
import StatusLabel from '../../components/common/StatusLabel.vue'
import LightCustomerEditor from '../../components/sales-lite/LightCustomerEditor.vue'
import LightQuoteEditor from '../../components/sales-lite/LightQuoteEditor.vue'
import { useEditProtection } from '../../composables/useEditProtection.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import { useRegister } from '../../composables/useRegister.js'
import { useResource } from '../../composables/useResource.js'
import { getSales } from '../../composables/useSalesFlow.js'
import { canSell, currentUser } from '../../stores/auth.js'
import { formatAmount } from '../../stores/baseData.js'
import { contactHref, customerAddress, hasValue, openCustomerFromRow } from '../../utils/customerDetails.js'

const router = useRouter()
const keyword = usePageQuery('keyword')
const customerId = usePageQuery('selected', { record: true })
const pageSize = usePageQuery('page_size')
const sort = usePageQuery('sort')
const { filtersActive, resetFilters } = useQueryFilterReset({ keyword })
const { data, loading, error, refresh } = useRegister('/api/customers', () => ({
  keyword: keyword.value, recent_followup: 1,
  page_size: [20, 50, 100].includes(Number(pageSize.value)) ? Number(pageSize.value) : 50,
  sort: ['name_asc', 'name_desc'].includes(sort.value) ? sort.value : 'updated_desc'
}), customerId, { retainData: true, page: usePageQuery('page') })
const selected = computed(() => data.value?.selected?.customer_id === customerId.value ? data.value.selected : null)
const address = computed(() => customerAddress(selected.value || {}))
const editor = ref(null)
const activeTab = ref('overview')
const tabs = { follow: '跟进记录', quotes: '报价记录', orders: '销售订单' }
const counts = ref({})
const tones = { 已接受: 'success', 已转单: 'success', 已签收: 'success', 已拒绝: 'danger', 已取消: 'muted' }
const busy = computed(() => loading.value || !!error.value || !!editor.value)

function selectRow(row, column, event) {
  if (openCustomerFromRow(event, window.getSelection()?.toString())) customerId.value = row.customer_id
}
function selectName(row) {
  if (!window.getSelection()?.toString().trim()) customerId.value = row.customer_id
}
function sortChanged({ order }) {
  sort.value = order === 'ascending' ? 'name_asc' : order === 'descending' ? 'name_desc' : ''
}
function edit(customer = null, focusField) {
  if (canSell.value && !editor.value) editor.value = { customer, focusField }
}
function customerSaved(id) {
  const created = !editor.value.customer
  editor.value = null
  ElMessage.success('客户资料已保存')
  if (created && id) customerId.value = id
  else refresh()
}

// One active request for the visible tab. Switching tabs or customers invalidates the previous response.
const history = useResource(async (kind, id, page, signal) => {
  if (kind === 'follow') {
    const { follows } = await getSales('customer', { id }, signal)
    if (!Array.isArray(follows)) throw Error('跟进记录响应无效，请重试')
    return { items: follows }
  }
  const path = kind === 'quotes' ? '/api/quotations' : '/api/sales-orders'
  const { data } = await axios.get(path, { params: { customer: id, page }, signal, timeout: 15000 })
  if (!Array.isArray(data?.items) || !Number.isSafeInteger(data.total)) throw Error('关联记录响应无效，请重试')
  return data
}, { retainData: (args, previous) => JSON.stringify(args) === JSON.stringify(previous) })
const { data: records, loading: reading, error: readError } = history
const quotes = computed(() => activeTab.value === 'quotes')
const historyPage = ref(1)
function loadHistory(page = 1) {
  if (!selected.value || activeTab.value === 'overview') return
  historyPage.value = page
  return history.load(activeTab.value, customerId.value, page)
}
watch([activeTab, () => selected.value?.customer_id], () => {
  history.reset()
  loadHistory()
})
watch(records, result => {
  if (result?.total != null) counts.value[activeTab.value] = result.total
})
function count(kind) {
  if (activeTab.value === kind && readError.value) return '读取失败'
  return counts.value[kind] ?? selected.value?.[kind === 'quotes' ? 'quotation_count' : 'order_count'] ?? '…'
}

const note = ref('')
const savingNote = ref(false)
const noteGuard = useEditProtection({
  key: 'sales-lite:follow', state: () => note.value, busy: savingNote, persistDraft: false,
  discardMessage: '跟进内容尚未保存，离开后会丢失。'
})
async function saveFollowup() {
  if (!canSell.value || !selected.value || busy.value || savingNote.value || !note.value.trim()) return
  savingNote.value = true
  try {
    await addLightFollowup({
      id: customerId.value, note: note.value.trim(), owner: currentUser.value.username, status: '跟进中'
    })
    note.value = ''
    noteGuard.markSaved()
    ElMessage.success('跟进记录已保存')
    if (activeTab.value === 'follow') loadHistory()
    refresh()
  } catch (cause) {
    ElMessage.error(cause.response?.data?.error || '跟进保存失败，请重试')
  } finally {
    savingNote.value = false
  }
}
const followTime = value => new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false })

const quoteId = ref('')
const creatingQuote = ref(false)
const quoteRequest = useResource(async (id, customer, signal) => {
  const { data } = await axios.get('/api/quotations', { params: { selected: id, customer }, signal, timeout: 15000 })
  const quote = data?.selected
  if (quote?.quotation_id !== id || quote.customer_id !== customer || !Array.isArray(quote.items)) {
    throw Error('未找到该客户的完整报价，请重新加载')
  }
  return quote
})
const { data: quoteDetail, error: quoteError, loading: readingQuote } = quoteRequest
function closeQuote() {
  quoteRequest.reset()
  quoteId.value = ''
  creatingQuote.value = false
}
function openQuote(id) {
  closeQuote()
  if (!selected.value) return
  if (!id) {
    creatingQuote.value = canSell.value
    return
  }
  quoteId.value = id
  return quoteRequest.load(id, customerId.value)
}
function quoteSaved(id) {
  if (quotes.value) loadHistory()
  else activeTab.value = 'quotes'
  openQuote(id)
}
watch(customerId, () => {
  // Keep the list mounted for focus restoration, but never reuse an earlier visit's detail.
  if (data.value?.selected) data.value = { ...data.value, selected: null }
  activeTab.value = 'overview'
  counts.value = {}
  note.value = ''
  noteGuard.markSaved()
  editor.value = null
  closeQuote()
})
</script>

<template>
  <LightCustomerEditor v-if="editor" :customer="editor.customer" :focus-field="editor.focusField"
    @close="editor = null" @saved="customerSaved" />
  <LightQuoteEditor v-if="selected && (creatingQuote || quoteDetail)" :customer="selected" :quote="quoteDetail"
    @close="closeQuote" @saved="quoteSaved" />
  <DocumentWorkspace record variant="customer" label="客户" id-key="customer_id" :selected="customerId"
    :rows="data?.items" :ready="Boolean(selected)" :loading="loading" :error="error" :busy="savingNote"
    @select="customerId = $event" @retry="refresh()">
    <ListWorkspace title="客户关系" register-label="客户档案" :loading="loading" :error="error"
      :has-data="Boolean(data)" :total="data?.total" count-unit="位客户" :page="data?.page"
      :page-size="data?.page_size" :page-sizes="[20, 50, 100]" :refresh="() => refresh()"
      :filters-active="filtersActive" :reset-filters="resetFilters" :disabled="Boolean(editor)"
      :create-label="canSell ? '新增客户' : undefined" @create="edit()" @page-change="refresh"
      @size-change="pageSize = String($event)">
      <template #filters>
        <div class="crm-search-field">
          <label for="lite-customer-search">搜索客户</label>
          <el-input id="lite-customer-search" v-model="keyword" :prefix-icon="Search"
            placeholder="客户名称、编号、联系人或电话" clearable />
        </div>
      </template>
      <el-table :data="data?.items" row-key="customer_id" @row-click="selectRow" @sort-change="sortChanged"
        :default-sort="sort === 'name_asc' || sort === 'name_desc' ? { prop: 'customer_name', order: sort === 'name_asc' ? 'ascending' : 'descending' } : {}">
        <el-table-column prop="customer_name" label="客户名称 / 编号" sortable="custom" min-width="240">
          <template #default="{ row }">
            <el-button class="crm-customer-name" link type="primary" @click.stop="selectName(row)">{{ row.customer_name }}</el-button>
            <span class="crm-secondary">{{ row.customer_code }}</span>
          </template>
        </el-table-column>
        <el-table-column label="联系人 / 电话" min-width="160">
          <template #default="{ row }">
            {{ row.contact_name || '—' }}<span class="crm-secondary">{{ row.phone || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="recent_followup" label="最近跟进" min-width="200" show-overflow-tooltip />
        <el-table-column prop="shipping_address" label="收货地址" min-width="220" show-overflow-tooltip />
        <el-table-column v-if="canSell" label="操作" width="64" fixed="right">
          <template #default="{ row }">
            <RowActions :label="row.customer_name" :disabled="busy" @command="edit(row)">
              <template #menu><el-dropdown-item command="edit">编辑客户</el-dropdown-item></template>
            </RowActions>
          </template>
        </el-table-column>
        <template #empty>
          <div class="crm-empty"><h3>{{ filtersActive ? '没有找到匹配的客户' : '还没有客户档案' }}</h3></div>
        </template>
      </el-table>
    </ListWorkspace>

    <template #document>
      <header class="document-title">
        <div>
          <h1>{{ selected.customer_name }}</h1>
          <span class="crm-secondary">客户编号 {{ selected.customer_code }}</span>
        </div>
        <div v-if="canSell" class="workspace-actions">
          <el-button :disabled="busy || readingQuote" @click="edit(selected)">编辑客户</el-button>
          <el-button :disabled="busy" @click="router.push({ name: 'sales-lite.orders', query: { new: '1', customer: customerId } })">新建订单</el-button>
          <el-button type="primary" :icon="Plus" :disabled="busy || readingQuote" @click="openQuote()">新建报价</el-button>
        </div>
      </header>
      <RequestState v-if="readingQuote || quoteError" :loading="readingQuote" :error="quoteError" @retry="openQuote(quoteId)" />
      <el-tabs v-model="activeTab" stretch aria-label="客户业务资料">
        <el-tab-pane name="overview" label="客户概览">
          <div class="overview">
            <section class="workspace-card">
              <h2>主要联系人</h2>
              <dl class="document-facts">
                <div v-if="hasValue(selected.contact_name)"><dt>联系人姓名</dt><dd>{{ selected.contact_name }}</dd></div>
                <div v-if="hasValue(selected.phone)"><dt>联系电话</dt>
                  <dd><CopyText :value="selected.phone" label="联系电话" :href="contactHref('phone', selected.phone)" /></dd>
                </div>
                <div v-if="hasValue(selected.email)" class="wide"><dt>电子邮箱</dt>
                  <dd><CopyText :value="selected.email" label="电子邮箱" :href="contactHref('email', selected.email)" /></dd>
                </div>
              </dl>
              <el-button v-if="!hasValue(selected.phone) && canSell" link type="primary" :icon="Plus" :disabled="busy" @click="edit(selected, 'phone')">补充电话</el-button>
              <p v-else-if="!selected.phone && !selected.email" class="muted">未填写联系方式</p>
            </section>
            <section class="workspace-card">
              <h2>地址信息</h2>
              <dl v-if="address || hasValue(selected.shipping_address)" class="document-facts">
                <div v-if="address" class="wide"><dt>详细地址</dt><dd><CopyText :value="address" label="详细地址" /></dd></div>
                <div v-if="hasValue(selected.shipping_address)" class="wide"><dt>收货地址</dt><dd><CopyText :value="selected.shipping_address" label="收货地址" /></dd></div>
              </dl>
              <el-button v-else-if="canSell" link type="primary" :icon="Plus" :disabled="busy" @click="edit(selected, 'address')">补充地址</el-button>
              <p v-else class="muted">未填写地址</p>
            </section>
            <section class="workspace-card wide">
              <h2>商务信息</h2>
              <dl v-if="hasValue(selected.payment_terms) || hasValue(selected.remark)" class="document-facts">
                <div v-if="hasValue(selected.payment_terms)"><dt>付款条件</dt><dd>{{ selected.payment_terms }}</dd></div>
                <div v-if="hasValue(selected.remark)"><dt>备注</dt><dd>{{ selected.remark }}</dd></div>
              </dl>
              <el-button v-else-if="canSell" link type="primary" :icon="Plus" :disabled="busy" @click="edit(selected, 'payment_terms')">补充商务信息</el-button>
              <p v-else class="muted">未填写商务信息</p>
            </section>
          </div>
        </el-tab-pane>
        <el-tab-pane v-for="(label, kind) in tabs" :key="kind" :name="kind"
          :label="kind === 'follow' ? label : label + '（' + count(kind) + '）'">
          <section v-if="activeTab === kind" class="workspace-card">
            <form v-if="activeTab === 'follow' && canSell" class="follow-form" @submit.prevent="saveFollowup">
              <label for="lite-follow-note">跟进内容</label>
              <el-input id="lite-follow-note" v-model="note" type="textarea" :rows="3" maxlength="2000"
                show-word-limit :disabled="savingNote" placeholder="记录沟通内容和客户需求" />
              <el-button type="primary" native-type="submit" :loading="savingNote" :disabled="busy || !note.trim()">保存跟进</el-button>
            </form>
            <RequestState :loading="reading" :error="readError" :has-data="Boolean(records)" @retry="loadHistory(historyPage)">
              <template v-if="activeTab === 'follow'">
                <p v-if="records?.items.length === 0" class="muted">暂无跟进记录</p>
                <article v-for="item in records?.items" :key="item.id" class="follow-note">
                  <span class="crm-secondary">{{ item.owner_name }} · {{ followTime(item.created_at) }}</span>
                  <p>{{ item.note }}</p>
                </article>
              </template>
              <template v-else-if="records">
                <el-table :data="records.items" :row-key="quotes ? 'quotation_id' : 'order_id'"
                  :empty-text="quotes ? '暂无报价记录' : '暂无销售订单'">
                  <el-table-column :label="quotes ? '报价单编号' : '订单编号'" min-width="190">
                    <template #default="{ row }">
                      <el-button v-if="quotes" link type="primary" :disabled="readingQuote" @click="openQuote(row.quotation_id)">
                        {{ row.quotation_number }} / V{{ row.revision }}
                      </el-button>
                      <router-link v-else :to="{ name: 'sales-lite.orders', query: { selected: row.order_id } }">{{ row.order_id }}</router-link>
                    </template>
                  </el-table-column>
                  <el-table-column v-if="quotes" prop="title" label="报价主题" min-width="180" />
                  <el-table-column :prop="quotes ? 'quote_date' : 'order_date'" :label="quotes ? '报价日期' : '订单日期'" min-width="120" />
                  <el-table-column :label="quotes ? '含税总额' : '订单金额'" align="right" min-width="150">
                    <template #default="{ row }">
                      {{ formatAmount(row.pricing_mode === 'legacy' ? row.amount : row.grand_total) }} {{ quotes ? row.currency : 'CNY' }}
                    </template>
                  </el-table-column>
                  <el-table-column v-if="!quotes" prop="due_date" label="承诺交付日期" min-width="130" />
                  <el-table-column :label="quotes ? '报价状态' : '订单状态'" min-width="106">
                    <template #default="{ row }"><StatusLabel :tone="tones[row.status]">{{ quotes && row.converted_order_id ? '已转订单' : row.status }}</StatusLabel></template>
                  </el-table-column>
                </el-table>
                <el-pagination v-if="records.total > records.page_size" layout="prev, pager, next" :current-page="records.page"
                  :page-size="records.page_size" :total="records.total" @current-change="loadHistory" />
              </template>
            </RequestState>
          </section>
        </el-tab-pane>
      </el-tabs>
    </template>
  </DocumentWorkspace>
</template>

<style scoped>
h1, h2 { margin: 0; overflow-wrap: anywhere; }
h1 { font-size: 22px; }
h2 { font-size: 16px; margin-bottom: 12px; }
.overview { display: grid; grid-template-columns: minmax(0, 11fr) minmax(0, 9fr); gap: var(--workspace-spacing); }
.overview .wide { grid-column: 1 / -1; }
.workspace-card { min-width: 0; border-radius: 12px; }
.follow-form { display: grid; gap: 8px; margin-bottom: 16px; }
.follow-form .el-button { justify-self: end; }
.follow-note { border-top: 1px solid var(--edge); padding-top: 12px; }
.follow-note p { white-space: pre-wrap; overflow-wrap: anywhere; margin: 4px 0 12px; }
.el-pagination { margin-top: 16px; justify-content: flex-end; }
.el-table a { color: var(--accent); }
@container (max-width: 800px) {
  .overview { grid-template-columns: 1fr; }
}
</style>
