<script setup>
import {ref,watch} from 'vue'
import {ElMessageBox} from 'element-plus'
import {useSalesFlow} from '../composables/useSalesFlow.js'
const emit=defineEmits(['close'])
const {data,error,busy,write}=useSalesFlow('settings',()=>({}))
const jobs={sales:'销售',manager:'销售主管',finance:'财务',planner:'计划员'}
const member=ref({})
const checks=[['products','产品','process.products'],['bom','启用 BOM','process.bom'],['routes','发布工艺','process.routes'],['prices','销售定价','process.products'],['stock','库存','inventory.stock'],['dsh','DSH 地址','system.configuration']]
function preset(){
 const s=data.value
 s.validity_days??=30;s.lead_days??=7;s.tax??=13;s.discount_limit??=10
 if(!s.industries.length)s.industries=['阀门制造','铸造','通用机械']
 if(!s.sources.length)s.sources=['转介绍','展会','官网','电话开发']
 s.require_bom=true;s.auto_plan=true
}
// 分配岗位会重新读取成员列表，只保留当前弹窗中正在编辑的规则。
let pendingRules
watch(data,settings=>{
 if(settings && pendingRules){
   Object.assign(settings,pendingRules)
   pendingRules=null
 }
})
async function assign(){
 if(!await ElMessageBox.confirm('岗位会限制该账号的业务入口与操作范围。销售和主管仅可访问本团队账号负责的客户及其单据。请先核对客户负责人。','确认分配岗位').catch(()=>false))return
 if(busy.value || !data.value)return
 const keys=['validity_days','lead_days','tax','discount_limit','require_bom','require_trace','auto_plan','industries','sources']
 pendingRules=Object.fromEntries(keys.map(k=>[k,data.value[k]]))
 if(await write('assign',member.value,'已分配，请提醒该账号刷新页面'))member.value={}
 else pendingRules=null
}
async function save(){if(await write('config',data.value,'规则已更新'))emit('close')}
</script>
<template>
<el-dialog title="销售流程初始化与规则" :model-value="true" width="min(540px,96vw)" @close="emit('close')">
 <el-alert v-if="error" :title="error" type="error"/>
 <el-form v-if="data" :disabled="busy" label-position="top">
 <section v-if="data.setup" class="setup">
 <strong>上线检查</strong>
 <p>{{[data.lead_days,data.tax,data.discount_limit].every(x=>x!=null)?'规则已填写':'待补销售规则'}} · {{data.industries.length&&data.sources.length?'字典已填写':'待补行业或来源'}} · {{data.has_sales_member?'已有销售成员':'待分配销售岗位'}}</p>
 <router-link v-for="[key,label,name] in checks" :key="key" :to="{name}" @click="emit('close')">{{label}} · {{data.setup[key]?'已录入':'待配置'}}</router-link>
 <router-link :to="{name:'planning.plans'}" @click="emit('close')">产能 · 人工核对</router-link>
 <p>已录入仅代表存在记录，报价时仍逐项检查所选产品。</p>
 <el-button @click="preset">补齐建议值并开启 BOM 校验与自动计划</el-button>
 </section>
 <el-form-item v-for="[key,label,min,max] in [['validity_days','有效天数',1,3650],['lead_days','计划交付天数',1,3650],['tax','默认税率 %',0,100],['discount_limit','折扣超过此比例须审批 %',0,100]]" :key="key" :label="label">
 <el-input-number v-model="data[key]" :min="min" :max="max" :precision="max===100?2:0" placeholder="未设置"/>
 </el-form-item>
 <el-checkbox v-model="data.require_bom">自产产品缺 BOM 时禁止转单</el-checkbox>
 <el-checkbox v-model="data.require_trace">生产入库必须分配投入批次</el-checkbox>
 <el-checkbox v-model="data.auto_plan">建单时自动生成符合条件的计划草稿</el-checkbox>
 <el-form-item v-for="[k,label] in [['industries','客户行业'],['sources','客户来源']]" :key="k" :label="label">
 <el-select multiple allow-create filterable default-first-option v-model="data[k]" placeholder="输入后回车添加选项"><el-option v-for="s in data[k]" :key="s" :value="s"/></el-select>
 </el-form-item>
 </el-form>
 <details v-if="data?.members" :open="!data.has_sales_member"><summary>分配销售岗位</summary>
 <p v-if="!data.members.length">暂无启用的业务操作员，请先在<router-link :to="{name:'system.users'}" @click="emit('close')">用户管理</router-link>创建账号。</p>
 <el-select v-model="member.id" filterable placeholder="选择业务操作员" @change="id=>{const m=data.members.find(v=>v.user_id===id);member={id,job:m.job,team:m.team}}">
 <el-option v-for="m in data.members" :key="m.user_id" :value="m.user_id" :label="m.username+' · '+(jobs[m.job]||'沿用原权限')"/></el-select>
 <el-select v-model="member.job" placeholder="岗位"><el-option v-for="(label,id) in jobs" :key="id" :value="id" :label="label"/></el-select>
 <el-input v-model="member.team" maxlength="80" placeholder="团队名称，相同团队共享客户"/>
 <el-button :disabled="busy||!member.id||!member.job||!member.team?.trim()" @click="assign">单独保存岗位</el-button>
 </details>
 <template #footer><el-button @click="emit('close')">取消</el-button><el-button type="primary" :disabled="!data" :loading="busy" @click="save">保存</el-button></template>
</el-dialog>
</template>
<style scoped>
.setup{margin-bottom:16px;padding-bottom:12px;border-bottom:1px solid var(--el-border-color)}
.setup a{display:inline-block;color:var(--el-color-primary);margin:4px 14px 4px 0}
.setup p{color:var(--el-text-color-secondary);margin:8px 0}
</style>
