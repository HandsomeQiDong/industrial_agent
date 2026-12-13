<script setup>
import ProductAttributes from './ProductAttributes.vue'
import TableToolbar from './common/TableToolbar.vue'
import { canWrite } from '../stores/auth.js'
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
  <div class="sales-order-detail">
  <div class="sales-detail-identity"><h3>{{order.order_id}}</h3><p class="crm-secondary">{{order.customer}} · {{order.product}}</p><router-link v-if="order.product_id" :to="{name:'process.products',query:{product:order.product_id}}">产品档案：{{order.product_snapshot?.product_code}}</router-link><small v-else class="crm-secondary">未关联产品档案</small></div>
  <p><router-link :to="{name:'planning.plans',query:{order:order.order_id}}">查看 / 编制生产计划 →</router-link></p>
  <p><router-link :to="{name:'planning.work-orders',query:{order:order.order_id}}">查看生产工单与报工 →</router-link> · <router-link :to="{name:'production.progress',query:{order:order.order_id}}">查看真实生产进度 →</router-link></p>
  <p v-if="order.bom_id"><router-link :to="{name:'process.bom',query:{bom:order.bom_id}}">查看关联产品 BOM →</router-link></p>
  <p v-if="order.customer_id"><router-link :to="{name:'sales.customers',query:{customer:order.customer_id}}">查看关联客户档案 →</router-link><small class="crm-secondary">订单客户名称保留成交时的历史快照。</small></p>
  <p v-else class="crm-secondary">历史订单尚未关联客户档案，可在编辑订单时选择客户；原始客户名称已保留。</p>
  <OrderActivityEditor v-if="kind" :order-id="order.order_id" :kind="kind" :record="editing" @close="kind=''" @saved="saved" />
  <el-tabs v-model="activeTab">
    <el-tab-pane name="info" label="订单资料">
      <el-button v-if="canWrite" class="edit-order" @click="$emit('edit',order)">编辑订单资料</el-button>
      <dl class="sales-info-grid">
        <div v-for="(label,key) in details" :key="key"><dt>{{label}}</dt><dd>{{order[key] === '' || order[key] == null ? '—' : order[key]}}</dd></div>
        <div v-if="order.customer_snapshot?.original_customer_name"><dt>原始客户名称</dt><dd>{{order.customer_snapshot.original_customer_name}}</dd></div>
        <div><dt>创建时间</dt><dd>{{time(order.created_at)}}</dd></div>
        <div><dt>更新时间</dt><dd>{{time(order.updated_at)}}</dd></div>
      </dl><template v-if="order.product_snapshot?.attribute_schema?.length"><h3>成交时的产品属性</h3><ProductAttributes :schema="order.product_snapshot.attribute_schema" :model-value="order.product_snapshot.attributes" readonly/></template>
    </el-tab-pane>
    <el-tab-pane name="progress" label="履约进展">
      <TableToolbar :loading="loading" :refresh="()=>refresh()" />
      <RequestState :loading="loading" :error="error" @retry="refresh()">
        <template v-if="data">
          <div class="delivery-summary">
            <el-tag :type="['已逾期','预计延期'].includes(data.delivery_state) ? 'danger' : 'info'">{{data.delivery_state}}</el-tag>
            <span v-if="!['已取消','已交付'].includes(data.delivery_state)">{{data.days_until_due<0 ? '逾期 '+Math.abs(data.days_until_due)+' 天' : data.days_until_due===0 ? '今天到期' : '距承诺交期 '+data.days_until_due+' 天'}}</span>
            <span>预计交付 {{data.estimated_delivery_date || '未填写'}}</span>
            <router-link v-if="data.quote" :to="{name:'sales.quotes',query:{quote:data.quote.quotation_id}}">来源报价 {{data.quote.quotation_number}} / V{{data.quote.revision}}</router-link>
          </div>
          <div class="toolbar"><h3>履约节点</h3><el-button v-if="canWrite&&!data.milestones.length" :loading="saving" @click="initialize">建立标准节点</el-button></div>
          <p v-if="canWrite&&!data.milestones.length">尚未登记履约节点</p>
          <el-table v-else :data="data.milestones" row-key="milestone_id">
            <el-table-column prop="stage_name" label="节点" min-width="100" />
            <el-table-column prop="status" label="状态" min-width="90" />
            <el-table-column label="计划完成" min-width="110"><template #default="{row}">{{row.planned_date || '—'}}</template></el-table-column>
            <el-table-column label="实际完成" min-width="110"><template #default="{row}">{{row.actual_date || '—'}}</template></el-table-column>
            <el-table-column prop="remark" label="说明" min-width="150" />
            <el-table-column prop="updated_by" label="更新人" />
            <el-table-column v-if="canWrite" label="操作" width="100"><template #default="{row}"><el-button v-if="!row.readonly" link type="primary" @click="editActivity('milestones',row)">更新</el-button><el-button v-else link @click="$emit('edit',order)">订单资料</el-button></template></el-table-column>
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
      <TableToolbar class="toolbar" :loading="loading" :refresh="()=>refresh()">
        <span v-if="data">待跟进 {{data.followup_counts.open}} 条 · 已到跟进时间 {{data.followup_counts.due}} 条</span>
        <el-button v-if="canWrite" class="followup-add" type="primary" @click="editActivity('followups')">新增跟进</el-button>
      </TableToolbar>
      <RequestState :loading="loading" :error="error" @retry="refresh()">
        <template v-if="data">
          <article v-for="record in data.followups" :key="record.followup_id" class="followup-record">
            <div class="toolbar"><b>{{time(record.created_at)}} · {{record.created_by}}</b><div>
              <el-tag :type="record.status==='已完成' ? 'success' : record.is_due ? 'warning' : 'info'">{{record.status}}{{record.is_due ? ' · 已到跟进时间' : ''}}</el-tag>
              <el-button v-if="canWrite" text @click="editActivity('followups',record)">编辑记录</el-button>
            </div></div>
            <p class="record-text">{{record.content}}</p>
            <dl class="sales-info-grid">
              <div><dt>当前问题</dt><dd>{{record.issue || '—'}}</dd></div>
              <div><dt>处理负责人</dt><dd>{{record.owner_name || '—'}}</dd></div>
              <div><dt>下一步措施</dt><dd>{{record.next_step || '—'}}</dd></div>
              <div><dt>下次跟进</dt><dd>{{time(record.next_followup_at)}}</dd></div>
              <div v-if="record.completed_at"><dt>完成时间</dt><dd>{{time(record.completed_at)}}</dd></div>
              <div><dt>最近更新</dt><dd>{{record.updated_by}} · {{time(record.updated_at)}}</dd></div>
            </dl>
          </article>
          <el-empty v-if="!data.followups.length" description="暂无跟进记录" />
          <el-pagination v-if="data.followup_counts.total>data.page_size" :total="data.followup_counts.total" :page-size="data.page_size" :current-page="data.page" layout="prev,pager,next" @current-change="refresh" />
        </template>
      </RequestState>
    </el-tab-pane>
  </el-tabs>
  </div>
</template>
<style scoped>
.edit-order {margin-bottom:12px;}
.delivery-summary {display:flex;flex-wrap:wrap;gap:16px;align-items:center;margin:12px 0 24px;}
.activity-note {font-size:12px;color:var(--muted);margin:12px 0 24px;}
.followup-record {border-top:1px solid var(--edge);padding:16px 0;}
.record-text {white-space:pre-wrap;overflow-wrap:anywhere;}
</style>

<style scoped>.followup-add { margin-inline-start: auto; }</style>
