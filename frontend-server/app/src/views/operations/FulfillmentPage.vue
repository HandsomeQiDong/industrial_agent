<script setup>
import {useRoute} from 'vue-router'
import FulfillmentView from './FulfillmentView.vue'
const route=useRoute()
</script>
<template><FulfillmentView :key="route.name"/></template>
