<script setup>
import WorkOrderFulfillment from '../../components/WorkOrderFulfillment.vue'
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import { releaseReview } from '../../utils/productReadiness.js'
import ColumnFilter from '../../components/common/ColumnFilter.vue'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import TableToolbar from '../../components/common/TableToolbar.vue'
import { canWrite } from '../../stores/auth.js'
import {computed,ref,watch} from 'vue'
import {useRoute} from 'vue-router'
import axios from 'axios'
import {ElMessage,ElMessageBox} from 'element-plus'
import {Search} from '@element-plus/icons-vue'
import {usePageQuery} from '../../composables/usePageQuery.js'
import {useRegister} from '../../composables/useRegister.js'
import {useResource} from '../../composables/useResource.js'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import DocumentDrawer from '../../components/common/DocumentDrawer.vue'
import StatusLabel from '../../components/common/StatusLabel.vue'
import RequestState from '../../components/RequestState.vue'
import WorkOrderEditor from '../../components/WorkOrderEditor.vue'
import ProductionReportEditor from '../../components/ProductionReportEditor.vue'
import '../../assets/styles/sales-workspace.css'
const route=useRoute(),keyword=usePageQuery('keyword'),category=usePageQuery('category'),plan=usePageQuery('plan'),order=usePageQuery('order'),selected=usePageQuery('workOrder', { record:true }),mine=usePageQuery('mine')
const onlyMine=computed({get:()=>mine.value?mine.value==='1':route.name==='production.tasks',set:v=>mine.value=v?'1':'0'})
const todo=usePageQuery('todo'),onlyTodo=computed({get:()=>todo.value?todo.value==='1':route.name==='production.tasks',set:v=>todo.value=v?'1':'0'})
const title=computed(()=>route.name==='production.tasks'?'生产任务':route.name==='production.reporting'?'生产报工':'生产工单')
const {data,loading,error,refresh}=useRegister('/api/work-orders',()=>({keyword:keyword.value,category:category.value,plan:plan.value,order:order.value,mine:onlyMine.value?'1':undefined,todo:onlyTodo.value?'1':undefined}),selected,{retainData:true})
const row=computed(()=>data.value?.selected?.work_order_id===selected.value?data.value.selected:null),editor=ref(false),editing=ref(null),reporting=ref(false),reversal=ref(null),busy=ref(false),tab=ref(route.name==='production.reporting'?'reports':'info'),page=ref(1)
const unavailable=computed(()=>busy.value||loading.value||Boolean(error.value)),canReport=computed(()=>canWrite.value&&row.value?.plan_status==='已确认'&&(row.value.status==='生产中'||(row.value.status==='已暂停'&&row.value.correction_only)))
const {data:reports,loading:reportLoading,error:reportError,load:loadReports}=useResource(async(id,p,signal)=>(await axios.get('/api/work-orders/reports',{params:{work_order_id:id,page:p},signal,timeout:15000})).data)
function refreshReports(p=page.value){page.value=p;if(row.value)return loadReports(row.value.work_order_id,p)}
watch(()=>row.value?.work_order_id,()=>{page.value=1;if(row.value)refreshReports(1)})
watch([selected,()=>route.name],()=>{tab.value=route.name==='production.reporting'?'reports':'info'})
function edit(record=null){editing.value=record;editor.value=true}
async function saved(id){editor.value=false;if(id===selected.value)await refresh();else selected.value=id;ElMessage.success('工单草稿已保存')}
function report(original=null){reversal.value=original;reporting.value=true}
async function reported(){reporting.value=false;await Promise.all([refresh(),refreshReports(1)]);ElMessage.success('报工记录已保存，进度已重新计算')}
const actions=computed(()=>{
 const w=row.value;if(!w)return []
 if(w.plan_status!=='已确认')return []
 if(w.status==='草稿')return [['release','下达'],['cancel','取消任务']]
 if(w.status==='已下达')return [['start','开工'],['cancel','取消任务']]
 if(w.status==='生产中')return [['pause','暂停'],['finish','完工'],['cancel','取消剩余任务']]
 if(w.status==='已暂停')return w.correction_only?[['finish','更正后结案'],['cancel','更正后取消']]:[['resume','恢复生产'],['finish','完工'],['cancel','取消剩余任务']]
 return reports.value?.total>0?[['reopen','重开更正']]:[]
})
async function releaseMessage(workOrder){
  let bom
  try{
    if(workOrder.bom_id){
      const {data}=await axios.get('/api/boms',{params:{selected:workOrder.bom_id},timeout:8000})
      bom=data.selected
    }
  }catch{
    // 只增加核对提示，仍由原下达接口进行最终校验。
  }
  return releaseReview(workOrder,bom)+' 请确认与工单一致后再下达给负责人。系统按计划剩余目标校验，不代表库存齐套。'
}
async function act(action,label){if(unavailable.value||!row.value)return;const w=row.value;busy.value=true;try{
 let reason=''
 if(['pause','cancel','reopen'].includes(action)){
 const result=await ElMessageBox.prompt(action==='reopen'?'仅用于冲销与更正已有报工；更正模式不允许恢复生产，完成后须结案。':'请说明原因。取消后已报工产出仍计入计划，释放未完成目标。',label,{inputValidator:x=>Boolean(x?.trim())&&x.length<=2000||'请输入1至2000字的原因',confirmButtonText:label,cancelButtonText:'返回'});reason=result.value
 }else {
   const message=action==='release'?await releaseMessage(w):action==='finish'?'依据有效报工结束本批任务。报废未满足的合格产出目标可另建补产工单。':'记录此次执行操作？'
   if(selected.value!==w.work_order_id||row.value?.version!==w.version)return
   await ElMessageBox.confirm(message,label,{confirmButtonText:label,cancelButtonText:'返回'})
 }
 if(selected.value!==w.work_order_id||row.value?.version!==w.version)return
 await axios.patch('/api/work-orders',{work_order_id:w.work_order_id,version:w.version,action,reason});await Promise.all([refresh(),refreshReports()]);ElMessage.success(label+'成功')
 }catch(cause){if(!['cancel','close'].includes(cause))ElMessage.error(cause.response?.data?.error||'操作失败，请刷新后重试')}finally{busy.value=false}}
