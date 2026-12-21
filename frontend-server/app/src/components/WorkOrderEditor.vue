<script setup>
import AutoNumberField from './AutoNumberField.vue'
import {ref,watch,onBeforeUnmount} from 'vue'
import baseAxios from 'axios'
import {useNumberReservation} from '../composables/useNumberReservation.js'
import {useResource} from '../composables/useResource.js'
import {useEditProtection} from '../composables/useEditProtection.js'
import {executionId} from '../utils/executionId.js'
import EditorDraftNotice from './EditorDraftNotice.vue'
import RequestState from './RequestState.vue'
import '../assets/styles/sales-workspace.css'
const props=defineProps({record:Object,planId:{type:String,default:''}}),emit=defineEmits(['close','saved'])
const numbering=useNumberReservation('work-orders',Boolean(props.record),()=>emit('close'))
const axios=numbering.client(baseAxios)
const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai'}).format(new Date())
const defaults={plan_id:props.planId,owner_id:'',quantity:1,start_date:today,finish_date:today,remark:''}
const form=ref(Object.fromEntries(Object.keys(defaults).map(k=>[k,props.record?.[k]??defaults[k]]))),requestId=ref(executionId()),busy=ref(false),error=ref(''),plans=ref([]),searching=ref(false)
const {data,loading,error:sourceError,load}=useResource(async(id,signal)=>{
 const [a,b]=await Promise.all([axios.get('/api/production-plans',{params:{selected:id,keyword:id},signal,timeout:15000}),axios.get('/api/production-plans/options',{params:{owner_id:form.value.owner_id},signal,timeout:15000})]);return {plan:a.data.selected,owners:b.data.owners}
})
const guard=useEditProtection({numbering,key:'work-order:'+(props.record?.work_order_id||'new'),version:props.record?.version||'',busy,state:()=>({form:form.value,requestId:requestId.value}),restore:s=>{if(s.form){form.value={...form.value,...s.form};requestId.value=s.requestId||requestId.value}},close:()=>emit('close')})
watch(()=>form.value.plan_id,async id=>{await load(id);const p=data.value?.plan;if(!props.record&&p&&!form.value.owner_id){form.value.owner_id=data.value.owners.find(u=>u.user_id===p.owner_id&&u.is_active)?.user_id||'';form.value.start_date=p.start_date;form.value.finish_date=p.finish_date;form.value.quantity=Math.max(1,Math.min(Number(p.gap)||p.quantity,p.quantity-Number(p.good_quantity)-Number(p.pending_quantity)))}},{immediate:true})
let searchRequest
async function search(word=''){
 searchRequest?.abort();const abort=new AbortController();searchRequest=abort;searching.value=true
 try{const r=await axios.get('/api/production-plans',{params:{keyword:word,category:'已确认'},signal:abort.signal,timeout:15000});if(!abort.signal.aborted)plans.value=r.data.items}catch(cause){if(!abort.signal.aborted)error.value=cause.response?.data?.error||'计划搜索失败，请重试'}finally{if(!abort.signal.aborted)searching.value=false}
}
search();onBeforeUnmount(()=>searchRequest?.abort())
function choosePlan(){form.value.owner_id='';form.value.quantity=1}
async function save(){if(busy.value||loading.value)return;busy.value=true;error.value='';try{
 const result=props.record?await axios.put('/api/work-orders',{...form.value,work_order_id:props.record.work_order_id,version:props.record.version}):await axios.post('/api/work-orders',{...form.value,work_order_id:requestId.value})
 guard.markSaved();emit('saved',result.data.work_order_id)
 }catch(cause){error.value=cause.response?.data?.error||'保存失败，输入已保留，请重试'}finally{busy.value=false}}
</script>
<template><el-dialog v-if="numbering.ready.value" class="crm-editor-dialog" :model-value="true" :title="record?'编辑工单草稿':'新增生产工单'" width="min(840px,96vw)" :before-close="guard.requestClose"><form @submit.prevent="save"><EditorDraftNotice :guard="guard"/><p class="crm-form-intro">一份工单对应一批生产任务；草稿不占用目标，下达时校验剩余可安排数量。补产请在来源计划下另建工单并注明原因。</p><div class="sales-form-scroll"><fieldset :disabled="busy"><legend>来源计划与执行安排</legend>
<AutoNumberField label="工单编号" :value="record?.work_order_number" />
<label>来源计划 *<el-select v-model="form.plan_id" filterable remote :remote-method="search" :loading="searching" :disabled="Boolean(record)||busy" @change="choosePlan" placeholder="搜索计划、订单或产品" aria-label="来源生产计划"><el-option v-if="form.plan_id&&!plans.some(p=>p.plan_id===form.plan_id)" :value="form.plan_id" :label="data?.plan?.plan_number||form.plan_id"/><el-option v-for="p in plans" :key="p.plan_id" :value="p.plan_id" :label="p.plan_number+' · '+p.product+' · '+p.order_id"/></el-select></label>
<div class="wide"><RequestState :loading="loading" :error="sourceError" @retry="load(form.plan_id)"><p v-if="data?.plan" class="work-note">{{data.plan.product}} {{data.plan.product_model}} · {{data.plan.unit}} · {{data.plan.status}}<br/>计划目标 {{data.plan.quantity}}，有效合格 {{data.plan.good_quantity}}，未结目标占用 {{data.plan.pending_quantity}}；剩余可下达 {{Math.max(0,data.plan.quantity-Number(data.plan.good_quantity)-Number(data.plan.pending_quantity))}} {{data.plan.unit}}。<br/>沿用 {{data.plan.bom_code}} / V{{data.plan.bom_revision}}，下达不会扣减库存或声称物料齐套。</p></RequestState></div>
<label>工单数量 *<input v-model.number="form.quantity" required type="number" min="1" max="2147483647" step="1" aria-label="工单数量"/></label>
<label>工单负责人 *<el-select v-model="form.owner_id" :disabled="busy||loading" aria-label="工单负责人" placeholder="选择负责账号"><el-option v-for="u in data?.owners||[]" :key="u.user_id" :value="u.user_id" :label="u.username" :disabled="!u.is_active"/></el-select></label>
<label>计划开工 *<input v-model="form.start_date" type="date" required aria-label="工单开工日期"/></label><label>计划完工 *<input v-model="form.finish_date" :min="form.start_date" type="date" required aria-label="工单完工日期"/></label>
<label class="wide">{{!record&&data?.plan?.gap>0?'补产原因 * · 原工单 '+data.plan.originals:'备注 / 补产说明'}}<textarea :required="!record&&data?.plan?.gap>0" v-model="form.remark" maxlength="10000" rows="3" aria-label="工单备注"/></label>
</fieldset></div><el-alert v-if="error" :title="error" role="alert" type="error" :closable="false"/><div class="sales-editor-actions"><el-button :disabled="busy" @click="guard.requestClose">取消</el-button><el-button type="primary" native-type="submit" :loading="busy" :disabled="loading||data?.plan?.status!=='已确认'||['已取消','已交付'].includes(data?.plan?.order_status)||!form.owner_id||Boolean(sourceError)">保存草稿</el-button></div></form></el-dialog></template>
<style scoped>.work-note{color:var(--muted);font-size:13px;line-height:1.8;margin:0}</style>
