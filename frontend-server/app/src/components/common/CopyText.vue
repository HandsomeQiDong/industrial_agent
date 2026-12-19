<script setup>
import {ref} from 'vue'
import {CopyDocument} from '@element-plus/icons-vue'
import {ElMessage} from 'element-plus'
import IconButton from './IconButton.vue'
const props=defineProps({value:{type:[String,Number],required:true},label:{type:String,required:true},href:String})
const copying=ref(false)
async function copy(){
 if(copying.value)return
 copying.value=true
 try{
  if(navigator.clipboard?.writeText)await navigator.clipboard.writeText(String(props.value))
  else {
   const focus=document.activeElement,node=document.createElement('textarea')
   node.value=String(props.value);node.setAttribute('readonly','');node.style.cssText='position:fixed;opacity:0;pointer-events:none'
   document.body.append(node)
   try{node.select();if(!document.execCommand('copy'))throw Error('copy')}finally{node.remove();focus?.focus({preventScroll:true})}
  }
  ElMessage.success(props.label+'已复制')
 }catch{ElMessage.error('复制失败，请选择文本后手动复制')}finally{copying.value=false}
}
</script>
<template><span class="copy-text"><a v-if="href" :href="href">{{value}}</a><span v-else>{{value}}</span><IconButton :label="'复制'+label" :disabled="copying" @click="copy"><el-icon><CopyDocument/></el-icon></IconButton></span></template>
<style scoped>.copy-text{display:inline-flex;align-items:baseline;gap:4px;max-width:100%;overflow-wrap:anywhere}.copy-text>span,.copy-text>a{min-width:0}.copy-text :deep(.document-icon-trigger){flex:none;align-self:center}.copy-text a{color:var(--accent);text-decoration:underline;text-underline-offset:3px}</style>
