<script setup>
import {ref,onMounted,onBeforeUnmount,watch} from 'vue'
import axios from 'axios'
import {quantityText} from '../../utils/display.js'
const props=defineProps({modelValue:String,resource:{type:String,default:'items'},params:{type:Object,default:()=>({})},disabled:Boolean,label:{type:String,default:'选择物料'},snapshot:Object})
const emit=defineEmits(['update:modelValue','select'])
const rows=ref([]),loading=ref(false),error=ref('')
const keys={documents:'document_id',items:'item_id',racks:'rack_id',batches:'batch_id',ledger:'ledger_id','work-orders':'work_order_id',orders:'order_id'}
let pending,keyword=''
function text(row){return props.resource==='documents'?[row.document_number,row.kind,row.business_date].join(' · '):props.resource==='items'?[row.item_name,row.model,row.item_code,row.unit].filter(Boolean).join(' · '):props.resource==='racks'?row.rack_name:props.resource==='batches'?[row.batch_code,row.supplier_batch,row.furnace_number].filter(Boolean).join(' · '):props.resource==='work-orders'?[row.work_order_number,row.product,row.status].join(' · '):props.resource==='orders'?[(row.sales_order_id||row.order_id)+' / 明细'+(row.line_number||1),row.customer,row.product].join(' · '):[row.document_number,row.item_name,row.batch_code,'领用 '+quantityText(row.quantity).replace('-','')+' '+row.unit].filter(Boolean).join(' · ')}
async function search(value=keyword){keyword=value;pending?.abort();const request=new AbortController();pending=request;loading.value=true;error.value=''
 try{const path=['work-orders','orders'].includes(props.resource)?'/api/'+props.resource:'/api/inventory/'+props.resource;const {data}=await axios.get(path,{params:{...props.params,keyword:value,selected:props.modelValue||undefined},signal:request.signal,timeout:15000});if(request.signal.aborted)return;if(!Array.isArray(data.items))throw Error();rows.value=data.items;if(data.selected&&!rows.value.some(r=>r[keys[props.resource]]===props.modelValue))rows.value.unshift(data.selected);if(props.snapshot&&props.modelValue&&!rows.value.some(r=>r[keys[props.resource]]===props.modelValue))rows.value.unshift({...props.snapshot,[keys[props.resource]]:props.modelValue})
 }catch{if(!request.signal.aborted)error.value='选项读取失败，请重新打开重试'}finally{if(!request.signal.aborted)loading.value=false}}
function select(id){emit('update:modelValue',id||null);emit('select',rows.value.find(r=>r[keys[props.resource]]===id)||null)}
watch(()=>JSON.stringify([props.modelValue,props.resource,props.params]),()=>search());onMounted(()=>search());onBeforeUnmount(()=>pending?.abort())
</script>
<template><el-select :model-value="modelValue" :aria-label="label" :placeholder="label" :disabled="disabled" remote filterable clearable :remote-method="search" :loading="loading" @visible-change="open=>open&&search()" @update:model-value="select"><el-option v-for="row in rows" :key="row[keys[resource]]" :value="row[keys[resource]]" :label="text(row)" :disabled="row.is_active===false || (resource==='ledger' && (Number(row.quantity)>=0||row.status!=='已过账'))"/></el-select><small v-if="error" class="inventory-error" role="alert">{{error}}</small></template>
