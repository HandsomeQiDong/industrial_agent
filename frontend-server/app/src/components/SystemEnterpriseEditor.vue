<script setup>
import { reactive, ref, computed } from 'vue'
import axios from 'axios'
import { ElMessage } from 'element-plus'
import { applyBranding } from '../stores/platformSettings.js'
import { useEditProtection } from '../composables/useEditProtection.js'
const props=defineProps({record:{type:Object,required:true}})
const emit=defineEmits(['saved','reload'])
const form=reactive({company_name:props.record.company_name,short_name:props.record.short_name,platform_name:props.record.platform_name,reason:''})
const busy=ref(false),error=ref(''),logoAction=ref('keep'),logoData=ref(null),fileInput=ref(null),reading=ref(false)
const preview=computed(()=>logoAction.value==='remove'?null:logoData.value||props.record.logo_url)
const protection=useEditProtection({key:'enterprise-settings',version:props.record.version,state:()=>({...form}),restore:value=>Object.assign(form,value),busy:computed(()=>busy.value||reading.value),close:()=>{},transientState:()=>({action:logoAction.value,data:logoData.value})})
defineExpose({requestClose:protection.requestClose})
async function chooseLogo(event){
 const file=event.target.files?.[0];event.target.value='';if(!file)return
 if(file.type!=='image/png'||file.size>65536){error.value='请上传64KB以内的PNG图片，长边不超过512像素。';return}
 reading.value=true;error.value=''
 try{const value=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=reject;reader.readAsDataURL(file)});const image=new Image();image.src=value;await image.decode();if(image.naturalWidth>512||image.naturalHeight>512)throw Error('size');logoData.value=value;logoAction.value='replace'}
 catch{error.value='图片无法读取或尺寸过大，请重新导出512像素以内的PNG。'}finally{reading.value=false}
}
async function save(){
 if(busy.value||reading.value)return;busy.value=true;error.value=''
 try{const {data}=await axios.put('/api/settings',{...form,version:props.record.version,logo_action:logoAction.value,logo_data:logoData.value},{timeout:15000});protection.markSaved();applyBranding(data);ElMessage.success('企业信息已保存');emit('saved',data)}
 catch(cause){error.value=cause.response?.data?.error||'保存失败，输入已保留，请重试。'}finally{busy.value=false}
}
async function reload(){if(await protection.requestClose())emit('reload')}
</script>
<template><form class="settings-form" @submit.prevent="save"><div class="settings-section-heading"><div><h2>企业信息</h2><p>统一工作台与登录页标识。新建报价默认使用企业全称，已保存的业务快照保持原样。</p></div><el-button :disabled="busy||reading" @click="reload">重新载入</el-button></div>
<div v-if="protection.draft.value" class="settings-notice"><span>{{protection.stale.value?'草稿基于旧版本，不能恢复，请重新核对。':'此标签页有未保存的文字草稿；图片需重新选择。'}}</span><el-button v-if="!protection.stale.value" link type="primary" @click="protection.restoreDraft">恢复草稿</el-button><el-button link @click="protection.discardDraft">丢弃草稿</el-button></div>
<fieldset :disabled="busy||reading"><label for="company-name"><span>企业全称 <b class="required-mark">*</b></span><el-input id="company-name" v-model="form.company_name" required maxlength="200" show-word-limit/></label><label for="company-short">企业简称<el-input id="company-short" v-model="form.short_name" maxlength="40" placeholder="可选，用于窄屏顶栏"/></label><label for="platform-name"><span>平台名称 <b class="required-mark">*</b></span><el-input id="platform-name" v-model="form.platform_name" required maxlength="100"/></label>
<div class="settings-logo-field"><span>企业标识</span><div class="settings-logo"><img v-if="preview" :src="preview" alt="企业标识预览"/><span v-else class="settings-muted">使用平台默认图标</span><input ref="fileInput" type="file" accept="image/png" aria-label="选择企业标识" hidden @change="chooseLogo"/><el-button :disabled="reading" @click="fileInput.click()">{{reading?'读取中…':'上传 PNG'}}</el-button><el-button v-if="preview" text @click="logoAction='remove';logoData=null">移除</el-button><el-button v-if="logoAction!=='keep'" text @click="logoAction='keep';logoData=null">撤销标识修改</el-button></div><small>64KB以内，长边不超过512像素。支持透明背景。</small></div>
<label class="settings-wide" for="settings-reason"><span>变更说明 <b class="required-mark">*</b></span><el-input id="settings-reason" v-model="form.reason" type="textarea" :rows="3" required maxlength="2000" show-word-limit placeholder="说明本次调整的原因，供管理员追溯"/></label></fieldset>
<p v-if="error" role="alert" class="settings-error">{{error}}</p><footer class="settings-form-footer"><span class="settings-muted">{{protection.dirty.value?'修改尚未保存'+(protection.stored.value?' · 文字草稿已保存在本标签页':''):'带 * 的项目为必填项'}}</span><el-button type="primary" native-type="submit" :disabled="!protection.dirty.value||reading" :loading="busy">保存企业信息</el-button></footer></form></template>
