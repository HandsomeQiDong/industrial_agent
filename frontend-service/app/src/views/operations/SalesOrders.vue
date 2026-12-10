<script setup>
import { Search } from '@element-plus/icons-vue'
import { useRoute, useRouter } from 'vue-router'
import PageHeading from '../../components/common/PageHeading.vue'
import RequestState from '../../components/RequestState.vue'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useRegister } from '../../composables/useRegister.js'

const keyword = usePageQuery('keyword')
const category = usePageQuery('category')
const order = usePageQuery('order')
const route = useRoute()
const router = useRouter()
const { data, loading, error, refresh } = useRegister('/api/orders',
  () => ({ keyword: keyword.value, category: category.value }), order)
const details = {
  order_id: '订单号', customer: '客户', product: '产品', product_model: '规格型号', status: '状态',
  quantity: '数量', unit: '单位', unit_price: '单价（元）', amount: '金额（元）', priority: '优先级',
  order_date: '下单日期', due_date: '计划交付', actual_delivery_date: '实际交付', remark: '备注',
  created_at: '创建时间', updated_at: '更新时间'
}
</script>
<template>
  <PageHeading title="销售订单"><el-button @click="refresh()">刷新</el-button></PageHeading>
  <div class="register-layout" :class="{'with-selection': order}">
    <section class="panel">
      <div class="filter-row">
        <el-input v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索订单、客户或产品" aria-label="搜索订单" />
        <el-select v-model="category" clearable placeholder="全部状态" aria-label="状态">
          <el-option v-for="item in data?.categories" :key="item" :value="item" />
        </el-select>
        <el-button v-if="keyword || category" text size="small" @click="router.replace({query:{...route.query,keyword:undefined,category:undefined}})">清除筛选</el-button>
        <small v-if="data" class="result-count">{{ data.total }} 条订单</small>
      </div>
      <RequestState :loading="loading" :error="error" @retry="refresh()">
        <el-table :data="data?.items" row-key="order_id" highlight-current-row :current-row-key="order"
          empty-text="无匹配订单" @row-click="row => order = row.order_id">
          <el-table-column label="订单号" min-width="120"><template #default="{row}">
            <el-button link type="primary" @click.stop="order = row.order_id">{{ row.order_id }}</el-button>
          </template></el-table-column>
          <el-table-column prop="customer" label="客户" min-width="110" />
          <el-table-column prop="product" label="产品" min-width="110" />
          <el-table-column prop="status" label="订单状态" min-width="90" />
          <el-table-column label="数量"><template #default="{row}">{{ row.quantity }} {{ row.unit }}</template></el-table-column>
          <el-table-column label="金额（元）" min-width="110"><template #default="{row}">{{ row.amount ?? '未报价' }}</template></el-table-column>
          <el-table-column prop="due_date" label="计划交付" min-width="110" />
        </el-table>
        <el-pagination v-if="data && data.total > data.page_size" layout="prev, pager, next"
          :current-page="data.page" :page-size="data.page_size" :total="data.total" @current-change="refresh" />
      </RequestState>
    </section>
    <section v-if="order" class="panel detail-block">
      <div class="toolbar"><h2>订单详情</h2><el-button text @click="order = ''">收起</el-button></div>
      <template v-if="data?.selected">
        <el-descriptions :column="1" border><el-descriptions-item v-for="(label, key) in details" :key="key" :label="label">
          {{ data.selected[key] ?? '—' }}
        </el-descriptions-item></el-descriptions>
        <router-link class="details-link" :to="{name:'events.feed',query:{order}}">查看关联事件附件 →</router-link>
      </template>
      <el-empty v-else-if="data" description="未找到该订单" />
    </section>
  </div>
</template>
