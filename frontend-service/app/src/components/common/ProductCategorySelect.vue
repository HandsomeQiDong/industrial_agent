<script setup>
import {computed,onMounted,ref} from 'vue'
import {loadProductOptions,productOptions,categoryLabel} from '../../stores/productCatalog.js'
const props=defineProps({modelValue:String,disabled:Boolean,scope:String,filter:Boolean,parent:Boolean,excludeId:String,unclassified:Boolean,teleported:{type:Boolean,default:true},label:{type:String,default:'产品分类'},placeholder:{type:String,default:'请选择产品分类'}})
const emit=defineEmits(['update:modelValue','change'])
const loading=ref(false),error=ref('')
async function load(force=false){loading.value=true;error.value='';try{await loadProductOptions(force)}catch{error.value='分类读取失败，请重试'}finally{loading.value=false}}
onMounted(()=>load())
const selectedPath=computed(()=>props.modelValue==='unclassified'?'未分类':categoryLabel(productOptions.value.category_records.find(c=>c.category_id===props.modelValue)||{name:'',category_id:''}))
const tree=computed(()=>{
 const records=productOptions.value.category_records,keep=new Set(),excluded=new Set()
 if(props.excludeId){excluded.add(props.excludeId);let changed=true;while(changed){changed=false;for(const c of records)if(excluded.has(c.parent_id)&&!excluded.has(c.category_id)){excluded.add(c.category_id);changed=true}}}
 for(const c of records){if(excluded.has(c.category_id))continue;const historical=c.category_id===props.modelValue;if((c.effective_active&&!c.is_legacy&&(!props.scope||c.applicable_scopes.includes(props.scope)))||historical){let row=c;while(row&&!keep.has(row.category_id)){keep.add(row.category_id);row=records.find(p=>p.category_id===row.parent_id)}}}
 const mapped=new Map(records.filter(c=>keep.has(c.category_id)&&!excluded.has(c.category_id)).map(c=>[c.category_id,{...c,value:c.category_id,label:categoryLabel(c)+(c.effective_active?'':'（已停用）'),children:[],disabled:props.filter?false:props.parent?!c.effective_active:!c.selectable||Boolean(props.scope&&!c.applicable_scopes.includes(props.scope))}]))
 const roots=[];for(const row of mapped.values()){const parent=mapped.get(row.parent_id);if(parent)parent.children.push(row);else roots.push(row)}
 if(props.unclassified)roots.unshift({value:'unclassified',label:'未分类',name:'未分类',children:[],disabled:false})
 return roots
})
function filterNode(value,data){const text=value.trim().toLocaleLowerCase();return [data.name,data.category_code,data.label].some(v=>String(v||'').toLocaleLowerCase().includes(text))}
function change(value){emit('update:modelValue',value||'');emit('change',value||null)}
</script>
<template><div class="product-category-select"><el-tooltip :content="selectedPath" :disabled="!selectedPath" placement="top" :show-after="600"><el-tree-select :model-value="modelValue||undefined" :data="tree" node-key="value" :props="{label:'label',children:'children',disabled:'disabled'}" :indent="18" :disabled="disabled||loading||Boolean(error)" :loading="loading" :aria-label="label" :placeholder="loading?'正在读取分类…':placeholder" filterable clearable check-strictly :render-after-expand="false" :filter-node-method="filterNode" :teleported="teleported" popper-class="product-category-popper" @update:model-value="change"><template #default="{data}"><span class="category-tree-node" :title="data.label">{{data.name}}<small v-if="!data.effective_active&&data.value!=='unclassified'">已停用</small></span></template><template #empty><p class="category-select-empty">没有匹配的分类</p></template></el-tree-select></el-tooltip><small v-if="error" role="alert">{{error}} <el-button text :disabled="disabled" @click="load(true)">重新读取</el-button></small></div></template>
<style scoped>.product-category-select{width:100%;min-width:0}.product-category-select :deep(.el-select){width:100%}.category-tree-node{display:flex;gap:8px;align-items:center;min-width:0;white-space:nowrap}.category-tree-node small{color:var(--muted);font-size:12px}.category-select-empty{padding:12px;color:var(--muted);font-size:13px}</style>
<style>.product-category-popper .el-tree-node__content{height:30px}.product-category-popper .el-select-dropdown__item{height:30px;line-height:30px}.product-category-popper .el-select-dropdown__wrap{max-height:340px}.product-category-popper .el-tree-node.is-current>.el-tree-node__content{background:var(--nav-selected);color:var(--accent)}</style>
