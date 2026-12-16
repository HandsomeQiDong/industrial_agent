<script setup>
import {computed,onMounted,onBeforeUnmount,ref,nextTick} from 'vue'
import {productReadiness,hasValue} from '../utils/productReadiness.js'
import {copyProduct,attributeRequired} from '../utils/productWorkspace.js'
import baseAxios from 'axios'
import {useNumberReservation} from '../composables/useNumberReservation.js'
import {ElMessageBox} from 'element-plus'
import AutoNumberField from './AutoNumberField.vue'
import DictionarySelect from './common/DictionarySelect.vue'
import ProductCategorySelect from './common/ProductCategorySelect.vue'
import EditorDraftNotice from './EditorDraftNotice.vue'
import ProductAttributes from './ProductAttributes.vue'
import {useEditProtection} from '../composables/useEditProtection.js'
import {loadBaseData,defaultCode,baseData} from '../stores/baseData.js'
import {loadProductOptions,productOptions} from '../stores/productCatalog.js'
import '../assets/styles/sales-workspace.css'
const props=defineProps({initialSection:String,product:Object,copySource:Object,forceStock:Boolean,initialStockCategory:{type:String,default:'成品'}})
const emit=defineEmits(['close','saved'])
const numbering=useNumberReservation('products',Boolean(props.product),()=>emit('close'))
const axios=numbering.client(baseAxios)
const clone=value=>JSON.parse(JSON.stringify(value))
const defaults={product_name:'',product_model:'',category_id:null,template_revision:null,template_signature:'legacy',attributes:{},retired_attributes:{},manufacturing_processes:[],delivery_state:'',supply_mode:'',lifecycle_status:'开发中',product_type:'标准品',unit:defaultCode('unit'),technical_requirements:'',remark:'',is_active:false,change_reason:'',can_sell:!props.forceStock,can_purchase:props.forceStock,can_manufacture:!props.forceStock,can_stock:true,stock_category:props.initialStockCategory}
const initial=props.copySource?copyProduct(props.copySource):props.product
const form=ref(Object.fromEntries(Object.keys(defaults).map(k=>[k,k==='change_reason'?'':clone(initial?.[k]??defaults[k])])))
const busy=ref(false),previewBusy=ref(false),error=ref(''),ready=ref(false),formElement=ref(null)
const schema=ref(clone(props.product?.attribute_schema||[])),sources=ref(clone(props.product?.template_sources||[])),latest=ref(null)
const report=computed(()=>productReadiness({...form.value,attribute_schema:schema.value}))
const locked=computed(()=>Number(props.product?.reference_count||0)>0)
const lockedKeys=computed(()=>[...(props.product?.attribute_schema||[]).filter(f=>f.identity).map(f=>f.key),...Object.entries(props.product?.retired_attributes||{}).filter(([,entry])=>entry.definition.identity).map(([key])=>key)])
const selectedCategory=computed(()=>productOptions.value.category_records.find(c=>c.category_id===form.value.category_id))
const needsModel=computed(()=>Boolean(form.value.category_id)&&form.value.product_type==='标准品'&&(form.value.template_signature==='latest'?latest.value?.model_required!==false:props.product?.model_required??selectedCategory.value?.model_required??true))
const modelRequired=computed(()=>(!props.product||form.value.lifecycle_status==='启用')&&needsModel.value)
const unitValid=computed(()=>baseData.value.some(i=>i.category==='unit'&&i.code===form.value.unit&&i.is_active)||Boolean(props.product&&props.product.unit===form.value.unit))
const inactiveAttributes=computed(()=>Object.entries(form.value.retired_attributes).filter(([key])=>!schema.value.some(f=>f.key===key)))
const guard=useEditProtection({numbering,key:'product:'+(props.product?.product_id||(props.copySource?'copy:'+props.copySource.product_id:props.forceStock?'new-stock':'new')),version:props.product?.version||'',state:()=>({...form.value,_schema:schema.value,_sources:sources.value}),restore:saved=>{form.value={...form.value,...Object.fromEntries(Object.keys(defaults).filter(k=>k in saved).map(k=>[k,saved[k]]))};if(saved._schema)schema.value=saved._schema;if(saved._sources)sources.value=saved._sources},busy:computed(()=>busy.value||previewBusy.value),close:()=>emit('close')})
let controller
async function readPreview(category,processes){controller?.abort();controller=new AbortController();return (await axios.get('/api/products/template-preview',{params:{category_id:category||undefined,processes:processes.join(',')},signal:controller.signal,timeout:15000})).data}
async function initialize(){const pristine=!guard.dirty.value,hasDraft=Boolean(guard.draft.value);try{await Promise.all([loadBaseData(),loadProductOptions()]);if(!form.value.unit)form.value.unit=defaultCode('unit');latest.value=await readPreview(form.value.category_id,form.value.manufacturing_processes);if(!props.product&&!hasDraft){schema.value=latest.value.attribute_schema;sources.value=latest.value.template_sources
 if(props.copySource){
   const original=props.copySource.attribute_schema||[]
   for(const [key,value] of Object.entries(form.value.attributes)){
     const definition=original.find(f=>f.key===key)
     if(definition&&!schema.value.some(f=>f.key===key&&f.type===definition.type)){
       form.value.retired_attributes[key]={definition,value}
       delete form.value.attributes[key]
     }
   }
 }}ready.value=true;if(pristine&&!hasDraft)guard.markSaved()}catch(cause){if(!axios.isCancel(cause))error.value=cause.response?.data?.error||'分类、模板或单位读取失败，请重新读取后保存'}}
