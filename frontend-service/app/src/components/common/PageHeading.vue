<script setup>
defineProps({ title: { type: String, required: true } })
</script>
<template><header class="view-heading"><h1>{{ title }}</h1><div v-if="$slots.default" class="actions"><slot /></div></header></template>
