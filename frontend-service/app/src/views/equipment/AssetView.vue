<script setup>
import ResetFiltersButton from '../../components/common/ResetFiltersButton.vue'
import PageHeading from '../../components/common/PageHeading.vue'
import { Search } from '@element-plus/icons-vue'
import { computed, reactive, ref, watch } from 'vue'
import { useWorkspace } from '../../stores/workspace.js'
import { ElMessage } from 'element-plus'
import { apiEnabled, assetApi } from '../../api/index.js'
const props = defineProps({ assets: Array, valves: Array })
const emit = defineEmits(['refresh','select'])
const query = ref('')
const filtered = computed(() => {
  const key = query.value.trim().toLowerCase()
  return props.assets.filter(a => [a.tag_number, a.name, a.location].join(' ').toLowerCase().includes(key))
})
const health = computed(() => new Map(props.valves.map(v => [v.tag, v.health])))
const open = ref(false)
const workspace = useWorkspace()
watch(() => workspace.operation, op => {
  if (op === 'assetRegistration') {
    open.value = true
    workspace.operation = ''
  }
}, { immediate: true })
const busy = ref(false)
const error = ref('')
const form = reactive({ tag_number: '', name: '', location: '' })
async function save() {
  if (!apiEnabled || busy.value) return
  if (!form.tag_number) { error.value = '请输入阀门位号'; return }
  error.value = ''
  busy.value = true
  try {
    await assetApi.create({ ...form })
    Object.assign(form, { tag_number: '', name: '', location: '' })
    open.value = false
    ElMessage.success('资产已保存')
    emit('refresh')
  } catch (cause) { error.value = cause.message }
  finally { busy.value = false }
}
function show(asset) {
  if (props.valves.some(v => v.tag === asset.tag_number)) emit('select', asset.tag_number)
  else ElMessage.info('当前工艺流程中没有此位号的在线诊断。')
}
</script>
<template>
  <PageHeading title="设备台账"><el-button type="primary" @click="open = true; error = ''">新增阀门资产</el-button></PageHeading>
  <div class="panel"><div class="filter-row"><el-input v-model="query" :prefix-icon="Search" clearable aria-label="搜索台账" placeholder="搜索位号、名称或位置" /><ResetFiltersButton :active="Boolean(query)" :action="()=>{query=''}" /><small v-if="apiEnabled" class="result-count">{{ filtered.length }} 台设备</small></div>
    <el-table :data="filtered" :empty-text="apiEnabled ? (query ? '无匹配设备' : '尚未登记阀门资产') : '等待资产台账接入'" @row-click="show">
    <el-table-column label="阀门位号" min-width="150"><template #default="{ row }"><el-button link type="primary" @click.stop="show(row)">{{ row.tag_number }}</el-button></template></el-table-column>
    <el-table-column prop="name" label="名称" min-width="130" /><el-table-column prop="location" label="位置" min-width="120" />
    <el-table-column label="健康状态" min-width="110"><template #default="{ row }">{{ health.get(row.tag_number)?.grade || '—' }} {{ health.get(row.tag_number)?.score ?? '' }}</template></el-table-column>
    <el-table-column prop="training_status" label="训练状态" /><el-table-column prop="inference_status" label="推理状态" />
    <el-table-column label="模型数"><template #default="{ row }">{{ row.trained_indicators?.length || 0 }}</template></el-table-column>
  </el-table></div>
  <el-dialog v-model="open" title="新增阀门资产" width="min(470px, 94vw)" :close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy">
    <el-form label-position="top" :disabled="busy" @submit.prevent="save">
      <el-form-item label="阀门位号" required><el-input v-model.trim="form.tag_number" /></el-form-item>
      <el-form-item label="资产名称"><el-input v-model.trim="form.name" /></el-form-item>
      <el-form-item label="装置 / 位置"><el-input v-model.trim="form.location" /></el-form-item>
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <p v-if="!apiEnabled" class="muted">可预览登记表单，接入资产服务后可保存。</p>
      <div class="actions"><el-button @click="open = false">取消</el-button><el-button type="primary" native-type="submit" :disabled="!apiEnabled" :loading="busy">保存资产</el-button></div>
    </el-form>
  </el-dialog>
</template>
