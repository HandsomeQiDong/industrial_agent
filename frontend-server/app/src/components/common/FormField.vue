<script setup>
defineProps({label:String,required:Boolean})
</script>
<template><label class="document-form-field"><span class="document-field-label">{{label}}<span v-if="required" class="required-mark" aria-hidden="true"> *</span></span><span class="document-field-control"><slot /></span></label></template>
