<script setup>
import { ref } from 'vue'
import axios from 'axios'
import EditorDraftNotice from './EditorDraftNotice.vue'
import { useEditProtection } from '../composables/useEditProtection.js'
import '../assets/styles/sales-workspace.css'
const props = defineProps({ orderId: String, kind: String, record: Object })
const emit = defineEmits(['close','saved'])
function newId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 15) | 64
  bytes[8] = (bytes[8] & 63) | 128
  const hex = Array.from(bytes, b => b.toString(16).padStart(2,'0')).join('')
  return [hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20)].join('-')
}
function localTime(value) {
  return value ? new Date(new Date(value).getTime()+8*3600000).toISOString().slice(0,16) : ''
}
const milestone = props.kind === 'milestones'
const form = ref(milestone ? {
  status:props.record.status, planned_date:props.record.planned_date || '', actual_date:props.record.actual_date || '',
  remark:props.record.remark,
} : {
  followup_id:props.record?.followup_id || newId(), content:props.record?.content || '', issue:props.record?.issue || '',
  owner_name:props.record?.owner_name || '', next_step:props.record?.next_step || '',
  next_followup_at:localTime(props.record?.next_followup_at), status:props.record?.status || '待跟进',
})
const busy = ref(false)
const error = ref('')
const guard = useEditProtection({ key: 'activity:' + props.orderId + ':' + props.kind + ':' + (props.record?.milestone_id || props.record?.followup_id || 'new'), version: props.record?.version || '',
  state: () => form.value, restore: saved => { form.value = { ...form.value, ...saved } }, busy, close: () => emit('close') })
async function save() {
  if(busy.value) return
  busy.value=true
  error.value=''
  const body = {...form.value, order_id:props.orderId}
  if(props.record) body.version=props.record.version
  if(milestone) {
    body.milestone_id=props.record.milestone_id
    body.planned_date=body.planned_date || null
    body.actual_date=body.status==='已完成' ? body.actual_date || null : null
  } else {
    body.next_followup_at=body.next_followup_at ? body.next_followup_at+':00+08:00' : null
  }
  try {
    await axios({url:'/api/orders/'+props.kind, method:props.record ? 'put' : 'post',data:body})
    guard.markSaved()
    emit('saved')
  } catch(cause) {error.value=cause.response?.data?.error || '保存失败，请重试'}
  finally {busy.value=false}
}
</script>
<template>
  <el-dialog append-to-body class="crm-editor-dialog activity-editor-dialog" :model-value="true" :title="milestone ? '更新履约节点 · '+record.stage_name : record ? '编辑跟进记录' : '新增跟进记录'"
    width="min(800px,95vw)" top="6vh" :before-close="guard.requestClose">
    <form class="activity-form" @submit.prevent="save">
      <EditorDraftNotice :guard="guard" />
      <p class="crm-form-intro">订单 {{orderId}}<span v-if="!milestone">，带 <span class="required-mark" aria-hidden="true">*</span> 为必填项</span>。</p>
      <div class="sales-form-scroll"><fieldset :disabled="busy"><legend>{{milestone ? '履约节点' : '客户跟进'}}</legend>
      <template v-if="milestone">
        <label>节点状态<select v-model="form.status" aria-label="节点状态"><option v-for="s in ['未开始','进行中','已完成','不适用']" :key="s">{{s}}</option></select></label>
        <label>计划完成日期<input v-model="form.planned_date" type="date" /></label>
        <label v-if="form.status==='已完成'"><span>实际完成日期 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.actual_date" type="date" required /></label>
        <label class="wide">节点说明<textarea v-model="form.remark" rows="3" /></label>
      </template>
      <template v-else>
        <label class="wide"><span>跟进内容 <span class="required-mark" aria-hidden="true">*</span></span><textarea v-model="form.content" rows="3" maxlength="10000" required aria-label="跟进内容" /></label>
        <label class="wide">当前问题<textarea v-model="form.issue" rows="2" maxlength="10000" /></label>
        <label>处理负责人<input v-model="form.owner_name" maxlength="100" /></label>
        <label>下一步措施<textarea v-model="form.next_step" rows="2" maxlength="10000" /></label>
        <label>下次跟进时间（北京时间）<input v-model="form.next_followup_at" type="datetime-local" /></label>
        <label>跟进状态<select v-model="form.status" aria-label="跟进状态"><option>待跟进</option><option>已完成</option></select></label>
      </template>
      </fieldset></div>
      <el-alert v-if="error" :title="error" type="error" :closable="false" role="alert" />
      <div class="sales-editor-actions"><el-button :disabled="busy" @click="guard.requestClose">取消</el-button><el-button type="primary" native-type="submit" :loading="busy">保存记录</el-button></div>
    </form>
  </el-dialog>
</template>
