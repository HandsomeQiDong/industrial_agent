<script setup>
defineProps({ tone: { type: String, default: 'neutral' } })
</script>
<template><span class="status-label" :data-tone="tone"><slot /></span></template>
