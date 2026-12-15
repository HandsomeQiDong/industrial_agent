<script setup>
import {Plus} from '@element-plus/icons-vue'
import {canWrite} from '../../stores/auth.js'
defineProps({label:{type:String,required:true},disabled:Boolean})
defineEmits(['create'])
</script>
<template>
  <el-button v-if="canWrite" :disabled="disabled" type="primary" :icon="Plus" @click="$emit('create')">{{label}}</el-button>
</template>
