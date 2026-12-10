<script setup>
defineProps({ report: Object })
defineEmits(['select'])
</script>
<template>
  <h2>{{ report.headline }}</h2><p>{{ report.summary }}</p>
  <h3>建议动作</h3>
  <el-table :data="report.actions" empty-text="暂无处置动作">
    <el-table-column prop="priority" label="优先级" width="86" /><el-table-column prop="tag" label="位号" min-width="110" />
    <el-table-column prop="action" label="处置" min-width="180" /><el-table-column prop="reason" label="依据" min-width="160" />
  </el-table>
  <h3>阀门健康排名</h3>
  <el-table :data="report.items" stripe @row-click="row => $emit('select', row.tag)">
    <el-table-column type="index" label="排名" width="64" />
    <el-table-column label="位号" min-width="135"><template #default="{ row }"><el-button link type="primary" @click.stop="$emit('select', row.tag)">{{ row.tag }}</el-button></template></el-table-column>
    <el-table-column prop="headline" label="健康结论" min-width="170" /><el-table-column prop="score" label="评分" width="70" /><el-table-column prop="grade" label="评级" width="76" />
  </el-table>
</template>
