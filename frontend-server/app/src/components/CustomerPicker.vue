<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import axios from 'axios'
import {Search} from '@element-plus/icons-vue'
const props = defineProps({ modelValue: String, snapshot: Object, disabled: Boolean, searchIcon:Boolean })
const emit = defineEmits(['update:modelValue', 'select'])
const customers = ref([]), loading = ref(false), error = ref('')
let request, lastKeyword = ''
async function search(keyword = lastKeyword) {
  lastKeyword = keyword
  request?.abort()
  const active = new AbortController()
  request = active
  loading.value = true
  error.value = ''
  try {
    const { data } = await axios.get('/api/customers', { params: { keyword, selected: props.modelValue || undefined }, signal: active.signal, timeout: 15000 })
    if (active.signal.aborted) return
    if (!Array.isArray(data.items)) throw new Error('Invalid customers response')
    customers.value = data.items
    const selected = data.selected || (props.modelValue && props.snapshot ? { ...props.snapshot, customer_id: props.modelValue } : null)
    if (selected && !customers.value.some(row => row.customer_id === selected.customer_id)) customers.value.unshift(selected)
  } catch {
    if (!active.signal.aborted) error.value = '客户列表读取失败，请重试'
  } finally { if (!active.signal.aborted) loading.value = false }
}
function choose(id) {
  emit('update:modelValue', id)
  emit('select', customers.value.find(row => row.customer_id === id))
}
onMounted(() => search())
watch(() => props.modelValue, () => search())
onBeforeUnmount(() => request?.abort())
</script>
<template>
  <el-select :model-value="modelValue" :suffix-icon="searchIcon?Search:undefined" :remote-show-suffix="searchIcon" :title="customers.find(row=>row.customer_id===modelValue)?.customer_name || snapshot?.customer_name" :disabled="disabled" filterable remote :remote-method="search" :loading="loading"
    placeholder="搜索客户名称或编号" aria-label="关联客户档案" @update:model-value="choose" @visible-change="open => open && search()">
    <el-option v-for="row in customers" :key="row.customer_id" :value="row.customer_id" :label="row.customer_name + (row.customer_code ? ' · ' + row.customer_code : '')" />
  </el-select>
  <small v-if="error" role="alert">{{ error }} <el-button size="small" text :disabled="disabled" @click="search()">重试</el-button></small>
</template>
