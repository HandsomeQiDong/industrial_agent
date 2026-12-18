<script setup>
import {useRoute} from 'vue-router'
import TechnicalCostView from './TechnicalCostView.vue'
const route=useRoute()
</script>
<template><TechnicalCostView :key="route.name"/></template>
