<script setup>
import ResponsibilityPanel from './ResponsibilityPanel.vue'
import {watch,ref} from 'vue'
import axios from 'axios'
import {canWrite} from '../stores/auth.js'
import {useResource} from '../composables/useResource.js'
import InventoryDocumentEditor from './inventory/InventoryDocumentEditor.vue'
const props=defineProps({workOrder:Object})
const editor=ref(false)
const docs=useResource(async(id,signal)=>(await axios.get('/api/fulfillment/work-documents',{params:{work_order_id:id},signal,timeout:10000})).data)
const {data,error,loading,load}=useResource(async(id,signal)=>(await axios.get('/api/fulfillment/progress',{params:{work_order_id:id},signal,timeout:10000})).data)
watch(()=>[props.workOrder.work_order_id,props.workOrder.version],()=>{load(props.workOrder.work_order_id);docs.load(props.workOrder.work_order_id)},{immediate:true})
function saved(){editor.value=false;load(props.workOrder.work_order_id)}
</script>
<template><section class="document-group"><ResponsibilityPanel kind="工单" :record-id="workOrder.work_order_id" :editable="workOrder.status==='草稿'"/><h3>检验与入库</h3><p v-if="error" role="alert">{{error}} <el-button link @click="load(workOrder.work_order_id)">重试</el-button></p><p v-else-if="loading">正在核对产出…</p><template v-else-if="data"><dl class="document-facts"><div v-for="(label,key) in {good_quantity:'报工合格',released:'检验放行',received:'已入库',pending_receipt:'待入库'}" :key="key"><dt>{{label}}</dt><dd>{{data[key]}} {{data.unit}}</dd></div></dl><p class="muted">{{data.inspection_required?'入库时须核对本工单本批次放行数量。':'当前产品采用检验提示，请确认质量后办理入库。'}}</p><div class="workspace-actions"><router-link :to="{name:'quality.final',query:{work_order:workOrder.work_order_id}}">检验与复检 →</router-link><el-button v-if="canWrite&&workOrder.status!=='已取消'" :disabled="!Number(data.pending_receipt)" @click="editor=true">办理生产入库</el-button><router-link :to="{name:'inventory.movements',query:{kind:'生产入库',work_order:workOrder.work_order_id}}">查看入库记录 →</router-link></div></template><h3>下达时的技术资料</h3><p v-if="docs.error.value" role="alert">{{docs.error.value}}</p><p v-else-if="!docs.loading.value&&!docs.data.value?.length" class="muted">本工单没有已绑定的技术资料，请人工核对。历史工单不自动补配最新版本。</p><p v-for="d in docs.data.value||[]" :key="d.document_id"><router-link :to="{name:d.kind==='图纸'?'process.drawings':d.kind==='工艺路线'?'process.routes':'process.instructions',query:{record:d.document_id}}">{{d.kind}} · {{d.code}} / {{d.revision}} · {{d.title}}</router-link></p><router-link :to="{name:'overview.costs',query:{work_order:workOrder.work_order_id}}">工单成本核算 →</router-link></section><InventoryDocumentEditor v-if="editor" initial-kind="生产入库" :initial-work-order="workOrder.work_order_id" @close="editor=false" @saved="saved"/></template>