onMounted(initialize);onBeforeUnmount(()=>controller?.abort())
async function configure(category=form.value.category_id,processes=form.value.manufacturing_processes){
 if(previewBusy.value||busy.value)return
 previewBusy.value=true;error.value=''
 try{const resolved=await readPreview(category,processes);const removed=schema.value.filter(f=>form.value.attributes[f.key]!==undefined&&form.value.attributes[f.key]!==''&&!resolved.attribute_schema.some(next=>next.key===f.key&&next.type===f.type));if(removed.length||Boolean(props.product&&category!==form.value.category_id)){try{await ElMessageBox.confirm((removed.length?'以下 '+removed.length+' 项参数不适用于新模板，将移入暂存区保留原值：'+removed.map(f=>f.label).join('、')+'。':'')+'调整只影响产品当前分类及后续选品，历史单据和库存身份保持不变。确认后继续。','调整参数模板',{confirmButtonText:'保留并继续',cancelButtonText:'继续编辑'})}catch{return}}
 const retained={...form.value.retired_attributes};for(const f of removed)retained[f.key]={definition:clone(f),value:form.value.attributes[f.key]}
 const values={};for(const f of resolved.attribute_schema){const previous=schema.value.find(old=>old.key===f.key&&old.type===f.type);if(previous&&f.key in form.value.attributes)values[f.key]=form.value.attributes[f.key];else if(retained[f.key]?.definition.type===f.type)values[f.key]=retained[f.key].value}
 form.value.attributes=values;form.value.retired_attributes=retained;form.value.category_id=category||null;form.value.manufacturing_processes=[...processes];form.value.template_signature='latest';form.value.template_revision=productOptions.value.category_records.find(c=>c.category_id===category)?.schema_revision??null;schema.value=resolved.attribute_schema;sources.value=resolved.template_sources;latest.value=resolved
 }catch(cause){if(!axios.isCancel(cause))error.value=cause.response?.data?.error||'模板加载失败，原输入已保留'}finally{previewBusy.value=false}
}
const scroller=ref(null),current=ref('base')
const sections=computed(()=>[
 ['base','基础资料'],['use','业务用途'],['spec','技术参数'],
 ...(form.value.can_stock?[['stock','库存设置']]:[]),['other','其他信息']
])
const missing=computed(()=>{
 const result={base:[],spec:[],other:[]}
 const f=form.value
 if(!f.product_name.trim())result.base.push('产品名称')
 if(!unitValid.value)result.base.push('基本单位')
 if(!props.product||f.lifecycle_status==='启用'){
   if(!f.category_id)result.base.push('产品分类')
   if(needsModel.value&&!f.product_model.trim())result.base.push('规格型号')
   for(const field of schema.value){
     if(attributeRequired(field,schema.value,f.attributes)&&!hasValue(f.attributes[field.key]))result.spec.push(field.label)
   }
 }
 if(props.product&&!f.change_reason.trim())result.other.push('修改原因')
 return result
})
const missingCount=computed(()=>Object.values(missing.value).flat().length)
function jump(key){
 const box=scroller.value,el=box?.querySelector('[data-section="'+key+'"]')
 if(!el)return
 current.value=key
 box.scrollTop+=el.getBoundingClientRect().top-box.getBoundingClientRect().top
 el.focus({preventScroll:true})
}
function track(){
 const box=scroller.value
 if(!box)return
 const nodes=[...box.querySelectorAll('[data-section]')]
 const active=box.scrollTop>0&&box.scrollHeight-box.scrollTop-box.clientHeight<3?nodes.at(-1):nodes.filter(el=>el.getBoundingClientRect().top<=box.getBoundingClientRect().top+24).at(-1)
 current.value=active?.dataset.section||'base'
}
function locate(key,label){
 jump(key)
 const target=[...formElement.value.querySelectorAll('[aria-label]')].find(el=>el.getAttribute('aria-label')===label)
 if(target){target.scrollIntoView({block:'center'});target.focus()}
}
function nextMissing(){
 for(const [key,labels] of Object.entries(missing.value))if(labels.length){locate(key,labels[0]);return}
}
async function save(status=form.value.lifecycle_status){
 if(busy.value||previewBusy.value||!ready.value)return
 error.value=''
 form.value.lifecycle_status=status
 await nextTick()
 const requiredNow=Object.values(missing.value).flat().filter(label=>status==='启用'||['产品名称','基本单位','修改原因'].includes(label))
 if(requiredNow.length){error.value='请补齐：'+requiredNow.join('、');locate(requiredNow[0]==='修改原因'?'other':missing.value.base.includes(requiredNow[0])?'base':'spec',requiredNow[0]);return}
 const invalid=formElement.value.querySelector(':invalid:not(fieldset)')
 if(invalid){invalid.scrollIntoView({block:'center'});invalid.focus();invalid.reportValidity();return}
 busy.value=true
 try{
   const body=clone({...form.value,is_active:status==='启用',...(props.product?{product_id:props.product.product_id,version:props.product.version}:{})})
   const check=await baseAxios.post('/api/products/batch?action=check',body)
   if(check.data.duplicate){
     await ElMessageBox.confirm('已有同名、同型号、同单位和相同分类参数的产品 '+check.data.duplicate+'。是否继续保存？','核对重复产品',{type:'warning',confirmButtonText:'继续保存',cancelButtonText:'返回修改'})
   }
   const {data}=props.product?await axios.put('/api/products',body):await axios.post('/api/products',body)
   guard.markSaved();emit('saved',{...data,duplicate_count:check.data.duplicate?0:data.duplicate_count})
 }catch(cause){
   if(['cancel','close'].includes(cause))return
   error.value=cause.response?.data?.error||'保存失败，输入已保留，请重试'
   const field=schema.value.find(f=>error.value.includes(f.label))
   busy.value=false
   await nextTick()
   if(field)locate('spec',field.label)
   else if(/分类|产品名称|单位|型号/.test(error.value))jump('base')
   else if(/工艺|用途/.test(error.value))jump('use')
   else if(/库存/.test(error.value)&&form.value.can_stock)jump('stock')
 }finally{busy.value=false}
}
</script>
<template><el-dialog @opened="initialSection==='spec' && jump('spec')" v-if="numbering.ready.value" class="crm-editor-dialog product-editor-dialog" :model-value="true" :title="product?'编辑产品':copySource?'复制新增产品':'新增产品'" width="min(1080px,96vw)" top="4vh" :before-close="guard.requestClose"><form ref="formElement" novalidate @submit.prevent="save(product?form.lifecycle_status:'开发中')"><EditorDraftNotice :guard="guard"/><div class="editor-sections">
<nav aria-label="产品编辑分区">
  <button v-for="[key,label] in sections" :key="key" type="button" :aria-current="key===current?'location':undefined" @click="jump(key)">
    {{label}}<small v-if="missing[key]?.length" :title="missing[key].join('、')">缺 {{missing[key].length}}</small>
  </button>
