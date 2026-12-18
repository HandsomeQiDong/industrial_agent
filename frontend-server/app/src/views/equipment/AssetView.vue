<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import axios from 'axios'
import { useRoute, useRouter } from 'vue-router'
import EquipmentListPreferences from './EquipmentListPreferences.vue'
import { Search } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import ColumnFilter from '../../components/common/ColumnFilter.vue'
import StatusLabel from '../../components/common/StatusLabel.vue'
import ProductAttributes from '../../components/ProductAttributes.vue'
import RequestState from '../../components/RequestState.vue'
import { useRegister } from '../../composables/useRegister.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import { useResource } from '../../composables/useResource.js'
import { canWrite, isAdmin } from '../../stores/auth.js'
import { useWorkspace } from '../../stores/workspace.js'
import EquipmentEditor from './EquipmentEditor.vue'
import RowActions from '../../components/common/RowActions.vue'
import DocumentDrawer from '../../components/common/DocumentDrawer.vue'
import { Filter } from '@element-plus/icons-vue'
import EquipmentAction from './EquipmentAction.vue'
import EquipmentImport from './EquipmentImport.vue'
import EquipmentLabel from './EquipmentLabel.vue'
import { apiEnabled, assetApi } from '../../api/index.js'

const route=useRoute(),router=useRouter(),columns=ref(['model','category','location','management','owner'])
const department=usePageQuery('department'),criticality=usePageQuery('criticality'),owner=usePageQuery('owner')
const moreFilters=ref(false)
const extraCount=computed(()=>[location,view,category,status,criticality,department,owner].filter(x=>x.value).length)
function applySaved(filters){router.replace({query:{...route.query,...Object.fromEntries(Object.entries({department:null,criticality:null,owner:null,...filters}).map(([key,value])=>[key,value||undefined]))}})}
const keyword=usePageQuery('keyword'),category=usePageQuery('category'),location=usePageQuery('location'),status=usePageQuery('status'),view=usePageQuery('view'),selectedId=usePageQuery('equipment', { record:true })
const filters=()=>({keyword:keyword.value,category:category.value,location:location.value,status:status.value,view:view.value,department:department.value,criticality:criticality.value,owner:owner.value})
const {data,loading,error,refresh}=useRegister('/api/equipment',filters,selectedId,{retainData:true})
const detail=computed(()=>data.value?.selected?.equipment_id===selectedId.value ? data.value.selected : null)
const {filtersActive,resetFilters}=useQueryFilterReset({keyword,category,location,status,view,department,criticality,owner})
const options=ref({categories:[],locations:[],owners:[],equipment:[]}),optionError=ref(''),optionsLoading=ref(false)
const editorOpen=ref(false),editing=ref(null),importOpen=ref(false),labelOpen=ref(false),action=ref(''),initialKind=ref(''),exporting=ref(false),busy=ref(false),tab=ref('basic'),historyPage=ref(1)
const actionEquipment=ref(null),labelEquipment=ref(null)
const states=['草稿','待验收','在用','封存','待报废','已报废']
const tabs=[['basic','设备概览'],['capabilities','技术与能力'],['maintenance','运维管理'],['work-orders','生产任务'],['documents','相关资料']]
const activeTab=computed({
  get:()=>tab.value==='structure'?'documents':tab.value,
  set:value=>{tab.value=value}
})
const historyOpen=ref(false)
const history=useResource(async(id,page,signal)=>(await axios.get('/api/equipment/workspace',{params:{equipment_id:id,kind:'changes',page},signal,timeout:15000})).data)
const changePage=ref(1)
function loadChanges(page=1){
  changePage.value=page
  historyOpen.value=true
  history.load(selectedId.value,page)
}
const categoryOptions=computed(()=>options.value.categories.map(r=>({value:r.category_id,label:r.name})))
const statuses=states.map(value=>({value,label:value}))
const locationTree=computed(()=>{const rows=options.value.locations.map(l=>({...l,label:l.name,value:l.location_id,children:[]}));const map=new Map(rows.map(l=>[l.location_id,l]));const roots=[];for(const row of rows){const parent=map.get(row.parent_id);if(parent)parent.children.push(row);else roots.push(row)}return roots})
const labels={model:'规格型号',manufacturer:'制造商',serial_number:'出厂编号',ownership:'取得方式',asset_code:'财务资产编码',installed_at:'安装位置',purpose:'设备用途',manufactured_on:'出厂日期',arrived_on:'到厂日期',accepted_on:'验收日期',commissioned_on:'投用日期',warranty_until:'质保截止日期',remark:'备注',capabilities:'工序能力',legacy_tag:'专业诊断位号',source_name:'数据源名称',external_id:'外部设备标识'}
const actionNames={create:'新建设备',edit:'编辑档案',transfer:'变更归属',status:'变更状态',entry:'登记关联记录','close-entry':'处理运维记录',category:'分类配置',location:'位置配置'}
const fieldNames={name:'设备名称',category_id:'设备分类',location_id:'生产位置',department:'责任部门',owner_id:'负责人',parent_id:'父设备',management_status:'管理状态',criticality:'关键等级',profile:'技术与生命周期',attributes:'分类参数'}
const time=v=>v?new Date(v).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'—'
const display=v=>v===null||v===undefined||v===''?'—':typeof v==='object'?JSON.stringify(v):String(v)
const tone=s=>s==='在用'?'success':s==='待报废'?'warning':'neutral'
const mutable=computed(()=>canWrite.value&&detail.value?.management_status!=='已报废'&&!error.value&&!loading.value)
const workspace=useResource(async(id,kind,page,signal)=>(await axios.get('/api/equipment/workspace',{params:{equipment_id:id,kind,page},signal,timeout:15000})).data)
function loadWorkspace(){if(detail.value&&['structure','maintenance','documents','work-orders'].includes(tab.value))return workspace.load(detail.value.equipment_id,tab.value==='structure'?'spares':tab.value,historyPage.value)}
watch(selectedId,()=>{tab.value='basic';historyOpen.value=false})
watch(tab,()=>{historyPage.value=1;loadWorkspace()})
watch(detail,loadWorkspace)
async function loadOptions(){optionsLoading.value=true;optionError.value='';try{options.value=(await axios.get('/api/equipment/options',{timeout:15000})).data}catch(e){optionError.value=e.response?.data?.error||'设备配置读取失败，请重试'}finally{optionsLoading.value=false}}
onMounted(loadOptions)
const optionalColumns=[['department','责任部门'],['criticality','关键等级'],['manufacturer','制造商'],['serial_number','出厂编号'],['commissioned_on','投用日期']]
function runAction(command,row){
  if(command==='qr')return showLabel(row)
  if(['transfer','status'].includes(command))return openAction(command,'',row)
  openAction('entry',command,row)
}
function edit(row=null){if(!canWrite.value)return;editing.value=row;editorOpen.value=true}
function openAction(mode,kind='',row=detail.value){actionEquipment.value=JSON.parse(JSON.stringify(row));action.value=mode;initialKind.value=kind}
function showLabel(row=detail.value){labelEquipment.value=JSON.parse(JSON.stringify(row));labelOpen.value=true}
async function registerProfessional(){if(!detail.value?.profile.legacy_tag||busy.value)return;try{await ElMessageBox.confirm('将使用当前专业诊断位号、设备名称和生产位置登记专业资产；已有资产请直接查看诊断。','登记专业资产',{confirmButtonText:'确认登记',cancelButtonText:'取消'});busy.value=true;await assetApi.create({tag_number:detail.value.profile.legacy_tag,name:detail.value.name,location:detail.value.location_path});ElMessage.success('专业资产已登记，可在工业算法中选择此位号')}catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(e.message||'专业资产登记失败')}finally{busy.value=false}}
async function saved(id){
  editorOpen.value=false
  ElMessage.success('设备资料已保存')
  if(id&&!editing.value&&id!==selectedId.value)selectedId.value=id
  await Promise.all([refresh(),loadOptions()])
}
async function exportEquipment(){if(exporting.value)return;exporting.value=true;try{const r=await axios.get('/api/equipment/export',{params:filters(),responseType:'blob',timeout:30000});const url=URL.createObjectURL(r.data);const a=document.createElement('a');a.href=url;a.download='设备台账.csv';a.click();URL.revokeObjectURL(url)}catch(e){let message='导出失败，请重试';try{message=JSON.parse(await e.response.data.text()).error||message}catch{}ElMessage.error(message)}finally{exporting.value=false}}
async function closeEntry(row){try{const {value}=await ElMessageBox.prompt('填写处理结果，原始记录与操作履历将保留。','完成运维记录',{inputType:'textarea',inputValidator:v=>Boolean(v?.trim())||'请填写处理结果',confirmButtonText:'确认完成',cancelButtonText:'取消'});busy.value=true;await axios.post('/api/equipment',{action:'close-entry',identifier:detail.value.equipment_id,version:detail.value.version,reason:value.trim(),payload:{entry_id:row.entry_id,status:'已完成'}});await saved()}catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(e.response?.data?.error||'记录处理失败')}finally{busy.value=false}}
function changes(entry){
  const rows=[]
  const add=(key,label,oldValue,newValue)=>{
    if(oldValue==null&&Array.isArray(newValue)&&!newValue.length)return
    if(JSON.stringify(oldValue??'')===JSON.stringify(newValue??''))return
    rows.push({key,label,before:resolved(key,oldValue),after:resolved(key,newValue)})
  }
  for(const [key,label] of Object.entries(fieldNames)){
    const before=entry.before_data?.[key],after=entry.after_data?.[key]
    if(key!=='profile'&&key!=='attributes'){add(key,label,before,after);continue}
    for(const field of new Set([...Object.keys(before||{}),...Object.keys(after||{})])){
      const name=key==='profile'?labels[field]:detail.value?.attribute_schema?.find(a=>a.key===field)?.label
      add(key+'.'+field,name||field,before?.[field],after?.[field])
    }
  }
  return rows
}
function resolved(key,value){
  if(Array.isArray(value))return value.map(row=>typeof row==='object'&&row?Object.values(row).filter(Boolean).join(' / '):row).join('、')||'—'
  if(key==='category_id')return options.value.categories.find(r=>r.category_id===value)?.name||display(value);if(key==='location_id')return options.value.locations.find(r=>r.location_id===value)?.path||display(value);if(key==='owner_id')return options.value.owners.find(r=>r.user_id===value)?.display_name||display(value);if(key==='parent_id')return options.value.equipment.find(r=>r.equipment_id===value)?.equipment_code||display(value);return display(value)}
