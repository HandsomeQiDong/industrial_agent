<script setup>
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import ColumnFilter from '../../components/common/ColumnFilter.vue'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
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
  router[selectedId.value?'replace':'push']({ query:{ ...route.query, order:row.order, workOrder:row.workOrder, inspection:quality.value ? row.id : undefined } })
}
function close() { router.replace({ query:{ ...route.query, order:undefined, workOrder:undefined, inspection:undefined } }) }
const { filtersActive, resetFilters } = useQueryFilterReset({keyword,category})
</script>
<template>
  <DocumentWorkspace record :label="route.meta.title" :selected="selectedId" :rows="rows" id-key="id"
    :ready="Boolean(selected)" @select="id=>id?show(rows.find(row=>row.id===id)):close()">
    <ListWorkspace :title="route.meta.title" :register-label="route.meta.title" has-data :total="rows.length"
      :page-size="0" :filters-active="filtersActive" :reset-filters="resetFilters">
      <template #filters>
        <label class="crm-search-field"><span>搜索记录</span><el-input v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索编号或名称" aria-label="搜索编号或名称" /></label>
      </template>
  <el-table row-key="id" highlight-current-row :current-row-key="selectedId" :data="rows" empty-text="没有匹配的示例记录" @row-click="show">
    <el-table-column :label="quality ? '检验单号' : '工单号'" min-width="108">
      <template #default="{row}"><el-button link type="primary" @click.stop="show(row)"><span class="object-id">{{ row.id }}</span></el-button></template>
    </el-table-column>
    <el-table-column prop="name" :label="quality ? '检验对象' : '阀门产品'" min-width="112" />
    <el-table-column :label="quality ? '检验结果' : '当前工序'" min-width="120"><template #header><ColumnFilter :label="quality?'检验结果':'当前工序'" :model-value="category" :options="categories" :allow-empty="false" @apply="category=$event.value"/></template><template #default="{row}">
      <StatusLabel :tone="quality ? (row.status === '合格' ? 'success' : 'warning') : 'info'">{{ row.status }}</StatusLabel>
    </template></el-table-column>
    <el-table-column v-if="!quality" label="完成进度" min-width="100"><template #default="{row}"><el-progress :percentage="row.progress" /></template></el-table-column>
    <el-table-column v-if="quality" prop="order" label="关联订单" />
    </el-table>
    </ListWorkspace>
    <template #document>
      <header class="document-title">
        <h2>{{selected.name}}</h2>
        <StatusLabel :tone="quality ? (selected.status === '合格' ? 'success' : 'warning') : 'info'">{{ selected.status }}</StatusLabel>
        <span class="crm-secondary">{{selected.id}}</span>
        <div class="workspace-actions"><router-link class="details-link" :to="{ name:'events.feed',query:{order:selected.order} }">查看关联生产事件 →</router-link></div>
      </header>
      <dl class="document-facts">
        <div><dt>关联订单</dt><dd>{{selected.order}}</dd></div>
        <div v-if="!quality"><dt>规格 / 数量</dt><dd>{{selected.spec}} · {{selected.qty}} 件</dd></div>
      </dl>
    </template>
  </DocumentWorkspace>
</template>