</nav>
<div ref="scroller" class="sales-form-scroll" @scroll="track">
<fieldset data-section="base" tabindex="-1" :disabled="busy"><legend>基础资料</legend>
<p v-if="copySource" class="wide product-editor-note">复制自 {{copySource.product_code}} · {{copySource.product_name}}。使用新编号，不复制库存余额、订单或 BOM。请核对新产品的规格。</p>
<AutoNumberField label="产品编号" :value="product?.product_code"/><label><span>产品名称 <span class="required-mark">*</span></span><input v-model="form.product_name" aria-label="产品名称" required maxlength="100"/></label>
<label><span>产品分类 <span v-if="!product||form.lifecycle_status==='启用'" class="required-mark">*</span></span><ProductCategorySelect :model-value="form.category_id" :scope="forceStock||product?.can_stock?undefined:'product'" :disabled="!ready||busy||previewBusy" label="产品分类" placeholder="请选择产品分类" @update:model-value="value=>configure(value||null)"/></label>
<label><span>产品类型 <span class="required-mark">*</span></span><select v-model="form.product_type" aria-label="产品类型" required :disabled="!ready"><option v-for="type in productOptions.types" :key="type">{{type}}</option></select></label>
<label><span>规格型号 <span v-if="modelRequired" class="required-mark">*</span></span><input v-model="form.product_model" aria-label="规格型号" :required="modelRequired&&form.lifecycle_status==='启用'" maxlength="100" :readonly="locked" :class="{'system-number':locked}"/></label>
<label><span>基本单位 <span class="required-mark">*</span></span><DictionarySelect v-model="form.unit" category="unit" label="基本单位" :disabled="locked||!ready||busy" required :historical="product?.unit"/></label>
<p v-if="locked" class="wide product-editor-note">已有业务引用：型号、单位和关键规格只读；管理分类可调整，旧参数保留在暂存区，历史单据不变。</p>
</fieldset><fieldset data-section="use" tabindex="-1" :disabled="busy"><legend>业务用途</legend><div class="wide product-purposes"><label v-for="[key,label] in [['can_sell','可销售'],['can_purchase','可采购'],['can_manufacture','可制造'],['can_stock','可库存']]" :key="key"><input class="purpose-check" v-model="form[key]" type="checkbox" :aria-label="label" :disabled="busy||(key==='can_stock'&&(forceStock||Boolean(product?.inventory?.used)))"/>{{label}}</label></div>
<label v-if="product">生命周期状态<select v-model="form.lifecycle_status" aria-label="产品生命周期"><option>开发中</option><option>启用</option><option>停用</option></select></label>
<label v-if="form.can_manufacture||form.manufacturing_processes.length">制造工艺<el-select :model-value="form.manufacturing_processes" multiple clearable :disabled="busy||previewBusy||!ready" aria-label="产品制造工艺" placeholder="可同时选择铸造与机加工" @update:model-value="value=>configure(form.category_id,value)"><el-option v-for="process in productOptions.processes" :key="process.code" :value="process.code" :label="process.name" :disabled="!process.is_active"/></el-select></label><label v-if="form.can_sell||form.can_manufacture||form.delivery_state">交付状态<select v-model="form.delivery_state" aria-label="产品交付状态"><option value="">未指定</option><option>毛坯</option><option>粗加工</option><option>精加工</option><option>装配成品</option></select></label><label v-if="form.can_purchase||form.can_manufacture||form.supply_mode">供应方式<select v-model="form.supply_mode" aria-label="产品供应方式"><option value="">按业务用途确定</option><option>自制</option><option>外购</option><option>委外</option><option>外购/自制</option><option>仅存量</option></select></label></fieldset>
<fieldset data-section="spec" tabindex="-1" :disabled="busy"><legend>技术参数</legend>
<p class="wide product-editor-note" v-if="report.total" role="status">已填写 {{report.count}} / {{report.total}} 项<span v-if="report.note"> · {{report.note}}</span>
  <span v-if="locked&&report.keyMissing.length">。已引用的关键规格受保护，请核对后按需复制新增。</span>
