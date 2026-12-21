<script setup>
import { computed,ref,watch,onMounted,onBeforeUnmount } from 'vue'
import axios from 'axios'
import {useRoute,useRouter} from 'vue-router'
import ColumnFilter from '../../components/common/ColumnFilter.vue'
import {loadBaseData,units} from '../../stores/baseData.js'
import { ElMessage,ElMessageBox } from 'element-plus'
import { Search } from '@element-plus/icons-vue'
import { currentUser,canWrite,isAdmin } from '../../stores/auth.js'
import { useRegister } from '../../composables/useRegister.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { keySpecs,specText,purposes,deliveryStates,display } from '../../utils/productWorkspace.js'
import { productReadiness } from '../../utils/productReadiness.js'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import { loadProductOptions,productOptions,categoryLabel } from '../../stores/productCatalog.js'
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import ProductBatch from '../../components/ProductBatch.vue'
import ProductDetail from '../../components/ProductDetail.vue'
import ProductEditor from '../../components/ProductEditor.vue'
import RowActions from '../../components/common/RowActions.vue'
import {Setting} from '@element-plus/icons-vue'
import ProductCategorySelect from '../../components/common/ProductCategorySelect.vue'
const keyword=usePageQuery('keyword'),category=usePageQuery('category'),kind=usePageQuery('kind'),active=usePageQuery('active'),selectedId=usePageQuery('product', { record:true })
const usage=usePageQuery('usage'),scope=usePageQuery('scope'),process=usePageQuery('process'),material=usePageQuery('material'),deliveryState=usePageQuery('delivery_state')
const model=usePageQuery('model'),unit=usePageQuery('unit'),route=useRoute(),router=useRouter()
const lifecycle=usePageQuery('lifecycle_status')
const filters=()=>({lifecycle_status:lifecycle.value,model:model.value,unit:unit.value,keyword:keyword.value,category_id:category.value,kind:kind.value,active:active.value,scope:scope.value,process:process.value,material:material.value,delivery_state:deliveryState.value,...(usage.value?{[usage.value]:'1'}:{})})
const {data,loading,error,refresh}=useRegister('/api/products',filters,selectedId,{retainData:true})
const detail=computed(()=>data.value?.selected?.product_id===selectedId.value?data.value.selected:null)
const {filtersActive,resetFilters}=useQueryFilterReset({keyword,category,kind,active,lifecycle_status:lifecycle,usage,scope,process,material,delivery_state:deliveryState,model,unit},{},()=>tags.value)
const editorOpen=ref(false),editing=ref(null),busy=ref(false),exporting=ref(false),tab=ref('basic'),optionError=ref('')
const section=ref('boms'),copySource=ref(null),batch=ref(''),selectedRows=ref([]),table=ref(null)
const usageOptions=[{value:'sell',label:'可销售'},{value:'purchase',label:'可采购'},{value:'manufacture',label:'可制造'},{value:'stock',label:'可库存'}]
const stateOptions=['开发中','启用','停用']
const unitOptions=computed(()=>{const rows=units.value.map(u=>({value:u.code,label:u.code+(u.name!==u.code?' · '+u.name:'')+(u.is_active?'':'（已停用）')}));if(unit.value&&!rows.some(u=>u.value===unit.value))rows.unshift({value:unit.value,label:unit.value});return rows})
const categoryDraft=ref({category:'',kind:''}),advancedDraft=ref({scope:'',process:'',delivery_state:'',material:''})
const advancedValues=()=>({scope:scope.value,process:process.value,delivery_state:deliveryState.value,material:material.value})
const advancedCount=computed(()=>Object.values(advancedValues()).filter(Boolean).length)
const categorySummary=computed(()=>{const row=productOptions.value.category_records.find(c=>c.category_id===category.value);return category.value||kind.value?'分类 / 类型筛选：'+[category.value?'分类 '+(category.value==='unclassified'?'未分类':row?categoryLabel(row):category.value):'',kind.value?'类型 '+kind.value:''].filter(Boolean).join('；'):'筛选分类 / 类型'})
const advancedSummary=computed(()=>{const v=advancedValues();return advancedCount.value?'更多筛选：'+[v.scope?'适用范围 '+(productOptions.value.scopes[v.scope]||v.scope):'',v.process?'制造工艺 '+(productOptions.value.processes.find(p=>p.code===v.process)?.name||v.process):'',v.delivery_state?'交付状态 '+v.delivery_state:'',v.material?'材料牌号 '+v.material:''].filter(Boolean).join('；'):'更多筛选'})
function applyFilters(values){const query={...route.query};for(const [key,value] of Object.entries(values))query[key]=value||undefined;delete query.page;return router.replace({query})}
function applyCategory({clear}){return applyFilters(clear?{category:'',kind:''}:categoryDraft.value)}
function applyAdvanced({clear}){return applyFilters(clear?{scope:'',process:'',delivery_state:'',material:''}:{...advancedDraft.value,material:advancedDraft.value.material.trim()})}