async function remove(){if(unavailable.value)return;const w=row.value;busy.value=true;try{await ElMessageBox.confirm('只可删除草稿。','删除工单草稿',{confirmButtonText:'删除',cancelButtonText:'返回'});await axios.delete('/api/work-orders',{data:{work_order_id:w.work_order_id,version:w.version}});selected.value='';await refresh()}catch(cause){if(!['cancel','close'].includes(cause))ElMessage.error(cause.response?.data?.error||'删除失败')}finally{busy.value=false}}
const time=v=>v?new Date(v).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'—'
const { filtersActive, resetFilters } = useQueryFilterReset({keyword,category,plan,order,mine:onlyMine,todo:onlyTodo}, {mine:()=>route.name==='production.tasks',todo:()=>route.name==='production.tasks'})
</script>
<template><div class="crm-workspace">
<WorkOrderEditor v-if="editor" :record="editing" :plan-id="plan" @close="editor=false" @saved="saved"/><ProductionReportEditor v-if="reporting" :work-order="row" :reversal="reversal" @close="reporting=false" @saved="reported"/>
<DocumentWorkspace :label="title" :selected="selected" :rows="data?.items" id-key="work_order_id"
  :busy="busy" :ready="Boolean(row)" :loading="loading" :error="error" @select="selected=$event" @retry="refresh()">
<ListWorkspace :title="title" register-label="生产工单列表" :loading="loading" :error="error"
    :has-data="Boolean(data)" :total="data?.total" count-unit="份工单" :page="data?.page" :page-size="data?.page_size"
    :refresh="()=>refresh()" :disabled="busy || editor || reporting" :filters-active="filtersActive" :reset-filters="resetFilters"
    :create-label="'新增生产工单'" @create="edit()" @page-change="refresh">
    <template #filters>
      <div class="crm-search-field"><label for="wo-search">搜索工单</label><el-input id="wo-search" v-model="keyword" :prefix-icon="Search" clearable placeholder="工单、计划、订单、产品或负责人"/></div>
      <el-checkbox v-model="onlyMine">仅看我的工单</el-checkbox><el-checkbox v-model="onlyTodo">仅看未结工单</el-checkbox>
    </template>
    <template #selection>
<p v-if="plan||order" class="execution-note">当前按{{plan?'来源计划':'来源订单'}}筛选。<router-link :to="{name:'planning.work-orders'}">查看全部工单</router-link></p>
    </template>
    <el-table :data="data?.items||[]" row-key="work_order_id" :row-class-name="({row})=>row.work_order_id===selected?'crm-row-selected':''" @row-click="w=>selected=w.work_order_id"><template #empty><p>暂无匹配的生产工单</p></template>
