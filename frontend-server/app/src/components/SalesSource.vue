<script setup>
import {computed} from 'vue'
import {pageAllowed} from '../stores/auth.js'
import {pageById} from '../config/platform.js'
const props=defineProps({to:{type:Object,required:true}})
const visible=computed(()=>{
  const page=pageById.get(props.to.name)
  return page && pageAllowed(page)
})
</script>
<template>
  <router-link v-if="visible" :to="to"><slot/></router-link>
  <span v-else title="当前岗位仅可查看摘要"><slot/></span>
</template>