const workspaceStore=useWorkspace()
watch(()=>workspaceStore.operation,op=>{if(op==='assetRegistration'){workspaceStore.operation='';edit()}},{immediate:true})
</script>
<template>
<EquipmentEditor v-if="editorOpen" :equipment="editing" :options="options" @close="editorOpen=false" @saved="saved"/>

<EquipmentAction v-if="action&&actionEquipment" :mode="action" :equipment="actionEquipment" :options="options" :initial-kind="initialKind" @close="action=''" @saved="saved()"/>
<EquipmentImport v-if="importOpen" @close="importOpen=false" @saved="saved()"/>
<EquipmentLabel v-if="labelOpen&&labelEquipment" :equipment="labelEquipment" @close="labelOpen=false"/>
<DocumentWorkspace record label="设备台账" :selected="selectedId" :rows="data?.items" id-key="equipment_id"
  :ready="Boolean(detail)" :loading="loading" :error="error" :busy="busy" @select="selectedId=$event" @retry="refresh()">
<ListWorkspace class="equipment-registry" title="设备台账" register-label="设备档案列表" :loading="loading" :error="error" :has-data="Boolean(data)" :total="data?.total" count-unit="台设备" :page="data?.page" :page-size="20" :refresh="()=>refresh()" :export-action="exportEquipment" :disabled="busy||exporting" :export-disabled="!data||Boolean(error)" :filters-active="filtersActive" :reset-filters="resetFilters" :create-label="canWrite?'新增设备':undefined" @create="edit()" @page-change="refresh">



