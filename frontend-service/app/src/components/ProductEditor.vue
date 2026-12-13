<script setup>
import { computed,onMounted,ref } from 'vue'
import axios from 'axios'
import AutoNumberField from './AutoNumberField.vue'
import DictionarySelect from './common/DictionarySelect.vue'
import EditorDraftNotice from './EditorDraftNotice.vue'
import { useEditProtection } from '../composables/useEditProtection.js'
import { loadBaseData,defaultCode,baseData } from '../stores/baseData.js'
import { loadProductOptions,productOptions } from '../stores/productCatalog.js'
import '../assets/styles/sales-workspace.css'
const props=defineProps({product:Object})
const emit=defineEmits(['close','saved'])
const defaults={product_name:'',product_model:'',category:'',product_type:'标准品',unit:defaultCode('unit'),dn:'',pressure:'',material:'',connection:'',actuator:'',technical_requirements:'',remark:'',is_active:true,change_reason:''}
const form=ref(Object.fromEntries(Object.keys(defaults).map(k=>[k,k==='change_reason'?'':props.product?.[k]??defaults[k]])))
const busy=ref(false),error=ref(''),ready=ref(false)
const locked=computed(()=>Number(props.product?.reference_count||0)>0)
const unitValid=computed(()=>baseData.value.some(i=>i.category==='unit'&&i.code===form.value.unit&&i.is_active)||Boolean(props.product&&props.product.unit===form.value.unit))
const guard=useEditProtection({key:'product:'+(props.product?.product_id||'new'),version:props.product?.version||'',state:()=>form.value,restore:saved=>{form.value={...form.value,...Object.fromEntries(Object.keys(defaults).filter(k=>k in saved).map(k=>[k,saved[k]]))}},busy,close:()=>emit('close')})
async function initialize(){
 const pristine=!guard.dirty.value,hasDraft=Boolean(guard.draft.value)
 try{await Promise.all([loadBaseData(),loadProductOptions()]);if(!form.value.unit)form.value.unit=defaultCode('unit');ready.value=true;if(pristine&&!hasDraft)guard.markSaved()}catch{error.value='产品分类或单位读取失败，请重新读取后保存'}
}
onMounted(initialize)
const technical=[['dn','公称通径 DN',50],['pressure','公称压力',50],['material','阀体材质',100],['connection','连接方式',100],['actuator','驱动方式',100]]
async function save(){
 if(busy.value||!ready.value||!unitValid.value)return
 busy.value=true;error.value=''
 try{const body={...form.value};const {data}=props.product?await axios.put('/api/products',{...body,product_id:props.product.product_id,version:props.product.version}):await axios.post('/api/products',body)
 guard.markSaved();emit('saved',data)
 }catch(cause){error.value=cause.response?.data?.error||'产品保存失败，请保留输入后重试'}finally{busy.value=false}
}
</script>
<template><el-dialog class="crm-editor-dialog product-editor-dialog" :model-value="true" :title="product?'编辑产品':'新增产品'" width="min(860px,95vw)" top="4vh" :before-close="guard.requestClose"><form @submit.prevent="save"><EditorDraftNotice :guard="guard"/><p class="crm-form-intro">维护可独立销售、生产管理的产品规格，带 <span class="required-mark">*</span> 为必填项。</p><div class="sales-form-scroll"><fieldset :disabled="busy"><legend>基础资料</legend>
<AutoNumberField label="产品编号" :value="product?.product_code"/>
<label><span>产品名称 <span class="required-mark">*</span></span><input v-model="form.product_name" aria-label="产品名称" required maxlength="100"/></label>
<label><span>产品类型 <span class="required-mark">*</span></span><select v-model="form.product_type" aria-label="产品类型" required :disabled="!ready"><option v-for="type in productOptions.types" :key="type">{{type}}</option></select></label>
<label><span>规格型号 <span v-if="form.product_type==='标准品'" class="required-mark">*</span></span><input v-model="form.product_model" aria-label="规格型号" :required="form.product_type==='标准品'" maxlength="100" :readonly="locked" :class="{'system-number':locked}"/></label>
<label><span>产品分类 <span class="required-mark">*</span></span><select v-model="form.category" aria-label="产品分类" required :disabled="!ready"><option value="" disabled>请选择分类</option><option v-for="category in productOptions.categories" :key="category">{{category}}</option></select></label>
<label><span>基本单位 <span class="required-mark">*</span></span><DictionarySelect v-model="form.unit" category="unit" label="基本单位" :disabled="locked||!ready||busy" required :historical="product?.unit"/></label>
<label>启用状态<select v-model="form.is_active" aria-label="启用状态"><option :value="true">启用</option><option :value="false">停用</option></select></label>
<p v-if="locked" class="wide product-editor-note">已被业务引用：型号、基本单位和关键规格只读。新规格请另建产品档案；名称和说明的修改仅影响后续选品。</p>
</fieldset><fieldset :disabled="busy"><legend>技术参数</legend><label v-for="[key,label,max] in technical" :key="key">{{label}}<input v-model="form[key]" :aria-label="label" :maxlength="max" :readonly="locked" :class="{'system-number':locked}"/></label><label class="wide">标准技术说明<textarea v-model="form.technical_requirements" aria-label="标准技术说明" rows="2" maxlength="10000"/></label></fieldset><fieldset :disabled="busy"><legend>管理信息</legend><label class="wide">备注<textarea v-model="form.remark" aria-label="产品备注" rows="2" maxlength="10000"/></label><label v-if="product" class="wide"><span>修改原因 <span class="required-mark">*</span></span><textarea v-model="form.change_reason" aria-label="修改原因" required rows="2" maxlength="2000"/></label></fieldset></div><el-alert v-if="error" :title="error" type="error" :closable="false" role="alert"/><div class="sales-editor-actions"><el-button v-if="!ready" :disabled="busy" @click="initialize">重新读取选项</el-button><el-button :disabled="busy" @click="guard.requestClose">取消</el-button><el-button type="primary" native-type="submit" :loading="busy" :disabled="!ready||!unitValid">保存产品</el-button></div></form></el-dialog></template>
<style scoped>.product-editor-note{margin:0;color:var(--muted);font-size:12px;line-height:1.7}</style>
