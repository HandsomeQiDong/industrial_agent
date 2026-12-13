<script setup>
defineProps({title:String,disabled:Boolean})
</script>
<template><fieldset class="document-form-grid" :disabled="disabled"><legend>{{title}}</legend><slot /></fieldset></template>
