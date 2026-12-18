<script setup>
import { computed, ref } from 'vue'
import DocumentDrawer from './DocumentDrawer.vue'
import { present, specText, technicalFields } from '../../utils/documentDetails.js'
const props = defineProps({ item:{type:Object,required:true}, note:String })
const open = ref(false)
const fields = computed(() => technicalFields(props.item))
const requirements = computed(() => props.item.technical_requirements || props.item.legacy_commercial?.技术要求)
const summary = computed(() => fields.value.map(f => f.label+' '+specText(f)).join(' · '))
const compact = computed(() => fields.value.length <= 2 && summary.value.length <= 36 &&
  !present(requirements.value) && !present(props.note))
</script>
<template>
  <span v-if="compact" class="crm-secondary">{{summary || '技术参数未填写'}}</span>
  <template v-else>
    <el-button link type="primary" @click.stop="open=true">查看规格{{fields.length?'（'+fields.length+'）':''}}</el-button>
    <DocumentDrawer :open="open" :title="item.product+' · 技术规格'" @close="open=false">
      <p v-if="item.product_model" class="muted">{{item.product_model}}</p>
      <dl class="spec-list">
        <div v-for="field in fields" :key="field.key"><dt>{{field.label}}</dt><dd>{{specText(field)}}</dd></div>
        <div v-if="present(requirements)"><dt>技术要求</dt><dd>{{requirements}}</dd></div>
        <div v-if="present(note)"><dt>明细说明</dt><dd>{{note}}</dd></div>
      </dl>
    </DocumentDrawer>
  </template>
</template>
<style scoped>
.spec-list > div { display:grid; grid-template-columns: minmax(90px, 34%) 1fr; gap:12px; border-bottom:1px solid var(--edge); padding-block:12px; }
.spec-list dt { color:var(--muted); }
.spec-list dd { margin:0; white-space:pre-wrap; overflow-wrap:anywhere; }
</style>
