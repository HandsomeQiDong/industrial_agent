<script setup>
import { executionId } from '../utils/executionId.js'
import EditableDocumentTable from './common/EditableDocumentTable.vue'
import {computed,ref} from 'vue'
import {fieldSets,additions} from '../utils/productReadiness.js'
import {productOptions} from '../stores/productCatalog.js'
const schema=defineModel({type:Array,default:()=>[]})
defineProps({disabled:Boolean,revision:Number})
const stableCodes=computed(()=>new Set([...productOptions.value.templates,...productOptions.value.category_records].flatMap(source=>(source.attribute_schema||[]).map(field=>field.key))))
const selectedParameter=ref('')
const preset=ref('')
const candidates=computed(()=>{
  const group=fieldSets.find(g=>g.name===preset.value)
  if(!group)return []
  return additions(schema.value,group).map(f=>catalog.value.find(saved=>saved.key===f.key)||f)
})
function addFields(){
  if(!candidates.value.length || candidates.value.length+schema.value.length>40)return
  schema.value=[...schema.value,...JSON.parse(JSON.stringify(candidates.value))]
  preset.value=''
}
const catalog=computed(()=>{const map=new Map();for(const source of [...productOptions.value.templates,...productOptions.value.category_records])for(const field of source.attribute_schema||[])if(!map.has(field.key))map.set(field.key,field);return [...map.values()].filter(f=>!schema.value.some(current=>current.key===f.key))})
function reuse(key){const field=catalog.value.find(f=>f.key===key);if(field&&schema.value.length<40)schema.value=[...schema.value,JSON.parse(JSON.stringify(field))];selectedParameter.value=''}
function copyAttribute(row){return {...JSON.parse(JSON.stringify(row)),key:newAttribute().key,label:row.label+'（副本）'}}
const newAttribute=()=>({key:'attr_'+executionId().replaceAll('-',''),label:'',type:'text',required:false,identity:false,searchable:true})
const columns=[{key:'label',label:'属性名称',width:180,required:true,maxlength:50,expand:true},{key:'type',label:'数据类型',width:120},{key:'required',label:'必填',width:70},{key:'identity',label:'关键规格',width:90},{key:'searchable',label:'可检索',width:90}]
const types={text:'文本',number:'数值',enum:'下拉选项',date:'日期',boolean:'是 / 否'}
function typeChanged(row){delete row.options;delete row.min;delete row.max;delete row.precision;delete row.max_length;if(row.type==='enum')row.options=[];if(row.type==='number')row.precision=2}
function condition(row,key){if(!key)delete row.required_when;else row.required_when={key,equals:''}}
function expected(row,value){const field=schema.value.find(f=>f.key===row.required_when.key);row.required_when.equals=field?.type==='boolean'?(value==='true'?true:value==='false'?false:value):value}
</script>
<template><section class="category-attribute-section"><h3>参数定义 <span v-if="revision">V{{revision}}</span></h3><p>属性可按产品品类配置。关键规格在被业务引用后只读；模板修改后，已有产品仍使用原版本。</p><label class="parameter-reuse">引用已有稳定参数<el-select v-model="selectedParameter" filterable clearable :disabled="disabled||schema.length>=40" aria-label="引用已有稳定参数" placeholder="按参数名称或编码选择" @update:model-value="reuse"><el-option v-for="field in catalog" :key="field.key" :value="field.key" :label="field.label+' · '+field.key"/></el-select></label>
<div class="preset-row">
  <label>现场参数组
    <select v-model="preset" :disabled="disabled">
      <option value="">选择参数组</option>
      <option v-for="group in fieldSets" :key="group.name" :value="group.name">{{group.name}}</option>
    </select>
  </label>
  <el-button :disabled="disabled||!candidates.length||schema.length+candidates.length>40" @click="addFields">加入当前模板</el-button>
  <p v-if="preset" role="status">{{candidates.length?candidates.map(f=>f.label).join('、'):'当前模板已包含整组参数'}}
    <span v-if="schema.length+candidates.length>40">。加入后超过 40 项，请分开配置模板。</span>
  </p>
