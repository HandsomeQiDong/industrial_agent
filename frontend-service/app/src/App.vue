<script setup>
import MainLayout from './layouts/MainLayout.vue'
import { useRoute } from 'vue-router'
const route = useRoute()
</script>
<template><router-view v-if="['login','account.password'].includes(route.name)" /><MainLayout v-else /></template>
