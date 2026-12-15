<script setup>
import AppliedFilters from '../../components/common/AppliedFilters.vue'
import ResetFiltersButton from '../../components/common/ResetFiltersButton.vue'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import PageHeading from '../../components/common/PageHeading.vue'
import StatusLabel from '../../components/common/StatusLabel.vue'
import { Search } from '@element-plus/icons-vue'
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { orders, inspections } from '../../config/preview.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
const route = useRoute()
const router = useRouter()
const keyword = usePageQuery('keyword')
const category = usePageQuery('category')
const quality = computed(() => route.meta.section === 'quality')
const base = computed(() => quality.value
  ? inspections.filter(i => i.stage === route.path.split('/').at(-1)).map(i => ({...i, name:i.subject, status:i.result}))
  : orders.map(o => ({...o, order:o.id, id:o.workOrder, name:o.product})))
const rows = computed(() => base.value.filter(row => (!category.value || row.status === category.value) &&
  [row.id,row.name,row.order].join(' ').toLowerCase().includes(keyword.value.trim().toLowerCase())))
const categories = computed(() => [...new Set(base.value.map(r => r.status))])
const selectedId = computed(() => quality.value ? route.query.inspection : route.query.workOrder)
const selected = computed(() => base.value.find(r => r.id === selectedId.value))
function show(row) {
  router.replace({ query:{ ...route.query, order:row.order, workOrder:row.workOrder, inspection:quality.value ? row.id : undefined } })
}
function close() { router.replace({ query:{ ...route.query, order:undefined, workOrder:undefined, inspection:undefined } }) }
const { filtersActive, resetFilters } = useQueryFilterReset({keyword,category})
</script>
<template>
  <PageHeading :title="route.meta.title" />
  <div class="register-layout" :class="{'with-selection':selectedId}">
  <section class="panel"><div class="filter-row">
    <el-input v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索编号或名称" aria-label="搜索编号或名称" />
    <el-select v-model="category" clearable placeholder="全部状态" aria-label="状态"><el-option v-for="c in categories" :key="c" :value="c" /></el-select>
    <ResetFiltersButton :active="filtersActive" :action="resetFilters" />
    <small class="result-count">{{ rows.length }} 条记录</small>
  </div>
  <AppliedFilters/>
  <el-table row-key="id" highlight-current-row :current-row-key="selectedId" :data="rows" empty-text="没有匹配的示例记录" @row-click="show">
    <el-table-column :label="quality ? '检验单号' : '工单号'" min-width="108">
      <template #default="{row}"><el-button link type="primary" @click.stop="show(row)"><span class="object-id">{{ row.id }}</span></el-button></template>
    </el-table-column>
    <el-table-column prop="name" :label="quality ? '检验对象' : '阀门产品'" min-width="112" />
    <el-table-column :label="quality ? '检验结果' : '当前工序'" min-width="100"><template #default="{row}">
      <StatusLabel :tone="quality ? (row.status === '合格' ? 'success' : 'warning') : 'info'">{{ row.status }}</StatusLabel>
    </template></el-table-column>
    <el-table-column v-if="!quality" label="完成进度" min-width="100"><template #default="{row}"><el-progress :percentage="row.progress" /></template></el-table-column>
    <el-table-column v-if="quality" prop="order" label="关联订单" />
  </el-table></section>
  <section v-if="selectedId" class="panel detail-block">
    <div class="toolbar"><h2>{{ selectedId }} · 记录详情</h2><el-button text @click="close">收起</el-button></div>
    <el-empty v-if="!selected" description="当前预览中未找到该记录" />
    <template v-else>
      <el-descriptions border :column="1"><el-descriptions-item label="对象">{{ selected.name }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ selected.status }}</el-descriptions-item>
        <el-descriptions-item label="关联订单">{{ selected.order }}</el-descriptions-item>
        <el-descriptions-item v-if="!quality" label="规格 / 数量">{{ selected.spec }} · {{ selected.qty }} 件</el-descriptions-item>
      </el-descriptions>
      <router-link class="details-link" :to="{ name:'events.feed',query:{order:selected.order} }">查看关联生产事件 →</router-link>
    </template>
  </section>
  </div>
</template>
