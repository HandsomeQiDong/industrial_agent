<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { ArrowLeft, ArrowRight, FullScreen, Back } from '@element-plus/icons-vue'
import RequestState from '../RequestState.vue'
import '../../assets/styles/sales-workspace.css'

const props = defineProps({
  label: { type:String, required:true },
  selected: String,
  record: Boolean,
  rows: Array,
  idKey: { type:String, required:true },
  ready: Boolean,
  loading: Boolean,
  error: String,
  busy: Boolean
})
defineEmits(['select','retry'])
const index = computed(() => props.rows?.findIndex(row => row[props.idKey] === props.selected) ?? -1)
const list = ref(null)
const sheet = ref(null)
const maximized = ref(false)
let top = 0, left = 0, origin
function tableScroll() {
  return list.value?.querySelector('.crm-register .el-table__body-wrapper .el-scrollbar__wrap')
}
watch(() => props.selected, async (id, before) => {
  const area = list.value?.closest('.business-area')
  if (id && !before) {
    top = area?.scrollTop || 0
    left = tableScroll()?.scrollLeft || 0
    origin = list.value?.contains(document.activeElement) ? document.activeElement : null
  }
  if (!id) maximized.value = false
  await nextTick()
  // 等待隐藏的表格恢复尺寸，再设置横向滚动位置。
  if (!id) await new Promise(resolve => requestAnimationFrame(resolve))
  if (!list.value || props.selected !== id) return
  if (area) area.scrollTop = id ? 0 : top
  if (id) sheet.value?.focus({preventScroll:true})
  else {
    const scroll = tableScroll()
    if (scroll) scroll.scrollLeft = left
    const target = origin?.isConnected ? origin : list.value
    target?.focus({preventScroll:true})
  }
})
</script>

<template>
  <div ref="list" v-show="!selected" tabindex="-1" class="document-list"><slot /></div>
  <article v-if="selected" ref="sheet" class="crm-workspace document-sheet" tabindex="-1"
    :class="{'document-maximized':maximized}" :aria-label="label+'详情'">
    <nav class="document-nav" :aria-label="label+'浏览'">
      <el-button text :icon="Back" :disabled="busy" @click="$emit('select','')">返回列表</el-button>
      <h1>{{label}}</h1>
      <div v-if="index >= 0 && rows.length > 1" class="workspace-actions">
        <el-button text :icon="ArrowLeft" :disabled="busy || loading || !index" @click="$emit('select',rows[index-1][idKey])">{{record?'上一条':'上一单'}}</el-button>
        <span class="muted">本页 {{index+1}} / {{rows.length}}</span>
        <el-button text :disabled="busy || loading || index===rows.length-1" @click="$emit('select',rows[index+1][idKey])">{{record?'下一条':'下一单'}}<el-icon><ArrowRight /></el-icon></el-button>
      </div>
      <el-button text :icon="FullScreen" :aria-pressed="maximized" @click="maximized=!maximized">{{maximized?'还原':'最大化'}}</el-button>
    </nav>
    <section class="crm-detail document-body">
      <RequestState :loading="loading" :error="error" :has-data="ready" @retry="$emit('retry')">
        <slot v-if="ready" name="document" />
        <el-empty v-else :description="label+'不存在或已删除'" />
      </RequestState>
    </section>
  </article>
</template>

<style>
.document-list, .document-sheet { min-width:0; }
.document-list:focus, .document-sheet:focus { outline:none; }
.document-nav, .document-title { display:flex; align-items:center; flex-wrap:wrap; gap:var(--s2); margin-bottom:var(--s3); }
.document-nav { position:sticky; top:0; z-index:6; background:var(--canvas); padding-block:var(--s1); }
.document-nav h1 { font-size:var(--type-title); margin:0 auto 0 0; }
.document-nav .el-button + .el-button { margin-left:0; }
.document-title h2 { font-size:18px; margin:0; overflow-wrap:anywhere; }
.document-title .workspace-actions { margin-left:auto; }
.document-title .workspace-actions a { color:var(--accent); }
.document-body { container-type:inline-size; }
.document-title > .crm-secondary { overflow-wrap:anywhere; }
.document-group { padding-top:var(--s4); margin-top:var(--s4); border-top:1px solid var(--edge); }
.document-group > h3 { margin:0; font-size:var(--type-body,14px); }
.document-facts > div { min-width:0; }
.document-facts .wide { grid-column:1/-1; }
.document-body .document-facts:last-child { margin-bottom:0; }
.document-body .document-facts, .document-drawer .document-facts { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(220px,100%),1fr)); gap:var(--s3) var(--s5); margin:var(--s4) 0; }
.document-facts dt { color:var(--muted); font-size:var(--type-small); }
.document-facts dd { margin:var(--s1) 0 0; overflow-wrap:anywhere; white-space:pre-wrap; }
.document-body .el-table { width:100%; }
.platform:not(.agent-fullscreen):has(.document-maximized) > :is(div:first-child,.platform-footer),
.platform:not(.agent-fullscreen):has(.document-maximized) .platform-body > :not(.business-area),
.business-area:has(.document-maximized) > .business-path { display:none !important; }
@container (max-width:640px) {
  .document-nav { position:static; gap:var(--s1); }
  .document-nav .workspace-actions { order:1; width:100%; justify-content:center; }
  .document-title .workspace-actions { margin-left:0; width:100%; }
}
</style>
