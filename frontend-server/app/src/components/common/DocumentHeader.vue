<script setup>
defineProps({title:String,titleId:String,identity:String,version:String})
</script>
<template><div class="document-header"><h2 :id="titleId">{{title}}</h2><slot name="status"/><span class="document-identity" :title="identity">{{identity}}</span><span v-if="version" class="document-version">{{version}}</span></div></template>
