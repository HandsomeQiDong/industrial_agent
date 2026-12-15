<script setup>
import {inject} from 'vue'
import {filterContext} from '../../composables/useQueryFilterReset.js'
const context=inject(filterContext,null)
defineProps({disabled:Boolean})
</script>
<template>
  <div v-if="context?.tags.value.length" class="workspace-tags" aria-label="已选条件">
    <el-tag v-for="[key,label,value] in context.tags.value" :key="key" :closable="!disabled" @close="context.clear(key)">{{label}} · {{value}}</el-tag>
  </div>
</template>