</div>
<EditableDocumentTable v-model:rows="schema" :columns="columns" :new-row="newAttribute" :copy-row="copyAttribute" :min-rows="0" :max-rows="40" :disabled="disabled" label="分类属性" row-noun="属性" add-label="添加属性" details-label="属性规则">
<template #cell-type="{row,index}"><select v-model="row.type" :aria-label="'属性类型 '+(index+1)" :disabled="disabled||stableCodes.has(row.key)" title="已保存的稳定参数编码不能更换类型" @change="typeChanged(row)"><option v-for="[key,label] in Object.entries(types)" :key="key" :value="key">{{label}}</option></select></template>
<template v-for="key in ['required','identity','searchable']" :key="key" #[`cell-${key}`]="{row,index}"><input v-model="row[key]" type="checkbox" :aria-label="columns.find(c=>c.key===key).label+' '+(index+1)" :disabled="disabled"/></template>
<template #details="{row,index}"><div class="attribute-rules"><label>属性标识（系统生成）<input :value="row.key" readonly class="system-number" :aria-label="'属性标识 '+(index+1)"/></label><label>单位说明<input v-model="row.unit" maxlength="20" :disabled="disabled" :aria-label="'属性单位 '+(index+1)"/></label><label v-if="row.type==='text'">最多字符数<input v-model.number="row.max_length" type="number" min="1" max="1000" step="1" :disabled="disabled" :aria-label="'属性文本长度 '+(index+1)"/></label><template v-if="row.type==='number'"><label>最小值<input v-model="row.min" type="number" step="any" :disabled="disabled" :aria-label="'属性最小值 '+(index+1)"/></label><label>最大值<input v-model="row.max" type="number" step="any" :disabled="disabled" :aria-label="'属性最大值 '+(index+1)"/></label><label>小数位<select v-model.number="row.precision" :disabled="disabled" :aria-label="'属性小数位 '+(index+1)"><option v-for="n in 7" :key="n" :value="n-1">{{n-1}}</option></select></label></template><label v-if="row.type==='enum'" class="wide"><span>选项（每行一个） <span class="required-mark">*</span></span><textarea :value="(row.options||[]).join('\n')" required :disabled="disabled" rows="3" :aria-label="'属性选项 '+(index+1)" @input="row.options=$event.target.value.split('\n')"/></label><label>条件必填：当以下属性<select :value="row.required_when?.key||''" :disabled="disabled" :aria-label="'条件属性 '+(index+1)" @change="condition(row,$event.target.value)"><option value="">不设置</option><option v-for="f in schema.filter(f=>f.key!==row.key)" :key="f.key" :value="f.key">{{f.label||'未命名属性'}}</option></select></label><label v-if="row.required_when">等于<input :value="row.required_when.equals" :disabled="disabled" :aria-label="'条件值 '+(index+1)" placeholder="是/否属性填 true 或 false" @input="expected(row,$event.target.value)"/></label></div></template>
</EditableDocumentTable></section></template>
<style scoped>
.preset-row{display:flex;align-items:center;flex-wrap:wrap;gap:var(--s2);margin-block:var(--s3)}
.preset-row label{display:flex;align-items:center;gap:var(--s2)}
.preset-row select{color:var(--text);background:var(--surface);padding:6px;border:1px solid var(--edge);border-radius:var(--radius-control)}
.preset-row p{margin:0;flex-basis:100%;font-size:var(--type-small);color:var(--muted)}
.category-attribute-section :deep(table){min-width:760px}.category-attribute-section :deep(.document-cell-editor > input[type=checkbox]){width:16px;height:16px;min-height:16px;margin:auto;display:block;accent-color:var(--accent)}.category-attribute-section :deep(.document-cell-editor > select){width:100%;min-width:0;height:32px;border:1px solid transparent;background:transparent;color:var(--text);border-radius:4px;font:inherit}.category-attribute-section :deep(.document-cell-editor > select:focus){outline:1px solid var(--accent)}.parameter-reuse{display:flex;gap:8px;align-items:center;margin:12px 0;font-size:12px}.parameter-reuse .el-select{max-width:360px;flex:1}.category-attribute-section{margin:16px 0 24px;min-width:0}.category-attribute-section h3{font-size:14px;margin:0 0 8px}.category-attribute-section h3 span{font-size:12px;color:var(--muted);font-weight:400}.category-attribute-section p{color:var(--muted);font-size:12px;line-height:1.7}.attribute-rules{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 20px}.attribute-rules label{display:flex;flex-direction:column;gap:6px;font-size:13px}.attribute-rules .wide{grid-column:1/-1}.attribute-rules input,.attribute-rules select,.attribute-rules textarea{box-sizing:border-box;width:100%;min-height:32px;padding:6px 8px;border:1px solid var(--edge);border-radius:4px;background:var(--surface);color:var(--text);font:inherit}.attribute-rules .system-number{background:var(--canvas);color:var(--muted)}@media(max-width:600px){.attribute-rules{grid-template-columns:1fr}}</style>