const batchRows=ref([])
function startBatch(mode){
  batchRows.value=[...selectedRows.value]
  batch.value=mode
}
function open(row,target='basic'){
  tab.value=target
  if(target==='business')section.value='boms'
  selectedId.value=row.product_id
}
watch(selectedId,(id,previous)=>{if(previous)tab.value='basic'})
function copy(row){editing.value=null;copySource.value=row;editorOpen.value=true}
function closeEditor(){editorOpen.value=false;copySource.value=null}
const columnLabels={model:'规格型号',drawing:'图号 / 版本',material:'材料牌号',spec:'关键规格',category:'分类 / 类型',delivery:'交付状态',unit:'基本单位',usage:'业务用途',status:'状态',technical:'技术资料',boms:'启用 BOM',time:'更新时间'}
const defaults=['model','drawing','material','spec','category','delivery','status','technical','boms']
const readiness=computed(()=>new Map((data.value?.items||[]).map(row=>[row.product_id,productReadiness(row)])))
function visibleSpecs(row){
  return keySpecs(row).filter(f=>!(shown('drawing')&&['drawing_number','drawing_revision'].includes(f.key))&&!(shown('material')&&f.key==='material'))
}
const preferenceKey='industrial.product.columns.'+currentUser.value?.user_id
function readColumns(){
  try{
    const saved=JSON.parse(localStorage.getItem(preferenceKey))
    if(Array.isArray(saved))return saved.filter(k=>Object.hasOwn(columnLabels,k))
  }catch{}
  return [...defaults]
}
const columns=ref(readColumns())
watch(columns,v=>{try{localStorage.setItem(preferenceKey,JSON.stringify(v))}catch{ElMessage.warning('列设置仅本次有效')}},{deep:true})
function shown(key){return columns.value.includes(key)}
const tags=computed(()=>{
  const processName=productOptions.value.processes.find(p=>p.code===process.value)?.name
  const categoryRow=productOptions.value.category_records.find(c=>c.category_id===category.value)
  return [
    ['keyword','搜索',keyword.value],['category','分类',category.value==='unclassified'?'未分类':categoryRow?categoryLabel(categoryRow):category.value],
    ['kind','类型',kind.value],['model','型号',model.value],['unit','单位',unit.value],
    ['active','启用状态',active.value?(active.value==='1'?'启用':'未启用'):''],['lifecycle_status','状态',lifecycle.value],
    ['usage','用途',usageOptions.find(o=>o.value===usage.value)?.label||usage.value],['scope','范围',productOptions.value.scopes[scope.value]||scope.value],
    ['process','工艺',processName||process.value],['delivery_state','交付',deliveryState.value],['material','材料',material.value]
  ].filter(t=>t[2])
})
function clearSelection(){table.value?.clearSelection();selectedRows.value=[]}
watch(()=>data.value?.items,clearSelection)
function batchSaved(){batch.value='';clearSelection();refresh()}
function rowAction(key,row){
  if(key==='copy')copy(row)
  if(key==='boms')open(row,'business')
  if(key==='changes')open(row,'changes')
  if(key==='state')changeState(row)
  if(key==='delete')remove(row)
}
async function options(){try{await Promise.all([loadProductOptions(),loadBaseData()]);optionError.value=''}catch{optionError.value='筛选选项读取失败，请重试'}}
onMounted(options)
const editSection=ref('base')
function edit(row=null,section='base'){editSection.value=section;copySource.value=null;editing.value=row;editorOpen.value=true}
async function saved(result){closeEditor();if(selectedId.value===result.product_id)await refresh();else selectedId.value=result.product_id
 if(result.duplicate_count)ElMessage.warning('产品已保存；另有 '+result.duplicate_count+' 条相同名称和规格的档案，请核对重复建档。');else ElMessage.success('产品已保存')}
