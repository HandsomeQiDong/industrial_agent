<script setup>
import {canSell} from '../stores/auth.js'
import {watch} from 'vue'
import axios from 'axios'
import RequestState from './RequestState.vue'
import {useResource} from '../composables/useResource.js'
import {formatAmount} from '../stores/baseData.js'
const props=defineProps({customerId:{type:String,required:true},kind:{type:String,required:true},active:Boolean})
const emit=defineEmits(['total'])
const quotes=props.kind==='quotes'
const records=useResource(async({customerId,page},signal)=>{
 const {data}=await axios.get(quotes?'/api/quotations':'/api/sales-orders',{params:{customer:customerId,page},signal,timeout:15000})
 if(!Array.isArray(data.items)||!Number.isSafeInteger(data.total))throw Error('关联记录响应无效，请重试')
 return {...data,customerId}
})
const {data,loading,error}=records
function load(page=1){return records.load({customerId:props.customerId,page})}
const docs=useResource(async(id,page,signal)=>(await axios.get('/api/quotes',{params:{customer_id:id,page,size:10},signal,timeout:15000})).data)
watch([()=>props.customerId,()=>props.active,canSell],([id,active,allowed])=>{
 docs.reset()
 if(quotes&&allowed&&active&&id)docs.load(id,1)
},{immediate:true})
watch(()=>props.customerId,()=>records.reset())
watch([()=>props.customerId,()=>props.active],([id,active])=>{if(id&&active&&!data.value)load()},{immediate:true})
watch(data,value=>{if(value?.customerId===props.customerId)emit('total',{customerId:props.customerId,total:value.total})})
</script>
<template><section class="customer-business-records" :aria-label="quotes?'客户报价记录':'客户销售订单'">
 <RequestState :loading="loading" :error="error" :has-data="Boolean(data)" @retry="load(data?.page)">
 <el-table v-if="data?.items.length" :data="data.items" :row-key="quotes?'quotation_id':'order_id'">
  <el-table-column :label="quotes?'报价单编号':'订单编号'" min-width="190"><template #default="{row}"><router-link :to="quotes?{name:'sales.quotes',query:{customer:customerId,quote:row.quotation_id}}:{name:'sales.orders',query:{customer:customerId,order:row.order_id}}">{{quotes?row.quotation_number+' / V'+row.revision:row.order_id}}</router-link></template></el-table-column>
  <el-table-column v-if="quotes" prop="title" label="报价主题" min-width="180"/>
  <el-table-column :prop="quotes?'quote_date':'order_date'" :label="quotes?'报价日期':'订单日期'" min-width="115"/>
  <el-table-column :label="quotes?'含税总额':'订单金额'" min-width="160" align="right"><template #default="{row}">{{formatAmount(row.pricing_mode==='legacy'?row.amount:row.grand_total)}} {{quotes?row.currency:'CNY'}}<span v-if="!quotes" class="crm-secondary">{{row.pricing_mode==='legacy'?'历史货款':'含税总额'}}</span></template></el-table-column>
  <el-table-column v-if="!quotes" prop="due_date" label="承诺交付日期" min-width="120"/>
  <el-table-column prop="status" :label="quotes?'报价状态':'订单状态'" min-width="100"/>
 </el-table>
 <p v-else-if="data" class="customer-records-empty" role="status">{{quotes?'暂无报价记录':'暂无销售订单'}}</p>
 </RequestState>
 <el-pagination v-if="data&&data.total>data.page_size" layout="prev, pager, next" :current-page="data.page" :page-size="data.page_size" :total="data.total" @current-change="load"/>
 <details v-if="quotes&&canSell" class="documents">
 <summary>报价单文档（仅打印，不参与交易） {{docs.data.value?.total??''}}</summary>
 <RequestState :error="docs.error.value" :loading="docs.loading.value" @retry="docs.load(customerId,1)">
 <p v-if="docs.data.value?.total===0">暂无关联文档</p>
 <p v-for="doc in docs.data.value?.items" :key="doc.id"><router-link :to="{name:'sales.quote-documents',query:{document:doc.id}}">{{doc.quote_no}} · {{doc.title}} · {{doc.quote_date}}</router-link></p>
 <el-pagination v-if="docs.data.value?.total>10" :total="docs.data.value.total" :current-page="docs.data.value.page" :page-size="10" layout="prev,pager,next" @current-change="docs.load(customerId,$event)"/>
 </RequestState>
</details></section></template>
<style scoped>.customer-business-records{background:var(--surface);border:1px solid var(--edge);border-radius:12px;padding:16px;min-width:0}.customer-records-empty{margin:12px 0;color:var(--muted);font-size:14px}.customer-business-records a{color:var(--accent);text-decoration:underline;text-underline-offset:3px}.customer-business-records :deep(.el-pagination){justify-content:flex-end;margin-top:16px}.customer-business-records :deep(td .cell){overflow-wrap:anywhere}</style>