<template #toolbar-actions>
  <EquipmentListPreferences :filters="filters()" @columns="columns=$event" @apply="applySaved"/>
  <el-button v-if="canWrite" :disabled="busy||exporting||optionsLoading||Boolean(optionError)" @click="importOpen=true">批量导入</el-button>
</template>
<template #filters>
<div class="crm-search-field"><label for="equipment-search">搜索设备</label><el-input id="equipment-search" v-model="keyword" :prefix-icon="Search" clearable placeholder="设备名称、编号、型号或出厂编号"/></div>
<el-popover v-model:visible="moreFilters" trigger="click" placement="bottom-start" :width="320">
<template #reference><el-button text :icon="Filter">更多筛选{{extraCount?' ('+extraCount+')':''}}</el-button></template>
<div class="equipment-filters">
<label>所属位置<el-tree-select v-model="location" :data="locationTree" check-strictly clearable filterable placeholder="全部位置（含下级）" aria-label="筛选生产位置" node-key="value"/></label>
<label>设备视图<el-select v-model="view" clearable placeholder="全部设备"><el-option label="关键设备" value="critical"/><el-option label="停用设备" value="inactive"/><el-option label="我的设备" value="mine"/></el-select></label>
<label>设备分类<el-select v-model="category" clearable filterable placeholder="全部分类"><el-option v-for="c in categoryOptions" :key="c.value" v-bind="c"/></el-select></label>
<label>管理状态<el-select v-model="status" clearable placeholder="全部状态"><el-option v-for="v in states" :key="v" :value="v"/></el-select></label>
<label>关键等级<el-select v-model="criticality" clearable placeholder="全部等级"><el-option v-for="v in ['一般','重要','关键']" :key="v" :value="v"/></el-select></label>
<label>责任部门<el-select v-model="department" filterable clearable allow-create default-first-option placeholder="选择或输入部门"><el-option v-for="d in options.departments" :key="d" :value="d"/></el-select></label>
<label>负责人<el-select v-model="owner" filterable clearable placeholder="全部人员"><el-option v-for="u in options.owners" :key="u.user_id" :label="u.display_name||u.username" :value="u.user_id"/></el-select></label>
<div><el-button text @click="resetFilters()">重置筛选</el-button><el-button type="primary" @click="moreFilters=false">完成</el-button></div>
</div></el-popover></template>
<p v-if="optionError" role="alert">{{optionError}} <el-button text @click="loadOptions">重试配置读取</el-button></p>
<el-table :data="data?.items" row-key="equipment_id" :row-class-name="({row})=>row.equipment_id===selectedId?'crm-row-selected':''" @row-click="row=>selectedId=row.equipment_id">
<el-table-column label="设备名称 / 编码" min-width="175"><template #default="{row}"><el-button link class="crm-record-link" @click.stop="selectedId=row.equipment_id">{{row.name}}</el-button><span class="crm-secondary">{{row.equipment_code}}<span v-if="row.criticality!=='一般'"> · {{row.criticality}}设备</span></span></template></el-table-column>
<el-table-column v-if="columns.includes('model')" label="规格型号" min-width="115" show-overflow-tooltip><template #default="{row}">{{row.profile.model||'—'}}</template></el-table-column>
<el-table-column v-if="columns.includes('category')" label="设备分类" min-width="120" show-overflow-tooltip><template #header><ColumnFilter label="设备分类" :model-value="category" :options="categoryOptions" @apply="({value})=>category=value"/></template><template #default="{row}">{{row.category_name}}</template></el-table-column>
<el-table-column v-if="columns.includes('location')" label="所属位置" min-width="145" show-overflow-tooltip><template #default="{row}">{{row.location_path}}<span v-if="row.profile.installed_at" class="crm-secondary">{{row.profile.installed_at}}</span></template></el-table-column>
<el-table-column v-if="columns.includes('management')" label="管理状态" min-width="120"><template #header><ColumnFilter label="管理状态" :model-value="status" :options="statuses" @apply="({value})=>status=value"/></template><template #default="{row}"><StatusLabel :tone="tone(row.management_status)">{{row.management_status}}</StatusLabel></template></el-table-column>
<el-table-column v-if="columns.includes('runtime')" label="运行状态" min-width="105"><template #default="{row}"><StatusLabel>{{row.communication_status==='未接入'?'未采集':row.runtime_status}}</StatusLabel></template></el-table-column>
<el-table-column v-if="columns.includes('owner')" label="负责人" min-width="120" show-overflow-tooltip><template #default="{row}">{{row.owner_name||row.owner_username||'未分配'}}</template></el-table-column>
<el-table-column v-for="[key,label] in optionalColumns.filter(([key])=>columns.includes(key))" :key="key" :label="label" min-width="130" show-overflow-tooltip><template #default="{row}">{{row[key]||row.profile[key]||'—'}}</template></el-table-column>
<el-table-column label="操作" width="112" fixed="right"><template #default="{row}">
<RowActions :label="row.name" :disabled="busy||loading" @command="command=>runAction(command,row)">
<el-button v-if="canWrite&&row.management_status!=='已报废'" link type="primary" :disabled="busy||loading||Boolean(optionError)" @click="edit(row)">编辑</el-button>
<template #menu>
<template v-if="canWrite&&row.management_status!=='已报废'">
<el-dropdown-item command="点检">登记点检</el-dropdown-item>
<el-dropdown-item command="保养">登记保养</el-dropdown-item>
<el-dropdown-item command="故障">登记故障</el-dropdown-item>
<el-dropdown-item command="transfer" :disabled="Boolean(optionError)" divided>变更归属</el-dropdown-item>
<el-dropdown-item command="status">变更状态</el-dropdown-item>
</template>
<el-dropdown-item command="qr">设备二维码</el-dropdown-item>
</template></RowActions></template></el-table-column>
<template #empty><div class="crm-empty">{{filtersActive?'没有匹配设备，请调整筛选条件':'暂无设备数据'}}</div></template>
</el-table>
</ListWorkspace>
<template #document>
<header class="document-title">
  <h2>{{detail.name}}</h2>
  <StatusLabel :tone="tone(detail.management_status)">{{detail.management_status}}</StatusLabel>
  <span class="crm-secondary">{{detail.equipment_code}} · {{detail.location_path}}</span>
  <div class="workspace-actions equipment-detail-actions"><el-button v-if="mutable" type="primary" @click="openAction('entry','故障')">登记故障</el-button><el-button text @click="loadChanges()">变更履历</el-button><el-button v-if="canWrite" :disabled="!mutable||Boolean(optionError)" @click="edit(detail)">编辑档案</el-button>
    <el-dropdown trigger="click" @command="command=>runAction(command,detail)">
      <el-button>更多操作 ▾</el-button>
      <template #dropdown><el-dropdown-menu>
        <el-dropdown-item v-if="mutable" command="transfer" :disabled="Boolean(optionError)">变更归属</el-dropdown-item>
        <el-dropdown-item v-if="mutable" command="status">变更状态</el-dropdown-item>
        <el-dropdown-item command="qr">设备二维码</el-dropdown-item>
      </el-dropdown-menu></template>
    </el-dropdown>
  </div>
