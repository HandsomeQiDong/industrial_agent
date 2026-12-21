<script setup>
import WorkOrderEditor from '../../components/WorkOrderEditor.vue'
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import ColumnFilter from '../../components/common/ColumnFilter.vue'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import { canWrite } from '../../stores/auth.js'
import {computed,ref,watch} from 'vue'
import axios from 'axios'
import {useRoute,useRouter} from 'vue-router'
import {ElMessage,ElMessageBox} from 'element-plus'
import {Search} from '@element-plus/icons-vue'
import {useRegister} from '../../composables/useRegister.js'
import {usePageQuery} from '../../composables/usePageQuery.js'
import {useResource} from '../../composables/useResource.js'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import DocumentDrawer from '../../components/common/DocumentDrawer.vue'
import StatusLabel from '../../components/common/StatusLabel.vue'
import RequestState from '../../components/RequestState.vue'
import ProductionPlanEditor from '../../components/ProductionPlanEditor.vue'
import '../../assets/styles/sales-workspace.css'
const route=useRoute(),progressOnly=computed(()=>route.name==='production.progress')
const keyword=usePageQuery('keyword'),category=usePageQuery('category'),selected=usePageQuery('plan', { record:true }),order=usePageQuery('order'),owner=usePageQuery('owner'),from=usePageQuery('start_from'),to=usePageQuery('start_to')
const router=useRouter()
const dates=ref({from:'',to:''})
function applyStartDates({clear}) {
  router.replace({query:{...route.query,
    start_from:clear ? undefined : dates.value.from || undefined,
    start_to:clear ? undefined : dates.value.to || undefined
  }})
}
const {data,loading,error,refresh}=useRegister('/api/production-plans',()=>({keyword:keyword.value,category:category.value,order:order.value,owner:owner.value,start_from:from.value,start_to:to.value}),selected,{retainData:true})
const replenishing=ref(false)
const plan=computed(()=>data.value?.selected?.plan_id===selected.value?data.value.selected:null),editor=ref(false),editing=ref(null),busy=ref(false),tab=ref('info')
const {data:ownerOptions,error:ownerError,load:loadOwners}=useResource(async(signal)=>(await axios.get('/api/production-plans/options',{signal,timeout:15000})).data.owners)
loadOwners()
const unavailable=computed(()=>busy.value||loading.value||Boolean(error.value)),time=x=>x?new Date(x).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'—'
const {data:materials,loading:materialLoading,error:materialError,load:loadMaterials}=useResource(async(id,signal)=>(await axios.get('/api/production-plans/materials',{params:{plan_id:id},signal,timeout:15000})).data)
watch(()=>plan.value?.version,()=>{if(plan.value?.bom_id&&tab.value==='materials')loadMaterials(plan.value.plan_id)})
watch(tab,value=>{if(value==='materials'&&plan.value?.bom_id)loadMaterials(plan.value.plan_id)})
watch([selected,()=>route.name],()=>{tab.value='info'})
function edit(row=null){editing.value=row;editor.value=true}
async function saved(id){editor.value=false;if(selected.value===id)await refresh();else selected.value=id;ElMessage.success('生产计划草稿已保存')}
async function act(action,label){if(unavailable.value||!plan.value)return;const record=plan.value;busy.value=true;try{
 let reason=''
 if(action==='confirm')await ElMessageBox.confirm('确认后占用订单数量并冻结计划资料，调整前须撤销确认。','确认生产计划',{confirmButtonText:'确认',cancelButtonText:'返回'})
 else if(action==='delete')await ElMessageBox.confirm('仅删除此草稿，不影响来源订单。','删除计划草稿',{confirmButtonText:'删除',cancelButtonText:'返回',type:'warning'})
 else{const result=await ElMessageBox.prompt(action==='close'?'关闭仅结束计划管理，不代表生产完工或订单交付，请填写关闭说明。':'请填写'+label+'原因。',label+'生产计划',{inputValidator:x=>Boolean(x?.trim())&&x.length<=2000||'请输入1至2000字的原因',confirmButtonText:label,cancelButtonText:'返回'});reason=result.value}
 const body={plan_id:record.plan_id,version:record.version}
 if(action==='delete'){await axios.delete('/api/production-plans',{data:body});selected.value='';await refresh()}
 else{await axios.patch('/api/production-plans',{...body,action,reason});await refresh()}
 ElMessage.success(label+'成功')
 }catch(cause){if(!['cancel','close'].includes(cause))ElMessage.error(cause.response?.data?.error||'操作失败，请刷新后重试')}finally{busy.value=false}}
