<script setup>
import { orderProgressStages } from '../utils/orderProgressStages.js'
import SalesSource from './SalesSource.vue'
import OrderProgress from './OrderProgress.vue'
import SalesAccount from './SalesAccount.vue'
import {useSalesFlow} from '../composables/useSalesFlow.js'
import DocumentDrawer from './common/DocumentDrawer.vue'
import DocumentSpecs from './common/DocumentSpecs.vue'
import {formatAmount} from '../stores/baseData.js'
import TableToolbar from './common/TableToolbar.vue'
import { canSell as canWrite, currentUser } from '../stores/auth.js'
import { computed, ref, watch } from 'vue'
import axios from 'axios'
import { ElMessage } from 'element-plus'
import { useResource } from '../composables/useResource.js'
import { usePageQuery } from '../composables/usePageQuery.js'
import RequestState from './RequestState.vue'
import OrderActivityEditor from './OrderActivityEditor.vue'
const props = defineProps({ order: Object, disabled:Boolean })
const emit = defineEmits(['edit','updated'])
const tab = usePageQuery('tab'), selectedLine=usePageQuery('line')
const flow=useSalesFlow('tracking',()=>({id:props.order.order_id,v:props.order.version}))
const progress=computed(()=>flow.data.value?.items?.[0])
const timeline=computed(()=>orderProgressStages(progress.value?.phase))
watch(tab,flow.refresh)
const sections = {progress:'生产与履约', followups:'跟进记录', related:'关联单据', fees:'历史报价费用'}
const active = computed(() => Object.hasOwn(sections,tab.value) ? tab.value : '')
const page = ref(1)
const { data, loading, error, load } = useResource(async (page,signal) => {
  const response=await axios.get('/api/orders/workspace',{params:{order_id:props.order.order_id,page},signal,timeout:15000})
  if(!Array.isArray(response.data?.milestones)) throw new Error('订单跟进接口响应无效')
  return response.data
})
function refresh(nextPage=page.value) {page.value=nextPage;return load(nextPage)}
watch(()=>[props.order.order_id,props.order.version],()=>refresh(1),{immediate:true})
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
const lines=computed(()=>data.value?.items||props.order.items||[])
const legacy=computed(()=>props.order.pricing_mode==='legacy')
function note(row){if(row.legacy_commercial)return '';try{const parsed=JSON.parse(row.remark);if(parsed&&typeof parsed==='object'&&'报价单' in parsed&&'报价单运费' in parsed)return ''}catch{}return row.remark||''}
const price=value=>value==null?'未定价':formatAmount(value)
const priority=value=>['最低','较低','普通','较高','最高'][Number(value)-1]||'未指定'
const deliveryText=computed(()=>{const d=data.value;if(!d)return '正在核对交付情况';if(d.delivery_state==='已交付')return '已签收';if(d.delivery_state==='已取消')return d.delivery_state;return d.days_until_due<0?'逾期 '+Math.abs(d.days_until_due)+' 天':d.days_until_due===0?'今日到期':d.delivery_state==='预计延期'?'预计延期':'距承诺交期 '+d.days_until_due+' 天'})
const deliveryRisk=computed(()=>data.value&&!['已取消','已交付'].includes(data.value.delivery_state)&&(data.value.days_until_due<=0||data.value.delivery_state==='预计延期'))

