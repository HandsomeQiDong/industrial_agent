<script setup>
import MainLayout from './layouts/MainLayout.vue'
import { useRoute } from 'vue-router'
const route = useRoute()
</script>
<template><router-view v-if="route.name === 'login'" /><MainLayout v-else /></template>
