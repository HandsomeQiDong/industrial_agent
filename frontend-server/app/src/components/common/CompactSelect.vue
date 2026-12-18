<script setup>
import { ref } from 'vue'
const props=defineProps({modelValue:String,options:{type:Array,default:()=>[]},label:String,disabled:Boolean,required:Boolean,placeholder:{type:String,default:'请选择'}})
const emit=defineEmits(['update:modelValue'])
const opened=ref(false)
let wasOpen=false
function capture(){wasOpen=opened.value}
function ownKeys(event){if(wasOpen && ['Enter','ArrowUp','ArrowDown','Escape'].includes(event.key))event.stopPropagation()}
</script>
<template><el-select class="compact-select" :model-value="modelValue" :disabled="disabled" :aria-label="label" :aria-required="required" :placeholder="placeholder" @update:model-value="emit('update:modelValue',$event)" @visible-change="opened=$event" @keydown.capture="capture" @keydown="ownKeys"><el-option v-for="option in options" :key="option.value" :value="option.value" :label="option.label" :disabled="option.disabled" /></el-select></template>
