<script setup>
import {computed} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import OrganizationWorkspace from './OrganizationWorkspace.vue'
import {organizationTabs} from '../../config/organization.js'
const route=useRoute(),router=useRouter()
const tab=computed(()=>Object.hasOwn(organizationTabs,route.query.tab)?route.query.tab:'units')
function select(value){router.replace({query:{tab:value,unit:route.query.unit||undefined}})}
</script>
<template><nav class="workspace-actions" aria-label="组织管理分区"><el-button v-for="(label,key) in organizationTabs" :key="key" :type="tab===key?'primary':''" :aria-current="tab===key?'page':undefined" @click="select(key)">{{label}}</el-button></nav><OrganizationWorkspace :key="tab" :resource="tab"/></template>
