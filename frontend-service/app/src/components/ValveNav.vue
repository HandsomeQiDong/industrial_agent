<script setup>
import { computed, ref } from 'vue'
import { levelColor, number } from '../utils/display.js'
const props = defineProps({ scene: Object, selected: String })
defineEmits(['select','mode'])
const query = ref('')
const groups = computed(() => (props.scene?.loops || []).map(loop => ({
  ...loop, items: props.scene.valves.filter(v => v.loop_id === loop.id &&
    (v.tag + v.name).toLowerCase().includes(query.value.trim().toLowerCase()))
})).filter(loop => loop.items.length))
</script>
<template>
  <aside class="valve-nav">
    <h2>装置导航</h2><el-input v-model="query" clearable placeholder="搜索位号或名称" aria-label="搜索位号或名称" />
    <details v-for="loop in groups" :key="loop.id" open>
      <summary>{{ loop.name }} <small>{{ loop.items.length }}</small></summary>
      <button v-for="v in loop.items" :key="v.tag" :class="{selected: selected === v.tag}" @click="$emit('select', v)">
        <i :style="{ background: levelColor[v.health.level] }"></i>{{ v.tag }} <small>{{ number(v.health.score, 0) }}</small>
      </button>
    </details>
    <el-empty v-if="!groups.length" :description="scene ? '无匹配阀门' : '等待装置清单'" :image-size="48" />
    <div class="actions"><el-button size="small" @click="$emit('mode', false)">流程总貌</el-button><el-button size="small" @click="$emit('mode', true)">控制分组</el-button></div>
  </aside>
</template>
