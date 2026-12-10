<script setup>
import { computed } from 'vue'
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
const { data, loading, error, refresh } = useRegister('/api/production-event-files',
  () => ({ category: category.value, order: order.value, keyword: keyword.value, event: event.value }), file)
const detail = computed(() => data.value?.selected)
const fields = {
  file_id: '附件编号', file_name: '文件名', file_category: '附件分类', content_type: '文件类型',
  file_size: '文件大小（字节）', file_path: '存储路径', sha256: 'SHA256', remark: '附件备注',
  event_id: '事件编号', event_type: '事件分类', source: '事件来源'
}
function time(value) {
  return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false })
}
function switchView(name) { router.push({ name, query: route.query }) }
function clearFilters() {
  router.replace({ query: { ...route.query, category: undefined, order: undefined, keyword: undefined, event: undefined } })
}
</script>
<template>
  <PageHeading title="生产事件中心"><el-button @click="refresh()">刷新</el-button>
    <el-radio-group :model-value="route.name" size="small" @update:model-value="switchView">
      <el-radio-button value="events.feed">列表</el-radio-button><el-radio-button value="events.timeline">时间轴</el-radio-button>
    </el-radio-group>
  </PageHeading>
  <section class="panel">
    <div class="filter-row">
      <el-select v-model="category" clearable placeholder="全部事件分类" aria-label="事件分类">
        <el-option v-for="item in data?.categories" :key="item" :value="item" />
      </el-select>
      <el-select v-model="order" filterable clearable placeholder="全部订单" aria-label="关联订单">
        <el-option v-for="id in data?.orders" :key="id" :value="id" />
      </el-select>
      <el-input v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索文件名或事件" aria-label="搜索附件" />
      <el-button v-if="category || order || keyword || event" text size="small" @click="clearFilters">清除筛选</el-button>
      <small v-if="data" class="result-count">{{ data.total }} 条附件记录</small>
    </div>
    <RequestState :loading="loading" :error="error" @retry="refresh()">
      <el-table v-if="route.name === 'events.feed'" :data="data?.items" row-key="file_id"
        empty-text="无匹配的事件附件" @row-click="row => file = row.file_id">
        <el-table-column label="事件时间" min-width="145"><template #default="{row}">{{ time(row.occurred_at) }}</template></el-table-column>
        <el-table-column prop="event_type" label="事件分类" min-width="110" />
        <el-table-column label="文件名" min-width="160"><template #default="{row}">
          <el-button link type="primary" @click.stop="file = row.file_id">{{ row.file_name }}</el-button>
        </template></el-table-column>
        <el-table-column label="附件分类"><template #default="{row}">{{ row.file_category ?? '—' }}</template></el-table-column>
        <el-table-column label="关联订单" min-width="110"><template #default="{row}">{{ row.order_id ?? '—' }}</template></el-table-column>
      </el-table>
      <el-timeline v-else-if="data?.items.length">
        <el-timeline-item v-for="row in data.items" :key="row.file_id" :timestamp="time(row.occurred_at)">
          <el-button link type="primary" @click="file = row.file_id">{{ row.file_name }}</el-button>
          <small class="object-detail">{{ row.event_type }} · {{ row.order_id ?? '无关联订单' }}</small>
        </el-timeline-item>
      </el-timeline>
      <el-empty v-else description="无匹配的事件附件" />
      <el-pagination v-if="data && data.total > data.page_size" layout="prev, pager, next"
        :current-page="data.page" :page-size="data.page_size" :total="data.total" @current-change="refresh" />
    </RequestState>
  </section>
  <el-dialog :model-value="Boolean(file && data)" title="事件附件详情" width="min(620px, 94vw)" @update:model-value="open => { if (!open) file = '' }">
    <template v-if="detail">
      <el-descriptions :column="1" border>
        <el-descriptions-item v-for="(label, key) in fields" :key="key" :label="label">{{ detail[key] ?? '—' }}</el-descriptions-item>
        <el-descriptions-item label="事件时间">{{ time(detail.occurred_at) }}</el-descriptions-item>
        <el-descriptions-item label="附件登记时间">{{ time(detail.created_at) }}</el-descriptions-item>
        <el-descriptions-item label="关联订单"><router-link v-if="detail.order_id" :to="{name:'sales.orders',query:{order:detail.order_id}}">{{ detail.order_id }}</router-link><span v-else>—</span></el-descriptions-item>
      </el-descriptions>
    </template>
    <el-empty v-else description="未找到该附件" />
  </el-dialog>
</template>
