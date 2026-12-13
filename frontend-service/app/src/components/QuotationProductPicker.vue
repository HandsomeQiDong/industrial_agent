<script setup>
import { onBeforeUnmount, ref } from 'vue'
import axios from 'axios'

const props = defineProps({ modelValue: String, disabled: Boolean, label: String })
const emit = defineEmits(['update:modelValue', 'select'])
const error = ref('')
let request
async function suggest(keyword, done) {
  request?.abort()
  const current = new AbortController()
  request = current
  error.value = ''
  try {
    const {data} = await axios.get('/api/boms', {params:{keyword}, signal:current.signal, timeout:10000})
    if (current.signal.aborted) return
    if (!Array.isArray(data.items)) throw Error('Invalid products')
    const seen = new Set()
    done(data.items.filter(row => {
      const key = JSON.stringify([row.product_name,row.product_model,row.unit])
      if (seen.has(key)) return false
      seen.add(key)
      return true
    }).map(row => ({...row, value:row.product_name})))
  } catch {
    if (!current.signal.aborted) { error.value = 'BOM 产品暂不可用，可直接录入'; done([]) }
  }
}
onBeforeUnmount(() => request?.abort())
</script>

<template>
  <el-autocomplete :model-value="modelValue" :fetch-suggestions="suggest" :disabled="disabled"
    :aria-label="label" placeholder="选择或输入产品" :debounce="250" maxlength="100" required
    :title="error || '可选择已建 BOM 的母件，或直接输入产品名称'" popper-class="quote-product-suggestions"
    @update:model-value="emit('update:modelValue',$event)" @select="emit('select',$event)">
    <template #default="{item}"><div class="product-suggestion"><span>{{item.product_name}}</span><small>{{item.product_model || '未填型号'}} · {{item.product_code}} · {{item.unit}}</small></div></template>
  </el-autocomplete>
</template>

<style scoped>
.el-autocomplete { width: 100%; }
.product-suggestion { display: grid; padding-block: 4px; line-height: 1.5; }
.product-suggestion small { color: var(--muted); font-size: 12px; }
</style>