const changes=['quantity','bom_id','owner_name','start_date','finish_date','priority','delay_reason','remark']
const labels={quantity:'数量',bom_id:'BOM',owner_name:'负责人',start_date:'开工',finish_date:'完工',priority:'优先级',delay_reason:'延期原因',remark:'备注'}
function describe(event){if(!event.before)return '创建草稿';const fields=changes.filter(k=>event.before[k]!==event.after[k]).map(k=>labels[k]+': '+(event.before[k]??'—')+' → '+(event.after[k]??'—'));return [event.before.status!==event.after.status?event.before.status+' → '+event.after.status:'',...fields].filter(Boolean).join('；')||'更新记录'}
const { filtersActive, resetFilters } = useQueryFilterReset({keyword,category,order,owner,start_from:from,start_to:to})
</script>
<template>
 <div class="crm-workspace">
<ProductionPlanEditor v-if="editor" :plan="editing" :order-id="order" @close="editor=false" @saved="saved"/>
 <DocumentWorkspace :label="progressOnly?'生产进度':'生产计划'" :selected="selected" :rows="data?.items" id-key="plan_id"
  :busy="busy" :ready="Boolean(plan)" :loading="loading" :error="error" @select="selected=$event" @retry="refresh()">
<ListWorkspace :title="progressOnly?'生产进度':'生产计划'" register-label="生产计划列表" :loading="loading" :error="error"
    :has-data="Boolean(data)" :total="data?.total" count-unit="份计划" :page="data?.page" :page-size="data?.page_size"
    :refresh="()=>refresh()" :disabled="busy || editor" :filters-active="filtersActive" :reset-filters="resetFilters"
    :create-label="progressOnly?undefined:'新增生产计划'" @create="edit()" @page-change="refresh">
    <template #filters>
      <div class="crm-search-field"><label for="plan-search">搜索计划</label><el-input id="plan-search" v-model="keyword" clearable :prefix-icon="Search" placeholder="计划号、订单、产品、客户或负责人"/></div>
    </template>
    <template #selection>
 <p v-if="order" class="plan-note">当前订单：{{order}}。</p>
 <el-alert v-if="ownerError" :title="ownerError" type="error" :closable="false"><el-button @click="loadOwners()">重试负责人筛选</el-button></el-alert>
    </template>
    <el-table :data="data?.items||[]" row-key="plan_id" @row-click="row=>selected=row.plan_id" :row-class-name="({row})=>row.plan_id===selected?'crm-row-selected':''">
 <template #empty><p>{{filtersActive?'没有匹配的生产计划，请调整筛选条件。':'暂无生产计划'}}</p></template>
 <el-table-column label="计划 / 订单" min-width="190"><template #default="{row}"><el-button link type="primary" @click.stop="selected=row.plan_id">{{row.plan_number}}</el-button><small class="crm-secondary">{{row.sales_order_id||row.order_id}} / 明细{{row.order_line_number||1}}</small></template></el-table-column>
 <el-table-column label="客户 / 产品" min-width="170"><template #default="{row}">{{row.product}} {{row.product_model}}<small class="crm-secondary">{{row.customer}}</small></template></el-table-column>
 <el-table-column label="数量" min-width="90" align="right"><template #default="{row}">{{row.quantity}} {{row.unit}}</template></el-table-column>
 <el-table-column label="计划日期" min-width="150">
   <template #header>
     <ColumnFilter label="计划日期" :active-override="Boolean(from||to)" :width="280"
       :summary="from||to?'开工日期：'+(from||'不限')+' 至 '+(to||'不限'):'筛选开工日期'"
       @open="dates={from,to}" @apply="applyStartDates">
       <template #fields>
         <label class="column-filter-field">开工起日<input v-model="dates.from" type="date" :max="dates.to||undefined"/></label>
         <label class="column-filter-field">开工止日<input v-model="dates.to" type="date" :min="dates.from||undefined"/></label>
       </template>
     </ColumnFilter>
   </template>
   <template #default="{row}">{{row.start_date}}<small class="crm-secondary">至 {{row.finish_date}}</small></template></el-table-column>
 <el-table-column label="状态 / 风险" min-width="130">
          <template #header><ColumnFilter label="状态 / 风险" :model-value="category" :options="['草稿','已确认','已取消','已关闭']" :allow-empty="false" @apply="category=$event.value"/></template><template #default="{row}"><StatusLabel :tone="row.status==='已确认'?'success':'neutral'">{{row.close_ready?'可关闭':row.status}}</StatusLabel><small v-if="row.gap>0" class="plan-warning">报废缺口 {{row.gap}} {{row.unit}}</small><small v-if="row.delivery_risk" class="plan-warning">完工晚于交期</small><small v-if="row.overdue" class="plan-warning">已过计划完工日</small></template></el-table-column>
 <el-table-column label="执行进度" min-width="150"><template #default="{row}">{{row.execution_status}} · {{row.completion_percent}}%<small class="crm-secondary">合格 {{row.good_quantity}} / 报废 {{row.scrap_quantity}}</small></template></el-table-column>
 <el-table-column prop="owner_name" label="负责人" min-width="115">
   <template #header><ColumnFilter label="负责人" :model-value="owner" :options="(ownerOptions||[]).map(user=>({value:user.user_id,label:user.username}))" :allow-empty="false" @apply="owner=$event.value"/></template>
 </el-table-column>
        <el-table-column prop="priority" label="优先级" width="85"/></el-table>
  </ListWorkspace>
 <template #document>
