<script setup>
import { computed, defineAsyncComponent, provide, ref, watch } from 'vue'
import axios from 'axios'
import { useRoute, useRouter, onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search } from '@element-plus/icons-vue'
import { baseData, baseDataError, loadBaseData } from '../stores/baseData.js'
import ListWorkspace from './common/ListWorkspace.vue'
import { filterContext } from '../composables/useQueryFilterReset.js'
import StatusLabel from './common/StatusLabel.vue'
import EquipmentCatalog from '../views/equipment/EquipmentCatalog.vue'
const route=useRoute(),router=useRouter(),catalog=ref(null)
const ProductClassifications=defineAsyncComponent(()=>import('../views/system/ProductClassifications.vue'))
const categories=[['unit','计量单位'],['currency','币种'],['product-categories','产品及物料分类'],['category','设备分类'],['location','生产位置']]
const category=computed(()=>categories.some(([id])=>id===route.query.catalog)?route.query.catalog:'unit')
async function selectCategory(value){
 if(value===category.value||!await requestClose())return
 await router.replace({query:{...route.query,catalog:value,config_record:undefined,category:undefined,classification:undefined,template:undefined}})
}
let original=''
const loading=ref(false),busy=ref(false),editing=ref(null),error=ref('')
const keyword=ref(''),status=ref(''),group=ref(''),showSort=ref(false)
const groups=computed(()=>[...new Set(baseData.value.filter(r=>r.category==='unit').map(r=>r.group_name).filter(Boolean))])
const entries=computed(()=>baseData.value.filter(i=>i.category===category.value&&
 (!keyword.value||(i.code+' '+i.name).toLowerCase().includes(keyword.value.toLowerCase()))&&
 (!status.value||i.is_active===(status.value==='active'))&&(!group.value||i.group_name===group.value)))
const filtered=computed(()=>Boolean(keyword.value||status.value||group.value))
function reset(){keyword.value='';status.value='';group.value=''}
watch(category,reset)
const filterTags=computed(()=>[
  keyword.value&&['keyword','搜索',keyword.value],
  status.value&&['status','状态',status.value==='active'?'启用':'停用'],
  group.value&&['group','单位分类',group.value]
].filter(Boolean))
provide(filterContext,{tags:filterTags,clear:key=>{({keyword,status,group})[key].value=''}})