</p><div class="wide product-template-line"><span>{{previewBusy?'正在组合参数模板…':sources.length+' 项模板／分类定义'}}</span><el-button v-if="product&&latest&&latest.signature!==product.template_signature&&form.template_signature!=='latest'" text :disabled="busy||previewBusy" @click="configure()">应用最新组合模板</el-button></div><p class="wide product-editor-note">{{sources.map(s=>s.name+' V'+s.revision).join(' → ')||'无分类专项模板时仍可填写通用参数。'}}<br>开发中可暂不选择分类，启用前需补齐分类与必填参数。</p><ProductAttributes class="wide" v-model="form.attributes" :schema="schema" :disabled="busy||previewBusy||!ready" :validate-required="form.lifecycle_status==='启用'" :locked="locked" :locked-keys="lockedKeys"/><details v-if="inactiveAttributes.length" class="wide product-attribute-stash"><summary>暂存参数 {{inactiveAttributes.length}} 项（原值保留，不参与当前模板）</summary><dl><template v-for="[key,entry] in inactiveAttributes" :key="key"><dt>{{entry.definition.label}}</dt><dd>{{typeof entry.value==='boolean'?(entry.value?'是':'否'):entry.value}}</dd></template></dl></details><label class="wide">标准技术说明<textarea v-model="form.technical_requirements" aria-label="标准技术说明" rows="2" maxlength="10000"/></label></fieldset>
<fieldset v-if="form.can_stock" data-section="stock" tabindex="-1" :disabled="busy"><legend>库存设置</legend>
<label><span>库存类别 <span class="required-mark">*</span></span><select v-model="form.stock_category" aria-label="库存类别" :disabled="locked"><option>原材料</option><option>半成品</option><option>成品</option></select></label>
<p class="wide product-editor-note">{{locked?'已被业务引用，库存类别只读。':''}}库存用途自动建立对应物料资料，货架、批次和数量精度在库存物料中维护。</p>
</fieldset>
<fieldset data-section="other" tabindex="-1" :disabled="busy"><legend>其他信息</legend><label class="wide">备注<textarea v-model="form.remark" aria-label="产品备注" rows="2" maxlength="10000"/></label><label v-if="product" class="wide"><span>修改原因 <span class="required-mark">*</span></span><textarea v-model="form.change_reason" aria-label="修改原因" required rows="2" maxlength="2000"/></label></fieldset></div></div><el-alert v-if="error" :title="error" type="error" :closable="false" role="alert"/><div class="sales-editor-actions">
<button v-if="ready&&missingCount" class="jump-required" type="button" @click="nextMissing">{{product?'必填':'启用前'}}还缺 {{missingCount}} 项 · 去完善</button><el-button v-if="!ready" :disabled="busy" @click="initialize">重新读取选项</el-button><el-button :disabled="busy" @click="guard.requestClose">取消</el-button><el-button v-if="!product" :type="copySource?'primary':'default'" :disabled="busy||previewBusy||!ready" @click="save('开发中')">保存草稿</el-button><el-button :type="copySource?'default':'primary'" :loading="busy" :disabled="!ready||previewBusy" @click="save(product?form.lifecycle_status:'启用')">{{product?'保存产品':'保存并启用'}}</el-button></div></form></el-dialog></template>
<style scoped>
.editor-sections {display:grid;grid-template-columns:158px minmax(0,1fr);margin-top:var(--s4);border-top:1px solid var(--edge)}
.editor-sections nav {background:var(--canvas);border-right:1px solid var(--edge);padding:var(--s3);display:flex;flex-direction:column;gap:var(--s1)}
.editor-sections nav button,.jump-required {display:flex;align-items:center;justify-content:space-between;gap:var(--s2);font:inherit;color:var(--text);background:none;border:0;padding:var(--s2);border-radius:var(--radius-control)}
.editor-sections nav button:hover {background:var(--hover)}
.editor-sections nav button[aria-current] {color:var(--accent);background:var(--nav-selected);font-weight:600}
.editor-sections nav small,.jump-required {color:var(--warning)}
.jump-required {margin-right:auto}
.editor-sections .sales-form-scroll {padding-top:var(--s4);min-width:0;max-height:min(62vh,720px)}
.editor-sections fieldset:first-child {border-top:0}
.editor-sections fieldset:focus {outline:none}
.sales-editor-actions {flex-wrap:wrap;align-items:center}
@media(max-width:720px){
 .editor-sections {grid-template-columns:minmax(0,1fr)}
 .editor-sections nav {flex-direction:row;overflow:auto;padding:var(--s1);white-space:nowrap}
 .editor-sections .sales-form-scroll {max-height:50vh}
 .jump-required {width:100%;padding:0}
}
.product-attribute-stash{font-size:12px;background:var(--canvas);padding:10px}.product-attribute-stash summary{cursor:pointer;color:var(--muted)}.product-attribute-stash dl{display:grid;grid-template-columns:140px 1fr;gap:8px}.product-attribute-stash dd{margin:0;overflow-wrap:anywhere}.product-editor-note{margin:0;color:var(--muted);font-size:12px;line-height:1.7}.product-purposes{display:flex;flex-wrap:wrap;gap:16px}.product-purposes label{display:flex;flex-direction:row;align-items:center;gap:6px}.product-editor-dialog .product-purposes input.purpose-check{width:16px;min-height:16px;height:16px;padding:0;margin:0;accent-color:var(--accent)}.product-template-line{display:flex;flex-wrap:wrap;align-items:center;gap:8px;color:var(--muted);font-size:12px}</style>
