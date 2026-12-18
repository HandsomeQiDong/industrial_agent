<script setup>
import { Setting } from '@element-plus/icons-vue'
import { onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { currentUser } from '../../stores/auth.js'
const props=defineProps({filters:Object})
const emit=defineEmits(['apply','columns'])
const choices=[['model','规格型号'],['category','设备分类'],['location','所属位置'],['management','管理状态'],['owner','负责人'],['department','责任部门'],['criticality','关键等级'],['runtime','运行状态'],['manufacturer','制造商'],['serial_number','出厂编号'],['commissioned_on','投用日期']]
const storageKey='industrial.equipment-list.'+currentUser.value?.username
const columns=ref(choices.slice(0,5).map(([key])=>key)),views=ref([])
try{const saved=JSON.parse(localStorage.getItem(storageKey));if(Array.isArray(saved?.columns))columns.value=saved.columns.filter(k=>choices.some(([key])=>key===k));if(Array.isArray(saved?.views))views.value=saved.views.filter(v=>typeof v.name==='string'&&v.filters&&Object.values(v.filters).every(x=>typeof x==='string')).slice(0,10)}catch{}
function persist(){emit('columns',columns.value);try{localStorage.setItem(storageKey,JSON.stringify({columns:columns.value,views:views.value}))}catch{ElMessage.warning('浏览器未允许保存列表设置，本次设置仍然生效')}}
watch([columns,views],persist,{deep:true});onMounted(()=>emit('columns',columns.value))
async function saveView(){try{const {value}=await ElMessageBox.prompt('保存当前搜索、生产位置、分类、状态、人员和设备视图。','保存常用筛选',{inputPlaceholder:'例如：机加工关键设备',inputValidator:v=>Boolean(v?.trim())&&v.trim().length<=30||'名称请填写1–30字',confirmButtonText:'保存',cancelButtonText:'取消'});const name=value.trim();const index=views.value.findIndex(v=>v.name===name);const row={name,filters:{...props.filters}};if(index>=0)views.value.splice(index,1,row);else if(views.value.length<10)views.value.push(row);else ElMessage.info('最多保存10个常用筛选，请先移除不用的筛选')}catch{}}
</script>
<template><el-popover trigger="click" placement="bottom-end" :width="280"><template #reference><el-button text :icon="Setting">显示列</el-button></template><div class="equipment-list-settings"><strong>显示列</strong><el-checkbox-group v-model="columns"><el-checkbox v-for="[key,label] in choices" :key="key" :value="key">{{label}}</el-checkbox></el-checkbox-group><strong>常用筛选</strong><div v-for="(v,index) in views" :key="v.name" class="saved-equipment-view"><el-button link type="primary" @click="emit('apply',v.filters)">{{v.name}}</el-button><el-button text :aria-label="'移除筛选'+v.name" @click="views.splice(index,1)">移除</el-button></div><el-button @click="saveView">保存当前筛选</el-button><small>保存在当前浏览器，按账号区分。</small></div></el-popover></template>
<style scoped>.equipment-list-settings{display:grid;gap:12px}.equipment-list-settings .el-checkbox-group{display:grid;gap:4px}.saved-equipment-view{display:flex;align-items:center;justify-content:space-between;gap:8px}.saved-equipment-view .el-button:first-child{white-space:normal;text-align:left}.equipment-list-settings small{color:var(--muted)}</style>
