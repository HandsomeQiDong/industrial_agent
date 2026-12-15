<script setup>
import {MoreFilled} from '@element-plus/icons-vue'
defineProps({label:{type:String,required:true},disabled:Boolean})
defineEmits(['command'])
</script>
<template>
  <div class="row-actions" @click.stop>
    <slot/>
    <el-dropdown v-if="$slots.menu" trigger="click" :disabled="disabled" @command="$emit('command',$event)">
      <el-button :icon="MoreFilled" text :aria-label="label+' 更多操作'" :disabled="disabled"/>
      <template #dropdown><el-dropdown-menu><slot name="menu"/></el-dropdown-menu></template>
    </el-dropdown>
  </div>
</template>
<style scoped>
.row-actions {display:flex;align-items:center;gap:var(--s2)}
.row-actions .el-dropdown .el-button {padding-inline:6px}
</style>
