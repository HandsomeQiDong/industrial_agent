<script setup>
import MainLayout from './layouts/MainLayout.vue'
import { useRoute } from 'vue-router'
import { onMounted, onBeforeUnmount, watch } from 'vue'
import { loadBranding } from './stores/platformSettings.js'
import { brand } from './config/platform.js'
const route = useRoute()
onMounted(()=>{loadBranding();window.addEventListener('focus',loadBranding)})
onBeforeUnmount(()=>window.removeEventListener('focus',loadBranding))
watch(()=>brand.platform,()=>{document.title=route.meta.title+' · '+brand.platform})
</script>
<template><router-view v-if="['login','account.password'].includes(route.name)" /><MainLayout v-else /></template>