</script>
<template>
  <div class="sales-order-detail">
  <header class="order-card"><div class="document-title">
    <h2>{{order.order_id}}</h2>
    <span class="crm-status" :data-tone="order.status==='已签收'?'success':order.status==='已发运'?'warning':'neutral'">{{order.status}}</span>
    <div class="workspace-actions">
      <el-button v-if="canWrite" type="primary" :disabled="disabled" @click="$emit('edit',order)">编辑订单</el-button>
    </div>
  </div>
  <dl class="order-summary-grid"><div><dt>成交客户</dt><dd><SalesSource v-if="order.customer_id" :to="{name:'sales.customers',query:{customer:order.customer_id}}">{{order.customer}}</SalesSource><span v-else>{{order.customer}} · 未关联档案</span></dd></div>
  <div><dt>销售负责人</dt><dd>{{order.owner_name||'未分配'}}</dd></div><div><dt>{{order.items_count>1?'最近承诺交付日期':'承诺交付日期'}}</dt><dd>{{order.due_date}} <span :class="{'order-risk':deliveryRisk}">{{error?'交付情况暂未读取':deliveryText}}</span></dd></div>
  <div v-if="legacy"><dt>历史货款（元）</dt><dd class="order-amount">{{price(order.amount)}}</dd></div>
  <div><dt>来源报价</dt><dd><SalesSource v-if="data?.quote" :to="{name:'sales.quotes',query:{quote:data.quote.quotation_id}}">{{data.quote.quotation_number}} / V{{data.quote.revision}}</SalesSource><span v-else>{{loading?'正在读取':error?'读取失败':'独立建单 / 历史未关联'}}</span></dd></div>
  <div><dt>预计交付日期</dt><dd>{{progress?.eta||progress?.lines.find(l=>!l.eta&&l.stage!==6)?.basis||flow.error.value||(flow.loading.value?'正在评估':'已取消')}}</dd></div><div><dt>实际交付日期</dt><dd>{{progress?.signed_date||order.actual_delivery_date||(order.status==='已取消'?'不适用':'尚未全部交付')}}</dd></div><div><dt>下单日期 / 优先级</dt><dd>{{order.order_date}} · {{priority(order.priority)}}</dd></div></dl>
  <div v-if="data" class="order-related-strip">生产计划 {{progress?.plans??data.related_counts.plans}} 项 · 生产工单 {{progress?.works??data.related_counts.work_orders}} 份</div></header>
  <div v-if="progress?.risks.length" class="order-risk">{{progress.risks.join(' · ')}}</div>
  <OrderActivityEditor v-if="kind" :order-id="order.order_id" :kind="kind" :record="editing" @close="kind=''" @saved="saved" />
  <p v-if="error" class="order-load-error" role="alert">关联与履约资料读取失败。<el-button text @click="refresh()">重新读取</el-button></p>
    <section class="order-card"><h4 class="order-section-title">产品明细 <small>{{lines.length}} 项产品 · 金额单位：人民币</small></h4>
      <el-table :data="lines" row-key="order_id" class="order-lines-table" :row-class-name="({row})=>row.order_id===selectedLine?'crm-row-selected':''">
      <el-table-column prop="line_number" label="行号" width="60"/><el-table-column label="产品 / 编号" min-width="190"><template #default="{row}"><SalesSource v-if="row.product_id" :to="{name:'process.products',query:{product:row.product_id}}">{{row.product}}</SalesSource><span v-else>{{row.product}}</span><small class="crm-secondary">{{row.product_snapshot?.product_code||'临时 / 历史产品'}}</small></template></el-table-column>
      <el-table-column label="型号 / 技术规格" min-width="190"><template #default="{row}">{{row.product_model||'—'}}<DocumentSpecs :item="row" :note="note(row)" inline /></template></el-table-column><el-table-column label="数量" min-width="85" align="right"><template #default="{row}">{{row.quantity}} {{row.unit}}</template></el-table-column>
      <el-table-column :label="legacy?'单价（原口径）':'未税原价'" min-width="110" align="right"><template #default="{row}">{{(legacy?row.unit_price:row.line_unit_price)??'未定价'}}</template></el-table-column>
      <el-table-column v-if="!legacy" label="折扣 / 税率" min-width="110" align="right"><template #default="{row}">{{row.discount_percent}}% / {{row.tax_percent}}%</template></el-table-column>
      <el-table-column :label="legacy?'历史货款（元）':'未税货款（元）'" min-width="120" align="right"><template #default="{row}">{{price(row.line_net_amount)}}</template></el-table-column>
      <el-table-column prop="status" label="明细状态" min-width="100"/><el-table-column prop="due_date" label="承诺交付日期" min-width="135"/>
      <el-table-column label="库存与交付" min-width="155"><template #default="{row}"><SalesSource :to="{name:'inventory.movements',query:{kind:'销售出库',order:row.order_id,create:'1'}}">销售出库</SalesSource> · <SalesSource :to="{name:'sales.deliveries',query:{order:row.order_id}}">物流与签收</SalesSource></template></el-table-column>
      </el-table>
      <dl v-if="!legacy" class="sales-totals order-totals" aria-label="订单金额汇总"><div><dt>未税金额</dt><dd>{{price(order.amount)}}</dd></div><div><dt>税额</dt><dd>{{price(order.tax_total)}}</dd></div><div><dt>运费（含税）</dt><dd>{{formatAmount(order.shipping_fee)}}</dd></div><div class="sales-total-final"><dt>含税总额</dt><dd>{{price(order.grand_total)}}</dd></div></dl>
      <p v-if="!legacy&&lines.some(row=>row.status==='已取消')" class="order-help">金额保留单据成交口径，已取消明细不自动扣减；执行情况按明细状态查看。</p>
      </section>
      <div class="order-cards-grid"><section class="order-card order-commercial"><h4 class="order-section-title">商务与交付</h4><dl class="order-summary-grid"><div><dt>付款条件</dt><dd>{{order.payment_terms||lines.find(row=>row.legacy_commercial)?.legacy_commercial?.付款条件||'未登记'}}</dd></div><div><dt>交货地点</dt><dd>{{order.delivery_address||lines.find(row=>row.legacy_commercial)?.legacy_commercial?.交货地点||'未登记'}}</dd></div>
      <div v-if="legacy"><dt>来源报价运费（整份报价）</dt><dd>{{data?.quote?formatAmount(data.quote.shipping_fee):lines.find(row=>row.legacy_commercial)?.legacy_commercial?.报价单运费??'未登记'}} {{data?.quote?.currency||'（来源币种未登记）'}}</dd></div><div v-if="legacy"><dt>计价说明</dt><dd>保留历史货款口径，报价税费和运费未分摊</dd></div></dl>
      <p v-if="order.remark" class="order-line-note"><b>订单备注：</b>{{order.remark}}</p><el-button v-if="legacy&&lines.some(row=>row.legacy_commercial)" link type="primary" @click="tab='fees'">查看历史报价费用资料</el-button></section>
      <section v-if="currentUser?.sales_job!=='planner'" class="order-card order-account"><SalesAccount @updated="flow.refresh" :key="order.order_id+order.version" :id="order.order_id"/></section>
      <section class="order-card" aria-label="订单进展"><h4 class="order-section-title">订单进展</h4>
        <p v-if="flow.loading.value" class="order-help" role="status">正在读取订单进展…</p>
        <p v-else-if="flow.error.value" class="order-load-error" role="alert">订单进展读取失败：{{flow.error.value}} <el-button link @click="flow.refresh()">重试</el-button></p>
        <p v-else-if="progress?.phase===6 || order.status==='已取消'" class="order-help">订单已取消</p>
        <ol v-else-if="timeline.length" class="order-timeline" aria-label="订单整体履约阶段">
          <li v-for="stage in timeline" :key="stage.label" :class="{'is-current':stage.current}">
            <span class="order-timeline-dot" aria-hidden="true"></span><strong>{{stage.label}}</strong><span v-if="stage.current"> · 当前阶段</span><span v-else-if="stage.future"> · 待推进</span>
          </li>
        </ol>
        <p v-else class="order-help">暂无订单进展</p>
        <p v-if="timeline.length && lines.length>1" class="order-help">整体阶段按未取消明细中最早的阶段展示，具体进度请查看各明细。</p>
      </section></div>
      <footer class="order-audit"><span>创建：{{order.created_by}} · {{time(order.created_at)}}</span><span>最近更新：{{order.updated_by}} · {{time(order.updated_at)}}</span></footer>
    <DocumentDrawer :open="Boolean(active)" :title="(sections[active] || '订单资料')+' · '+order.order_id" wide @close="tab=''">
    <template v-if="active==='progress'">
      <TableToolbar :loading="loading||flow.loading.value" :refresh="()=>{refresh();flow.refresh()}" />
      <p v-if="flow.error.value" role="alert">{{flow.error.value}}</p>
      <OrderProgress :doc="progress" :busy="flow.busy.value" :write="flow.write" @updated="refresh();emit('updated')"/>
      <RequestState :loading="loading" :error="error" @retry="refresh()">
        <template v-if="data">
          <p v-if="!progress&&!flow.loading.value" class="order-help">生产计划与工单暂未读取，请刷新重试。</p>
          <div class="toolbar"><h3>履约节点</h3><el-button v-if="canWrite&&!data.milestones.length" :loading="saving" @click="initialize">建立标准节点</el-button></div>
          <p v-if="canWrite&&!data.milestones.length">尚未登记履约节点</p>
          <el-table v-else :data="data.milestones" row-key="milestone_id">
            <el-table-column prop="stage_name" label="节点" min-width="100" />
            <el-table-column prop="status" label="状态" min-width="90" />
            <el-table-column label="计划完成" min-width="110"><template #default="{row}">{{row.planned_date || '—'}}</template></el-table-column>
            <el-table-column label="实际完成" min-width="110"><template #default="{row}">{{row.actual_date || '—'}}</template></el-table-column>
            <el-table-column prop="remark" label="说明" min-width="150" />
            <el-table-column prop="updated_by" label="更新人" />
            <el-table-column v-if="canWrite" label="操作" width="100"><template #default="{row}"><el-button v-if="!row.readonly" link type="primary" @click="editActivity('milestones',row)">更新</el-button><el-button v-else link :disabled="disabled" @click="$emit('edit',order)">订单资料</el-button></template></el-table-column>
          </el-table>
          <p class="activity-note">交付完成节点使用订单实际交付日期及状态，其他节点由业务人员登记。</p>
          <div class="toolbar"><h3>最近 20 条生产事件</h3><SalesSource :to="{name:'events.feed',query:{order:order.order_id}}">查看全部事件 →</SalesSource></div>
          <el-timeline v-if="data.events.length">
            <el-timeline-item v-for="event in data.events" :key="event.event_id" :timestamp="time(event.occurred_at)">
              <SalesSource :to="{name:'events.feed',query:{event:event.event_id}}">{{event.title}}</SalesSource>
              <small class="object-detail">{{event.event_type}} · {{event.source}}</small>
            </el-timeline-item>
          </el-timeline>
          <el-empty v-else description="暂无关联生产事件" />
        </template>
      </RequestState>
    </template>
    <template v-else-if="active==='followups'">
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
    </template>
    <template v-else-if="active==='related'">
      <RequestState :loading="loading" :error="error" @retry="refresh()"><dl class="order-summary-grid"><div><dt>客户档案</dt><dd><SalesSource v-if="order.customer_id" :to="{name:'sales.customers',query:{customer:order.customer_id}}">{{order.customer}}</SalesSource><span v-else>历史未关联</span></dd></div><div><dt>来源报价</dt><dd><SalesSource v-if="data?.quote" :to="{name:'sales.quotes',query:{quote:data.quote.quotation_id}}">{{data.quote.quotation_number}} / V{{data.quote.revision}}</SalesSource><span v-else>独立建单 / 历史未关联</span></dd></div></dl><el-table :data="lines"><el-table-column label="明细行" width="80"><template #default="{row}">{{row.line_number}}</template></el-table-column><el-table-column prop="product" label="产品" min-width="160"/><el-table-column label="产品档案" min-width="160"><template #default="{row}"><SalesSource v-if="row.product_id" :to="{name:'process.products',query:{product:row.product_id}}">{{row.product_snapshot?.product_code}}</SalesSource><span v-else>未关联</span></template></el-table-column><el-table-column label="计划及执行" min-width="180"><template #default="{row}"><SalesSource :to="{name:'planning.plans',query:{order:row.order_id}}">生产计划</SalesSource> · <SalesSource :to="{name:'planning.work-orders',query:{order:row.order_id}}">工单与报工</SalesSource></template></el-table-column><el-table-column label="产品BOM" min-width="110"><template #default="{row}"><SalesSource v-if="row.bom_id" :to="{name:'process.bom',query:{bom:row.bom_id}}">查看</SalesSource><span v-else>未直接关联</span></template></el-table-column></el-table><p class="order-help">客户及产品展示成交时快照；打开档案可查看当前资料。生产仍引用原执行明细ID，历史关联保持。</p></RequestState>
    </template>
    <template v-else-if="active==='fees' && legacy">
      <section v-for="row in lines.filter(row=>row.legacy_commercial)" :key="row.order_id">
        <h3>{{row.product}} · 第 {{row.line_number}} 行</h3>
        <dl class="order-summary-grid"><div v-for="(value,key) in row.legacy_commercial" :key="key"><dt>{{key}}</dt><dd>{{value??'未登记'}}</dd></div></dl>
      </section>
    </template>
    </DocumentDrawer>
  </div>
