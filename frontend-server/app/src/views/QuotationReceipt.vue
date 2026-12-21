<script setup>
import {ref,onMounted} from 'vue'
import {useRoute} from 'vue-router'
import {endpoint,errorText} from '../composables/useSalesFlow.js'
import axios from 'axios'
const route=useRoute(),quote=ref(),status=ref(''),note=ref(''),error=ref(''),busy=ref(false),submitted=ref(false)
async function request(reply){
 if(busy.value)return
 busy.value=true;error.value=''
 try{
   const {data}=await axios.post(endpoint+'/receipt',{token:route.query.token,reply,note:note.value},{timeout:15000})
   quote.value=data.quote;status.value=data.status;submitted.value=Boolean(reply)
 }catch(e){error.value=errorText(e)}
 finally{busy.value=false}
}
onMounted(()=>request())
</script>
<template>
<main class="receipt" v-loading="busy">
 <el-alert v-if="error" :title="error" type="error" :closable="false"/>
 <template v-if="quote">
 <p>{{quote.seller_name}} · {{quote.quotation_number}} / V{{quote.revision}}</p>
 <h1>{{quote.title}}</h1><p>客户 {{quote.customer}}</p>
 <p>报价日期 {{quote.quote_date}}　有效至 {{quote.valid_until}}　计划交付 {{quote.delivery_date}}</p>
 <el-table :data="quote.items">
 <el-table-column label="产品 / 型号" min-width="170"><template #default="{row}">{{row.product}} {{row.product_model}}</template></el-table-column>
 <el-table-column label="数量" min-width="100"><template #default="{row}">{{row.quantity}} {{row.unit}}</template></el-table-column>
 <el-table-column prop="unit_price" label="未税单价" min-width="105"/>
 <el-table-column prop="discount_percent" label="折扣 %"/>
 <el-table-column prop="tax_percent" label="税率 %"/>
 <el-table-column prop="net_amount" label="未税金额" min-width="105"/>
 <el-table-column prop="tax_amount" label="税额"/>
 </el-table>
 <p>含税运费 {{quote.shipping_fee}}　付款条件 {{quote.payment_terms||'未约定'}}</p>
 <h2>含税总额 {{quote.currency}} {{quote.total}}</h2>
 <el-alert v-if="submitted" type="success" :title="'已收到反馈 · '+status" :closable="false"/>
 <p v-else>当前状态 {{status}}。转单前可在有效期内更新回复，以最后一次有效回复为准。</p>
 <el-input v-model="note" type="textarea" maxlength="1000" placeholder="填写意见（选填）" aria-label="确认意见"/>
 <footer><el-button :disabled="busy" @click="request('已拒绝')">拒绝报价</el-button><el-button type="primary" :disabled="busy" @click="request('已接受')">接受报价</el-button></footer>
 </template>
</main>
</template>
<style scoped>
.receipt{max-width:960px;margin:4vh auto;padding:24px;background:var(--el-bg-color);border:1px solid var(--edge);border-radius:12px;overflow:auto;max-height:90dvh}
h1{font-size:22px}h2{font-size:20px;color:var(--el-color-primary)}p,h1,h2,footer{margin:16px 0;overflow-wrap:anywhere}footer{text-align:right}
</style>
