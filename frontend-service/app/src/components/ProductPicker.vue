<script setup>
import { ref,onMounted,onBeforeUnmount,watch } from 'vue'
import axios from 'axios'
import {productSpecification} from '../stores/productCatalog.js'
const props=defineProps({modelValue:String,snapshot:Object,disabled:Boolean,usage:String,label:{type:String,default:'关联产品档案'}})
const emit=defineEmits(['update:modelValue','select'])
const options=ref([]),loading=ref(false),error=ref('')
let request,lastKeyword=''
async function search(keyword=lastKeyword){
 lastKeyword=keyword;request?.abort();const active=new AbortController();request=active;loading.value=true;error.value=''
 try{const {data}=await axios.get('/api/products',{params:{keyword,active:'1',...(props.usage?{[props.usage]:'1'}:{}),selected:props.modelValue||undefined},signal:active.signal,timeout:10000});if(active.signal.aborted)return
 if(!Array.isArray(data.items))throw Error('产品列表格式无效')
 options.value=data.items
 const selected=data.selected||(props.modelValue&&props.snapshot?{...props.snapshot,product_id:props.modelValue}:null)
 if(selected&&!options.value.some(i=>i.product_id===selected.product_id))options.value.unshift(selected)
 }catch{if(!active.signal.aborted)error.value='产品档案读取失败，请重试'}finally{if(!active.signal.aborted)loading.value=false}
}
function selectedData(item){return item&&props.snapshot?.product_id===item.product_id?{...item,...props.snapshot}:item}
function optionLabel(item){const value=item.product_id===props.modelValue?selectedData(item):item;return [value.product_name,value.product_code,value.product_model,value.attribute_schema?productSpecification(value):[value.dn,value.pressure,value.material].filter(Boolean).join(' / ')].filter(Boolean).join(' · ')}
function select(id){emit('update:modelValue',id||null);emit('select',selectedData(options.value.find(i=>i.product_id===id))||null)}
onMounted(()=>search());watch(()=>props.modelValue,()=>search());onBeforeUnmount(()=>request?.abort())
</script>
<template><el-select :model-value="modelValue" :disabled="disabled" filterable remote clearable :remote-method="search" :loading="loading" :aria-label="label" placeholder="搜索产品名称、编号或型号" @update:model-value="select" @visible-change="open=>open&&search()"><el-option v-for="item in options" :key="item.product_id" :value="item.product_id" :label="optionLabel(item)" :disabled="item.is_active===false || item.unit_enabled===false"/></el-select><small v-if="error" role="alert">{{error}} <el-button text size="small" :disabled="disabled" @click="search()">重试</el-button></small></template>
