<script setup>
import { computed } from 'vue'
import ProductAttributes from './ProductAttributes.vue'
const props = defineProps({ item: { type: Object, required: true } })
const schema = computed(() => props.item.product_snapshot?.attribute_schema || [])
const values = computed(() => props.item.product_snapshot?.attributes || {})
const filled = key => values.value[key] !== null && values.value[key] !== undefined && values.value[key] !== ''
const filledSchema = computed(() => schema.value.filter(field => filled(field.key)))
const emptySchema = computed(() => schema.value.filter(field => !filled(field.key)))
const legacy = computed(() => [props.item.dn, props.item.pressure, props.item.material, props.item.connection, props.item.actuator].filter(Boolean).join(' / '))
</script>
<template>
  <div class="quote-technical">
    <ProductAttributes v-if="filledSchema.length" :schema="filledSchema" :model-value="values" readonly />
    <p v-else class="muted">{{schema.length ? '未填写技术参数。' : legacy || '未填写技术规格。'}}</p>
    <details v-if="emptySchema.length"><summary>查看未填写字段（{{emptySchema.length}}）</summary>
      <ProductAttributes :schema="emptySchema" :model-value="values" readonly />
    </details>
    <p v-if="item.technical_requirements" class="technical-note"><span class="muted">本次技术要求</span>{{item.technical_requirements}}</p>
  </div>
</template>
<style scoped>
.quote-technical { padding:var(--s3) var(--s4); background:var(--canvas); }
.quote-technical p { margin:0; }
.quote-technical details { margin-top:var(--s2); }
.quote-technical summary { width:fit-content; cursor:pointer; color:var(--muted); font-size:var(--type-small); padding-block:var(--s1); }
.quote-technical :deep(.product-attributes) { grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr)); gap:var(--s2) var(--s5); padding-block:var(--s2); }
.quote-technical :deep(.product-attributes label) { display:grid; grid-template-columns:minmax(100px,.8fr) minmax(0,1fr); align-items:baseline; gap:var(--s2); }
.quote-technical :deep(.product-attributes label > span:first-child) { color:var(--muted); }
.technical-note { display:grid; gap:var(--s1); white-space:pre-wrap; overflow-wrap:anywhere; padding-top:var(--s2); }
</style>
