<script setup>
import { computed, reactive, ref } from 'vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useEditProtection } from '../composables/useEditProtection.js'
import { normalizeDshAddress, resolveDshAddress } from '../config/dshAddress.js'
import { activeDshUrl, desiredDsh, dshConnection, dshAddressPending, stageDshSettings, applyDshAddress } from '../stores/dshConnection.js'

const props=defineProps({record:{type:Object,required:true}})
const emit=defineEmits(['saved','reload'])
const form=reactive({dsh_web_url:props.record.dsh_web_url||'',reason:''})
const busy=ref(false),error=ref('')
const preview=computed(()=>resolveDshAddress(form.dsh_web_url.trim(),import.meta.env.VITE_DSH_WEB_URL,location.href))
const protection=useEditProtection({key:'dsh-connection',version:props.record.version,state:()=>({...form}),restore:value=>Object.assign(form,value),busy,close:()=>{}})
defineExpose({requestClose:protection.requestClose})
async function confirmApply(address){
  if(address===activeDshUrl.value)return true
  try{await ElMessageBox.confirm('应用新地址会重新载入 DSH，可能中断当前操作。目标服务仍需使用 DSH 原生认证登录。','切换 DSH 服务？',{confirmButtonText:'应用新地址',cancelButtonText:'继续使用当前地址',type:'warning'});return true}catch{return false}
}
async function applySaved(){
  if(!await confirmApply(desiredDsh.value.url))return
  try{applyDshAddress();ElMessage.success('已应用保存的 DSH 地址')}catch(cause){error.value=cause.message}
}
async function save(){
  if(busy.value)return
  error.value=''
  let value=null
  try{if(form.dsh_web_url.trim())value=normalizeDshAddress(form.dsh_web_url.trim())}catch(cause){error.value=cause.message;return}
  if(preview.value.error){error.value=preview.value.error;return}
  if(!await confirmApply(preview.value.url))return
  busy.value=true
  try{
    const {data}=await axios.put('/api/settings/dsh',{dsh_web_url:value,reason:form.reason,version:props.record.version},{timeout:15000})
    stageDshSettings(data);applyDshAddress();protection.markSaved();ElMessage.success('DSH 地址已保存并应用');emit('saved',data)
  }catch(cause){error.value=cause.response?.data?.error||'保存失败，输入和当前工作区地址已保留，请重试。'}finally{busy.value=false}
}
async function reload(){if(await protection.requestClose())emit('reload')}
</script>
<template><form class="settings-form dsh-connection-form" @submit.prevent="save">
  <div class="settings-section-heading"><div><h2>DSH 服务地址</h2><p>设置所有管理员共享的 DSH 入口。保存后应用到当前工作区，无需重启前端。</p></div><el-button :disabled="busy" @click="reload">重新载入</el-button></div>
  <div v-if="protection.draft.value" class="settings-notice"><p>{{protection.stale.value?'草稿基于旧版本，请重新核对。':'有未保存的地址草稿，可恢复后核对。'}}</p><el-button v-if="!protection.stale.value" link type="primary" @click="protection.restoreDraft">恢复草稿</el-button><el-button link @click="protection.discardDraft">丢弃草稿</el-button></div>
  <dl class="settings-rules dsh-current-address"><dt>当前工作区地址</dt><dd>{{activeDshUrl||'等待载入'}}<small>这是当前 iframe 采用的地址；入口配置不代表服务已连通。</small></dd><dt>保存的配置来源</dt><dd>{{desiredDsh.source}}<template v-if="dshAddressPending"><p>有新地址等待应用：{{desiredDsh.url}}</p><el-button :disabled="Boolean(desiredDsh.error)||busy" @click="applySaved">应用已保存地址</el-button></template></dd></dl>
  <fieldset :disabled="busy"><label class="settings-wide" for="dsh-service-url">DSH Web 地址<el-input id="dsh-service-url" v-model="form.dsh_web_url" maxlength="2000" placeholder="例如 http://47.102.49.127:3080/" clearable/><small>填写浏览器可访问的完整 http 或 https 地址，不含账号、密码或令牌。留空使用部署环境地址；环境未设置时，自动使用当前访问主机的3080端口。</small></label>
  <p class="settings-wide settings-muted dsh-address-preview">应用后地址：{{preview.url||'地址无效'}}</p>
  <p v-if="preview.loopback" class="settings-wide settings-notice">此地址指向每位访问者自己电脑的 DSH。要访问 ECS 上的服务，请填写 ECS 公网地址或域名。</p>
  <p v-if="preview.error" class="settings-wide settings-error" role="alert">{{preview.error}}</p>
  <label class="settings-wide" for="dsh-change-reason"><span>变更说明 <b class="required-mark">*</b></span><el-input id="dsh-change-reason" v-model="form.reason" type="textarea" :rows="2" maxlength="2000" required placeholder="说明本次地址调整的原因"/></label></fieldset>
  <p v-if="error" class="settings-error" role="alert">{{error}}</p>
  <p v-if="dshConnection.error" class="settings-error" role="alert">{{dshConnection.error}}</p>
  <footer class="settings-form-footer"><small>地址优先级：系统配置 → 部署环境 → 当前访问主机。更换服务可能需要重新登录 DSH。</small><el-button type="primary" native-type="submit" :disabled="!protection.dirty.value||Boolean(preview.error)" :loading="busy">保存并应用</el-button></footer>
</form></template>