<el-table-column label="工单 / 计划" min-width="190"><template #default="{row:w}"><el-button link type="primary" @click.stop="selected=w.work_order_id">{{w.work_order_number}}</el-button><small class="crm-secondary">{{w.plan_number}}</small></template></el-table-column>
        <el-table-column label="产品 / 订单" min-width="170"><template #default="{row:w}">{{w.product}} {{w.product_model}}<small class="crm-secondary">{{w.sales_order_id||w.order_id}} / 明细{{w.order_line_number||1}}</small></template></el-table-column>
        <el-table-column label="执行数量" min-width="150" align="right"><template #default="{row:w}">{{w.good_quantity}} 合格 / {{w.scrap_quantity}} 报废<small class="crm-secondary">本批 {{w.quantity}} {{w.unit}}</small><small v-if="w.gap>0" class="execution-warning">计划缺 {{w.gap}} {{w.unit}} 合格品</small></template></el-table-column>
        <el-table-column label="状态" min-width="115">
          <template #header><ColumnFilter label="状态" :model-value="category" :options="['草稿','已下达','生产中','已暂停','已完工','已取消']" :allow-empty="false" @apply="category=$event.value"/></template><template #default="{row:w}"><StatusLabel :tone="w.status==='已完工'?'success':w.status==='已暂停'?'warning':'neutral'">{{w.status}}</StatusLabel><small v-if="w.correction_only" class="crm-secondary">更正模式</small><small v-if="w.schedule_risk" class="execution-warning">完工晚于计划</small><small v-if="w.overdue" class="execution-warning">已过计划完工日</small></template></el-table-column>
        <el-table-column prop="owner_name" label="负责人" min-width="105"/>
        <el-table-column prop="finish_date" label="计划完工" min-width="120"/></el-table>
  </ListWorkspace>
<template #document>
<template v-if="row">
  <header class="document-title">
    <h2>{{row.work_order_number}} · {{row.product}}</h2>
    <StatusLabel :tone="row.status==='已完工'?'success':row.status==='已暂停'?'warning':'neutral'">{{row.status}}</StatusLabel>
    <div class="workspace-actions">
      <el-button @click="tab='reports'">报工记录</el-button>
      <el-button @click="tab='history'">变更与事件</el-button>
    </div>
  </header>
<p class="execution-identity">本批 {{row.quantity}} {{row.unit}} · 有效合格 {{row.good_quantity}} {{row.unit}} · 有效报废 {{row.scrap_quantity}} {{row.unit}}</p>
<p v-if="row.gap>0" class="execution-warning">计划 {{row.plan_quantity}} · 合格 {{row.plan_good}} · 报废 {{row.plan_scrap}} · 缺 {{row.gap}} {{row.unit}} <router-link :to="{name:'planning.plans',query:{plan:row.plan_id}}">进入计划核对补产</router-link></p>
<div v-if="canWrite" class="execution-actions">
 <el-button v-if="row.status==='已完工'&&row.good_quantity>0" type="primary" @click="$router.push({name:'inventory.movements',query:{kind:'生产入库',work_order:row.work_order_id,create:'1'}})">完工入库</el-button><el-button v-if="row.status==='草稿'" :disabled="unavailable" @click="edit(row)">编辑草稿</el-button><el-button v-for="[action,label] in actions" :key="action" :disabled="unavailable" :type="['release','start','resume'].includes(action)?'primary':undefined" @click="act(action,label)">{{label}}</el-button><el-button v-if="canReport" type="primary" :disabled="unavailable" @click="report()">{{row.correction_only?'更正报工':'新增报工'}}</el-button><el-button v-if="row.status==='草稿'" text type="danger" :disabled="unavailable" @click="remove">删除草稿</el-button></div>
