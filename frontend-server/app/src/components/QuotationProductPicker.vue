<script setup>
import { onBeforeUnmount, ref } from 'vue'
import axios from 'axios'
import {productSpecification} from '../stores/productCatalog.js'
import { Link, Warning } from '@element-plus/icons-vue'

const props = defineProps({ modelValue: String, disabled: Boolean, label: String, linked: Boolean })
const emit = defineEmits(['update:modelValue', 'select', 'unlink'])
const error = ref('')
let request
async function suggest(keyword, done) {
  request?.abort()
  const current = new AbortController()
  request = current
  error.value = ''
  try {
    const {data} = await axios.get('/api/products', {params:{keyword,active:'1',sell:'1'}, signal:current.signal, timeout:10000})
    if (current.signal.aborted) return
    if (!Array.isArray(data.items)) throw Error('Invalid products')
    done(data.items.filter(row=>row.is_active && row.unit_enabled).map(row=>({...row,value:row.product_name})))
  } catch {
    if (!current.signal.aborted) { error.value = '产品档案暂不可用，可作为临时产品录入'; done([]) }
  }
}
onBeforeUnmount(() => request?.abort())
</script>

<template>
  <div class="quotation-product-control"><el-autocomplete :model-value="modelValue" :fetch-suggestions="suggest" :disabled="disabled"
    :aria-label="label" placeholder="选择或输入产品" :debounce="250" maxlength="100" required
    :title="error || '选择产品档案，或直接录入临时产品；选品带出型号、单位与标准技术参数'" popper-class="quote-product-suggestions"
    @update:model-value="emit('update:modelValue',$event)" @select="emit('select',$event)">
    <template #default="{item}"><div class="product-suggestion"><span>{{item.product_name}}</span><small>{{[item.product_model,productSpecification(item)].filter(Boolean).join(' / ') || '定制规格'}} · {{item.product_code}} · {{item.unit}}</small></div></template>
  </el-autocomplete><el-tooltip v-if="modelValue" :content="linked?'已关联产品档案；点击改为临时产品':'未关联产品档案，按临时产品报价'"><button v-if="linked" type="button" class="product-unlink" :disabled="disabled" :aria-label="label+'：解除产品档案关联'" @click="emit('unlink')"><el-icon aria-hidden="true"><Link/></el-icon></button><el-icon v-else class="product-link-indicator" aria-label="临时产品，未关联档案"><Warning/></el-icon></el-tooltip></div>
</template>

<style scoped>
.quotation-product-control { display:flex;align-items:center;gap:4px;min-width:0 }.el-autocomplete { flex:1;min-width:0;width:100% }.product-link-indicator { flex:0 0 14px;color:var(--muted);font-size:14px }button.product-unlink { display:inline-flex;align-items:center;justify-content:center;width:20px;height:26px;flex:0 0 20px;padding:0;border:0;border-radius:4px;background:transparent;color:var(--accent);cursor:pointer }button.product-unlink:hover:not(:disabled){background:var(--soft)}button.product-unlink:disabled{opacity:.45;cursor:not-allowed}
.product-suggestion { display: grid; padding-block: 4px; line-height: 1.5; }
.product-suggestion small { color: var(--muted); font-size: 12px; }
</style>
