<script setup>
import { computed, ref, watch } from 'vue'
import axios from 'axios'
import { ElMessage } from 'element-plus'
import { useResource } from '../composables/useResource.js'
import { usePageQuery } from '../composables/usePageQuery.js'
import RequestState from './RequestState.vue'
import OrderActivityEditor from './OrderActivityEditor.vue'
const props = defineProps({ order: Object })
const emit = defineEmits(['edit'])
const tab = usePageQuery('tab')
const activeTab = computed({get:()=>['info','progress','followups'].includes(tab.value) ? tab.value : 'info',set:value=>{tab.value=value}})
const page = ref(1)
const { data, loading, error, load } = useResource(async (page,signal) => {
  const response=await axios.get('/api/orders/workspace',{params:{order_id:props.order.order_id,page},signal,timeout:15000})
  if(!Array.isArray(response.data?.milestones)) throw new Error('订单跟进接口响应无效')
  return response.data
})
function refresh(nextPage=page.value) {page.value=nextPage;return load(nextPage)}
watch(()=>props.order.order_id,()=>refresh(1),{immediate:true})
const editing = ref(null)
const kind = ref('')
const saving = ref(false)
function editActivity(type, record=null) {kind.value=type;editing.value=record}
async function saved() {kind.value='';await refresh();ElMessage.success('记录已保存')}
async function initialize() {
  if(saving.value) return
  saving.value=true
  try {
    await axios.post('/api/orders/milestones',{order_id:props.order.order_id})
    await refresh()
  } catch(cause) {ElMessage.error(cause.response?.data?.error || '初始化失败')}
  finally {saving.value=false}
}
function time(value) {return value ? new Date(value).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}) : '—'}
const details = {
  order_id:'订单号',customer:'客户',product:'产品',product_model:'规格型号',status:'订单状态',
  quantity:'数量',unit:'单位',unit_price:'单价（元）',amount:'金额（元）',priority:'优先级',
  owner_name:'销售负责人',order_date:'下单日期',due_date:'承诺交付日期',estimated_delivery_date:'预计交付日期',
  actual_delivery_date:'实际交付日期',remark:'备注',
}
</script>
<template>
  <OrderActivityEditor v-if="kind" :order-id="order.order_id" :kind="kind" :record="editing" @close="kind=''" @saved="saved" />
  <el-tabs v-model="activeTab">
    <el-tab-pane name="info" label="订单资料">
      <el-button class="edit-order" @click="$emit('edit',order)">编辑订单资料</el-button>
      <el-descriptions :column="2" border>
        <el-descriptions-item v-for="(label,key) in details" :key="key" :label="label">{{order[key] ?? '—'}}</el-descriptions-item>
        <el-descriptions-item label="创建时间">{{time(order.created_at)}}</el-descriptions-item>
        <el-descriptions-item label="更新时间">{{time(order.updated_at)}}</el-descriptions-item>
      </el-descriptions>
    </el-tab-pane>
    <el-tab-pane name="progress" label="履约进展">
      <el-button text :disabled="loading" @click="refresh()">刷新履约进展</el-button>
      <RequestState :loading="loading" :error="error" @retry="refresh()">
        <template v-if="data">
          <div class="delivery-summary">
            <el-tag :type="['已逾期','预计延期'].includes(data.delivery_state) ? 'danger' : 'info'">{{data.delivery_state}}</el-tag>
            <span v-if="!['已取消','已交付'].includes(data.delivery_state)">{{data.days_until_due<0 ? '逾期 '+Math.abs(data.days_until_due)+' 天' : data.days_until_due===0 ? '今天到期' : '距承诺交期 '+data.days_until_due+' 天'}}</span>
            <span>预计交付 {{data.estimated_delivery_date || '未填写'}}</span>
            <router-link v-if="data.quote" :to="{name:'sales.quotes',query:{quote:data.quote.quotation_id}}">来源报价 {{data.quote.quotation_number}} / V{{data.quote.revision}}</router-link>
          </div>
          <div class="toolbar"><h3>履约节点</h3><el-button v-if="!data.milestones.length" :loading="saving" @click="initialize">建立标准节点</el-button></div>
          <p v-if="!data.milestones.length">尚未登记履约节点</p>
          <el-table v-else :data="data.milestones" row-key="milestone_id">
            <el-table-column prop="stage_name" label="节点" min-width="100" />
            <el-table-column prop="status" label="状态" min-width="90" />
            <el-table-column label="计划完成" min-width="110"><template #default="{row}">{{row.planned_date || '—'}}</template></el-table-column>
            <el-table-column label="实际完成" min-width="110"><template #default="{row}">{{row.actual_date || '—'}}</template></el-table-column>
            <el-table-column prop="remark" label="说明" min-width="150" />
            <el-table-column prop="updated_by" label="更新人" />
            <el-table-column label="操作" width="100"><template #default="{row}"><el-button v-if="!row.readonly" link type="primary" @click="editActivity('milestones',row)">更新</el-button><el-button v-else link @click="$emit('edit',order)">订单资料</el-button></template></el-table-column>
          </el-table>
          <p class="activity-note">交付完成节点使用订单实际交付日期及状态，其他节点由业务人员登记。</p>
          <div class="toolbar"><h3>最近 20 条生产事件</h3><router-link :to="{name:'events.feed',query:{order:order.order_id}}">查看全部事件 →</router-link></div>
          <el-timeline v-if="data.events.length">
            <el-timeline-item v-for="event in data.events" :key="event.event_id" :timestamp="time(event.occurred_at)">
              <router-link :to="{name:'events.feed',query:{event:event.event_id}}">{{event.title}}</router-link>
              <small class="object-detail">{{event.event_type}} · {{event.source}}</small>
            </el-timeline-item>
          </el-timeline>
          <el-empty v-else description="暂无关联生产事件" />
        </template>
      </RequestState>
    </el-tab-pane>
    <el-tab-pane name="followups" label="跟进记录">
      <div class="toolbar">
        <span v-if="data">待跟进 {{data.followup_counts.open}} 条 · 已到跟进时间 {{data.followup_counts.due}} 条</span>
        <div><el-button text :disabled="loading" @click="refresh()">刷新记录</el-button><el-button type="primary" @click="editActivity('followups')">新增跟进</el-button></div>
      </div>
      <RequestState :loading="loading" :error="error" @retry="refresh()">
        <template v-if="data">
          <article v-for="record in data.followups" :key="record.followup_id" class="followup-record">
            <div class="toolbar"><b>{{time(record.created_at)}} · {{record.created_by}}</b><div>
              <el-tag :type="record.status==='已完成' ? 'success' : record.is_due ? 'warning' : 'info'">{{record.status}}{{record.is_due ? ' · 已到跟进时间' : ''}}</el-tag>
              <el-button text @click="editActivity('followups',record)">编辑记录</el-button>
            </div></div>
            <p class="record-text">{{record.content}}</p>
            <el-descriptions :column="2">
              <el-descriptions-item label="当前问题">{{record.issue || '—'}}</el-descriptions-item>
              <el-descriptions-item label="处理负责人">{{record.owner_name || '—'}}</el-descriptions-item>
              <el-descriptions-item label="下一步措施">{{record.next_step || '—'}}</el-descriptions-item>
              <el-descriptions-item label="下次跟进">{{time(record.next_followup_at)}}</el-descriptions-item>
              <el-descriptions-item v-if="record.completed_at" label="完成时间">{{time(record.completed_at)}}</el-descriptions-item>
              <el-descriptions-item label="最近更新">{{record.updated_by}} · {{time(record.updated_at)}}</el-descriptions-item>
            </el-descriptions>
          </article>
          <el-empty v-if="!data.followups.length" description="暂无跟进记录" />
          <el-pagination v-if="data.followup_counts.total>data.page_size" :total="data.followup_counts.total" :page-size="data.page_size" :current-page="data.page" layout="prev,pager,next" @current-change="refresh" />
        </template>
      </RequestState>
    </el-tab-pane>
  </el-tabs>
</template>
<style scoped>
.edit-order {margin-bottom:12px;}
.delivery-summary {display:flex;flex-wrap:wrap;gap:16px;align-items:center;margin:12px 0 24px;}
.activity-note {font-size:12px;color:var(--muted);margin:12px 0 24px;}
.followup-record {border-top:1px solid var(--edge);padding:16px 0;}
.record-text {white-space:pre-wrap;overflow-wrap:anywhere;}
</style>