<template v-if="plan">
  <header class="document-title">
    <h2>{{plan.plan_number}} · {{plan.product}}</h2>
    <StatusLabel :tone="plan.status==='已确认'?'success':'neutral'">{{plan.close_ready?'可关闭':plan.status}}</StatusLabel>
    <div class="workspace-actions">
      <el-button @click="tab='materials'">理论用料</el-button>
      <el-button @click="tab='history'">变更记录</el-button>
    </div>
  </header>
 <WorkOrderEditor v-if="replenishing" :plan-id="plan.plan_id" @close="replenishing=false" @saved="replenishing=false;refresh()"/>
 <el-alert v-if="plan.gap>0" type="warning" :closable="false" :title="'报废后缺 '+plan.gap+' '+plan.unit+' 合格品 · 订单已占用 '+plan.allocated+' '+plan.unit">
 来源工单 {{plan.originals}} · 已下达未完成 {{plan.pending_quantity}} {{plan.unit}}
 <el-button v-if="!progressOnly&&canWrite&&plan.status==='已确认'&&plan.quantity>Number(plan.good_quantity)+Number(plan.pending_quantity)" type="primary" @click="replenishing=true">新建补产工单</el-button>
 </el-alert>
 <div v-if="!progressOnly&&canWrite" class="plan-actions"><el-button v-if="plan.status==='已关闭'" :disabled="unavailable" @click="act('reopen','重新打开')">重新打开</el-button><el-button v-if="plan.status==='草稿'" :disabled="unavailable" @click="edit(plan)">编辑草稿</el-button><el-button v-if="plan.status==='草稿'" type="primary" :disabled="unavailable" @click="act('confirm','确认')">确认计划</el-button><el-button v-if="plan.status==='已确认'" :disabled="unavailable" @click="act('revoke','撤销确认')">撤销确认</el-button><el-button v-if="['草稿','已确认'].includes(plan.status)" :disabled="unavailable" @click="act('cancel','取消')">取消计划</el-button><el-button v-if="plan.status==='已确认'" :disabled="unavailable" @click="act('close','关闭')">关闭计划</el-button><el-button v-if="plan.status==='草稿'" text type="danger" :disabled="unavailable" @click="act('delete','删除')">删除草稿</el-button></div>
 <p><router-link :to="{name:'planning.work-orders',query:{plan:plan.plan_id}}">查看 / 下达生产工单 →</router-link></p><p><router-link :to="{name:'sales.orders',query:{order:plan.order_id}}">订单 {{plan.sales_order_id||plan.order_id}} / 明细{{plan.order_line_number||1}}</router-link><span v-if="plan.bom_id"> · <router-link :to="{name:'process.bom',query:{bom:plan.bom_id}}">{{plan.bom_code}} / V{{plan.bom_revision}}</router-link></span></p>
 <dl class="document-facts"><div v-for="(label,key) in {execution_status:'执行进度',good_quantity:'有效合格数量',scrap_quantity:'有效报废数量',completion_percent:'完成率（%）',pending_quantity:'未完工目标占用',work_order_count:'工单数量',customer:'订单客户',product_model:'规格',quantity:'计划数量',unit:'单位',start_date:'计划开工',finish_date:'计划完工',owner_name:'负责人',priority:'优先级',order_quantity:'当前订单数量',order_due_date:'当前订单交期',delay_reason:'延期风险原因',remark:'备注',created_by:'创建人',updated_by:'最近修改人'}" :key="key"><dt>{{label}}</dt><dd>{{plan[key]===''||plan[key]==null?'—':plan[key]}}</dd></div><div><dt>计划记录的订单交期</dt><dd>{{plan.order_snapshot?.due_date||'尚未确认'}}</dd></div><div><dt>最近确认时间</dt><dd>{{time(plan.confirmed_at)}}</dd></div></dl><p class="plan-note">订单已安排 {{plan.reserved_quantity}} {{plan.unit}}，剩余可安排 {{Math.max(0,plan.order_quantity-Number(plan.reserved_quantity))}} {{plan.unit}}。</p><p v-if="plan.delivery_risk" class="plan-warning">计划完工晚于当前订单交期，请核对延期原因；订单交期不会被计划修改。</p><p class="plan-note">草稿不占用订单数量；已确认和已关闭计划计入已安排数量。关闭仅结束计划管理，执行进度来自有效报工合格数量，不改写订单交付状态。</p>
 <DocumentDrawer :open="tab!=='info'" :wide="tab==='materials'" :title="(tab==='materials'?'理论用料':'变更记录')+' · '+plan.plan_number" @close="tab='info'">
 <template v-if="tab==='materials'"><p class="plan-note">按此计划数量与关联BOM版本展开，仅为理论物料需求，不扣减库存。</p><RequestState v-if="plan.bom_id" :loading="materialLoading" :error="materialError" @retry="loadMaterials(plan.plan_id)"><el-table v-if="materials" :data="materials.materials"><el-table-column prop="material_code" label="物料编码" min-width="130"/><el-table-column prop="material_name" label="名称" min-width="130"/><el-table-column prop="model" label="规格" min-width="90"/><el-table-column prop="required_quantity" label="含损耗需求" min-width="130" align="right"/><el-table-column prop="unit" label="单位" width="75"/></el-table></RequestState><p v-else>尚未关联BOM，请编辑草稿选择。</p></template>
 <el-timeline v-else-if="tab==='history'"><el-timeline-item v-for="(event,index) in [...plan.history].reverse().slice(0,50)" :key="index" :timestamp="time(event.at)"><strong>{{event.by}}</strong><p class="plan-change">{{describe(event)}}</p><p v-if="event.reason">原因：{{event.reason}}</p></el-timeline-item></el-timeline>
 </DocumentDrawer>
</template></template></DocumentWorkspace></div>
</template>
<style scoped>.plan-actions{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px}.plan-actions .el-button+.el-button{margin-left:0}.plan-note{color:var(--muted);font-size:13px;line-height:1.8;margin:12px 0}.plan-warning{display:block;color:var(--warning);font-size:12px}.plan-change{white-space:pre-wrap;overflow-wrap:anywhere;margin:8px 0}.sales-info-grid dd{overflow-wrap:anywhere}</style>
