<script setup>
defineProps({label:String,disabled:Boolean,danger:Boolean,pressed:{type:Boolean,default:undefined}})
defineEmits(['click'])
</script>
<template><el-tooltip :content="label" placement="top" :show-after="250"><span class="document-icon-trigger"><button type="button" class="document-icon-button" :class="{'is-danger':danger}" :disabled="disabled" :aria-label="label" :aria-pressed="pressed" @click="$emit('click',$event)"><slot /></button></span></el-tooltip></template>
<style scoped>
.document-icon-trigger{display:inline-flex;vertical-align:middle}
button.document-icon-button{display:inline-flex;align-items:center;justify-content:center;width:26px;height:26px;min-height:26px;padding:0;border:0;border-radius:4px;background:transparent;color:var(--muted);cursor:pointer}
.document-icon-button :deep(.el-icon){font-size:15px}
button.document-icon-button:hover:not(:disabled){color:var(--accent);background:var(--soft)}
button.document-icon-button.is-danger:hover:not(:disabled){color:var(--danger);background:color-mix(in srgb,var(--danger) 8%,var(--surface))}
button.document-icon-button:disabled{opacity:.45;cursor:not-allowed}
button.document-icon-button:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
</style>
