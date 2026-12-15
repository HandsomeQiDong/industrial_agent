<script setup>
import AppliedFilters from '../../components/common/AppliedFilters.vue'
import ResetFiltersButton from '../../components/common/ResetFiltersButton.vue'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import TableToolbar from '../../components/common/TableToolbar.vue'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Search } from '@element-plus/icons-vue'
import PageHeading from '../../components/common/PageHeading.vue'
import RequestState from '../../components/RequestState.vue'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useRegister } from '../../composables/useRegister.js'

const route = useRoute()
const router = useRouter()
const category = usePageQuery('category')
const order = usePageQuery('order')
const keyword = usePageQuery('keyword')
const event = usePageQuery('event')
const file = usePageQuery('file')
const selected = computed(() => event.value || file.value)
const { data, loading, error, refresh } = useRegister('/api/production-events',
  () => ({ category: category.value, order: order.value, keyword: keyword.value,
    by_file: file.value && !event.value ? '1' : undefined }), selected)
const detail = computed(() => data.value?.selected)
const expandedFiles = ref([])
watch(selected, () => { expandedFiles.value = file.value ? [file.value] : [] }, { immediate: true })
const fileFields = {
  file_id: '附件编号', file_name: '文件名', file_category: '附件分类', content_type: '文件类型',
  file_size: '文件大小（字节）', file_path: '存储路径', sha256: 'SHA256', remark: '附件备注',
}
const eventFields = {
  event_id: '事件编号', event_type: '事件分类', remark: '事件备注', source: '来源渠道',
  source_id: '来源实例', source_event_id: '来源事件号', device_id: '采集设备',
  work_order_id: '工单', operation_id: '工序', operator_id: '操作人员',
  equipment_id: '设备', material_id: '物料', material_batch_id: '物料批次',
  workstation_id: '工位', process_route_id: '工艺路线', schema_version: '数据版本'
}
function time(value) {
  return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false })
}
function switchView(name) { router.push({ name, query: route.query }) }
function selectEvent(id) {
  router.replace({ query: { ...route.query, event: id || undefined, file: undefined } })
}
const { filtersActive, resetFilters } = useQueryFilterReset({keyword,category,order})
</script>
<template>
  <PageHeading title="生产事件中心">
    <el-radio-group :model-value="route.name" size="small" @update:model-value="switchView">
      <el-radio-button value="events.feed">列表</el-radio-button><el-radio-button value="events.timeline">时间轴</el-radio-button>
    </el-radio-group>
  </PageHeading>
  <section class="panel">
    <TableToolbar class="filter-row" :loading="loading" :refresh="()=>refresh()">
      <el-select v-model="category" clearable placeholder="全部事件分类" aria-label="事件分类">
        <el-option v-for="item in data?.categories" :key="item" :value="item" />
      </el-select>
      <el-select v-model="order" filterable clearable placeholder="全部订单" aria-label="关联订单">
        <el-option v-for="id in data?.orders" :key="id" :value="id" />
      </el-select>
      <el-input v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索事件或订单" aria-label="搜索事件" />
      <ResetFiltersButton :active="filtersActive" :action="resetFilters" />
      <small v-if="data" class="result-count">{{ data.total }} 条事件</small>
    </TableToolbar><AppliedFilters/>
    <RequestState :loading="loading" :error="error" @retry="refresh()">
      <el-table v-if="route.name === 'events.feed'" :data="data?.items" row-key="event_id"
        empty-text="无匹配事件" @row-click="row => selectEvent(row.event_id)">
        <el-table-column label="事件时间" min-width="145"><template #default="{row}">{{ time(row.occurred_at) }}</template></el-table-column>
        <el-table-column prop="event_type" label="事件分类" min-width="110" />
        <el-table-column label="事件" min-width="160"><template #default="{row}">
          <el-button link type="primary" @click.stop="selectEvent(row.event_id)">{{ row.title }}</el-button>
        </template></el-table-column>
        <el-table-column prop="source" label="来源渠道" />
        <el-table-column label="关联订单" min-width="110"><template #default="{row}">{{ row.order_id ?? '—' }}</template></el-table-column>
      </el-table>
      <el-timeline v-else-if="data?.items.length">
        <el-timeline-item v-for="row in data.items" :key="row.event_id" :timestamp="time(row.occurred_at)">
          <el-button link type="primary" @click="selectEvent(row.event_id)">{{ row.title }}</el-button>
          <small class="object-detail">{{ row.event_type }} · {{ row.order_id ?? '无关联订单' }}</small>
        </el-timeline-item>
      </el-timeline>
      <el-empty v-else description="无匹配事件" />
      <el-pagination v-if="data && data.total > data.page_size" layout="prev, pager, next"
        :current-page="data.page" :page-size="data.page_size" :total="data.total" @current-change="refresh" />
    </RequestState>
  </section>
  <el-dialog :model-value="Boolean(selected && data)" title="生产事件详情" width="min(680px, 94vw)" @update:model-value="open => { if (!open) selectEvent('') }">
    <template v-if="detail">
      <el-descriptions :column="1" border>
        <el-descriptions-item v-for="(label, key) in eventFields" :key="key" :label="label">{{ detail[key] ?? '—' }}</el-descriptions-item>
        <el-descriptions-item label="事件时间">{{ time(detail.occurred_at) }}</el-descriptions-item>
        <el-descriptions-item label="接收时间">{{ time(detail.received_at) }}</el-descriptions-item>
        <el-descriptions-item label="事件数据"><pre class="event-payload">{{ JSON.stringify(detail.payload, null, 2) }}</pre></el-descriptions-item>
        <el-descriptions-item label="关联订单"><router-link v-if="detail.order_id" :to="{name:'sales.orders',query:{order:detail.order_id}}">{{ detail.order_id }}</router-link><span v-else>—</span></el-descriptions-item>
        <el-descriptions-item v-if="detail.source==='production-execution'&&detail.work_order_id" label="关联工单"><router-link :to="{name:'planning.work-orders',query:{workOrder:detail.work_order_id}}">打开生产工单</router-link></el-descriptions-item>
      </el-descriptions>
      <h3>关联附件（{{ detail.files.length }}）</h3>
      <p v-if="!detail.files.length">暂无附件</p>
      <el-collapse v-else v-model="expandedFiles" :key="detail.event_id">
        <el-collapse-item v-for="attachment in detail.files" :key="attachment.file_id" :name="attachment.file_id" :title="attachment.file_name">
          <el-descriptions :column="1" border>
            <el-descriptions-item v-for="(label, key) in fileFields" :key="key" :label="label">{{ attachment[key] ?? '—' }}</el-descriptions-item>
            <el-descriptions-item label="附件登记时间">{{ time(attachment.created_at) }}</el-descriptions-item>
          </el-descriptions>
        </el-collapse-item>
      </el-collapse>
    </template>
    <el-empty v-else description="未找到该事件" />
  </el-dialog>
</template>
<style scoped>
.event-payload { white-space: pre-wrap; overflow-wrap: anywhere; margin: 0; }
</style>
