<script setup>
import PageHeading from '../../components/common/PageHeading.vue'
import { computed, ref, watch } from 'vue'
import { apiEnabled, assetApi, mappingFields } from '../../api/index.js'
import { number } from '../../utils/display.js'
const props = defineProps({ assets: Array, training: Boolean })
const emit = defineEmits(['refresh','register'])
const assetId = ref('')
const files = ref([])
const mapping = ref({})
const busy = ref(false)
const error = ref('')
const result = ref(null)
const selected = computed(() => props.assets.find(asset => asset.id === assetId.value))
watch(() => props.assets, assets => {
  if (!assets.some(asset => asset.id === assetId.value)) assetId.value = assets[0]?.id || ''
}, { immediate: true })
watch(assetId, () => {
  mapping.value = { ...selected.value?.tag_mapping }
  files.value = []
  result.value = null
  error.value = ''
}, { immediate: true })
const rows = computed(() => Object.entries(result.value?.baselines || result.value?.results || {}).map(([key,value]) => ({
  key, value: props.training ? number(value, 4) : JSON.stringify(value)
})))
async function submit() {
  if (!apiEnabled || busy.value) return
  error.value = ''
  result.value = null
  if (!selected.value) { error.value = '请先选择资产'; return }
  const uploads = files.value.map(item => item.raw)
  if (props.training) {
    if (!uploads.length || uploads.some(f => !f?.name.toLowerCase().endsWith('.csv'))) {
      error.value = '请选择一个或多个 CSV 文件'; return
    }
    if (uploads.reduce((sum, f) => sum + f.size, 0) >= 64 * 1024 * 1024) {
      error.value = '单次训练请求需小于 64 MB'; return
    }
  } else {
    const missing = mappingFields.filter(field => !mapping.value[field]?.trim())
    if (missing.length) { error.value = '请填写位号：' + missing.join('、'); return }
  }
  busy.value = true
  try {
    result.value = props.training ? await assetApi.train(assetId.value, uploads) : await assetApi.infer(assetId.value, { ...mapping.value })
    emit('refresh')
  } catch (cause) { error.value = cause.message }
  finally { busy.value = false }
}
</script>
<template>
  <PageHeading :title="training ? '模型训练' : '在线推理'" />
  <el-empty v-if="apiEnabled && !assets.length" description="请先登记阀门资产"><el-button @click="emit('register')">进入资产管理</el-button></el-empty>
  <template v-else>
    <el-form class="panel workflow" label-position="top" :disabled="busy" @submit.prevent="submit">
      <div class="workflow-section"><h2>{{ training ? '训练健康基准' : '在线位号绑定' }}</h2>
      <el-form-item label="目标资产" required>
        <el-select v-model="assetId" :disabled="!apiEnabled" :placeholder="apiEnabled ? '选择资产' : '等待资产服务接入'" filterable><el-option v-for="a in assets" :key="a.id" :value="a.id" :label="a.tag_number + ' · ' + a.name" /></el-select>
      </el-form-item>
      </div>
      <el-form-item v-if="training" label="健康状态下的阶跃响应数据" required>
        <el-upload v-model:file-list="files" action="#" drag multiple accept=".csv" :auto-upload="false" :disabled="busy">
          <strong>选择或拖入 CSV 文件</strong><p>支持多文件 · 单次请求上限 64 MB</p>
        </el-upload>
      </el-form-item>
      <template v-else>
        <h3>采集字段映射</h3><p class="muted">填写五个采集字段对应的 DCS 位号。当前后端使用所选资产最近上传的训练数据执行推理。</p>
        <el-form-item v-for="field in mappingFields" :key="field" :label="field" required>
          <el-input v-model.trim="mapping[field]" placeholder="输入采集位号" />
        </el-form-item>
      </template>
      <el-alert v-if="error" type="error" :title="error" :closable="false" show-icon />
      <p v-if="!apiEnabled" class="muted">当前仅预览表单，接入数据服务后可提交。</p>
      <el-button type="primary" native-type="submit" :disabled="!apiEnabled" :loading="busy">{{ training ? '开始训练' : '开始推理' }}</el-button>
    </el-form>
    <article v-if="result" class="panel"><h3>{{ result.message }}</h3>
      <p>{{ training ? '共生成 ' + result.model_count + ' 个指标模型' : '数据来源 · ' + result.source }}</p>
      <el-table :data="rows"><el-table-column prop="key" label="指标" /><el-table-column prop="value" :label="training ? '健康基准' : '推理结果'" /></el-table>
    </article>
  </template>
</template>
