<script setup>
import { Connection } from '@element-plus/icons-vue'
import PageHeading from '../components/common/PageHeading.vue'
import { useRoute } from 'vue-router'
const route = useRoute()
</script>
<template>
  <PageHeading :title="route.meta.title" />
  <section class="panel empty-state"><el-icon><Connection /></el-icon><span>{{ route.meta.title }}功能待接入</span></section>
</template>
