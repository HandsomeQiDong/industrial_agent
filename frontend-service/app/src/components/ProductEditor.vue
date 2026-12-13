<script setup>
import {computed,onMounted,ref} from 'vue'
import axios from 'axios'
import {ElMessageBox} from 'element-plus'
import AutoNumberField from './AutoNumberField.vue'
import DictionarySelect from './common/DictionarySelect.vue'
import EditorDraftNotice from './EditorDraftNotice.vue'
import ProductAttributes from './ProductAttributes.vue'
import {useEditProtection} from '../composables/useEditProtection.js'
import {loadBaseData,defaultCode,baseData} from '../stores/baseData.js'
import {loadProductOptions,productOptions,categoryLabel} from '../stores/productCatalog.js'
import '../assets/styles/sales-workspace.css'
const props=defineProps({product:Object,forceStock:Boolean,initialStockCategory:{type:String,default:'成品'}})
const emit=defineEmits(['close','saved'])
const defaults={product_name:'',product_model:'',category_id:null,template_revision:null,attributes:{},product_type:'标准品',unit:defaultCode('unit'),technical_requirements:'',remark:'',is_active:true,change_reason:'',can_sell:!props.forceStock,can_purchase:props.forceStock,can_manufacture:!props.forceStock,can_stock:true,stock_category:props.initialStockCategory}
const form=ref(Object.fromEntries(Object.keys(defaults).map(k=>[k,k==='change_reason'?'':JSON.parse(JSON.stringify(props.product?.[k]??defaults[k]))])))
const busy=ref(false),error=ref(''),ready=ref(false)
const locked=computed(()=>Number(props.product?.reference_count||0)>0)
const selectedCategory=computed(()=>productOptions.value.category_records.find(c=>c.category_id===form.value.category_id))
const originalTemplate=computed(()=>Boolean(props.product&&form.value.category_id===props.product.category_id&&form.value.template_revision===props.product.template_revision))
const schema=computed(()=>originalTemplate.value?props.product.attribute_schema:selectedCategory.value?.attribute_schema||[])
const modelRequired=computed(()=>form.value.product_type==='标准品'&&(originalTemplate.value?props.product.model_required!==false:selectedCategory.value?.model_required!==false))
const unitValid=computed(()=>baseData.value.some(i=>i.category==='unit'&&i.code===form.value.unit&&i.is_active)||Boolean(props.product&&props.product.unit===form.value.unit))
const guard=useEditProtection({key:'product:'+(props.product?.product_id||(props.forceStock?'new-stock':'new')),version:props.product?.version||'',state:()=>form.value,restore:saved=>{form.value={...form.value,...Object.fromEntries(Object.keys(defaults).filter(k=>k in saved).map(k=>[k,saved[k]]))}},busy,close:()=>emit('close')})
async function initialize(){const pristine=!guard.dirty.value,hasDraft=Boolean(guard.draft.value);try{await Promise.all([loadBaseData(),loadProductOptions()]);if(!form.value.unit)form.value.unit=defaultCode('unit');if(props.forceStock&&!form.value.category_id)form.value.category_id=productOptions.value.category_records.find(c=>c.name==='未分类物料')?.category_id;ready.value=true;if(pristine&&!hasDraft)guard.markSaved()}catch{error.value='分类或单位读取失败，请重新读取后保存'}}
onMounted(initialize)
async function categoryChanged(identifier){
 if(identifier===form.value.category_id)return
 if(Object.values(form.value.attributes).some(v=>v!==''&&v!=null)){try{await ElMessageBox.confirm('更换分类可能清除已填写的品类属性。请先记录需要保留的内容，确认后切换。','更换分类',{confirmButtonText:'更换分类',cancelButtonText:'继续编辑'})}catch{return}}
 const category=productOptions.value.category_records.find(c=>c.category_id===identifier)
 form.value.category_id=identifier;form.value.template_revision=category.schema_revision
 form.value.attributes=Object.fromEntries(category.attribute_schema.filter(f=>f.key in form.value.attributes).map(f=>[f.key,form.value.attributes[f.key]]))
}
async function upgrade(){try{await ElMessageBox.confirm('应用最新模板后需补齐新增必填项；已引用产品的关键规格仍不可更换。模板之外的旧属性将移除。','应用最新模板',{confirmButtonText:'应用模板',cancelButtonText:'取消'});const category=selectedCategory.value;form.value.template_revision=category.schema_revision;form.value.attributes=Object.fromEntries(category.attribute_schema.filter(f=>f.key in form.value.attributes).map(f=>[f.key,form.value.attributes[f.key]]))}catch{/* keep existing template */}}
async function save(){if(busy.value||!ready.value||!unitValid.value||!form.value.category_id)return;busy.value=true;error.value='';try{const body={...form.value,template_revision:form.value.template_revision??selectedCategory.value.schema_revision};const {data}=props.product?await axios.put('/api/products',{...body,product_id:props.product.product_id,version:props.product.version}):await axios.post('/api/products',body);guard.markSaved();emit('saved',data)}catch(cause){error.value=cause.response?.data?.error||'保存失败，输入已保留，请重试'}finally{busy.value=false}}
</script>
<template><el-dialog class="crm-editor-dialog product-editor-dialog" :model-value="true" :title="product?'编辑产品':'新增产品'" width="min(960px,95vw)" top="4vh" :before-close="guard.requestClose"><form @submit.prevent="save"><EditorDraftNotice :guard="guard"/><div class="sales-form-scroll"><fieldset :disabled="busy"><legend>基础资料</legend>
<AutoNumberField label="产品编号" :value="product?.product_code"/><label><span>产品名称 <span class="required-mark">*</span></span><input v-model="form.product_name" aria-label="产品名称" required maxlength="100"/></label>
<label><span>产品分类 <span class="required-mark">*</span></span><el-select :model-value="form.category_id" aria-label="产品分类" filterable :disabled="!ready||busy||locked" placeholder="选择分类及属性模板" @update:model-value="categoryChanged"><el-option v-for="category in productOptions.category_records" :key="category.category_id" :value="category.category_id" :label="categoryLabel(category)" :disabled="!category.is_active"/></el-select></label>
<label><span>产品类型 <span class="required-mark">*</span></span><select v-model="form.product_type" aria-label="产品类型" required :disabled="!ready"><option v-for="type in productOptions.types" :key="type">{{type}}</option></select></label>
<label><span>规格型号 <span v-if="modelRequired" class="required-mark">*</span></span><input v-model="form.product_model" aria-label="规格型号" :required="modelRequired" maxlength="100" :readonly="locked" :class="{'system-number':locked}"/></label>
<label><span>基本单位 <span class="required-mark">*</span></span><DictionarySelect v-model="form.unit" category="unit" label="基本单位" :disabled="locked||!ready||busy" required :historical="product?.unit"/></label>
<p v-if="locked" class="wide product-editor-note">已有业务引用：分类、型号、单位和关键规格只读。新规格请另建产品，历史单据保留原资料。</p>
</fieldset><fieldset :disabled="busy"><legend>业务用途</legend><div class="wide product-purposes"><label v-for="[key,label] in [['can_sell','可销售'],['can_purchase','可采购'],['can_manufacture','可制造'],['can_stock','可库存']]" :key="key"><input v-model="form[key]" type="checkbox" :aria-label="label" :disabled="busy||(key==='can_stock'&&(forceStock||Boolean(product?.inventory?.used)))"/>{{label}}</label></div>
<label v-if="form.can_stock"><span>库存类别 <span class="required-mark">*</span></span><select v-model="form.stock_category" aria-label="库存类别" :disabled="locked"><option>原材料</option><option>半成品</option><option>成品</option></select></label><label>启用状态<select v-model="form.is_active" aria-label="启用状态"><option :value="true">启用</option><option :value="false">停用</option></select></label>
<p class="wide product-editor-note">多种用途可同时启用。库存用途自动建立对应物料资料，货架、批次和数量精度在库存物料中维护。</p></fieldset>
<fieldset :disabled="busy"><legend>品类属性</legend><div class="wide product-template-line"><span>{{selectedCategory?.name||'请选择产品分类'}} · 模板 V{{form.template_revision??selectedCategory?.schema_revision??'—'}}</span><el-button v-if="product&&selectedCategory?.is_active&&form.template_revision<selectedCategory.schema_revision" text :disabled="busy" @click="upgrade">应用最新模板 V{{selectedCategory.schema_revision}}</el-button></div><ProductAttributes class="wide" v-model="form.attributes" :schema="schema" :disabled="busy||!ready" :locked="locked"/><label class="wide">标准技术说明<textarea v-model="form.technical_requirements" aria-label="标准技术说明" rows="2" maxlength="10000"/></label></fieldset>
<fieldset :disabled="busy"><legend>管理信息</legend><label class="wide">备注<textarea v-model="form.remark" aria-label="产品备注" rows="2" maxlength="10000"/></label><label v-if="product" class="wide"><span>修改原因 <span class="required-mark">*</span></span><textarea v-model="form.change_reason" aria-label="修改原因" required rows="2" maxlength="2000"/></label></fieldset></div><el-alert v-if="error" :title="error" type="error" :closable="false" role="alert"/><div class="sales-editor-actions"><el-button v-if="!ready" :disabled="busy" @click="initialize">重新读取选项</el-button><el-button :disabled="busy" @click="guard.requestClose">取消</el-button><el-button type="primary" native-type="submit" :loading="busy" :disabled="!ready||!unitValid||!form.category_id">保存产品</el-button></div></form></el-dialog></template>
<style scoped>.product-editor-note{margin:0;color:var(--muted);font-size:12px;line-height:1.7}.product-purposes{display:flex;flex-wrap:wrap;gap:16px}.product-purposes label{display:flex;flex-direction:row;align-items:center;gap:6px}.product-purposes input{width:16px;height:16px;margin:0;accent-color:var(--accent)}.product-template-line{display:flex;flex-wrap:wrap;align-items:center;gap:8px;color:var(--muted);font-size:12px}</style>
