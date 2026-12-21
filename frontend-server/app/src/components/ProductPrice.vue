<script setup>
import {ref,computed,watch} from 'vue'
import {customerStatuses} from '../config/customers.js'
import CustomerPicker from './CustomerPicker.vue'
import DictionarySelect from './common/DictionarySelect.vue'
import {useSalesFlow} from '../composables/useSalesFlow.js'
const props=defineProps({id:String})
const visible=ref(false),scope=ref('标准售价'),customer=ref(''),segment=ref(''),currency=ref('CNY')
const form=ref({})
const {data,error,busy,write,refresh}=useSalesFlow('prices',()=>({id:props.id}))
const key=computed(()=>({currency:currency.value,customer_id:scope.value==='指定客户'?customer.value:null,segment:scope.value==='客户阶段'?segment.value:null}))
watch([key,data],([k,rows])=>{
 const match=rows?.find(r=>Object.keys(k).every(p=>r[p]===k[p]))
 form.value={price:match?.price??'',tax:match?.tax??'',floor:match?.floor_price??''}
},{immediate:true})
async function save(){
 const values=Object.fromEntries(Object.entries(form.value).map(([k,v])=>[k,v===''?null:v]))
 if(await write('price',{...key.value,...values,id:props.id},'已更新价目'))visible.value=false
}
</script>
<template>
<el-button @click="visible=true;refresh()">销售定价</el-button>
<el-dialog v-model="visible" title="销售定价" append-to-body width="min(480px,94vw)">
<p v-if="error">{{error}}</p>
<form v-else-if="data" @submit.prevent="save">
<el-form-item label="币种"><DictionarySelect v-model="currency" category="currency" label="定价币种" required/></el-form-item>
<el-form-item><el-radio-group v-model="scope"><el-radio-button v-for="s in ['标准售价','指定客户','客户阶段']" :key="s" :value="s">{{s}}</el-radio-button></el-radio-group></el-form-item>
<el-form-item v-if="scope==='指定客户'" label="协议客户"><CustomerPicker v-model="customer"/></el-form-item>
<el-form-item v-if="scope==='客户阶段'" label="客户阶段"><el-select v-model="segment"><el-option v-for="s in customerStatuses" :key="s" :value="s"/></el-select></el-form-item>
<label>未税单价<input type="number" v-model="form.price" min="0" step="0.0001"/></label>
<label v-if="scope==='标准售价'">未税底价<input type="number" v-model="form.floor" min="0" step="0.0001"/></label>
<label>默认税率 %<input type="number" v-model="form.tax" min="0" max="100" step="0.01"/></label>
<el-button native-type="submit" type="primary" :loading="busy" :disabled="!currency||scope==='指定客户'&&!customer||scope==='客户阶段'&&!segment">保存定价</el-button>
</form></el-dialog>
</template>
<style scoped>label{display:grid;gap:6px;margin-bottom:14px}input{border:1px solid var(--edge);border-radius:4px;padding:8px;color:inherit;background:transparent}</style>