</header>
<dl class="document-facts equipment-summary">
<div><dt>运行状态</dt><dd>{{detail.communication_status==='未接入'?'未采集':detail.runtime_status}}</dd></div>
<div><dt>待处理运维</dt><dd><el-button link type="primary" @click="tab='maintenance'">{{detail.pending_count??'—'}} 项</el-button></dd></div>
<div><dt>负责人</dt><dd>{{detail.owner_name||detail.owner_username||'未分配'}}</dd></div>
<div><dt>关键等级</dt><dd>{{detail.criticality}}</dd></div>
</dl>
<el-tabs v-model="activeTab"><el-tab-pane v-for="[key,label] in tabs" :key="key" :name="key" :label="label"/></el-tabs>
<div v-if="activeTab==='documents'" class="equipment-subheading">
<el-radio-group v-model="tab" aria-label="资料类型"><el-radio-button value="documents">文档</el-radio-button><el-radio-button value="structure">结构与备件</el-radio-button></el-radio-group>
</div>
<div v-if="tab==='basic'" class="equipment-basic">
<h3>基础资料</h3><dl class="document-facts">
<div><dt>设备分类</dt><dd>{{detail.category_name}}</dd></div>
<div v-for="k in ['model','manufacturer','serial_number','ownership','asset_code','purpose']" :key="k"><dt>{{labels[k]}}</dt><dd>{{display(detail.profile[k])}}</dd></div></dl>
<h3>组织与位置</h3><dl class="document-facts">
<div><dt>责任部门</dt><dd>{{detail.department}}</dd></div>
<div><dt>生产位置</dt><dd>{{detail.location_path}}</dd></div>
<div><dt>关联车间</dt><dd>{{options.locations.find(l=>l.location_id===detail.location_id)?.workshop||'—'}}</dd></div>
<div><dt>安装位置</dt><dd>{{display(detail.profile.installed_at)}}</dd></div></dl>
<h3>生命周期</h3><dl class="document-facts">
<div v-for="k in ['manufactured_on','arrived_on','accepted_on','commissioned_on','warranty_until']" :key="k"><dt>{{labels[k]}}</dt><dd>{{display(detail.profile[k])}}</dd></div></dl>
<h3>档案记录</h3><dl class="document-facts"><div><dt>登记信息</dt><dd>{{detail.created_by}} · {{time(detail.created_at)}}</dd></div><div><dt>最近修改</dt><dd>{{detail.updated_by}} · {{time(detail.updated_at)}}</dd></div><div><dt>备注</dt><dd>{{display(detail.profile.remark)}}</dd></div></dl></div>
<div v-else-if="tab==='capabilities'"><ProductAttributes :schema="detail.attribute_schema" :model-value="detail.attributes" readonly/><el-table :data="detail.profile.capabilities||[]" empty-text="尚未维护工序能力"><el-table-column prop="process" label="支持工序" min-width="120"/><el-table-column prop="scope" label="加工范围" min-width="140"/><el-table-column prop="tooling" label="适配工装" min-width="130"/><el-table-column prop="restriction" label="能力限制" min-width="140"/></el-table><details v-if="Object.keys(detail.attributes).some(key=>!detail.attribute_schema.some(f=>f.key===key))"><summary>保留的历史参数</summary><p v-for="[key,value] in Object.entries(detail.attributes).filter(([key])=>!detail.attribute_schema.some(f=>f.key===key))" :key="key">{{key}}：{{value}}</p></details><h3>状态与接入</h3><div><dl class="document-facts"><div><dt>运行状态</dt><dd>{{detail.communication_status==='未接入'?'未采集':detail.runtime_status}}</dd></div><div><dt>健康状态</dt><dd>{{detail.health_status}}</dd></div><div><dt>通信状态</dt><dd>{{detail.communication_status}}</dd></div><div><dt>最后观测时间</dt><dd>{{time(detail.observed_at)}}</dd></div><div><dt>数据源名称</dt><dd>{{detail.profile.source_name||'未登记'}}</dd></div><div><dt>外部设备标识</dt><dd>{{detail.profile.external_id||'未登记'}}</dd></div><div><dt>专业诊断位号</dt><dd>{{detail.profile.legacy_tag||'未关联'}}</dd></div></dl><p class="equipment-note">当前档案未接入实时采集。接入标识仅供配置核对，不代表设备在线或健康正常。</p><router-link v-if="isAdmin&&detail.profile.legacy_tag" :to="{name:'equipment.health',query:{device:detail.profile.legacy_tag}}">查看专业诊断 →</router-link><el-button v-if="isAdmin&&detail.profile.legacy_tag" text :disabled="!apiEnabled||busy" @click="registerProfessional">登记到专业资产服务</el-button></div></div>