async function changeState(row){if(busy.value)return;busy.value=true
 try{const label=row.is_active?'停用':'启用';const {value}=await ElMessageBox.prompt('请填写'+label+'原因。停用不会改写历史单据。',label+'产品',{inputValidator:v=>Boolean(v?.trim())||'请填写原因',confirmButtonText:label,cancelButtonText:'取消'})
 await axios.patch('/api/products',{product_id:row.product_id,version:row.version,action:row.is_active?'disable':'enable',reason:value.trim()});await refresh();ElMessage.success('产品状态已更新')
 }catch(cause){if(cause!=='cancel'&&cause!=='close')ElMessage.error(cause.response?.data?.error||'状态修改失败，请刷新后重试')}finally{busy.value=false}}
async function remove(row){if(busy.value)return;busy.value=true
 try{await ElMessageBox.confirm('确认删除产品「'+row.product_name+'」？仅未被业务引用的产品可删除。','删除产品',{type:'warning',confirmButtonText:'确认删除',cancelButtonText:'取消'});await axios.delete('/api/products',{data:{product_id:row.product_id,version:row.version}});if(selectedId.value===row.product_id)selectedId.value='';await refresh();ElMessage.success('产品已删除')
 }catch(cause){if(cause!=='cancel'&&cause!=='close')ElMessage.error(cause.response?.data?.error||'产品删除失败，请刷新后重试')}finally{busy.value=false}}
let exportRequest
onBeforeUnmount(()=>exportRequest?.abort())
async function exportProducts(){if(exporting.value)return;exporting.value=true;exportRequest=new AbortController()
 try{const response=await axios.get('/api/products/export',{params:filters(),responseType:'blob',signal:exportRequest.signal,timeout:120000});if(!response.headers['content-type']?.startsWith('text/csv'))throw Error('产品导出响应无效')
 const url=URL.createObjectURL(response.data),a=document.createElement('a');a.href=url;a.download='产品资料.csv';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)
 }catch(cause){if(!axios.isCancel(cause)){let message='产品导出失败，请重试';if(cause.response?.data instanceof Blob){try{message=JSON.parse(await cause.response.data.text()).error||message}catch{/* JSON unavailable */}}ElMessage.error(message)}}finally{exporting.value=false}}
const time=value=>value?new Date(value).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'—'
</script>
<template>
  <ProductEditor v-if="editorOpen" :product="editing" :initial-section="editing?editSection:'base'" :copy-source="copySource" @close="closeEditor" @saved="saved"/>
  <ProductBatch v-if="batch" :mode="batch" :rows="batchRows" @close="batch=''" @saved="batchSaved"/>
<DocumentWorkspace record label="产品管理" :selected="selectedId" :rows="data?.items" id-key="product_id"
  :ready="Boolean(detail)" :loading="loading" :error="error" :busy="busy" @select="selectedId=$event" @retry="refresh()">
<ListWorkspace title="产品管理" register-label="产品档案"
  :loading="loading" :error="error" :has-data="Boolean(data)" :total="data?.total" count-unit="项产品"
  :page="data?.page" :page-size="data?.page_size" :refresh="()=>refresh()"
  :export-action="exportProducts" :disabled="busy||exporting" :export-disabled="!data||Boolean(error)"
  :filters-active="filtersActive" :reset-filters="resetFilters" create-label="新增产品"
  @create="edit()" @page-change="refresh">