</template>
<style scoped>
.order-card { min-width:0; padding:var(--workspace-spacing); background:var(--surface); border:1px solid var(--edge); border-radius:var(--radius-workspace); margin-bottom:var(--workspace-spacing); }
.order-card > .order-section-title { margin-top:0; }
.order-cards-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:var(--workspace-spacing); align-items:stretch; }
.order-cards-grid > .order-card { margin-bottom:0; }
.order-commercial .order-summary-grid { grid-template-columns:repeat(2,minmax(0,1fr)); }
.order-account :deep(.account) { margin:0; }
.order-account :deep(.ledger:first-child) { padding-top:0; }
.order-totals { margin-top:var(--s3); gap:var(--s3) var(--s6); }
.order-timeline { list-style:none; padding:0; margin:var(--s4) 0 0 7px; }
.order-timeline li { position:relative; border-left:1px solid var(--edge); padding:0 0 var(--s3) 20px; color:var(--muted); overflow-wrap:anywhere; }
.order-timeline li:last-child { border-color:transparent; padding-bottom:0; }
.order-timeline-dot { position:absolute; top:5px; left:-4px; width:7px; height:7px; border-radius:50%; background:var(--muted); }
.order-timeline .is-current { color:var(--accent); }
.order-timeline .is-current .order-timeline-dot { left:-6px; top:3px; width:11px; height:11px; background:var(--accent); box-shadow:0 0 0 4px color-mix(in srgb,var(--accent) 13%,transparent); }
@container (max-width:1050px) { .order-cards-grid { grid-template-columns:repeat(2,minmax(0,1fr)); } }
@container (max-width:700px) { .order-cards-grid { grid-template-columns:1fr; } }
.edit-order {margin-bottom:12px;}
.delivery-summary {display:flex;flex-wrap:wrap;gap:16px;align-items:center;margin:12px 0 24px;}
.activity-note {font-size:12px;color:var(--muted);margin:12px 0 24px;}
.followup-record {border-top:1px solid var(--edge);padding:16px 0;}
.record-text {white-space:pre-wrap;overflow-wrap:anywhere;}
.followup-add { margin-inline-start: auto; }
.order-summary-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px 24px;font-size:13px;line-height:1.7;margin:12px 0}.order-summary-grid>div{min-width:0}.order-summary-grid dt{color:var(--muted);font-size:12px;margin-bottom:4px}.order-summary-grid dd{margin:0;overflow-wrap:anywhere}.order-summary-grid dd>span{margin-left:4px}.order-amount{font-weight:600;font-variant-numeric:tabular-nums}.order-risk,.order-load-error{color:var(--danger)}.order-related-strip{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:8px 0 12px;font-size:12px;color:var(--muted)}.order-related-strip .el-button{margin:0;padding-inline:6px}.order-section-title{font-size:14px;font-weight:600;margin:16px 0 12px}.order-section-title small{font-size:12px;font-weight:400;color:var(--muted);margin-left:12px}.order-help{font-size:12px;color:var(--muted);line-height:1.8}.order-commercial{padding-top:8px}.order-total{display:flex;align-items:center;justify-content:flex-end;gap:16px;border-top:1px solid var(--edge);padding-block:12px;font-size:13px}.order-total strong{font-size:20px;color:var(--accent);font-variant-numeric:tabular-nums}.order-line-note{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px;line-height:1.8}.order-audit{display:flex;gap:20px;flex-wrap:wrap;border-top:1px solid var(--edge);padding:12px 0;margin-top:16px;font-size:12px;color:var(--muted)}summary{font-size:12px;color:var(--muted);cursor:pointer}.order-related-records{display:flex;flex-wrap:wrap;gap:8px 20px;font-size:13px;margin-block:12px}.order-lines-table{width:100%}@container(max-width:1050px){.order-summary-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:600px){.order-summary-grid{grid-template-columns:1fr 1fr;gap:12px}.order-total{flex-wrap:wrap;justify-content:flex-start}}
</style>
