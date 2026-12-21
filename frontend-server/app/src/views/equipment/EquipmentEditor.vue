<script setup>
import { executionId } from '../../utils/executionId.js'
import { computed, ref, watch } from 'vue'
import axios from 'axios'
import { useEditProtection } from '../../composables/useEditProtection.js'
import EditorDraftNotice from '../../components/EditorDraftNotice.vue'
import AutoNumberField from '../../components/AutoNumberField.vue'
import ProductAttributes from '../../components/ProductAttributes.vue'
const props = defineProps({ equipment: Object, options: Object })
const emit = defineEmits(['close', 'saved'])
const clone = value => JSON.parse(JSON.stringify(value))
const profileDefaults = {model:'',manufacturer:'',serial_number:'',ownership:'自有',asset_code:'',installed_at:'',purpose:'',manufactured_on:null,arrived_on:null,accepted_on:null,commissioned_on:null,warranty_until:null,legacy_tag:'',source_name:'',external_id:'',remark:'',capabilities:[]}
const defaults = {request_id:executionId(),name:'',category_id:'',location_id:'',department:'',owner_id:null,parent_id:null,criticality:'一般',attributes:{},profile:profileDefaults}
const form = ref(Object.fromEntries(Object.keys(defaults).map(key=>[key,clone(props.equipment?.[key]??defaults[key])])))
form.value.profile={...profileDefaults,...form.value.profile}
const reason=ref(''),busy=ref(false),error=ref(''),formElement=ref(null)
const schema = computed(()=>props.equipment?.category_id===form.value.category_id?props.equipment.attribute_schema:props.options.categories.find(c=>c.category_id===form.value.category_id)?.attribute_schema||[])
const editing=Boolean(props.equipment)
const guard=useEditProtection({key:'equipment:'+(props.equipment?.equipment_id||'new'),version:props.equipment?.version||'',state:()=>({form:form.value,reason:reason.value}),restore:saved=>{form.value=saved.form;reason.value=saved.reason},busy,close:()=>emit('close')})
watch(()=>form.value.category_id,(value,old)=>{if(old&&value!==old)error.value='分类已改变，原有参数值保留；投用前请核对新分类参数。'})
const dates=[['manufactured_on','出厂日期'],['arrived_on','到厂日期'],['accepted_on','验收日期'],['commissioned_on','投用日期'],['warranty_until','质保截止日期']]
async function save(){
 if(busy.value||!formElement.value.reportValidity())return
 busy.value=true;error.value=''
 try{
  const payload=clone(form.value)
  for(const [key] of dates)payload.profile[key] ||= null
  payload.owner_id ||= null;payload.parent_id ||= null
  const {data}=await axios.post('/api/equipment',{action:editing?'edit':'create',identifier:props.equipment?.equipment_id||null,version:props.equipment?.version||null,reason:editing?reason.value:'登记设备档案',payload})
  guard.markSaved();emit('saved',data.identifier)
 }catch(e){error.value=e.response?.data?.error||'保存失败，输入已保留，请重试'}finally{busy.value=false}
}
</script>
<template>
<el-dialog :model-value="true" :title="editing?'编辑设备档案':'新增设备'" width="min(1000px, 96vw)" class="crm-editor-dialog equipment-editor" :before-close="guard.requestClose" :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy">
<EditorDraftNotice :guard="guard"/>
<form ref="formElement" @submit.prevent="save"><div class="sales-form-scroll">
<fieldset :disabled="busy"><legend>设备身份与责任</legend>
<p v-if="!editing && (!options.locations.some(l=>l.effective_active)||!options.categories.some(c=>c.is_active))" class="wide" role="alert">请先由管理员在「系统配置 → 基础数据」中启用设备分类和生产位置。</p>
<AutoNumberField label="设备编码" :value="equipment?.equipment_code" placeholder="保存后系统分配"/>
<label><span>设备名称 <span class="required-mark">*</span></span><input v-model.trim="form.name" aria-label="设备名称" required maxlength="100"/></label>
<label><span>设备分类 <span class="required-mark">*</span></span><select v-model="form.category_id" aria-label="设备分类" required :disabled="editing&&equipment.management_status!=='草稿'"><option value="">请选择分类</option><option v-for="c in options.categories" :key="c.category_id" :value="c.category_id" :disabled="!c.is_active">{{c.name}}{{c.is_active?'':'（已停用）'}}</option></select></label>
<label><span>生产位置 <span class="required-mark">*</span></span><select v-model="form.location_id" aria-label="生产位置" required :disabled="editing"><option value="">请选择位置</option><option v-for="l in options.locations" :key="l.location_id" :value="l.location_id" :disabled="!l.effective_active">{{l.path}}{{l.effective_active?'':'（已停用）'}}</option></select></label>
<label><span>责任部门 <span class="required-mark">*</span></span><input v-model.trim="form.department" aria-label="责任部门" list="equipment-depts" required maxlength="100" :readonly="editing" :class="{'system-number':editing}"/></label>
<datalist id="equipment-depts"><option v-for="d in options.departments" :key="d" :value="d"/></datalist><label>负责人<select v-model="form.owner_id" aria-label="负责人" :disabled="editing"><option :value="null">未分配</option><option v-for="u in options.owners" :key="u.user_id" :value="u.user_id" :disabled="!u.is_active">{{u.display_name||u.username}}{{u.is_active?'':'（已停用）'}}</option></select></label>
<label>关键等级<select v-model="form.criticality" aria-label="关键等级"><option>一般</option><option>重要</option><option>关键</option></select></label>
<label v-if="editing">父设备<select v-model="form.parent_id" aria-label="父设备"><option :value="null">独立设备</option><option v-for="e in options.equipment.filter(e=>e.equipment_id!==equipment?.equipment_id)" :key="e.equipment_id" :value="e.equipment_id" :disabled="e.management_status==='已报废'">{{e.equipment_code}} · {{e.name}}</option></select></label>
<p v-if="editing" class="wide equipment-note">位置、责任部门和负责人通过详情中的“变更归属”维护，并保留变更履历。</p>
</fieldset>
<fieldset :disabled="busy"><legend>技术与生命周期</legend>
<label v-for="[key,label] in [['model','规格型号'],['manufacturer','制造商'],['serial_number','出厂编号'],['installed_at','安装位置']]" :key="key">{{label}}<input v-model.trim="form.profile[key]" :aria-label="label" :maxlength="key==='installed_at'?200:100"/></label>
<label v-if="editing">财务资产编码<input v-model.trim="form.profile.asset_code" maxlength="100"/></label><label v-if="editing">取得方式<select v-model="form.profile.ownership" aria-label="取得方式"><option>自有</option><option>租赁</option><option>借用</option></select></label>
<label v-for="[key,label] in (editing?dates:dates.slice(3,4))" :key="key">{{label}}<input v-model="form.profile[key]" :aria-label="label" type="date"/></label>
<label v-if="editing" class="wide">设备用途<textarea v-model="form.profile.purpose" aria-label="设备用途" rows="2" maxlength="2000"/></label>
<ProductAttributes v-if="editing" class="wide" v-model="form.attributes" :schema="schema" :validate-required="equipment?.management_status==='在用'"/>
<p v-if="editing" class="wide equipment-note">分类参数随档案冻结保存；分类模板后续调整不会覆盖已有设备。更换分类后，原参数值继续保留。</p>
</fieldset>
<fieldset v-if="editing" :disabled="busy"><legend>生产能力</legend>
<div class="wide equipment-capabilities" v-for="(c,index) in form.profile.capabilities" :key="index">
<label>支持工序<input v-model.trim="c.process" :aria-label="'支持工序'+(index+1)" required maxlength="100"/></label><label>加工范围<input v-model.trim="c.scope" aria-label="加工范围" maxlength="500"/></label><label>适配工装<input v-model.trim="c.tooling" aria-label="适配工装" maxlength="500"/></label><label>能力限制<input v-model.trim="c.restriction" aria-label="能力限制" maxlength="500"/></label><el-button text type="danger" @click="form.profile.capabilities.splice(index,1)">移除能力</el-button>
</div>
<el-button class="wide" :disabled="form.profile.capabilities.length>=50" @click="form.profile.capabilities.push({process:'',scope:'',tooling:'',restriction:''})">添加工序能力</el-button>
<p class="wide equipment-note">节拍由产品、工序、设备及工装共同确定，此处维护设备支持范围。</p>
</fieldset>
<fieldset :disabled="busy"><legend>{{editing?"接入标识与补充说明":"补充说明"}}</legend><template v-if="editing">
<label v-for="[key,label] in [['source_name','数据源名称'],['external_id','外部设备标识'],['legacy_tag','专业诊断位号']]" :key="key">{{label}}<input v-model.trim="form.profile[key]" :aria-label="label" maxlength="100"/></label>
<p class="wide equipment-note">登记接入标识不会自动建立通信或生成健康评估。</p>
</template><label class="wide">备注<textarea v-model="form.profile.remark" aria-label="设备备注" rows="2" maxlength="10000"/></label>
<label v-if="editing" class="wide"><span>修改原因 <span class="required-mark">*</span></span><textarea v-model.trim="reason" aria-label="修改原因" required rows="2" maxlength="2000"/></label>
</fieldset></div>
<el-alert v-if="error" :title="error" type="error" :closable="false" role="alert"/>
<div class="sales-editor-actions"><el-button :disabled="busy" @click="guard.requestClose">取消</el-button><el-button type="primary" native-type="submit" :loading="busy">{{editing?'保存修改':'保存草稿'}}</el-button></div>
</form></el-dialog>
</template>
<style scoped>
.equipment-note{margin:0;color:var(--muted);font-size:12px;line-height:1.7}.equipment-capabilities{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;border-bottom:1px solid var(--edge);padding-bottom:12px}.equipment-capabilities label{min-width:0}@media(max-width:600px){.equipment-capabilities{grid-template-columns:1fr}}
</style>
