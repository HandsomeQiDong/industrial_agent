<script setup>
import AutoNumberField from './AutoNumberField.vue'
import {computed,ref,watch,onBeforeUnmount} from 'vue'
import baseAxios from 'axios'
import {useNumberReservation} from '../composables/useNumberReservation.js'
import {useResource} from '../composables/useResource.js'
import {useEditProtection} from '../composables/useEditProtection.js'
import EditorDraftNotice from './EditorDraftNotice.vue'
import RequestState from './RequestState.vue'
const props=defineProps({plan:Object,orderId:{type:String,default:''}}),emit=defineEmits(['close','saved'])
const numbering=useNumberReservation('production-plans',Boolean(props.plan),()=>emit('close'))
const axios=numbering.client(baseAxios)
const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai'}).format(new Date())
function id(){const b=crypto.getRandomValues(new Uint8Array(16));b[6]=(b[6]&15)|64;b[8]=(b[8]&63)|128;return [...b].map((x,i)=>([4,6,8,10].includes(i)?'-':'')+x.toString(16).padStart(2,'0')).join('')}
const defaults={order_id:props.orderId,bom_id:null,owner_id:'',quantity:1,start_date:today,finish_date:today,priority:'普通',delay_reason:'',remark:''}
const form=ref(Object.fromEntries(Object.keys(defaults).map(k=>[k,props.plan?.[k]??defaults[k]]))),requestId=ref(id()),busy=ref(false),error=ref(''),search=ref(''),orders=ref([]),searching=ref(false)
const {data,loading,error:optionError,load}=useResource(async(order,signal)=>{
 const result=await axios.get('/api/production-plans/options',{params:{order_id:order||undefined,bom_id:form.value.bom_id||undefined,owner_id:form.value.owner_id||undefined},signal,timeout:15000});return result.data
})
const guard=useEditProtection({numbering,key:'production-plan:'+(props.plan?.plan_id||'new'),version:props.plan?.version||'',busy,state:()=>({form:form.value,requestId:requestId.value}),restore:s=>{if(s.form){form.value={...form.value,...s.form};requestId.value=s.requestId||requestId.value}},close:()=>emit('close')})
let orderSearch
async function findOrders(word=''){
 orderSearch?.abort();const abort=new AbortController();orderSearch=abort;searching.value=true
 try{const result=await axios.get('/api/orders',{params:{keyword:word},signal:abort.signal,timeout:15000});if(!abort.signal.aborted)orders.value=result.data.items.filter(x=>!['已交付','已取消'].includes(x.status))}catch(cause){if(!abort.signal.aborted)error.value=cause.response?.data?.error||'订单搜索失败，请重试'}finally{if(!abort.signal.aborted)searching.value=false}
}
watch(()=>form.value.order_id,async order=>{await load(order);if(!props.plan&&data.value?.order?.bom_id&&!form.value.bom_id)form.value.bom_id=data.value.order.bom_id},{immediate:true})
function chooseOrder(){form.value.bom_id=null;form.value.quantity=1}
onBeforeUnmount(()=>orderSearch?.abort())
findOrders()
const late=computed(()=>data.value?.order&&form.value.finish_date>data.value.order.due_date)
const terminal=computed(()=>['已取消','已交付'].includes(data.value?.order?.status))
const available=computed(()=>data.value?.order?Math.max(0,data.value.order.quantity-Number(data.value.order.reserved_quantity)):null)
async function save(){if(busy.value||loading.value)return;busy.value=true;error.value='';try{
 const body={...form.value,bom_id:form.value.bom_id||null}
 const result=props.plan?await axios.put('/api/production-plans',{...body,plan_id:props.plan.plan_id,version:props.plan.version}):await axios.post('/api/production-plans',{...body,plan_id:requestId.value})
 guard.markSaved();emit('saved',result.data.plan_id)
 }catch(cause){error.value=cause.response?.data?.error||'保存失败，输入已保留，请重试'}finally{busy.value=false}}
