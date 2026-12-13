<script setup>
import { computed } from 'vue'
import CompactSelect from './CompactSelect.vue'
import { baseData } from '../../stores/baseData.js'
const props=defineProps({modelValue:String,category:String,label:String,disabled:Boolean,required:Boolean,allowed:Array,historical:String})
defineEmits(['update:modelValue'])
const options=computed(()=>{
 const entries=baseData.value.filter(i=>i.category===props.category && i.is_active && (!props.allowed?.length || props.allowed.includes(i.code)))
 const result=entries.map(i=>({value:i.code,label:props.category==='currency'?i.code+' '+i.name:i.name}))
 // A stopped or legacy choice can only be retained by its original document row.
 if(props.modelValue && !result.some(i=>i.value===props.modelValue))result.unshift({value:props.modelValue,label:props.modelValue+'（历史）',disabled:props.modelValue!==props.historical})
 return result
})
</script>
<template><CompactSelect :model-value="modelValue" :options="options" :title="options.find(i=>i.value===modelValue)?.label" :label="label" :disabled="disabled" :required="required" @update:model-value="$emit('update:modelValue',$event)" /></template>
