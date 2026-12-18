<script setup>
import EquipmentConfiguration from '../views/equipment/EquipmentConfiguration.vue'
const equipmentOptions = ref(null)
const openingEquipment = ref(false)
async function openEquipment() {
  openingEquipment.value = true
  try {
    equipmentOptions.value = (await axios.get('/api/equipment/options', { timeout: 15000 })).data
  } catch (error) {
    ElMessage.error(error.response?.data?.error || '设备基础数据读取失败')
  } finally {
    openingEquipment.value = false
  }
}
import { computed, onMounted, ref } from 'vue'
import axios from 'axios'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import '../assets/styles/sales-workspace.css'
import { ElMessage, ElMessageBox } from 'element-plus'
import { baseData, baseDataError, loadBaseData } from '../stores/baseData.js'
import DataActionButton from './common/DataActionButton.vue'
let original=''
const category=ref('currency'),loading=ref(false),busy=ref(false),editing=ref(null),error=ref('')
const entries=computed(()=>baseData.value.filter(i=>i.category===category.value))
async function load(){loading.value=true;try{await loadBaseData(true)}catch{/* Inline error retains the previous catalog. */}finally{loading.value=false}}
onMounted(load)
function edit(row){editing.value={...row,reason:''};original=JSON.stringify(editing.value);error.value=''}
async function requestClose(){
 if(busy.value)return false
 if(editing.value && JSON.stringify(editing.value)!==original){try{await ElMessageBox.confirm('基础数据修改尚未保存，离开将放弃本次修改。','离开未保存的表单？',{confirmButtonText:'放弃修改并离开',cancelButtonText:'继续编辑',type:'warning'})}catch{return false}}
 editing.value=null;return true
}
defineExpose({requestClose})
onBeforeRouteLeave(requestClose)
onBeforeRouteUpdate(requestClose)
async function save(){
 if(busy.value)return
 busy.value=true;error.value=''
 try{const {category,code,is_active,is_default,sort_order,version,reason}=editing.value
 const {data}=await axios.patch('/api/base-data',{category,code,is_active,is_default,sort_order:Number(sort_order),version,reason},{timeout:15000})
 baseData.value=data.items;editing.value=null;ElMessage.success('基础数据已保存')
 }catch(cause){error.value=cause.response?.data?.error||'保存失败，请重试'}finally{busy.value=false}
}
</script>
<template><section class="base-data-settings"><div class="settings-section-heading"><div><h2>基础数据</h2><p>维护设备分类、生产位置、报价币种和计量单位。停用后不可用于新录入，历史单据继续保留原值。</p></div><el-button :loading="openingEquipment" :disabled="busy" @click="openEquipment">设备分类与生产位置</el-button>
<EquipmentConfiguration v-if="equipmentOptions" :options="equipmentOptions" @close="equipmentOptions=null" @saved="ElMessage.success('设备基础数据已保存')"/>
<DataActionButton :loading="loading" :disabled="busy" :action="load"/></div>
<div class="base-data-tabs" role="group" aria-label="基础数据分类"><el-button :type="category==='currency'?'primary':'default'" @click="category='currency'">币种</el-button><el-button :type="category==='unit'?'primary':'default'" @click="category='unit'">计量单位</el-button></div>
<p v-if="baseDataError" role="alert" class="base-data-error">{{baseDataError}}</p>
<el-table :data="entries" :aria-busy="loading" row-key="code"><el-table-column prop="code" label="编码" width="100"/><el-table-column prop="name" label="名称" min-width="100"/><el-table-column prop="group_name" label="分类" width="80"/><el-table-column prop="sort_order" label="排序" width="70"/><el-table-column label="状态" width="80"><template #default="{row}">{{row.is_active?'启用':'停用'}}</template></el-table-column><el-table-column label="默认值" width="80"><template #default="{row}">{{row.is_default?'默认':'—'}}</template></el-table-column><el-table-column label="操作" width="80"><template #default="{row}"><el-button link type="primary" :disabled="loading||busy" @click="edit(row)">编辑</el-button></template></el-table-column></el-table>
<p class="settings-muted">编码与名称保持稳定，不提供删除。币种不自动换汇，所有报价金额沿用两位小数；默认值仅影响新建行。现有产品来源为 BOM 母件，优先使用母件已启用的单位，尚无产品允许单位清单或单位换算规则。</p>
<el-dialog v-if="editing" :model-value="true" title="维护基础数据" width="min(440px,94vw)" :close-on-click-modal="false" :show-close="false" class="crm-editor-dialog base-data-dialog">
<form @submit.prevent="save"><div class="base-data-edit"><p>{{editing.code}} · {{editing.name}}</p><label><input v-model="editing.is_active" type="checkbox" :disabled="busy||editing.is_default"/> 启用</label><label><input v-model="editing.is_default" type="checkbox" :disabled="busy||baseData.find(i=>i.category===editing.category&&i.code===editing.code)?.is_default" @change="editing.is_default&&(editing.is_active=true)"/> 设为默认值</label><label>排序 <span class="required-mark">*</span><input v-model="editing.sort_order" type="number" min="0" max="9999" step="1" required :disabled="busy" aria-label="排序"/></label><label>修改原因 <span class="required-mark">*</span><textarea v-model="editing.reason" maxlength="2000" required rows="2" :disabled="busy" aria-label="修改原因"/></label><small>停用当前默认值前，请先将其他启用选项设为默认。</small><p v-if="error" role="alert" class="base-data-error">{{error}}</p></div><div class="customer-form-actions"><el-button :disabled="busy" @click="requestClose">取消</el-button><el-button native-type="submit" type="primary" :loading="busy">保存</el-button></div></form></el-dialog>
</section></template>
<style scoped>
.base-data-tabs{display:flex;gap:8px;margin-bottom:12px}.base-data-tabs .el-button{margin:0}.base-data-error{color:var(--danger);font-size:13px}.base-data-edit{padding:16px 24px;display:grid;gap:12px}.base-data-edit label{display:block}.base-data-edit label:has(input[type=checkbox]){display:flex;align-items:center;gap:6px}.base-data-dialog input[type=checkbox]{width:14px;height:14px;min-height:14px;padding:0}.base-data-edit small{color:var(--muted)}
</style>