</script>
<template>
 <el-dialog v-if="numbering.ready.value" class="crm-editor-dialog" :model-value="true" :title="plan?'编辑生产计划草稿':'新增生产计划'" width="min(860px,96vw)" :before-close="guard.requestClose">
 <form @submit.prevent="save"><EditorDraftNotice :guard="guard"/><p class="crm-form-intro">保存草稿不占用订单数量，确认时校验剩余数量、BOM和延期风险。</p>
 <div class="sales-form-scroll"><fieldset :disabled="busy"><legend>来源与计划资料</legend>
 <AutoNumberField label="计划编号" :value="plan?.plan_number" />
 <label>来源订单 *<el-select v-model="form.order_id" @change="chooseOrder" filterable remote :remote-method="findOrders" :loading="searching" :disabled="Boolean(plan)||busy" placeholder="搜索订单号、客户或产品" aria-label="来源订单"><el-option v-if="form.order_id&&!orders.some(o=>o.order_id===form.order_id)" :value="form.order_id" :label="form.order_id"/><el-option v-for="order in orders" :key="order.order_id" :value="order.order_id" :label="(order.sales_order_id||order.order_id)+' / 明细'+(order.line_number||1)+' · '+order.product+' · '+order.customer"/></el-select></label>
 <div class="wide"><RequestState :loading="loading" :error="optionError" @retry="load(form.order_id)"><template v-if="data?.order"><p class="plan-context">{{data.order.customer}} · {{data.order.product}} {{data.order.product_model}} · {{data.order.unit}} · {{data.order.status}}<br/>订单数量 {{data.order.quantity}}，已安排 {{data.order.reserved_quantity}}，剩余可安排 {{available}} {{data.order.unit}}；承诺交期 {{data.order.due_date}}</p><p v-if="terminal" class="plan-warning">订单已取消或已交付，不能新增或修改草稿，请选择其他订单；原草稿可在详情中取消或删除。</p></template></RequestState></div>
 <label>计划数量 *<input v-model.number="form.quantity" type="number" min="1" max="2147483647" step="1" required aria-label="计划数量"/></label>
 <label>负责人 *<el-select v-model="form.owner_id" :disabled="busy||loading" placeholder="选择负责账号" aria-label="计划负责人"><el-option v-for="owner in data?.owners||[]" :key="owner.user_id" :value="owner.user_id" :label="owner.username+(owner.is_active?'':'（已停用）')" :disabled="!owner.is_active"/></el-select></label>
 <label>计划开工日期 *<input v-model="form.start_date" type="date" required aria-label="计划开工日期"/></label>
 <label>计划完工日期 *<input v-model="form.finish_date" type="date" :min="form.start_date" required aria-label="计划完工日期"/></label>
 <label>BOM版本（确认前必选）<el-select v-model="form.bom_id" :disabled="busy||loading" clearable placeholder="选择匹配的已启用版本" aria-label="计划BOM版本"><el-option v-for="bom in data?.boms||[]" :key="bom.bom_id" :value="bom.bom_id" :label="bom.bom_code+' / V'+bom.revision+' · '+bom.product_code+' · '+bom.status+' · '+bom.valid_from+' 至 '+(bom.valid_to||'长期')" :disabled="bom.status!=='已启用'||Boolean(data?.order?.bom_id&&data.order.bom_id!==bom.bom_id)"/></el-select><small>须匹配订单，且在计划开工日有效；订单已指定BOM时沿用该版本。</small></label>
 <label>优先级<select v-model="form.priority" aria-label="计划优先级"><option>普通</option><option>紧急</option></select></label>
 <label class="wide">延期风险原因{{late?'（确认前必填）':''}}<textarea v-model="form.delay_reason" maxlength="2000" rows="2" aria-label="延期风险原因"/><small v-if="late" class="plan-warning">计划完工晚于订单承诺交期；不会修改订单原交期。</small></label>
 <label class="wide">备注<textarea v-model="form.remark" maxlength="10000" rows="2" aria-label="生产计划备注"/></label>
 </fieldset></div><el-alert v-if="error" :title="error" role="alert" type="error" :closable="false"/><div class="sales-editor-actions"><el-button :disabled="busy" @click="guard.requestClose">取消</el-button><el-button type="primary" native-type="submit" :loading="busy" :disabled="loading||!data?.order||terminal||!form.owner_id||Boolean(optionError)">保存草稿</el-button></div>
 </form></el-dialog>
</template>
<style scoped>.plan-context{margin:0;color:var(--muted);font-size:13px;line-height:1.8}.plan-warning{color:var(--warning)}</style>
