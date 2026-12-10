<script setup>
import RequestState from '../../components/RequestState.vue'
defineProps({ scene: Object, report: Object, loading: Boolean, error: String })
defineEmits(['select','patrol','retry'])
</script>
<template>
  <div class="view-heading"><h1>设备报警</h1><el-button type="primary" @click="$emit('patrol')">生成巡检报告</el-button></div>
  <RequestState :loading="loading" :error="error" @retry="$emit('retry')">
    <article v-if="report" class="panel accent-panel"><small>装置巡检结论</small><h3>{{ report.headline }}</h3><p>{{ report.summary }}</p></article>
  </RequestState>
  <section class="panel"><h3>越限报警 <span v-if="scene">· {{ scene.alarms.length }} 项</span></h3>
    <el-table :data="scene?.alarms || []" stripe :empty-text="scene ? '当前无越限报警' : '等待报警数据'" @row-click="row => $emit('select', row.tag)">
      <el-table-column label="等级" width="88"><template #default="{ row }"><el-tag :type="row.level === 'alarm' ? 'danger' : 'warning'">{{ row.level === 'alarm' ? '严重' : '关注' }}</el-tag></template></el-table-column>
      <el-table-column label="阀门位号" min-width="140"><template #default="{ row }"><el-button link type="primary" @click.stop="$emit('select', row.tag)">{{ row.tag }}</el-button></template></el-table-column>
      <el-table-column prop="key" label="指标" width="70" /><el-table-column prop="text" label="报警描述" min-width="210" />
    </el-table>
  </section>
</template>
