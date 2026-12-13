<script setup>
defineProps({title:String,titleId:String,identity:String})
</script>
<template><div class="document-header"><h2 :id="titleId">{{title}}</h2><slot name="status"/><span class="document-identity" :title="identity">{{identity}}</span></div></template>