<RequestState v-else :loading="workspace.loading.value" :error="workspace.error.value" :has-data="Boolean(workspace.data.value)" @retry="loadWorkspace">
<template v-if="workspace.data.value">
<template v-if="tab==='structure'"><p>父设备：<el-button v-if="detail.parent_id" link type="primary" @click="selectedId=detail.parent_id">{{options.equipment.find(e=>e.equipment_id===detail.parent_id)?.equipment_code||detail.parent_id}}</el-button><span v-else>独立设备</span></p><el-table :data="workspace.data.value.children" empty-text="尚无子设备"><el-table-column label="子设备" min-width="180"><template #default="{row}"><el-button link type="primary" @click="selectedId=row.equipment_id">{{row.equipment_code}} · {{row.name}}</el-button></template></el-table-column><el-table-column prop="management_status" label="管理状态"/></el-table><div class="equipment-subheading"><h3>配套备件</h3><el-button v-if="mutable" text @click="openAction('entry','备件')">关联备件</el-button></div></template>
<div v-if="['maintenance','documents','work-orders'].includes(tab)" class="equipment-subheading"><p class="equipment-note">{{tab==='maintenance'?'设备运维履历；手工登记不会自动生成维修工单。':tab==='documents'?'说明书、图纸与验收资料的链接和记录。':'显式关联生产工单，用于追溯与停用前检查。'}}</p><el-button v-if="mutable" text @click="openAction('entry',tab==='documents'?'文档':tab==='work-orders'?'生产任务':'点检')">{{tab==='work-orders'?'关联生产工单':tab==='documents'?'登记文档':'登记运维记录'}}</el-button></div>

