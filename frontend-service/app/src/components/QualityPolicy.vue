<script setup>
import {watch,ref} from 'vue'
import axios from 'axios'
import {ElMessageBox} from 'element-plus'
import {isAdmin} from '../stores/auth.js'
import {useResource} from '../composables/useResource.js'
const props=defineProps({productId:String})
const busy=ref(false),saveError=ref('')
const {data,loading,error,load}=useResource(async(id,signal)=>(await axios.get('/api/fulfillment/policy',{params:{product_id:id},signal,timeout:10000})).data)
watch(()=>props.productId,id=>{saveError.value='';if(id)load(id)},{immediate:true})
async function toggle(){if(busy.value||!data.value)return;const row=data.value;busy.value=true;saveError.value='';try{const {value}=await ElMessageBox.prompt(row.required?'关闭后新入库单仅提示检验，请填写变更原因。':'启用后按工单和产出批次校验累计入库量与放行量，已有入库量也参与核对。请填写变更原因。','调整产品检验规则',{inputValidator:v=>!!v?.trim()&&v.length<=2000||'请填写2000字以内原因'});await axios.put('/api/fulfillment/policy',{product_id:row.product_id,version:row.version,required:!row.required,reason:value});await load(props.productId)}catch(e){if(!['cancel','close'].includes(e))saveError.value=e.response?.data?.error||'保存失败，请重试'}finally{busy.value=false}}
</script>
<template><section class="document-group"><h3>生产入库检验规则</h3><p v-if="data">{{data.required?'必须检验放行后才能入库':'检验仅提示，由现场确认放行'}}<el-button v-if="isAdmin" link :disabled="busy||loading||!!error" @click="toggle">{{data.required?'改为仅提示':'启用强制检验'}}</el-button></p><p v-if="error||saveError" role="alert">{{error||saveError}} <el-button link @click="load(productId)">重试</el-button></p><p v-if="loading" class="muted">正在读取检验规则…</p></section></template>