<template #heading-actions>
  <router-link v-if="isAdmin" :to="{name:'system.configuration',query:{tab:'base-data',catalog:'product-categories',category:category||undefined}}">分类与参数模板</router-link>
</template>
<template #toolbar-actions>
    <el-popover trigger="click" width="210" placement="bottom-end">
      <template #reference><el-button :icon="Setting" text>显示列</el-button></template>
      <el-checkbox-group v-model="columns" class="column-choices">
        <el-checkbox v-for="(label,key) in columnLabels" :key="key" :value="key">{{label}}</el-checkbox>
      </el-checkbox-group>
      <el-button text type="primary" @click="columns=[...defaults]">恢复默认列</el-button>
    </el-popover>
    <el-button v-if="canWrite" :disabled="busy || exporting" @click="startBatch('import')">批量导入</el-button>
</template>
<template #selection>
  <div v-if="selectedRows.length" class="workspace-selection">
    <strong>已选 {{selectedRows.length}} 项</strong>
    <el-button link type="primary" :disabled="selectedRows.length<2||selectedRows.length>4" @click="startBatch('compare')">规格对比（2–4 项）</el-button>
    <el-button v-if="canWrite" link type="primary" :disabled="busy||loading||Boolean(error)" @click="startBatch('edit')">批量修改</el-button>
    <el-button text @click="clearSelection">取消选择</el-button>
  </div>
</template>
<template #filters>
<div class="crm-search-field"><label for="product-search">搜索产品</label><el-input id="product-search" v-model="keyword" :prefix-icon="Search" clearable placeholder="产品名称、编号、型号或关键参数"/></div>
<ColumnFilter clear-label="清空更多筛选" label="更多" :trigger-label="'更多筛选'+(advancedCount?'（'+advancedCount+'）':'')" :active-override="Boolean(advancedCount)" :summary="advancedSummary" :width="300" @open="advancedDraft=advancedValues()" @apply="applyAdvanced"><template #fields>
<label class="product-filter-field">适用范围<select v-model="advancedDraft.scope" aria-label="筛选适用范围"><option value="">全部范围</option><option v-for="[key,label] in Object.entries(productOptions.scopes)" :key="key" :value="key">{{label}}</option></select></label>
<label class="product-filter-field">制造工艺<select v-model="advancedDraft.process" aria-label="筛选制造工艺"><option value="">全部工艺</option><option v-for="p in productOptions.processes" :key="p.code" :value="p.code">{{p.name}}</option></select></label>
<label class="product-filter-field">交付状态<select v-model="advancedDraft.delivery_state" aria-label="筛选交付状态"><option value="">全部交付状态</option><option v-for="value in ['毛坯','粗加工','精加工','装配成品']" :key="value">{{value}}</option></select></label>
<label class="product-filter-field">材料牌号<input v-model="advancedDraft.material" aria-label="筛选材料牌号" maxlength="100" placeholder="精确材料牌号"/></label>
</template></ColumnFilter>
</template>

<p v-if="optionError" role="alert">{{optionError}} <el-button text @click="options">重试</el-button></p>
<el-table ref="table" :data="data?.items" row-key="product_id" :row-class-name="({row})=>row.product_id===selectedId?'crm-row-selected':''"
  @selection-change="rows=>selectedRows=rows" @row-click="(row,column)=>{if(column?.type!=='selection'&&column?.label!=='操作')open(row)}">
<el-table-column type="selection" width="42" :selectable="()=>!loading&&!error"/>
<el-table-column label="产品名称 / 编号" min-width="188"><template #default="{row}"><el-button link class="crm-record-link" @click.stop="open(row)">{{row.product_name}}</el-button><span class="crm-secondary">{{row.product_code}}</span></template></el-table-column>
<el-table-column v-if="shown('model')" prop="product_model" label="规格型号" min-width="122" show-overflow-tooltip><template #header><ColumnFilter label="规格型号" :model-value="model" :allow-empty="false" :maxlength="100" @apply="({value})=>applyFilters({model:value})"/></template></el-table-column>
<el-table-column v-if="shown('drawing')" label="图号 / 版本" min-width="142">
  <template #default="{row}">{{display(row.attributes?.drawing_number)}}
    <span v-if="row.attributes?.drawing_revision" class="crm-secondary">{{row.attributes.drawing_revision}}</span>
  </template>
