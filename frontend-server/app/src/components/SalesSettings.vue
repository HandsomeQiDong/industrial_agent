<script setup>
import {ref} from 'vue'
import {ElMessageBox} from 'element-plus'
import {useSalesFlow} from '../composables/useSalesFlow.js'
const emit=defineEmits(['close'])
const {data,error,busy,write}=useSalesFlow('settings',()=>({}))
const jobs={sales:'销售',manager:'销售主管',finance:'财务',planner:'计划员'}
const member=ref({})
async function assign(){
 if(!await ElMessageBox.confirm('岗位会限制该账号的业务入口与操作范围。销售和主管仅可访问本团队账号负责的客户及其单据。请先核对客户负责人。','确认分配岗位').catch(()=>false))return
 if(await write('assign',member.value,'已分配，请提醒该账号刷新页面'))member.value={}
}
async function save(){if(await write('config',data.value,'规则已更新'))emit('close')}
</script>
<template>
<el-dialog title="销售规则" :model-value="true" width="min(540px,96vw)" @close="emit('close')">
 <el-alert v-if="error" :title="error" type="error"/>
 <el-form v-if="data" label-position="top">
 <el-form-item v-for="[key,label,min,max] in [['validity_days','有效天数',1,3650],['lead_days','计划交付天数',1,3650],['tax','默认税率 %',0,100],['discount_limit','折扣超过此比例须审批 %',0,100]]" :key="key" :label="label">
 <el-input-number v-model="data[key]" :min="min" :max="max" :precision="max===100?2:0" placeholder="未设置"/>
 </el-form-item>
 <el-checkbox v-model="data.require_bom">自产产品缺 BOM 时禁止转单</el-checkbox>
 <el-checkbox v-model="data.auto_plan">建单时自动生成符合条件的计划草稿</el-checkbox>
 <el-form-item v-for="[k,label] in [['industries','客户行业'],['sources','客户来源']]" :key="k" :label="label">
 <el-select multiple allow-create filterable default-first-option v-model="data[k]" placeholder="输入后回车添加选项"><el-option v-for="s in data[k]" :key="s" :value="s"/></el-select>
 </el-form-item>
 </el-form>
 <details v-if="data?.members"><summary>分配销售岗位</summary>
 <el-select v-model="member.id" filterable placeholder="选择业务操作员" @change="id=>{const m=data.members.find(v=>v.user_id===id);member={id,job:m.job,team:m.team}}">
 <el-option v-for="m in data.members" :key="m.user_id" :value="m.user_id" :label="m.username+' · '+(jobs[m.job]||'沿用原权限')"/></el-select>
 <el-select v-model="member.job" placeholder="岗位"><el-option v-for="(label,id) in jobs" :key="id" :value="id" :label="label"/></el-select>
 <el-input v-model="member.team" maxlength="80" placeholder="团队名称，相同团队共享客户"/>
 <el-button :disabled="busy||!member.id||!member.job||!member.team?.trim()" @click="assign">单独保存岗位</el-button>
 </details>
 <template #footer><el-button @click="emit('close')">取消</el-button><el-button type="primary" :disabled="!data" :loading="busy" @click="save">保存</el-button></template>
</el-dialog>
</template>
