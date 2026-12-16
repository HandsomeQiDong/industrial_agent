<script setup>
import { ref } from 'vue'
import axios from 'axios'
import { currentUser, roleNames } from '../stores/auth.js'
import { executionId } from '../utils/executionId.js'
import { useEditProtection } from '../composables/useEditProtection.js'
import EditorDraftNotice from './EditorDraftNotice.vue'
import '../assets/styles/sales-workspace.css'
const props=defineProps({record:Object}),emit=defineEmits(['close','saved'])
const form=ref({username:props.record?.username||'',display_name:props.record?.display_name||'',role:props.record?.role||'operator',reason:''}),requestId=ref(executionId()),password=ref(''),repeat=ref(''),busy=ref(false),error=ref('')
const guard=useEditProtection({key:'user:'+(props.record?.user_id||'new'),version:props.record?.version||'',busy,state:()=>({form:form.value,requestId:requestId.value}),transientState:()=>({password:password.value,repeat:repeat.value}),restore:s=>{if(s.form)form.value={...form.value,...s.form};requestId.value=s.requestId||requestId.value},close:()=>emit('close')})
async function save(){if(busy.value)return;if(!props.record&&password.value!==repeat.value){error.value='两次初始密码输入不一致';return}busy.value=true;error.value='';try{
 const values={display_name:form.value.display_name,role:form.value.role}
 const response=props.record?await axios.put('/api/users',{...values,user_id:props.record.user_id,version:props.record.version,reason:form.value.reason}):await axios.post('/api/users',{...values,user_id:requestId.value,username:form.value.username,password:password.value})
 password.value='';repeat.value='';guard.markSaved();emit('saved',response.data.user_id)
 }catch(cause){error.value=cause.response?.data?.error||'保存失败，输入已保留，请重试'}finally{busy.value=false}}
defineExpose({requestClose:guard.requestClose})
</script>
<template>
<el-dialog :model-value="true" :title="record?'编辑账号资料':'新增用户'" width="min(560px,94vw)" append-to-body
  :close-on-click-modal="false" :before-close="()=>guard.requestClose()">
<form class="crm-editor-dialog user-editor" @submit.prevent="save"><p class="user-form-intro">带 <span class="required-mark" aria-hidden="true">*</span> 为必填项。密码不保存到草稿，恢复后须重新输入。</p><EditorDraftNotice :guard="guard"/><fieldset :disabled="busy"><label><span>登录账号 <span v-if="!record" class="required-mark" aria-hidden="true">*</span></span><input v-model="form.username" :disabled="Boolean(record)" required minlength="3" maxlength="50" pattern="[A-Za-z0-9_.\-]{3,50}" autocomplete="off" aria-label="登录账号"/><small>{{record?'创建后固定，不能修改。':'3～50位字母、数字、点、下划线或短横线。'}}</small></label><label><span>姓名 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.display_name" required maxlength="100" autocomplete="off" aria-label="用户姓名"/></label><label><span>角色 <span v-if="record?.user_id!==currentUser?.user_id" class="required-mark" aria-hidden="true">*</span></span><select v-model="form.role" required :disabled="busy||record?.user_id===currentUser?.user_id" aria-label="用户角色"><option v-for="(label,key) in roleNames" :key="key" :value="key">{{label}}</option></select></label><p class="user-role-note">{{form.role==='admin'?'管理账号及企业配置，拥有内部业务维护权限。':form.role==='operator'?'可维护内部业务资料，不能管理账号或修改企业配置。':'仅查阅内部业务资料，不允许新增、修改、删除或报工。'}}</p><template v-if="!record"><label><span>初始密码 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="password" type="password" required minlength="10" maxlength="128" autocomplete="new-password" aria-label="初始密码"/></label><label><span>确认初始密码 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="repeat" type="password" required minlength="10" maxlength="128" autocomplete="new-password" aria-label="确认初始密码"/></label><p>首次登录必须修改密码。</p></template><label v-else><span>修改原因 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.reason" required maxlength="2000" aria-label="修改原因"/></label></fieldset><el-alert v-if="error" :title="error" type="error" :closable="false" role="alert"/><div class="user-form-actions"><el-button :disabled="busy" @click="guard.requestClose">取消</el-button><el-button type="primary" native-type="submit" :loading="busy">{{record?'保存更改':'创建用户'}}</el-button></div></form>
</el-dialog>
</template>
<style scoped>.user-editor{overflow:visible}.user-editor fieldset{grid-template-columns:1fr;gap:18px;border:0;padding:16px 0 20px}.user-form-intro,.user-editor small{color:var(--muted)}.user-role-note{padding:10px 12px;background:var(--canvas);color:var(--muted);font-size:12px;margin:0}.user-form-actions{display:flex;justify-content:flex-end;gap:8px;border-top:1px solid var(--edge);padding-top:16px}.user-form-actions .el-button+.el-button{margin:0}.user-editor .el-alert{margin:0 0 16px}.user-editor :deep(.editor-draft-notice),.user-editor :deep(.editor-draft-status){margin-inline:0}</style>