</el-table-column>
<el-table-column v-if="shown('material')" label="材料牌号" min-width="115">
  <template #header><ColumnFilter label="材料牌号" :model-value="material" :allow-empty="false" placeholder="输入完整材料牌号" @apply="applyFilters({material:$event.value})"/></template>
  <template #default="{row}">{{display(row.attributes?.material)}}</template>
</el-table-column>
<el-table-column v-if="shown('spec')" label="关键规格" min-width="158">
  <template #default="{row}">
    <span v-if="!visibleSpecs(row).length">—</span>
    <div v-else class="product-specs"><span v-for="f in visibleSpecs(row).slice(0,3)" :key="f.key"><small>{{f.label}}</small> {{specText(f)}}</span><el-tooltip v-if="visibleSpecs(row).length>3" :content="visibleSpecs(row).map(f=>f.label+' '+specText(f)).join('，')"><small tabindex="0">另 {{visibleSpecs(row).length-3}} 项</small></el-tooltip></div>
  </template>
</el-table-column>
<el-table-column v-if="shown('category')" label="分类 / 类型" min-width="132"><template #header><ColumnFilter label="分类 / 类型" :active-override="Boolean(category||kind)" :summary="categorySummary" :width="320" @open="categoryDraft={category,kind}" @apply="applyCategory"><template #fields><div class="product-filter-field"><label>产品分类</label><ProductCategorySelect :teleported="false" v-model="categoryDraft.category" :scope="scope||undefined" filter unclassified label="筛选产品分类" placeholder="全部分类（含下级）"/></div><label class="product-filter-field">产品类型<select v-model="categoryDraft.kind" aria-label="筛选产品类型"><option value="">全部类型</option><option v-for="value in productOptions.types" :key="value" :value="value">{{value}}</option></select></label></template></ColumnFilter></template><template #default="{row}"><span :title="row.category_path">{{row.category}}</span><span v-if="row.classification_pending&&row.legacy_classification" class="crm-secondary">原：{{row.legacy_classification.name}} · 待分类</span><span class="crm-secondary">{{row.product_type}}</span></template></el-table-column>
<el-table-column v-if="shown('delivery')" prop="delivery_state" label="交付状态" min-width="116">
  <template #header><ColumnFilter label="交付状态" :model-value="deliveryState" :options="deliveryStates" :allow-empty="false" @apply="applyFilters({delivery_state:$event.value})"/></template>
  <template #default="{row}">{{display(row.delivery_state)}}</template>
</el-table-column>
<el-table-column v-if="shown('unit')" prop="unit" label="单位" min-width="86"><template #header><ColumnFilter label="单位" :model-value="unit" :options="unitOptions" @apply="({value})=>applyFilters({unit:value})"/></template></el-table-column><el-table-column v-if="shown('usage')" label="业务用途" min-width="124"><template #header><ColumnFilter label="业务用途" :model-value="usage" :options="usageOptions" @apply="({value})=>applyFilters({usage:value})"/></template><template #default="{row}"><div class="product-uses"><span v-for="purpose in purposes(row)" :key="purpose">{{purpose}}</span><template v-if="!purposes(row).length">—</template></div></template></el-table-column><el-table-column v-if="shown('status')" label="状态" min-width="90"><template #header><ColumnFilter label="状态" :model-value="lifecycle" :options="stateOptions" @apply="({value})=>applyFilters({active:'',lifecycle_status:value})"/></template><template #default="{row}"><span class="crm-status" :data-tone="row.is_active?'success':'neutral'">{{row.lifecycle_status||(row.is_active?'启用':'停用')}}</span><span v-if="!row.unit_enabled" class="crm-secondary sales-warning">单位已停用</span></template></el-table-column>
<el-table-column v-if="shown('technical')" label="技术资料" min-width="112">
  <template #default="{row}">
    <span v-if="readiness.has(row.product_id)" :title="readiness.get(row.product_id).note"
      :class="{'technical-warning':readiness.get(row.product_id).label==='待完善'}">
      {{readiness.get(row.product_id).label}}
      <small class="crm-secondary" v-if="readiness.get(row.product_id).total">{{readiness.get(row.product_id).count}} / {{readiness.get(row.product_id).total}} 项</small>
    </span>
  </template>
