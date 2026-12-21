<script setup>
import SalesSource from './SalesSource.vue'
import {computed,watch} from 'vue'
import {useSalesFlow} from '../composables/useSalesFlow.js'
const props=defineProps({item:Object,customer:String,currency:String,index:Number,selection:Object})
const emit=defineEmits(['suggest'])
const {data,error,refresh}=useSalesFlow('product',()=>({product_id:props.item.product_id,customer_id:props.customer||'',currency:props.currency||'CNY'}),100)
const covered=computed(()=>data.value?.available!=null && Number(props.item.quantity)>0 && Number(data.value.available)>=Number(props.item.quantity))
const causes=computed(()=>{
  const row=data.value
  if(!row || covered.value)return ''
  const codes=[]
  if(row.manufacture&&!row.bom)codes.push('NO_BOM')
  if(row.manufacture&&!row.process_ready)codes.push('NO_PROCESS')
  if(row.stock==null)codes.push('NO_STOCK_DATA')
  if(row.manufacture)codes.push('UNSCHEDULED','NO_CAPACITY')
  return codes.join(' · ')
})
watch(data,row=>{if(row&&props.selection)emit('suggest',row,props.selection)})
</script>
<template>
<div class="sales-hint">
 <strong>第 {{index+1}} 行</strong>
 <template v-if="data">
  <span v-if="currency">{{data.price==null?'请维护售价':data.source+' '+data.price}} · {{data.tax==null?'请维护税率':'税率 '+data.tax+'%'}}</span>
  <SalesSource target="_blank" :to="{name:'inventory.stock',query:{keyword:item.product}}">{{data.stock==null?'无库存数据':'现存 '+data.stock+' · 占用 '+data.reserved+' · 可用 '+data.available+' '+item.unit}}</SalesSource>
  <span v-if="data.floor!=null">底价 {{data.floor}}</span>
  <template v-if="data.manufacture">
   <SalesSource target="_blank" :to="{name:'process.bom',query:data.bom?{bom:data.bom}:{keyword:item.product}}">{{data.bom?'BOM 已就绪':'无可用 BOM'}}</SalesSource>
   <SalesSource target="_blank" :to="{name:'process.routes',query:{product:item.product_id}}">{{data.process_ready?'工艺已发布':'待补工艺路线'}}</SalesSource>
  </template>
  <span :title="causes">{{covered?'可用库存覆盖，建单占用后再承诺':data.manufacture?'交期待核对，需确认排产与产能':'请核对库存与供货日期'}}</span>
 </template>
 <span v-else>{{error||'正在核对产品资料…'}}</span>
 <el-button link type="primary" @click="refresh">重新评估</el-button>
</div>
</template>
<style scoped>
.sales-hint{display:flex;align-items:center;flex-wrap:wrap;gap:4px 16px;font-size:13px;color:var(--el-text-color-secondary);padding-top:8px}
a{color:var(--el-color-primary)}
</style>