<el-table :data="workspace.data.value.items" empty-text="尚无关联记录"><el-table-column label="标题 / 类型" min-width="180"><template #default="{row}">{{row.title}}<span class="crm-secondary">{{row.kind}} · {{row.occurred_on}}</span></template></el-table-column><el-table-column label="内容 / 关联" min-width="200"><template #default="{row}"><p class="equipment-record-text">{{row.details||'—'}}</p><a v-if="row.url" :href="row.url" target="_blank" rel="noopener noreferrer">打开文档 →</a><router-link v-if="row.item_id" :to="{name:'inventory.items',query:{record:row.item_id}}">{{row.item_code}} · {{row.item_name}}</router-link><router-link v-if="row.work_order_id" :to="{name:'planning.work-orders',query:{workOrder:row.work_order_id}}">{{row.work_order_number}}</router-link></template></el-table-column><el-table-column label="状态 / 登记人" min-width="140"><template #default="{row}">{{row.work_order_status||row.status}}<span class="crm-secondary">{{row.created_by}}</span></template></el-table-column><el-table-column v-if="tab==='maintenance'&&mutable" label="操作" width="90"><template #default="{row}"><el-button v-if="row.status==='待处理'" link type="primary" :disabled="busy" @click="closeEntry(row)">完成</el-button></template></el-table-column></el-table>
<el-pagination v-if="workspace.data.value.total>20" layout="prev,pager,next" :page-size="20" :current-page="historyPage" :total="workspace.data.value.total" @current-change="p=>{historyPage=p;loadWorkspace()}"/>
</template></RequestState>
</template>
</DocumentWorkspace>
<DocumentDrawer :open="historyOpen" title="变更履历" @close="historyOpen=false">
<RequestState :loading="history.loading.value" :error="history.error.value" :has-data="Boolean(history.data.value)" @retry="loadChanges(changePage)">
<template v-if="history.data.value"><div v-for="entry in history.data.value.items" :key="entry.change_id" class="equipment-change"><p><strong>{{actionNames[entry.action]||entry.action}}</strong> · {{entry.actor}} · {{time(entry.changed_at)}}</p><p>原因：{{entry.reason}}</p><dl v-if="entry.action==='entry'||entry.action==='close-entry'" class="equipment-info"><dt>记录</dt><dd>{{entry.after_data.title}} · {{entry.after_data.kind}} · {{entry.after_data.status}}</dd></dl><dl v-else class="equipment-info"><template v-for="item in changes(entry)" :key="item.key"><dt>{{item.label}}</dt><dd><template v-if="entry.before_data">{{item.before}} → </template>{{item.after}}</dd></template></dl></div><p v-if="!history.data.value.items.length" class="equipment-note">暂无变更记录</p>
<el-pagination v-if="history.data.value.total>20" :current-page="changePage" :page-size="20" :total="history.data.value.total" layout="prev,pager,next" @current-change="loadChanges"/>
</template></RequestState></DocumentDrawer>
</template>
<style scoped>
.equipment-detail-actions,.equipment-subheading{display:flex;align-items:center;flex-wrap:wrap;gap:8px}.equipment-detail-actions .el-button+.el-button{margin:0}.equipment-location-filter{width:240px}.equipment-view-filter{width:135px}.equipment-note{color:var(--muted);font-size:12px;line-height:1.7}.equipment-subheading{justify-content:space-between;padding:8px 0}.equipment-subheading h3{font-size:14px;margin:0}.equipment-change{border-bottom:1px solid var(--edge);padding:12px 0;font-size:13px}.equipment-change p{margin:0 0 8px;overflow-wrap:anywhere}.equipment-record-text{white-space:pre-wrap;overflow-wrap:anywhere;margin:0}.document-body :deep(.product-attributes){margin-bottom:16px}@media(max-width:600px){.equipment-location-filter{width:100%}.equipment-heading-actions{justify-content:flex-end}.equipment-detail-actions .el-button{flex:1 1 40%}}
.equipment-filters{display:grid;gap:10px;max-height:65vh;overflow:auto;padding:3px}
.equipment-filters label{display:grid;gap:4px;color:var(--muted);font-size:12px}
.equipment-filters>div{text-align:right}

.equipment-basic h3,.equipment-summary{margin:16px 0 10px;font-size:14px}
.equipment-basic h3:not(:first-child){border-top:1px solid var(--edge);padding-top:16px}
.equipment-summary{grid-template-columns:repeat(auto-fit,minmax(125px,1fr))}

.equipment-info{display:grid;grid-template-columns:100px minmax(0,1fr);gap:8px;margin:10px 0}
.equipment-info dt{color:var(--muted)}
.equipment-info dd{margin:0;overflow-wrap:anywhere}
</style>
