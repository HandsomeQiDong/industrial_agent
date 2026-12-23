<script setup>
import LightOrderList from '../../components/sales-lite/LightOrderList.vue'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { SALES_STAGES } from '../../config/salesStages.js'

const category = usePageQuery('category')
const stages = SALES_STAGES.slice(0, 6)
const cancelled = SALES_STAGES[6]
</script>

<template>
  <LightOrderList tracking>
    <template #filters>
      <div class="stages" role="group" aria-label="按订单状态筛选">
        <el-button v-for="stage in ['', ...stages, cancelled]" :key="stage" text
          :class="{ cancelled: stage === cancelled }" :aria-pressed="category === stage"
          :type="category === stage ? 'primary' : 'default'" :bg="category === stage"
          @click="category = stage">{{ stage || '全部' }}</el-button>
      </div>
    </template>
  </LightOrderList>
</template>

<style scoped>
.stages { display:flex; flex-wrap:wrap; align-items:center; gap:4px }
.stages .el-button { margin:0; padding-inline:10px }
.stages .cancelled { margin-inline-start:8px; border-inline-start:1px solid var(--edge) }
</style>
