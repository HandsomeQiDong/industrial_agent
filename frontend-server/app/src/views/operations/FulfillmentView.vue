<script setup>
import { executionId } from '../../utils/executionId.js'
import ResponsibilityPanel from '../../components/ResponsibilityPanel.vue'
import {computed,ref,watch} from 'vue'
import {useRoute} from 'vue-router'
import axios from 'axios'
import {ElMessageBox,ElMessage} from 'element-plus'
import {canWrite} from '../../stores/auth.js'
import {useRegister} from '../../composables/useRegister.js'
import {usePageQuery} from '../../composables/usePageQuery.js'
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import DocumentDrawer from '../../components/common/DocumentDrawer.vue'
import {useResource} from '../../composables/useResource.js'
import InventoryPicker from '../../components/inventory/InventoryPicker.vue'
const route=useRoute(),inspection=route.meta.section==='quality',resource=inspection?'inspections':'shipments'
const title=route.meta.title||'交付管理',key=inspection?'inspection_id':'shipment_id'
const selected=usePageQuery('record',{record:true}),keyword=usePageQuery('keyword'),status=usePageQuery('status'),workOrder=usePageQuery('work_order'),order=usePageQuery('order')
const {data,loading,error,refresh}=useRegister('/api/fulfillment/'+resource,()=>({keyword:keyword.value,status:status.value,work_order:workOrder.value,order:order.value,defects:route.name==='quality.defects'?'1':undefined}),selected)
const row=computed(()=>data.value?.selected),editor=ref(false),form=ref({}),busy=ref(false),saveError=ref('')
const historyOpen=ref(false)
const history=useResource(async(id,signal)=>(await axios.get('/api/fulfillment/history',{params:{record_id:id},signal,timeout:10000})).data)
function showHistory(){historyOpen.value=true;history.load(selected.value)}
watch(selected,()=>historyOpen.value=false)
const today=()=>new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Shanghai'})
function edit(record=null,retest=false){
 saveError.value=''
 form.value=inspection?{
  inspection_id:retest||!record?executionId():record.inspection_id,
  version:retest?null:record?.version??null,work_order_id:record?.work_order_id||workOrder.value||null,
  batch_id:record?.batch_id||null,parent_id:retest?record.inspection_id:record?.parent_id||null,
  quantity:retest?String(Number(record.quantity)-Number(record.accepted)):record?.quantity||'1',accepted:retest?'0':record?.accepted??'0',
  checks:record?structuredClone(record.checks):[{name:'',standard:'',actual:'',result:'合格'}],disposition:retest?'':record?.disposition||''
 }:{shipment_id:record?.shipment_id||executionId(),version:record?.version??null,document_id:record?.document_id||null,carrier:record?.carrier||'',tracking_number:record?.tracking_number||'',shipped_date:record?.shipped_date||today(),signed_date:record?.signed_date||null,signed_quantity:record?.signed_quantity??null,receiver:record?.receiver||'',remark:record?.remark||'',status:record?.status||'已发运'}
 editor.value=true
}
async function closeEditor(){if(busy.value)return;try{await ElMessageBox.confirm('关闭后本次未保存的输入将丢失。','关闭编辑',{confirmButtonText:'关闭',cancelButtonText:'继续编辑'});editor.value=false}catch{}}
async function save(){if(busy.value)return;busy.value=true;saveError.value='';try{const {data:result}=await axios[form.value.version?'put':'post']('/api/fulfillment/'+resource,form.value);editor.value=false;selected.value=result[key];await refresh();ElMessage.success('已保存')}catch(e){saveError.value=e.response?.data?.error||'保存失败，输入已保留'}finally{busy.value=false}}
async function act(action){if(busy.value||!row.value)return;const current=row.value;busy.value=true;try{let reason='';if(action==='void'){const result=await ElMessageBox.prompt('请记录作废原因，原始记录将保留。','作废记录',{inputValidator:v=>!!v?.trim()&&v.length<=2000||'请填写2000字以内原因'});reason=result.value}else await ElMessageBox.confirm('确认后将冻结本次检验结果，合格数量可用于入库放行。','确认检验');await axios.patch('/api/fulfillment/'+resource,{record_id:current[key],version:current.version,action,reason});await refresh();ElMessage.success('操作已完成')}catch(e){if(!['cancel','close'].includes(e))ElMessage.error(e.response?.data?.error||'操作失败，请刷新核对')}finally{busy.value=false}}
watch(()=>form.value.status,value=>{if(!inspection&&value==='已发运'){form.value.signed_date=null;form.value.signed_quantity=null}})
</script>
<template>
 <DocumentWorkspace :label="title" :selected="selected" :rows="data?.items||[]" :id-key="key" :ready="!!row" :loading="loading" :error="error" :busy="busy" @select="selected=$event" @retry="refresh()">
  <ListWorkspace :title="title" :register-label="title+'列表'" :loading="loading" :error="error" :has-data="!!data" :total="data?.total||0" :page="data?.page||1" :refresh="refresh" :create-label="canWrite?'新增'+(inspection?'检验':'发运'):''" :filters-active="!!(keyword||status||workOrder||order)" :reset-filters="()=>{keyword='';status='';workOrder='';order=''}" @create="edit()" @page-change="refresh($event)">
   <template #filters><label>搜索<el-input v-model="keyword" clearable :placeholder="inspection?'工单、产品或批次':'出库单、订单、客户或物流单号'"/></label><label>状态<el-select v-model="status" clearable aria-label="状态"><el-option v-for="s in inspection?['草稿','已确认','已作废']:['已发运','已签收','已作废']" :key="s" :value="s" :label="s"/></el-select></label></template>
   <el-table :data="data?.items||[]" :row-key="key" @row-click="selected=$event[key]">
    <el-table-column :label="inspection?'生产工单':'销售出库单'" min-width="170"><template #default="{row:r}"><el-button link type="primary" @click.stop="selected=r[key]">{{inspection?r.work_order_number:r.document_number}}</el-button></template></el-table-column>
    <el-table-column prop="product" label="产品" min-width="160"/>
    <el-table-column :prop="inspection?'batch_code':'customer'" :label="inspection?'批次':'客户'" min-width="170"/>
    <el-table-column :prop="inspection?'quantity':'shipped_quantity'" :label="inspection?'检验数量':'发运数量'" align="right"/>
    <el-table-column :prop="inspection?'accepted':'signed_quantity'" :label="inspection?'放行数量':'签收数量'" align="right"/>
    <el-table-column prop="unit" label="单位" width="85"/><el-table-column prop="status" label="状态"/>
   </el-table>
  </ListWorkspace>
  <template #document v-if="row">
   <div class="document-title"><h2>{{row.product}} · {{row.status}}</h2><el-button @click="showHistory">操作记录</el-button><div v-if="canWrite" class="workspace-actions">
    <el-button v-if="row.status==='草稿'||row.status==='已发运'" :disabled="busy" @click="edit(row)">{{inspection?'编辑检验':'登记物流与签收'}}</el-button>
    <el-button v-if="inspection&&row.status==='草稿'" :disabled="busy" type="primary" @click="act('confirm')">确认检验</el-button>
    <el-button v-if="inspection&&row.status==='已确认'&&Number(row.quantity)>Number(row.accepted)" :disabled="busy" @click="edit(row,true)">建立复检</el-button>
    <el-button v-if="row.status!=='已作废'" :disabled="busy" @click="act('void')">作废</el-button>
   </div></div>
   <ResponsibilityPanel v-if="inspection" kind="检验" :record-id="row.inspection_id" :editable="row.status==='草稿'"/><dl class="document-facts"><div v-for="(label,field) in inspection?{work_order_number:'工单',batch_code:'批次',quantity:'检验数量',accepted:'放行数量',unit:'单位',disposition:'不合格处置意见'}:{document_number:'出库单',order_id:'订单明细',customer:'客户',shipped_quantity:'发运数量',signed_quantity:'签收数量',unit:'单位',shipped_date:'发运日期',carrier:'承运人',tracking_number:'物流单号',signed_date:'签收日期',receiver:'签收人',remark:'备注及交付差异'}" :key="field"><dt>{{label}}</dt><dd>{{row[field]??'—'}}</dd></div></dl>
   <el-table v-if="inspection" :data="row.checks"><el-table-column prop="name" label="检验项目"/><el-table-column prop="standard" label="检验标准"/><el-table-column prop="actual" label="实测结果"/><el-table-column prop="result" label="结论"/></el-table>
   <p v-if="row.reason">作废原因 {{row.reason}}</p><p class="muted">最近操作 {{row.updated_by}} · {{new Date(row.updated_at).toLocaleString('zh-CN')}}</p>
   <router-link v-if="inspection" :to="{name:'inventory.movements',query:{kind:'生产入库',work_order:row.work_order_id}}">查看生产入库单 →</router-link>
   <router-link v-else :to="{name:'inventory.movements',query:{record:row.document_id}}">查看销售出库单 →</router-link>
  </template>
 </DocumentWorkspace>
 <DocumentDrawer :open="historyOpen" title="操作记录" @close="historyOpen=false"><p v-if="history.error.value" role="alert">{{history.error.value}}</p><p v-if="history.loading.value">正在读取…</p><p class="muted">最近100条记录</p><div v-for="(event,i) in history.data.value||[]" :key="i"><p>{{event.actor}} · {{new Date(event.occurred_at).toLocaleString('zh-CN')}}</p><p>{{event.before_data?.status||'新建'}} → {{event.after_data?.status}} {{event.after_data?.reason}}</p></div></DocumentDrawer>
 <el-dialog :model-value="editor" :title="inspection?'登记检验结果':'登记发运与签收'" width="min(1000px,96vw)" :before-close="closeEditor" :close-on-click-modal="false">
  <form @submit.prevent="save"><fieldset :disabled="busy" class="fulfillment-form">
   <template v-if="inspection"><label>生产工单<InventoryPicker v-model="form.work_order_id" resource="work-orders" label="选择生产工单" :disabled="!!form.version||!!form.parent_id"/></label><label>产出批次<InventoryPicker v-model="form.batch_id" resource="batches" label="选择产出批次" :disabled="!!form.version||!!form.parent_id"/></label><label>检验数量<input v-model="form.quantity" required type="number" min="0.000001" step="0.000001"/></label><label>放行数量<input v-model="form.accepted" required type="number" min="0" :max="form.quantity" step="0.000001"/></label>
    <div class="wide"><h3>检验项目</h3><div v-for="(check,i) in form.checks" :key="i" class="check-row"><input v-model="check.name" aria-label="检验项目" placeholder="检验项目" required maxlength="200"/><input v-model="check.standard" aria-label="检验标准" placeholder="标准与允许范围" required maxlength="1000"/><input v-model="check.actual" aria-label="实测结果" placeholder="实测结果" required maxlength="1000"/><select v-model="check.result" aria-label="结论"><option>合格</option><option>不合格</option></select><el-button :disabled="form.checks.length===1" @click="form.checks.splice(i,1)">移除</el-button></div><el-button :disabled="form.checks.length>=100" @click="form.checks.push({name:'',standard:'',actual:'',result:'合格'})">添加检验项目</el-button></div>
    <label class="wide">不合格处置意见<textarea v-model="form.disposition" maxlength="2000" :required="Number(form.accepted)<Number(form.quantity)" placeholder="记录隔离、返工、报废等处理意见；返工完成后可建立复检"/></label>
   </template>
   <template v-else><label>销售出库单<InventoryPicker v-model="form.document_id" resource="documents" :params="{kind:'销售出库',status:'已过账'}" label="选择已过账出库单" :disabled="!!form.version"/></label><label>发运日期<input v-model="form.shipped_date" type="date" required :max="today()"/></label><label>承运人<input v-model="form.carrier" maxlength="100"/></label><label>物流单号<input v-model="form.tracking_number" maxlength="100"/></label><label>交付状态<select v-model="form.status"><option>已发运</option><option>已签收</option></select></label><template v-if="form.status==='已签收'"><label>签收日期<input v-model="form.signed_date" required type="date" :min="form.shipped_date" :max="today()"/></label><label>签收数量<input v-model="form.signed_quantity" required type="number" min="0" step="0.000001"/></label><label>签收人<input v-model="form.receiver" required maxlength="100"/></label></template><label class="wide">备注及差异说明<textarea v-model="form.remark" maxlength="2000"/></label></template>
  </fieldset><p v-if="saveError" role="alert" class="inventory-error">{{saveError}}</p><div class="workspace-actions"><el-button :disabled="busy" @click="closeEditor">取消</el-button><el-button type="primary" native-type="submit" :loading="busy">保存</el-button></div></form>
 </el-dialog>
</template>
<style scoped>
.fulfillment-form{border:0;padding:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.fulfillment-form label{display:grid;gap:6px}.wide{grid-column:1/-1}.check-row{display:grid;grid-template-columns:1fr 2fr 2fr 100px 65px;gap:8px;margin-bottom:8px}.fulfillment-form input,.fulfillment-form select,.fulfillment-form textarea{width:100%;min-width:0;background:var(--panel);color:var(--text);border:1px solid var(--edge);border-radius:6px;padding:7px}.fulfillment-form textarea{min-height:75px}@media(max-width:680px){.fulfillment-form,.check-row{grid-template-columns:1fr}.wide{grid-column:1}}
</style>
