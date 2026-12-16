<script setup>
defineProps({ open:Boolean, title:{type:String,required:true}, wide:Boolean })
defineEmits(['close'])
</script>
<template>
  <el-drawer :model-value="open" :title="title" :size="wide?'min(920px, 100%)':'min(520px, 100%)'"
    append-to-body destroy-on-close class="document-drawer" @update:model-value="value=>!value && $emit('close')">
    <div class="crm-workspace"><slot /></div>
  </el-drawer>
</template>
<style>
.document-drawer .el-drawer__header { border-bottom:1px solid var(--edge); color:var(--text); padding:var(--s4); margin:0; }
.document-drawer .el-drawer__title { font-size:16px; font-weight:600; overflow-wrap:anywhere; }
.document-drawer .el-drawer__body { padding:var(--s4); }
.document-drawer .el-pagination { margin-top:var(--s3); max-width:100%; overflow:auto; }
.document-drawer a { color:var(--accent); }
</style>