</el-table-column>
<el-table-column v-if="shown('boms')" label="启用 BOM" min-width="86" align="right">
  <template #default="{row}"><el-button link type="primary" :aria-label="row.product_name+' 的关联 BOM'" @click.stop="open(row,'business')">{{row.active_bom_count|| (row.can_manufacture?'待补 BOM':'—')}}</el-button><small v-if="row.can_manufacture" class="muted" style="display:block">{{row.process_ready?'工艺已发布':'待补工艺'}}</small></template>
</el-table-column>
<el-table-column v-if="shown('time')" label="更新时间" min-width="160"><template #default="{row}">{{time(row.updated_at)}}</template></el-table-column>
<el-table-column label="操作" :width="canWrite?114:66" fixed="right">
  <template #default="{row}">
    <RowActions :label="row.product_name" :disabled="busy||loading||Boolean(error)" @command="cmd=>rowAction(cmd,row)">
      <el-button v-if="canWrite" link type="primary" :disabled="busy||loading||Boolean(error)" @click="edit(row)">编辑</el-button>
      <template #menu>
          <el-dropdown-item v-if="canWrite" command="copy">复制新增</el-dropdown-item>
          <el-dropdown-item command="boms">查看关联 BOM</el-dropdown-item>
          <el-dropdown-item command="changes">查看变更记录</el-dropdown-item>
          <el-dropdown-item v-if="canWrite" divided command="state">{{row.is_active?'停用':'启用'}}产品</el-dropdown-item>
          <el-dropdown-item v-if="canWrite" :disabled="Number(row.reference_count)>0" command="delete">{{Number(row.reference_count)>0?'已引用，不可删除':'删除产品'}}</el-dropdown-item>
      </template>
    </RowActions>
  </template>
</el-table-column>
<template #empty><div class="crm-empty"><h3>{{filtersActive?'没有找到匹配的产品':'还没有产品档案'}}</h3><p>{{filtersActive?'尝试其他关键词，或重置筛选条件。':canWrite?'从下方新增产品，统一维护报价和 BOM 使用的产品资料。':'请联系具有产品维护权限的人员新增产品。'}}</p></div></template></el-table>
</ListWorkspace>
<template #document>
  <ProductDetail v-if="detail" v-model:tab="tab" v-model:section="section" :detail="detail" :busy="busy||loading||Boolean(error)"
    @edit="edit(detail)" @edit-spec="edit(detail,'spec')" @copy="copy(detail)"/>
</template>
</DocumentWorkspace>
</template>
<style scoped>
.product-filter-field{display:flex;flex-direction:column;gap:6px;margin-bottom:12px;font-size:12px;color:var(--muted)}.product-filter-field>input,.product-filter-field>select{box-sizing:border-box;width:100%;min-height:var(--control-height);border:1px solid var(--edge);border-radius:var(--radius-control);background:var(--surface);color:var(--text);padding:0 8px;font:400 var(--type-body) var(--font-ui)}.product-filter-field>input:focus-visible,.product-filter-field>select:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.technical-warning{color:var(--el-color-warning-dark-2)}
.product-specs,.product-uses {display:flex;gap:4px 10px;flex-wrap:wrap;line-height:18px}
.product-uses {gap:4px}
.product-uses span {font-size:var(--type-small);background:var(--canvas);padding:0 5px;border-radius:var(--radius-control)}
.column-choices {display:grid;grid-template-columns:1fr}
</style>