async function load(){loading.value=true;try{await loadBaseData(true)}catch{/* Inline error retains the previous catalog. */}finally{loading.value=false}}
watch(category,value=>{
 if(['currency','unit'].includes(value)&&!loading.value)load()
},{immediate:true})
function edit(row){editing.value={...row,reason:''};original=JSON.stringify(editing.value);error.value=''}
async function requestClose(){
 if(busy.value)return false
 if(catalog.value&&!await catalog.value.requestClose())return false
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
<template>
<section class="base-data-settings">
  <h2>基础数据</h2>
  <nav class="base-data-tabs" aria-label="基础数据分类">
    <el-button v-for="[id,label] in categories" :key="id" :type="category===id?'primary':'default'" :aria-pressed="category===id" @click="selectCategory(id)">{{label}}</el-button>
  </nav>
  <ProductClassifications v-if="category==='product-categories'"/>
  <EquipmentCatalog v-else-if="['category','location'].includes(category)" ref="catalog" :key="category" :kind="category"/>
  <template v-else>
    <p class="settings-muted base-data-help">{{category==='currency'?'默认币种用于新建报价；此处不维护汇率。':'优先沿用产品单位；全局默认单位仅在业务未指定单位时作为后备值，不进行单位换算。'}}</p>
    <ListWorkspace class="base-data-list" :title="category==='currency'?'币种':'计量单位'" register-label="基础数据列表"
      :loading="loading" :error="baseDataError" :has-data="Boolean(baseData.length)" :total="entries.length" :page-size="0" count-unit="项"
      :refresh="load" :disabled="busy" :filters-active="filtered" :reset-filters="reset" table-hint="">
      <template #filters>
        <div class="crm-search-field"><label for="base-data-search">搜索{{category==='currency'?'币种':'单位'}}</label><el-input id="base-data-search" v-model="keyword" :prefix-icon="Search" clearable placeholder="编码或名称"/></div>
        <div class="base-data-filter"><label for="base-status">状态</label><el-select id="base-status" v-model="status" clearable placeholder="全部状态"><el-option label="启用" value="active"/><el-option label="停用" value="inactive"/></el-select></div>
        <div v-if="category==='unit'" class="base-data-filter"><label for="base-group">单位分类</label><el-select id="base-group" v-model="group" clearable placeholder="全部分类"><el-option v-for="g in groups" :key="g" :label="g" :value="g"/></el-select></div>
      </template>
      <template #toolbar-actions><el-checkbox v-model="showSort">显示排序</el-checkbox></template>
      <el-table :data="entries" row-key="code" empty-text="没有匹配的配置，请调整筛选">
        <el-table-column prop="code" label="编码" min-width="90"/>
        <el-table-column prop="name" label="名称" min-width="120"/>
        <el-table-column v-if="category==='unit'" prop="group_name" label="分类" min-width="85"/>
        <el-table-column v-if="showSort" prop="sort_order" label="排序" width="75"/>
        <el-table-column label="状态" width="85"><template #default="{row}"><StatusLabel :tone="row.is_active?'success':'neutral'">{{row.is_active?'启用':'停用'}}</StatusLabel></template></el-table-column>
        <el-table-column label="默认选项" min-width="100"><template #default="{row}">{{row.is_default?'默认':'—'}}</template></el-table-column>
        <el-table-column label="操作" fixed="right" width="80"><template #default="{row}"><el-button link type="primary" :disabled="loading||busy" @click="edit(row)">编辑</el-button></template></el-table-column>
      </el-table>
    </ListWorkspace>
    <p class="settings-muted base-data-help">预置编码与名称保持稳定；可调整启用状态、默认选项和显示顺序。</p>
  </template>
  <el-dialog v-if="editing" :model-value="true" :title="editing.category==='currency'?'编辑币种':'编辑计量单位'" width="min(440px,94vw)" :close-on-click-modal="false" :before-close="done=>requestClose().then(ok=>ok&&done())" class="crm-editor-dialog base-data-dialog">
    <form @submit.prevent="save"><div class="base-data-edit">
      <p><strong>{{editing.name}}</strong> · {{editing.code}}</p>
      <label><input v-model="editing.is_active" type="checkbox" :disabled="busy||editing.is_default"/> 启用</label>
      <label><input v-model="editing.is_default" type="checkbox" :disabled="busy||baseData.find(i=>i.category===editing.category&&i.code===editing.code)?.is_default" @change="editing.is_default&&(editing.is_active=true)"/> 设为{{editing.category==='currency'?'新建报价默认币种':'后备默认单位'}}</label>
      <small v-if="editing.is_default">当前为默认选项。如需停用，请先将其他启用项设为默认。</small>
      <label>显示顺序 <span class="required-mark">*</span><input v-model="editing.sort_order" type="number" min="0" max="9999" step="1" required :disabled="busy" aria-label="显示顺序"/></label>
      <small>数值越小，显示越靠前。</small>
      <label>修改原因 <span class="required-mark">*</span><textarea v-model.trim="editing.reason" maxlength="2000" required rows="2" :disabled="busy" aria-label="修改原因"/></label>
      <p v-if="error" role="alert" class="base-data-error">{{error}}</p>
    </div><div class="customer-form-actions"><el-button :disabled="busy" @click="requestClose">取消</el-button><el-button native-type="submit" type="primary" :loading="busy">保存</el-button></div></form>
  </el-dialog>
</section>
</template>
<style scoped>
.base-data-tabs{display:flex;gap:8px;flex-wrap:wrap;margin:var(--s3) 0 var(--s4)}
.base-data-tabs .el-button{margin:0}
.base-data-error{color:var(--danger);font-size:13px}
.base-data-edit{padding:16px 24px;display:grid;gap:12px}
.base-data-edit label{display:grid;gap:6px}
.base-data-edit label:has(input[type=checkbox]){display:flex;align-items:center;gap:6px}
.base-data-dialog input[type=checkbox]{width:14px;height:14px;min-height:14px;padding:0}
.base-data-edit small{color:var(--muted)}
.base-data-help{font-size:12px;margin:10px 0 16px}
.base-data-filter{display:grid;gap:6px;width:130px}
.base-data-filter label{font-size:12px;color:var(--muted)}
.base-data-list :deep(.crm-heading){display:none}
.base-data-list :deep(.crm-register){border:0;border-radius:0;padding:0;background:transparent}
@media(max-width:600px){.base-data-filter{width:100%}}
</style>
