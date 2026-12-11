<script setup>
import { useRouter } from 'vue-router'
import { useRegister } from '../composables/useRegister.js'
import RequestState from './RequestState.vue'
const router = useRouter()
const { data, loading, error, refresh } = useRegister('/api/orders', () => ({ featured: '1' }))
function orderLink(row) { return { name: 'sales.orders', query: { order: row.order_id } } }
</script>
<template>
  <section class="panel">
    <div class="toolbar"><h2>重点订单交付</h2><router-link :to="{name:'sales.orders'}">查看全部订单 →</router-link></div>
    <RequestState :loading="loading" :error="error" :has-data="Boolean(data)" @retry="refresh()">
      <el-table :data="data?.items" row-key="order_id" empty-text="暂无重点订单，可在销售订单中点击 ☆ 添加" @row-click="row => router.push(orderLink(row))">
        <el-table-column label="销售订单" min-width="145"><template #default="{row}">
          <router-link :to="orderLink(row)" @click.stop>{{ row.product }}</router-link>
          <small class="object-detail">{{ row.order_id }}</small>
        </template></el-table-column>
        <el-table-column prop="customer" label="客户" />
        <el-table-column prop="status" label="订单状态" />
        <el-table-column prop="due_date" label="计划交付" min-width="110" />
        <el-table-column label="实际交付" min-width="110"><template #default="{row}">{{ row.actual_delivery_date ?? '—' }}</template></el-table-column>
      </el-table>
      <el-pagination v-if="data && data.total > data.page_size" layout="prev, pager, next"
        :current-page="data.page" :page-size="data.page_size" :total="data.total" @current-change="refresh" />
    </RequestState>
  </section>
</template>
