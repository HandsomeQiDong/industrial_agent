<script setup>
import { ref } from 'vue'
import axios from 'axios'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { currentUser, clearSession, logout } from '../stores/auth.js'
import { useWorkspace } from '../stores/workspace.js'
import { useEditProtection, confirmPendingEdits } from '../composables/useEditProtection.js'
import '../assets/styles/sales-workspace.css'
const router=useRouter(),currentPassword=ref(''),password=ref(''),repeat=ref(''),busy=ref(false),error=ref('')
useWorkspace()
const guard=useEditProtection({key:'own-password',state:()=>({}),restore:()=>{},transientState:()=>({current:currentPassword.value,password:password.value,repeat:repeat.value}),persistDraft:false,busy,close:()=>router.push('/')})
async function save(){
 if(busy.value)return
 if(password.value!==repeat.value){error.value='两次新密码输入不一致';return}
 busy.value=true;error.value=''
 try{await axios.post('/api/auth/password',{current_password:currentPassword.value,new_password:password.value});currentPassword.value='';password.value='';repeat.value='';guard.markSaved();busy.value=false;clearSession();ElMessage.success('密码已修改，请使用新密码重新登录');await router.replace({name:'login'})}
 catch(cause){error.value=cause.response?.data?.error||'修改失败，输入已保留，请重试';if(cause.response?.status===401){ElMessage.error(error.value);currentPassword.value='';password.value='';repeat.value='';guard.markSaved();busy.value=false;clearSession();await router.replace({name:'login'})}}finally{busy.value=false}
}
async function signOut(){if(busy.value)return;await guard.requestClose()}
async function exit(){if(busy.value||!await confirmPendingEdits())return;try{await logout();currentPassword.value='';password.value='';repeat.value='';guard.markSaved();await router.replace({name:'login'})}catch(cause){error.value=cause.response?.data?.error||'退出失败，请重试'}}
</script>
<template><main class="password-page"><section class="crm-editor-dialog password-editor"><h1>修改登录密码</h1><p>{{currentUser?.display_name||currentUser?.username}} · {{currentUser?.username}}</p><p v-if="currentUser?.must_change_password">首次登录或密码已被重置，请先修改密码再进入工作台。</p><p>带 <span class="required-mark" aria-hidden="true">*</span> 为必填项。密码不保存到浏览器草稿。</p><form @submit.prevent="save"><fieldset :disabled="busy"><label><span>当前密码 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="currentPassword" type="password" required maxlength="1024" autocomplete="current-password" aria-label="当前密码"/></label><label><span>新密码 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="password" type="password" required minlength="10" maxlength="128" autocomplete="new-password" aria-label="新密码"/><small>10～128 位，不能与当前密码相同。</small></label><label><span>确认新密码 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="repeat" type="password" required minlength="10" maxlength="128" autocomplete="new-password" aria-label="确认新密码"/></label></fieldset><el-alert v-if="error" :title="error" type="error" :closable="false" role="alert"/><div class="password-actions"><el-button v-if="!currentUser?.must_change_password" :disabled="busy" @click="signOut">返回工作台</el-button><el-button :disabled="busy" @click="exit">退出登录</el-button><el-button native-type="submit" type="primary" :loading="busy">修改并重新登录</el-button></div></form></section></main></template>
<style scoped>.password-page{min-height:100dvh;display:grid;align-items:center;padding:24px;background:var(--canvas)}.password-editor{width:min(460px,100%);margin:auto;padding:24px;background:var(--surface);border:1px solid var(--edge)}.password-editor h1{margin-bottom:12px}.password-editor p,.password-editor small{color:var(--muted)}.password-editor fieldset{grid-template-columns:1fr;padding-bottom:20px}.password-editor .el-alert{margin:0 0 16px}.password-actions{display:flex;justify-content:flex-end;flex-wrap:wrap;gap:8px}.password-actions .el-button+.el-button{margin:0}</style>
