<script setup>
import PageHeading from '../../components/common/PageHeading.vue'
import StatusLabel from '../../components/common/StatusLabel.vue'
import { Search } from '@element-plus/icons-vue'
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { events, eventTypes, orders } from '../../config/preview.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
const route = useRoute()
const router = useRouter()
const category = usePageQuery('category')
const order = usePageQuery('order')
const keyword = usePageQuery('keyword')
const eventId = usePageQuery('event')
const rows = computed(() => events.filter(e => (!category.value || e.type === category.value) &&
  (!order.value || e.order === order.value) && (e.title + e.source + e.id).includes(keyword.value.trim())))
const detail = computed(() => events.find(e => e.id === eventId.value))
function switchView(name) { router.push({name, query:route.query}) }
</script>
<template>
  <PageHeading title="生产事件中心"><el-radio-group :model-value="route.name" size="small" @update:model-value="switchView">
    <el-radio-button value="events.feed">列表</el-radio-button><el-radio-button value="events.timeline">时间轴</el-radio-button></el-radio-group></PageHeading>
  <section class="panel"><div class="filter-row">
    <el-select v-model="category" clearable placeholder="全部事件分类" aria-label="事件分类"><el-option v-for="t in eventTypes" :key="t" :value="t" /></el-select>
    <el-select v-model="order" clearable placeholder="全部订单" aria-label="关联订单"><el-option v-for="o in orders" :key="o.id" :value="o.id" /></el-select>
    <el-input v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索事件" aria-label="搜索事件" />
    <el-button v-if="category || order || keyword" text size="small" @click="router.replace({query:{...route.query,category:undefined,order:undefined,keyword:undefined}})">清除筛选</el-button>
    <small class="result-count">{{ rows.length }} 条事件</small></div>
    <el-table v-if="route.name === 'events.feed'" :data="rows" empty-text="无匹配事件" @row-click="e => eventId = e.id">
      <el-table-column prop="time" label="时间" width="76" /><el-table-column label="分类" min-width="130"><template #default="{row}"><StatusLabel :tone="row.exception ? 'danger' : 'neutral'">{{ row.type }}</StatusLabel></template></el-table-column>
      <el-table-column label="事件" min-width="185"><template #default="{row}"><el-button class="event-title" link @click.stop="eventId = row.id">{{ row.title }}</el-button></template></el-table-column>
      <el-table-column prop="order" label="订单" width="94" />
    </el-table>
    <el-timeline v-else-if="rows.length"><el-timeline-item v-for="e in rows" :key="e.id" :timestamp="e.time" :type="e.exception ? 'warning' : 'primary'">
      <div><StatusLabel :tone="e.exception ? 'danger' : 'neutral'">{{ e.type }}</StatusLabel></div>
      <el-button link @click="eventId = e.id">{{ e.title }}</el-button><small class="object-detail">{{ e.order }} / {{ e.source }}</small>
    </el-timeline-item></el-timeline><el-empty v-else description="无匹配事件" />
  </section>
  <el-dialog :model-value="Boolean(detail)" title="事件详情" width="min(510px, 94vw)" @update:model-value="value => { if (!value) eventId = '' }">
    <template v-if="detail"><h2>{{ detail.title }}</h2><p>{{ detail.id }} · {{ detail.type }} · {{ detail.time }}</p>
      <p>来源单位 · {{ detail.source }}</p><router-link :to="{name:'sales.orders',query:{order:detail.order}}">查看订单 {{ detail.order }} →</router-link></template>
  </el-dialog>
</template>
