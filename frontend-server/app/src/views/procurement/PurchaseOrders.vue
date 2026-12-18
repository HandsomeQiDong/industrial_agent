<script setup>
import { computed, ref, watch } from 'vue'
import { Search } from '@element-plus/icons-vue'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import DocumentDrawer from '../../components/common/DocumentDrawer.vue'
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'

// 采购尚无后端数据源。只读视图接收完整单据，不从采购入库流水推断订单。
const props = defineProps({ orders:Array })
const selected = usePageQuery('purchase', { record:true })
const keyword = usePageQuery('keyword')
const {filtersActive,resetFilters} = useQueryFilterReset({keyword})
const historyOpen = ref(false)
const page = ref(1)
const size = 50
const filtered = computed(() => (props.orders || []).filter(row =>
  [row.order_number,row.supplier_name].some(value => String(value || '').toLowerCase().includes(keyword.value.trim().toLowerCase()))))
const rows = computed(() => filtered.value.slice((page.value-1)*size,page.value*size))
const order = computed(() => props.orders?.find(row => row.order_id === selected.value))
watch(keyword, () => { page.value = 1 })
watch(selected, () => { historyOpen.value = false })
</script>

<template>
  <DocumentWorkspace label="采购订单" :selected="orders ? selected : ''" :rows="rows" id-key="order_id"
    :ready="Boolean(order)" @select="selected=$event">
    <ListWorkspace title="采购订单" register-label="采购订单列表" :has-data="Boolean(orders)" :total="filtered.length" count-unit="份订单"
      :page="page" :page-size="size" :filters-active="filtersActive" :reset-filters="orders ? resetFilters : undefined"
      table-hint="" @page-change="page=$event">
      <template #filters>
        <div v-if="orders" class="crm-search-field">
          <label for="purchase-search">搜索采购订单</label>
          <el-input id="purchase-search" v-model="keyword" :prefix-icon="Search" clearable placeholder="订单号或供应商"/>
        </div>
        <span v-else class="muted">采购订单数据源待接入</span>
      </template>
      <el-table :data="rows" row-key="order_id" @row-click="row=>selected=row.order_id"
        :empty-text="orders?'暂无匹配的采购订单':'尚未接入采购订单，暂不能查询或制单'">
        <el-table-column label="采购订单号" min-width="180"><template #default="{row}">
          <el-button class="crm-record-link" link type="primary" @click.stop="selected=row.order_id">{{row.order_number}}</el-button>
        </template></el-table-column>
        <el-table-column prop="supplier_name" label="供应商" min-width="200"/>
        <el-table-column prop="status" label="状态" min-width="100"/>
        <el-table-column prop="order_date" label="下单日期" min-width="120"/>
        <el-table-column prop="due_date" label="预计到货" min-width="120"/>
        <el-table-column label="含税总额" min-width="140" align="right"><template #default="{row}">{{row.grand_total}} {{row.currency}}</template></el-table-column>
      </el-table>
    </ListWorkspace>
    <template #document>
      <template v-if="order">
        <header class="document-title">
          <h2>{{order.order_number}}</h2><span class="crm-status">{{order.status}}</span>
          <div class="workspace-actions"><el-button @click="historyOpen=true">到货记录</el-button></div>
        </header>
        <dl class="document-facts">
          <div><dt>供应商</dt><dd>{{order.supplier_name}}</dd></div>
          <div><dt>下单日期</dt><dd>{{order.order_date}}</dd></div>
          <div><dt>预计到货</dt><dd>{{order.due_date}}</dd></div>
          <div><dt>含税总额</dt><dd class="sales-amount">{{order.grand_total}} {{order.currency}}</dd></div>
        </dl>
        <el-table :data="order.lines">
          <el-table-column prop="item_name" label="物料" min-width="180"/>
          <el-table-column prop="model" label="型号" min-width="120"/>
          <el-table-column prop="quantity" label="采购数量" align="right" min-width="100"/>
          <el-table-column prop="unit" label="单位"/>
          <el-table-column prop="amount" label="金额" align="right" min-width="120"/>
        </el-table>
        <DocumentDrawer :open="historyOpen" :title="order.order_number+' · 到货记录'" @close="historyOpen=false">
          <el-table :data="order.receipts" empty-text="暂无到货记录">
            <el-table-column prop="received_date" label="到货日期" min-width="115"/>
            <el-table-column prop="item_name" label="物料" min-width="120"/>
            <el-table-column prop="quantity" label="实收数量" align="right" min-width="100"/>
            <el-table-column prop="unit" label="单位"/>
          </el-table>
        </DocumentDrawer>
      </template>
    </template>
  </DocumentWorkspace>
</template>
