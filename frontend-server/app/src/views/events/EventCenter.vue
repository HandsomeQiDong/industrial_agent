<script setup>
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import ColumnFilter from '../../components/common/ColumnFilter.vue'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import DocumentDrawer from '../../components/common/DocumentDrawer.vue'

import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Search } from '@element-plus/icons-vue'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useRegister } from '../../composables/useRegister.js'

const route = useRoute()
const router = useRouter()
const category = usePageQuery('category')
const order = usePageQuery('order')
const keyword = usePageQuery('keyword')
const event = usePageQuery('event', { record:true, clear:['file'] })
const file = usePageQuery('file')
const selected = computed(() => event.value || file.value)
const { data, loading, error, refresh } = useRegister('/api/production-events',
  () => ({ category: category.value, order: order.value, keyword: keyword.value,
    by_file: file.value && !event.value ? '1' : undefined }), selected, {retainData:true})
const payloadOpen = ref(false)
const detail = computed(() => {
  const row = data.value?.selected
  if (event.value) return row?.event_id===event.value ? row : null
  return row?.files?.some(item=>item.file_id===file.value) ? row : null
})
const expandedFiles = ref([])
watch(selected, () => { payloadOpen.value=false; expandedFiles.value = file.value ? [file.value] : [] }, { immediate: true })
const fileFields = {
  file_id: '附件编号', file_name: '文件名', file_category: '附件分类', content_type: '文件类型',
  file_size: '文件大小（字节）', file_path: '存储路径', sha256: 'SHA256', remark: '附件备注',
}
const eventFields = {
  event_type: '事件分类', remark: '事件备注', source: '来源渠道',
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
  event.value = id
}
const { filtersActive, resetFilters } = useQueryFilterReset({keyword,category,order})
</script>
<template>
  <DocumentWorkspace record label="生产事件中心" :selected="selected" :rows="data?.items" id-key="event_id"
    :ready="Boolean(detail)" :loading="loading" :error="error" @select="selectEvent" @retry="refresh()">
    <ListWorkspace title="生产事件中心" register-label="生产事件" :loading="loading" :error="error"
      :has-data="Boolean(data)" :total="data?.total" count-unit="条事件" :page="data?.page" :page-size="data?.page_size"
      :refresh="()=>refresh()" :filters-active="filtersActive" :reset-filters="resetFilters" @page-change="refresh">
      <template #heading-actions>
    <el-radio-group :model-value="route.name" size="small" @update:model-value="switchView">
      <el-radio-button value="events.feed">列表</el-radio-button><el-radio-button value="events.timeline">时间轴</el-radio-button>
    </el-radio-group>
      </template>
      <template #filters>
        <label class="crm-search-field"><span>搜索事件</span>
          <el-input v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索事件或订单" aria-label="搜索事件" />
        </label>
        <template v-if="route.name==='events.timeline'">
      <div class="crm-status-field"><label for="event-kind">事件分类</label>
      <el-select id="event-kind" v-model="category" clearable placeholder="全部事件分类" aria-label="事件分类">
        <el-option v-for="item in data?.categories" :key="item" :value="item" />
      </el-select>
      </div>
        </template>
      <div class="crm-status-field"><label for="event-order">关联订单</label>
      <el-select id="event-order" v-model="order" filterable clearable placeholder="全部订单" aria-label="关联订单">
        <el-option v-for="id in data?.orders" :key="id" :value="id" />
      </el-select>
      </div>
      </template>
      <el-table v-if="route.name === 'events.feed'" :data="data?.items" row-key="event_id"
        empty-text="无匹配事件" @row-click="row => selectEvent(row.event_id)">
        <el-table-column label="事件时间" min-width="145"><template #default="{row}">{{ time(row.occurred_at) }}</template></el-table-column>
        <el-table-column prop="event_type" label="事件分类" min-width="120"><template #header><ColumnFilter label="事件分类" :model-value="category" :options="data?.categories||[]" :allow-empty="false" @apply="category=$event.value"/></template></el-table-column>
        <el-table-column label="事件" min-width="160"><template #default="{row}">
          <el-button link class="crm-record-link" @click.stop="selectEvent(row.event_id)">{{ row.title }}</el-button>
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
    </ListWorkspace>
    <template #document>
      <header class="document-title">
        <h2>{{detail.title}}</h2><span class="crm-secondary">{{detail.event_id}}</span>
        <div class="workspace-actions">
          <router-link v-if="detail.order_id" :to="{name:'sales.orders',query:{order:detail.order_id}}">订单 {{detail.order_id}} →</router-link>
          <router-link v-if="detail.source==='production-execution'&&detail.work_order_id" :to="{name:'planning.work-orders',query:{workOrder:detail.work_order_id}}">关联工单 →</router-link>
          <el-button @click="payloadOpen=true">事件数据</el-button>
        </div>
      </header>
      <section class="document-group">
        <h3>事件信息</h3>
        <dl class="document-facts">
          <div><dt>事件时间</dt><dd>{{time(detail.occurred_at)}}</dd></div>
          <div><dt>接收时间</dt><dd>{{time(detail.received_at)}}</dd></div>
          <div v-for="(label,key) in eventFields" :key="key"><dt>{{label}}</dt><dd>{{detail[key]??'—'}}</dd></div>
        </dl>
      </section>
      <section class="document-group">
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
      </section>
      <DocumentDrawer :open="payloadOpen" title="事件数据" @close="payloadOpen=false">
        <pre class="event-payload">{{ JSON.stringify(detail.payload,null,2) }}</pre>
      </DocumentDrawer>
    </template>
  </DocumentWorkspace>
</template>
<style scoped>
.event-payload { white-space: pre-wrap; overflow-wrap: anywhere; margin: 0; }
</style>
