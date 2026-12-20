<script setup>
import {computed,onMounted,onBeforeUnmount,ref,nextTick} from 'vue'
import {productReadiness} from '../utils/productReadiness.js'
import {copyProduct,productEditorFields,deliveryStates,supplyModes} from '../utils/productWorkspace.js'
import baseAxios from 'axios'
import {useNumberReservation} from '../composables/useNumberReservation.js'
import {ElMessageBox} from 'element-plus'
import {Box, Files, Operation, ArrowRight} from '@element-plus/icons-vue'
import DocumentHeader from './common/DocumentHeader.vue'
import '../assets/styles/business-document.css'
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

const fields=computed(()=>productEditorFields(schema.value,form.value.attributes))
const attributeProps=computed(()=>({
 disabled:busy.value||previewBusy.value||!ready.value,
 validateRequired:form.value.lifecycle_status==='启用',
 locked:locked.value,lockedKeys:lockedKeys.value
}))
const missing=computed(()=>{
 const f=form.value
 const result=[]
 if(!f.product_name.trim())result.push('产品名称')
 if(!props.product||f.lifecycle_status==='启用'){
   if(!f.category_id)result.push('产品分类')
   if(needsModel.value&&!f.product_model.trim())result.push('规格型号')
 }
 if(!unitValid.value)result.push('基本单位')
 if(!props.product||f.lifecycle_status==='启用')result.push(...report.value.required)
 if(props.product&&!f.change_reason.trim())result.push('修改原因')
 return result
})
function reveal(target){
 if(!target)return
 const details=target.closest('details')
 if(details)details.open=true
 target.scrollIntoView({block:'center',inline:'nearest'})
 target.focus({preventScroll:true})
}
function jump(key){
 reveal(formElement.value?.querySelector('[data-section="'+key+'"]'))
}
function locate(label){
 const controls=formElement.value.querySelectorAll('input,select,textarea')
 const target=[...controls].find(el=>el.getAttribute('aria-label')===label)
 if(target)reveal(target)
 else jump(report.value.required.includes(label)?'spec':'base')
}
async function save(status=form.value.lifecycle_status){
 if(busy.value||previewBusy.value||!ready.value)return
 error.value=''
 form.value.lifecycle_status=status
 await nextTick()
 const requiredNow=missing.value.filter(label=>status==='启用'||['产品名称','基本单位','修改原因'].includes(label))
 if(requiredNow.length){
   error.value='请补齐：'+requiredNow.join('、')
   await nextTick()
   locate(requiredNow[0])
   return
 }
 const invalid=formElement.value.querySelector(':invalid:not(fieldset)')
 if(invalid){reveal(invalid);invalid.reportValidity();return}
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
   if(field)locate(field.label)
   else if(/分类|产品名称|单位|型号/.test(error.value))jump('base')
   else if(/工艺|用途/.test(error.value))jump('use')
   else if(/库存/.test(error.value)&&form.value.can_stock)jump('use')
 }finally{busy.value=false}
}
</script>
<template>
  <el-dialog v-if="numbering.ready.value" class="crm-editor-dialog product-editor-dialog business-document"
    append-to-body align-center :model-value="true" width="min(1120px,96vw)"
    :before-close="guard.requestClose" @opened="initialSection==='spec' && jump('spec')">
    <template #header="{titleId}">
      <DocumentHeader :title-id="titleId" :title="product?'编辑产品':copySource?'复制新增产品':'新增产品'"
        :identity="'产品编号  '+(product?.product_code || numbering.number.value)" />
    </template>
    <form ref="formElement" novalidate @submit.prevent="save(product?form.lifecycle_status:'开发中')">
      <div class="product-scroll">
        <EditorDraftNotice :guard="guard"/>
        <fieldset data-section="base" tabindex="-1" :disabled="busy" aria-labelledby="product-basic-title">
          <h3 id="product-basic-title" class="wide"><el-icon aria-hidden="true"><Box/></el-icon>基础资料</h3>
          <p v-if="copySource" class="wide product-editor-note">复制自 {{copySource.product_code}} · {{copySource.product_name}}。使用新编号，不复制库存余额、订单或 BOM。请核对新产品的规格。</p>
          <label><span>产品名称 <span class="required-mark">*</span></span>
            <input v-model="form.product_name" aria-label="产品名称" required maxlength="100"/>
          </label>
          <label><span>产品分类 <span v-if="!product||form.lifecycle_status==='启用'" class="required-mark">*</span></span>
            <ProductCategorySelect :model-value="form.category_id" :scope="forceStock||product?.can_stock?undefined:'product'"
              :disabled="!ready||busy||previewBusy" label="产品分类" placeholder="请选择产品分类"
              @update:model-value="value=>configure(value||null)"/>
          </label>
          <label><span>规格型号 <span v-if="modelRequired" class="required-mark">*</span></span>
            <input v-model="form.product_model" aria-label="规格型号" :required="modelRequired&&form.lifecycle_status==='启用'"
              maxlength="100" :readonly="locked" :class="{'system-number':locked}"/>
          </label>
          <label><span>产品类型 <span class="required-mark">*</span></span>
            <select v-model="form.product_type" aria-label="产品类型" required :disabled="!ready">
              <option v-for="type in productOptions.types" :key="type">{{type}}</option>
            </select>
          </label>
          <label><span>基本单位 <span class="required-mark">*</span></span>
            <DictionarySelect v-model="form.unit" category="unit" label="基本单位" :disabled="locked||!ready||busy" required :historical="product?.unit"/>
          </label>
          <label v-if="form.can_sell||form.can_manufacture||form.delivery_state">交付状态
            <select v-model="form.delivery_state" aria-label="产品交付状态">
              <option value="">未指定</option><option v-for="state in deliveryStates" :key="state">{{state}}</option>
            </select>
          </label>
          <p v-if="locked" class="wide product-editor-note">已有业务引用：型号、单位和关键规格只读；管理分类可调整，旧参数保留在暂存区，历史单据不变。</p>
        </fieldset>

        <fieldset data-section="use" tabindex="-1" :disabled="busy" aria-labelledby="product-use-title">
          <h3 id="product-use-title" class="wide"><el-icon aria-hidden="true"><Files/></el-icon>业务用途</h3>
          <div class="wide product-purposes">
            <label v-for="[key,label] in [['can_sell','可销售'],['can_purchase','可采购'],['can_manufacture','可制造'],['can_stock','可库存']]" :key="key">
              <input class="purpose-check" v-model="form[key]" type="checkbox" :aria-label="label"
                :disabled="busy||(key==='can_stock'&&(forceStock||Boolean(product?.inventory?.used)))"/>{{label}}
            </label>
          </div>
          <label v-if="form.can_manufacture||form.manufacturing_processes.length">制造工艺
            <el-select :model-value="form.manufacturing_processes" multiple clearable :disabled="busy||previewBusy||!ready"
              aria-label="产品制造工艺" placeholder="可同时选择铸造与机加工" @update:model-value="value=>configure(form.category_id,value)">
              <el-option v-for="process in productOptions.processes" :key="process.code" :value="process.code" :label="process.name" :disabled="!process.is_active"/>
            </el-select>
          </label>
          <label v-if="form.can_purchase||form.can_manufacture||form.supply_mode">供应方式
            <select v-model="form.supply_mode" aria-label="产品供应方式">
              <option value="">按业务用途确定</option><option v-for="mode in supplyModes" :key="mode">{{mode}}</option>
            </select>
          </label>
          <label v-if="form.can_stock"><span>库存类别 <span class="required-mark">*</span></span>
            <select v-model="form.stock_category" aria-label="库存类别" :disabled="locked">
              <option>原材料</option><option>半成品</option><option>成品</option>
            </select>
          </label>
          <label v-if="product">生命周期状态<select v-model="form.lifecycle_status" aria-label="产品生命周期"><option>开发中</option><option>启用</option><option>停用</option></select></label>
        </fieldset>

        <fieldset data-section="spec" tabindex="-1" :disabled="busy" aria-labelledby="product-spec-title">
          <div class="wide spec-heading">
            <h3 id="product-spec-title"><el-icon aria-hidden="true"><Operation/></el-icon>技术参数</h3>
            <span v-if="previewBusy" role="status">正在组合参数模板…</span>
            <el-button v-if="product&&latest&&latest.signature!==product.template_signature&&form.template_signature!=='latest'"
              text :disabled="busy||previewBusy" @click="configure()">应用最新组合模板</el-button>
            <el-popover v-if="sources.length" trigger="click" placement="bottom-end" :width="280" title="模板来源">
              <template #reference>
                <button type="button" class="source-link">模板来源 <el-icon aria-hidden="true"><ArrowRight/></el-icon></button>
              </template>
              <div v-for="(source,index) in sources" :key="index">{{source.name}} V{{source.revision}}</div>
              <div v-if="report.total">已填写 {{report.count}} / {{report.total}} 项</div>
              <div v-if="report.note">{{report.note}}</div>
            </el-popover>
          </div>
          <p v-if="locked&&report.keyMissing.length" class="wide product-editor-note">已引用的关键规格受保护，请核对后按需复制新增。</p>
          <ProductAttributes v-if="fields.primary.length" class="wide" v-model="form.attributes" :schema="fields.primary" v-bind="attributeProps"/>
          <details class="wide more-specs">
            <summary>更多技术参数</summary>
            <ProductAttributes v-if="fields.extra.length" v-model="form.attributes" :schema="fields.extra" v-bind="attributeProps"/>
            <label>标准技术说明<textarea v-model="form.technical_requirements" aria-label="标准技术说明" rows="2" maxlength="10000"/></label>
          </details>
          <details v-if="inactiveAttributes.length" class="wide product-attribute-stash">
            <summary>暂存参数 {{inactiveAttributes.length}} 项（原值保留，不参与当前模板）</summary>
            <dl><template v-for="[key,entry] in inactiveAttributes" :key="key">
              <dt>{{entry.definition.label}}</dt>
              <dd>{{typeof entry.value==='boolean'?(entry.value?'是':'否'):entry.value}}</dd>
            </template></dl>
          </details>
          <label class="wide">备注<textarea v-model="form.remark" aria-label="产品备注" rows="1" maxlength="10000" placeholder="请输入备注"/></label>
          <label v-if="product" class="wide"><span>修改原因 <span class="required-mark">*</span></span><textarea v-model="form.change_reason" aria-label="修改原因" required rows="2" maxlength="2000"/></label>
        </fieldset>
      </div>
      <el-alert v-if="error" :title="error" type="error" :closable="false" role="alert"/>
      <div class="sales-editor-actions">
        <button v-if="ready&&missing.length" class="jump-required" type="button" :disabled="busy||previewBusy"
          @click="locate(missing[0])">{{product?'必填':'启用前'}}还缺 {{missing.length}} 项 · 去完善</button>
        <el-button v-if="!ready" :disabled="busy" @click="initialize">重新读取选项</el-button>
        <el-button :disabled="busy" @click="guard.requestClose">取消</el-button>
        <el-button v-if="!product" :type="copySource?'primary':'default'" :disabled="busy||previewBusy||!ready" @click="save('开发中')">保存草稿</el-button>
        <el-button :type="copySource?'default':'primary'" :loading="busy" :disabled="!ready||previewBusy"
          @click="save(product?form.lifecycle_status:'启用')">{{product?'保存产品':'保存并启用'}}</el-button>
      </div>
    </form>
  </el-dialog>
