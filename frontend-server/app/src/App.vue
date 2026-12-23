<script setup>
import MainLayout from './layouts/MainLayout.vue'
import { useRoute } from 'vue-router'
import { onMounted, onBeforeUnmount, watch } from 'vue'
import { loadBranding } from './stores/platformSettings.js'
import { brand } from './config/platform.js'
import { currentUser, canUseAI } from './stores/auth.js'
import { refreshDshConnection, resetDshConnection } from './stores/dshConnection.js'
const route = useRoute()
function refreshConfiguration(){loadBranding();if(canUseAI.value)refreshDshConnection()}
watch(()=>[currentUser.value?.user_id,canUseAI.value],()=>{resetDshConnection();if(canUseAI.value)refreshDshConnection()},{immediate:true})
onMounted(()=>{refreshConfiguration();window.addEventListener('focus',refreshConfiguration)})
onBeforeUnmount(()=>window.removeEventListener('focus',refreshConfiguration))
watch(()=>brand.platform,()=>{document.title=route.meta.title+' · '+brand.platform})
</script>
<template>
  <router-view v-if="route.meta.lightSales" />
  <router-view v-else-if="['login','account.password','quote.receipt'].includes(route.name)" :key="route.name==='quote.receipt'?route.fullPath:route.name" />
  <MainLayout v-else />
</template>
