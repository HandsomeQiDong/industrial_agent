<script setup>
defineProps({ rows: Array, compact: Boolean })
</script>
<template>
  <el-table :data="rows" empty-text="暂无指标证据" stripe>
    <el-table-column v-if="!compact" type="expand">
      <template #default="{ row }"><p class="inset">{{ row.meaning }} · {{ row.component }}<br>处置建议：{{ row.action }}</p></template>
    </el-table-column>
    <el-table-column prop="key" label="编号" width="64" />
    <el-table-column prop="name" label="指标" min-width="130" />
    <el-table-column prop="display" label="读数" min-width="100" />
    <el-table-column prop="severity" label="严重度" sortable width="100" />
    <el-table-column label="关注 / 报警" min-width="128"><template #default="{ row }">{{ row.warn }} / {{ row.alarm }} {{ row.mode === 'ratio_dev' ? '（相对偏差）' : '' }}</template></el-table-column>
    <el-table-column v-if="!compact" prop="weight" label="权重" width="76" />
  </el-table>
</template>
