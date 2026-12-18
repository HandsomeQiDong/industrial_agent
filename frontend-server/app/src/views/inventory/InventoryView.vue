<script setup>
import {useRoute} from 'vue-router'
import InventoryRegister from './InventoryRegister.vue'
import '../../assets/styles/sales-workspace.css'
import '../../assets/styles/inventory.css'
const route=useRoute()
</script>
<template><InventoryRegister :key="route.name" :page="route.meta"/></template>
