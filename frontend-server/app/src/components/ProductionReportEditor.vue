<script setup>
import {ref} from 'vue'
import axios from 'axios'
import {useEditProtection} from '../composables/useEditProtection.js'
import {executionId} from '../utils/executionId.js'
import EditorDraftNotice from './EditorDraftNotice.vue'
import '../assets/styles/sales-workspace.css'
const props=defineProps({workOrder:Object,reversal:Object}),emit=defineEmits(['close','saved'])
const body=ref({report_id:executionId(),work_order_id:props.workOrder.work_order_id,good_quantity:0,scrap_quantity:0,minutes:0,reverses_id:props.reversal?.report_id||null,reason:'',issue:'',remark:''})
const busy=ref(false),error=ref('')
const guard=useEditProtection({key:'production-report:'+props.workOrder.work_order_id+':'+(props.reversal?.report_id||'new'),version:props.workOrder.version,busy,state:()=>body.value,restore:s=>{body.value={...body.value,...s}},close:()=>emit('close')})
async function save(){if(busy.value)return;busy.value=true;error.value='';try{await axios.post('/api/work-orders/reports',body.value);guard.markSaved();emit('saved')}catch(cause){error.value=cause.response?.data?.error||'报工未保存，请保留输入后重试'}finally{busy.value=false}}
</script>
<template><el-dialog append-to-body class="crm-editor-dialog" :model-value="true" :title="reversal?'冲销报工':workOrder.correction_only?'更正报工':'新增生产报工'" width="min(720px,96vw)" :before-close="guard.requestClose"><form @submit.prevent="save"><EditorDraftNotice :guard="guard"/><p class="crm-form-intro">{{workOrder.work_order_number}} · {{workOrder.product}}<br/>工单 {{workOrder.quantity}} {{workOrder.unit}}；当前有效合格 {{workOrder.good_quantity}}、报废 {{workOrder.scrap_quantity}}。操作人与记录时间由系统保存。</p><div class="sales-form-scroll"><fieldset :disabled="busy"><legend>{{reversal?'冲销原始记录':'本次报工'}}</legend>
<p v-if="reversal" class="wide">将追加冲销：合格 {{reversal.good_quantity}}、报废 {{reversal.scrap_quantity}}、人工工时 {{reversal.minutes}} 分钟。原始记录和异常通知继续保留。</p>
<template v-else><label>本次合格数量 *<input v-model.number="body.good_quantity" type="number" min="0" max="2147483647" step="1" required aria-label="本次合格数量"/></label><label>本次报废数量 *<input v-model.number="body.scrap_quantity" type="number" min="0" max="2147483647" step="1" required aria-label="本次报废数量"/></label><label>人工工时（分钟，未登记填0）<input v-model.number="body.minutes" type="number" min="0" max="144000" step="1" required aria-label="人工工时"/></label><label class="wide">异常说明<textarea v-model="body.issue" maxlength="2000" rows="2" aria-label="报工异常说明"/></label></template>
<label class="wide">{{reversal||workOrder.correction_only?'更正 / 冲销原因 *':'补充原因'}}<textarea v-model="body.reason" :required="Boolean(reversal||workOrder.correction_only)" maxlength="2000" rows="2" aria-label="报工更正原因"/></label>
<label class="wide">备注<textarea v-model="body.remark" maxlength="10000" rows="2" aria-label="报工备注"/></label></fieldset></div><el-alert v-if="error" :title="error" role="alert" type="error" :closable="false"/><div class="sales-editor-actions"><el-button :disabled="busy" @click="guard.requestClose">取消</el-button><el-button type="primary" native-type="submit" :loading="busy">{{reversal?'确认冲销':'提交报工'}}</el-button></div></form></el-dialog></template>