</template>

<style>
.crm-editor-dialog.product-editor-dialog {
  display:flex; flex-direction:column; max-height:94dvh; margin:auto;
  border-radius:var(--radius-workspace); padding:0; background:var(--surface);
}
.product-editor-dialog .el-dialog__header {
  flex:none; padding:0 var(--s5); border-bottom:1px solid var(--edge);
}
.product-editor-dialog .el-dialog__headerbtn { top:4px; right:6px }
.product-editor-dialog .document-header { min-height:52px; padding-right:38px }
.product-editor-dialog .document-header h2 { font-size:var(--type-title) }
.product-editor-dialog .document-header .document-identity {
  flex:1; text-align:right; max-width:none; font-size:var(--type-body);
}
.product-editor-dialog .el-dialog__body,.product-editor-dialog form {
  display:flex; flex-direction:column; min-height:0; overflow:hidden; padding:0; margin:0;
}
.product-editor-dialog .product-scroll {
  overflow:auto; overscroll-behavior:contain; scrollbar-width:thin;
  padding:var(--s4); background:var(--canvas);
}
.product-editor-dialog .editor-draft-notice { margin:0 0 var(--s3) }
.product-editor-dialog .editor-draft-status { margin:0 0 var(--s2); font-size:var(--type-small) }
.product-editor-dialog fieldset {
  --product-columns:3;
  grid-template-columns:repeat(var(--product-columns),minmax(0,1fr)); gap:var(--s3) var(--s5);
  background:var(--surface); border:1px solid var(--edge); border-radius:var(--radius-workspace);
  padding:var(--s4) var(--s5); color:var(--text);
}
.product-editor-dialog fieldset + fieldset { margin-top:var(--s3) }
.product-editor-dialog fieldset:focus { outline:none }
.product-editor-dialog fieldset label { gap:6px; grid-template-columns:minmax(0,1fr) }
.product-editor-dialog fieldset .product-attributes {
  grid-template-columns:repeat(var(--product-columns),minmax(0,1fr)); gap:var(--s3) var(--s5);
}
.product-editor-dialog .more-specs > :not(summary) { margin-top:var(--s3) }
.product-editor-dialog h3,.product-editor-dialog .spec-heading,.product-editor-dialog .source-link {
  display:flex; align-items:center; gap:var(--s2); margin:0;
}
.product-editor-dialog fieldset h3 { margin-block:0; font-size:16px; line-height:22px; font-weight:600 }
.product-editor-dialog h3 .el-icon { color:var(--accent); font-size:18px }
.product-editor-dialog .spec-heading { flex-wrap:wrap }
.product-editor-dialog .spec-heading h3 { margin-right:auto }
.product-editor-dialog .product-editor-note { margin:0; color:var(--muted); font-size:var(--type-small); line-height:1.6 }
.product-editor-dialog .product-purposes { display:flex; flex-wrap:wrap; gap:var(--s2) var(--s6) }
.product-editor-dialog .product-purposes label { display:flex; align-items:center; cursor:pointer }
.product-editor-dialog .product-purposes input.purpose-check {
  width:16px; min-height:16px; height:16px; padding:0; margin:0; accent-color:var(--accent);
}
.product-editor-dialog summary,.product-editor-dialog .source-link,.product-editor-dialog .jump-required {
  cursor:pointer; color:var(--accent); background:none; border:0; padding:0; font:inherit; width:fit-content;
}
.product-editor-dialog .product-attribute-stash dl { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,3fr); gap:8px; overflow-wrap:anywhere }
.product-editor-dialog .product-attribute-stash dd { margin:0 }
.product-editor-dialog .el-alert { flex:none; margin:0; max-height:18dvh; overflow:auto }
.product-editor-dialog .sales-editor-actions {
  flex:none; flex-wrap:wrap; align-items:center; padding:var(--s3) var(--s5); background:var(--surface);
}
.product-editor-dialog .jump-required { margin-right:auto; color:var(--warning) }
@media (min-width:901px) and (max-height:820px) {
  .product-editor-dialog .product-scroll { padding-block:var(--s3) }
  .product-editor-dialog fieldset { padding-block:var(--s3); row-gap:var(--s2) }
  .product-editor-dialog fieldset label { gap:var(--s1) }
  .product-editor-dialog fieldset + fieldset { margin-top:var(--s2) }
}
@media (max-width:900px) {
  .product-editor-dialog fieldset { --product-columns:2 }
}
@media (max-width:600px) {
  .product-editor-dialog .product-scroll { padding:var(--s2) }
  .product-editor-dialog fieldset { --product-columns:1; padding:var(--s3) }
  .product-editor-dialog .product-purposes { gap:var(--s3) }
  .product-editor-dialog .jump-required { width:100%; text-align:left }
  .product-editor-dialog .sales-editor-actions { padding:var(--s2) }
  .product-editor-dialog .sales-editor-actions .el-button { padding-inline:var(--s2) }
  .product-editor-dialog .document-header .document-identity { font-size:var(--type-small); flex-basis:auto }
}
</style>