<p><router-link :to="{name:'planning.plans',query:{plan:row.plan_id}}">{{row.plan_number}}</router-link> · <router-link :to="{name:'sales.orders',query:{order:row.order_id}}">订单 {{row.sales_order_id||row.order_id}} / 明细{{row.order_line_number||1}}</router-link> · <router-link :to="{name:'process.bom',query:{bom:row.bom_id}}">{{row.bom_code}} / V{{row.bom_revision}}</router-link></p>
<p v-if="row.plan_status!=='已确认'" class="execution-warning">来源计划{{row.plan_status}}，操作前请进入计划详情重新打开。</p><p v-if="row.correction_only&&row.status==='已暂停'" class="execution-warning">重开更正模式：仅纠错和结案，不占用新的未结目标，不可恢复生产。</p>
<dl class="document-facts"><div v-for="(label,key) in {product_model:'规格',minutes:'人工登记工时（分钟）',owner_name:'负责人',start_date:'计划开工',finish_date:'计划完工',remark:'备注',reason:'最近操作原因',updated_by:'最近修改人'}" :key="key"><dt>{{label}}</dt><dd>{{row[key]??'—'}}</dd></div><div><dt>首次开工</dt><dd>{{time(row.started_at)}}</dd></div><div><dt>最近完工</dt><dd>{{time(row.finished_at)}}</dd></div></dl>
<DocumentDrawer :open="tab!=='info'" :wide="tab==='reports'" :title="(tab==='reports'?'报工记录':'变更与事件')+' · '+row.work_order_number" @close="tab='info'">
<WorkOrderFulfillment v-if="tab==='info'" :work-order="row"/>
<template v-if="tab==='reports'"><p class="execution-note">产出合格数量为现场人工报工，尚非入库或终检结果。冲销为追加负向记录，原记录保留。0分钟表示未登记工时。</p><TableToolbar :loading="reportLoading" :refresh="()=>refreshReports()"><el-button v-if="canReport" :disabled="unavailable" @click="report()">{{row.correction_only?'更正报工':'新增报工'}}</el-button></TableToolbar><RequestState :loading="reportLoading" :error="reportError" @retry="refreshReports()"><template v-if="reports"><el-table :data="reports.items" row-key="report_id" empty-text="尚无报工记录"><el-table-column label="记录时间 / 人员" min-width="180"><template #default="{row:r}">{{time(r.reported_at)}}<small class="crm-secondary">{{r.reported_by}} · {{r.report_type}}{{r.reversed?'（已冲销）':''}}</small></template></el-table-column><el-table-column prop="good_quantity" label="合格" width="85" align="right"/><el-table-column prop="scrap_quantity" label="报废" width="85" align="right"/><el-table-column prop="minutes" label="分钟" width="85" align="right"/><el-table-column label="说明 / 原因" min-width="190"><template #default="{row:r}">{{r.issue||r.reason||r.remark||'—'}}<small v-if="r.reverses_id" class="crm-secondary">冲销原记录 {{r.reverses_id}}</small></template></el-table-column><el-table-column label="操作" width="90"><template #default="{row:r}"><el-button v-if="canWrite&&!r.reverses_id&&!r.reversed&&['生产中','已暂停'].includes(row.status)&&row.plan_status==='已确认'" link :disabled="unavailable" @click="report(r)">冲销</el-button></template></el-table-column></el-table><el-pagination v-if="reports.total>20" :total="reports.total" :current-page="reports.page" :page-size="20" layout="prev,pager,next" @current-change="refreshReports"/></template></RequestState></template>
<template v-else-if="tab==='history'"><el-timeline><el-timeline-item v-for="(e,index) in [...row.history].reverse().slice(0,50)" :key="index" :timestamp="time(e.at)"><strong>{{e.by}}</strong><p>{{e.before?.status||'新建'}} → {{e.after.status}}</p><p v-if="e.reason">{{e.reason}}</p></el-timeline-item></el-timeline><h3>最近生产事件</h3><RequestState :loading="reportLoading" :error="reportError" @retry="refreshReports()"><p v-if="!reports?.events?.length" class="muted">暂无生产事件</p><p v-for="e in reports?.events||[]" :key="e.event_id"><router-link :to="{name:'events.feed',query:{event:e.event_id}}">{{e.title}} · {{time(e.occurred_at)}}</router-link></p></RequestState></template>
</DocumentDrawer>
</template></template></DocumentWorkspace></div></template>
<style scoped>.execution-actions{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px}.execution-actions .el-button+.el-button{margin-left:0}.execution-note{color:var(--muted);font-size:13px;line-height:1.8;margin:12px 0}.execution-warning{display:block;color:var(--warning);font-size:13px}.sales-info-grid dd{overflow-wrap:anywhere}.el-pagination{margin-top:12px}</style>
