<script setup>
import { ref, watch } from 'vue'
import axios from 'axios'
import { useResource } from '../composables/useResource.js'
import RequestState from './RequestState.vue'
const props=defineProps({bom:Object})
const emit=defineEmits(['close','saved'])
const keyword=ref(props.bom.product_name),selected=ref(null),busy=ref(false),error=ref('')
const {data,loading,error:searchError,load}=useResource(async(word,signal)=>{
  const response=await axios.get('/api/orders',{params:{keyword:word},signal,timeout:15000})
  return response.data
})
watch(keyword,()=>{selected.value=null})
load(keyword.value)
async function save(){
  if(!selected.value||busy.value)return
  busy.value=true;error.value=''
  try{await axios.post('/api/boms/orders',{order_id:selected.value.order_id,version:selected.value.version,bom_id:props.bom.bom_id});emit('saved')}
  catch(cause){error.value=cause.response?.data?.error || '关联失败，请刷新订单后重试'}finally{busy.value=false}
}
const matches=row=>Boolean(row)&&!['已交付','已取消'].includes(row.status)&&row.product===props.bom.product_name&&(row.product_model||'')===props.bom.product_model&&row.unit===props.bom.unit&&(!props.bom.customer_id||row.customer_id===props.bom.customer_id)
</script>
<template>
  <el-dialog :model-value="true" title="关联销售订单" width="min(850px,94vw)" :close-on-click-modal="!busy" :show-close="!busy" :before-close="done=>{if(!busy)done()}" @closed="$emit('close')">
    <p>将订单绑定到 {{bom.bom_code}} / V{{bom.revision}}。产品名称、规格、单位和适用客户须一致。</p>
    <form class="bom-order-search" @submit.prevent="load(keyword)"><el-input v-model="keyword" aria-label="搜索待关联订单" placeholder="订单号、客户或产品" clearable :disabled="busy" /><el-button native-type="submit" :loading="loading" :disabled="busy">查询</el-button></form>
    <RequestState :loading="loading" :error="searchError" @retry="load(keyword)">
      <el-table v-if="data" :data="data.items" max-height="360" row-key="order_id" highlight-current-row @current-change="row=>{if(!busy)selected=matches(row)?row:null}">
        <el-table-column label="选择" width="60"><template #default="{row}"><input type="radio" name="bom-order" :aria-label="'选择订单 '+row.order_id" :checked="selected?.order_id===row.order_id" :disabled="busy||!matches(row)" @change="selected=row" /></template></el-table-column>
        <el-table-column prop="order_id" label="订单号" min-width="160" />
        <el-table-column prop="customer" label="客户" min-width="120" />
        <el-table-column label="产品 / 规格" min-width="140"><template #default="{row}">{{row.product}} {{row.product_model}}</template></el-table-column>
        <el-table-column label="数量 / 状态" min-width="140"><template #default="{row}">{{row.quantity}} {{row.unit}} · {{row.status}}<small v-if="!matches(row)" class="bom-link-note">条件不匹配或订单已完成</small><small v-else-if="row.bom_id" class="bom-link-note">已有BOM，将更换为此版本</small></template></el-table-column>
      </el-table>
      <p v-if="data" class="bom-link-note">展示前 {{data.items.length}} 条匹配结果，共 {{data.total}} 条；可输入订单号精准查找。</p>
    </RequestState>
    <el-alert v-if="error" :title="error" type="error" :closable="false" role="alert" />
    <template #footer><el-button :disabled="busy" @click="$emit('close')">取消</el-button><el-button type="primary" :loading="busy" :disabled="!selected||loading||Boolean(searchError)" @click="save">确认关联</el-button></template>
  </el-dialog>
</template>
<style scoped>.bom-order-search{display:flex;gap:10px;margin:16px 0}.bom-link-note{display:block;color:var(--muted);font-size:12px;line-height:1.7;margin:6px 0}.bom-order-search .el-input{flex:1}</style>
