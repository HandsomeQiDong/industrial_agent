<script setup>
import { ref } from 'vue'
import axios from 'axios'
import { useEditProtection } from '../../composables/useEditProtection.js'
const props=defineProps({options:Object})
const emit=defineEmits(['close','saved'])
const tab=ref('category'),selected=ref(''),busy=ref(false),error=ref(''),reason=ref(''),formElement=ref(null)
const empty=()=>({name:'',is_active:true,attribute_schema:[],parent_id:null,kind:'工厂',workshop_id:''})
const form=ref(empty())
const guard=useEditProtection({key:'equipment-config',state:()=>({form:form.value,reason:reason.value}),restore:()=>{},busy,close:()=>emit('close'),persistDraft:false})
function reset(kind){tab.value=kind;selected.value='';form.value=empty();reason.value='';error.value='';guard.markSaved()}
async function switchTab(kind){if(guard.dirty.value){try{const {ElMessageBox}=await import('element-plus');await ElMessageBox.confirm('切换会放弃未保存的配置。','放弃当前配置？',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'})}catch{return}}reset(kind)}
async function load(id){if(guard.dirty.value){try{const {ElMessageBox}=await import('element-plus');await ElMessageBox.confirm('切换会放弃未保存的配置。','放弃当前配置？',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'})}catch{return}}selected.value=id;const row=props.options[tab.value==='category'?'categories':'locations'].find(r=>(r.category_id||r.location_id)===id);form.value={...empty(),...JSON.parse(JSON.stringify(row||{}))};reason.value='';error.value='';guard.markSaved()}
async function save(){if(busy.value||!formElement.value.reportValidity())return;busy.value=true;error.value='';try{const payload=tab.value==='category'?{name:form.value.name,is_active:form.value.is_active,attribute_schema:form.value.attribute_schema}:{name:form.value.name,is_active:form.value.is_active,parent_id:form.value.parent_id||null,kind:form.value.kind,workshop_id:form.value.kind==='车间'&& !selected.value ? form.value.workshop_id||null : null};await axios.post('/api/equipment',{action:tab.value,identifier:selected.value||null,version:form.value.version||null,reason:reason.value,payload});guard.markSaved();emit('saved');emit('close')}catch(e){error.value=e.response?.data?.error||'配置保存失败，请重试'}finally{busy.value=false}}
function useWorkshop(){
  const workshop = props.options.workshops.find(w=>w.unit_id===form.value.workshop_id)
  if(!workshop)return
  form.value.name=workshop.name
  form.value.kind='车间'
  const factories=props.options.locations.filter(r=>r.effective_active&&r.kind==='工厂')
  if(factories.length===1&&!form.value.parent_id)form.value.parent_id=factories[0].location_id
}
</script>
<template><el-dialog :model-value="true" title="设备分类与生产位置" width="min(900px,96vw)" class="crm-editor-dialog" :before-close="guard.requestClose" :close-on-click-modal="false" :show-close="!busy">
<div class="equipment-config-tabs"><el-button :type="tab==='category'?'primary':'default'" :disabled="busy" @click="switchTab('category')">设备分类与参数</el-button><el-button :type="tab==='location'?'primary':'default'" :disabled="busy" @click="switchTab('location')">生产位置</el-button></div>
<form ref="formElement" @submit.prevent="save"><div class="sales-form-scroll"><fieldset :disabled="busy"><legend>{{tab==='category'?'分类配置':'位置配置'}}</legend>
<label class="wide">选择配置<select :value="selected" aria-label="选择配置" @change="load($event.target.value)"><option value="">新增{{tab==='category'?'分类':'位置'}}</option><option v-for="r in options[tab==='category'?'categories':'locations']" :key="r.category_id||r.location_id" :value="r.category_id||r.location_id">{{r.path||r.name}}{{r.is_active?'':'（已停用）'}}</option></select></label>
<label><span>名称 <span class="required-mark">*</span></span><input v-model.trim="form.name" aria-label="配置名称" maxlength="100" required/></label><label>状态<select v-model="form.is_active" aria-label="配置状态"><option :value="true">启用</option><option :value="false">停用</option></select></label>
<template v-if="tab==='location'"><label v-if="!selected" class="wide">引用组织架构中的车间
<select v-model="form.workshop_id" aria-label="引用车间" @change="useWorkshop">
<option value="">独立维护生产位置</option>
<option v-for="w in options.workshops" :key="w.unit_id" :value="w.unit_id">{{w.parent_name}} / {{w.name}}</option>
</select></label><label>位置类型<select v-model="form.kind" :disabled="Boolean(form.workshop_id)" aria-label="位置类型"><option>工厂</option><option>车间</option><option>产线/工作中心</option><option>工位</option></select></label><label>父位置<select v-model="form.parent_id" aria-label="父位置" :required="form.kind!=='工厂'"><option :value="null">根位置</option><option v-for="r in options.locations.filter(r=>r.location_id!==selected)" :key="r.location_id" :value="r.location_id" :disabled="!r.effective_active">{{r.path}}</option></select><small v-if="form.kind!=='工厂'&&!form.parent_id">请选择上级位置。首次配置请先新建工厂。</small></label></template>
<template v-else><p class="wide equipment-config-note">参数键使用小写字母、数字和下划线。必填项在设备投用前校验；已有设备保留原模板。</p>
<div v-for="(p,index) in form.attribute_schema" :key="index" class="wide equipment-parameter"><label>参数键<input v-model.trim="p.key" :aria-label="'参数键'+(index+1)" pattern="[a-z][a-z0-9_]{0,39}" maxlength="40" required/></label><label>参数名称<input v-model.trim="p.label" :aria-label="'参数名称'+(index+1)" required maxlength="100"/></label><label>类型<select v-model="p.type" aria-label="参数类型"><option value="text">文本</option><option value="number">数值</option></select></label><label>单位<input v-model.trim="p.unit" aria-label="参数单位" maxlength="20"/></label><label>投用必填<select v-model="p.required" aria-label="投用必填"><option :value="false">否</option><option :value="true">是</option></select></label><el-button text type="danger" @click="form.attribute_schema.splice(index,1)">移除</el-button></div>
<el-button class="wide" :disabled="form.attribute_schema.length>=40" @click="form.attribute_schema.push({key:'',label:'',type:'text',unit:'',required:false})">添加参数</el-button></template>
<label class="wide"><span>操作原因 <span class="required-mark">*</span></span><textarea v-model.trim="reason" aria-label="配置操作原因" required maxlength="2000" rows="2"/></label>
</fieldset></div><el-alert v-if="error" :title="error" type="error" :closable="false" role="alert"/><div class="sales-editor-actions"><el-button :disabled="busy" @click="guard.requestClose">取消</el-button><el-button type="primary" :loading="busy" native-type="submit">保存配置</el-button></div></form>
</el-dialog></template>
<style scoped>.equipment-config-tabs{display:flex;gap:8px;padding:0 28px 16px}.equipment-config-note{color:var(--muted);font-size:12px}.equipment-parameter{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;padding-bottom:12px;border-bottom:1px solid var(--edge)}@media(max-width:600px){.equipment-parameter{grid-template-columns:1fr 1fr}}</style>
