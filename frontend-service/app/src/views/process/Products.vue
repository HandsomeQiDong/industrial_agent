<script setup>
import { computed,ref,watch,nextTick,onMounted,onBeforeUnmount } from 'vue'
import axios from 'axios'
import {useRoute,useRouter} from 'vue-router'
import ColumnFilter from '../../components/common/ColumnFilter.vue'
import {loadBaseData,units} from '../../stores/baseData.js'
import { ElMessage,ElMessageBox } from 'element-plus'
import { Search } from '@element-plus/icons-vue'
import { canWrite,isAdmin } from '../../stores/auth.js'
import { useRegister } from '../../composables/useRegister.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useResource } from '../../composables/useResource.js'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import { loadProductOptions,productOptions,categoryLabel,productSpecification } from '../../stores/productCatalog.js'
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import RequestState from '../../components/RequestState.vue'
import ProductEditor from '../../components/ProductEditor.vue'
import ProductAttributes from '../../components/ProductAttributes.vue'
import ProductCategorySelect from '../../components/common/ProductCategorySelect.vue'
const keyword=usePageQuery('keyword'),category=usePageQuery('category'),kind=usePageQuery('kind'),active=usePageQuery('active'),selectedId=usePageQuery('product')
const usage=usePageQuery('usage'),scope=usePageQuery('scope'),process=usePageQuery('process'),material=usePageQuery('material'),deliveryState=usePageQuery('delivery_state')
const model=usePageQuery('model'),unit=usePageQuery('unit'),route=useRoute(),router=useRouter()
const filters=()=>({model:model.value,unit:unit.value,keyword:keyword.value,category_id:category.value,kind:kind.value,active:active.value,scope:scope.value,process:process.value,material:material.value,delivery_state:deliveryState.value,...(usage.value?{[usage.value]:'1'}:{})})
const {data,loading,error,refresh}=useRegister('/api/products',filters,selectedId,{retainData:true})
const detail=computed(()=>data.value?.selected)
const {filtersActive,resetFilters}=useQueryFilterReset({keyword,category,kind,active,usage,scope,process,material,delivery_state:deliveryState,model,unit})
const editorOpen=ref(false),editing=ref(null),busy=ref(false),exporting=ref(false),tab=ref('basic'),optionError=ref('')
const pages=ref({boms:1,quotes:1,orders:1,changes:1})
const usageOptions=[{value:'sell',label:'可销售'},{value:'purchase',label:'可采购'},{value:'manufacture',label:'可制造'},{value:'stock',label:'可库存'}]
const stateOptions=[{value:'1',label:'启用'},{value:'0',label:'停用'}]
const unitOptions=computed(()=>{const rows=units.value.map(u=>({value:u.code,label:u.code+(u.name!==u.code?' · '+u.name:'')+(u.is_active?'':'（已停用）')}));if(unit.value&&!rows.some(u=>u.value===unit.value))rows.unshift({value:unit.value,label:unit.value});return rows})
const categoryDraft=ref({category:'',kind:''}),advancedDraft=ref({scope:'',process:'',delivery_state:'',material:''})
const advancedValues=()=>({scope:scope.value,process:process.value,delivery_state:deliveryState.value,material:material.value})
const advancedCount=computed(()=>Object.values(advancedValues()).filter(Boolean).length)
const categorySummary=computed(()=>{const row=productOptions.value.category_records.find(c=>c.category_id===category.value);return category.value||kind.value?'分类 / 类型筛选：'+[category.value?'分类 '+(category.value==='unclassified'?'未分类':row?categoryLabel(row):category.value):'',kind.value?'类型 '+kind.value:''].filter(Boolean).join('；'):'筛选分类 / 类型'})
const advancedSummary=computed(()=>{const v=advancedValues();return advancedCount.value?'更多筛选：'+[v.scope?'适用范围 '+(productOptions.value.scopes[v.scope]||v.scope):'',v.process?'制造工艺 '+(productOptions.value.processes.find(p=>p.code===v.process)?.name||v.process):'',v.delivery_state?'交付状态 '+v.delivery_state:'',v.material?'材料牌号 '+v.material:''].filter(Boolean).join('；'):'更多筛选'})
function applyFilters(values){const query={...route.query};for(const [key,value] of Object.entries(values))query[key]=value||undefined;delete query.page;return router.replace({query})}
function applyCategory({clear}){return applyFilters(clear?{category:'',kind:''}:categoryDraft.value)}
function applyAdvanced({clear}){return applyFilters(clear?{scope:'',process:'',delivery_state:'',material:''}:{...advancedDraft.value,material:advancedDraft.value.material.trim()})}

const workspace=useResource(async(id,page,signal)=>{try{return (await axios.get('/api/products/workspace',{params:{product_id:id,...Object.fromEntries(Object.entries(page).map(([k,v])=>[k+'_page',v]))},signal,timeout:15000})).data}catch(cause){throw Error(cause.response?.data?.error||'关联资料读取失败，请重试')}})
function loadWorkspace(){if(selectedId.value&&detail.value?.product_id===selectedId.value)return workspace.load(selectedId.value,{...pages.value})}
watch(selectedId,()=>{pages.value={boms:1,quotes:1,orders:1,changes:1};tab.value='basic'})
const registerPanel=ref(null),detailPanel=ref(null)
let revealed=''
watch(detail,async value=>{loadWorkspace();if(!value){revealed='';return}if(revealed===value.product_id)return;revealed=value.product_id;await nextTick();if(detailPanel.value&&registerPanel.value?.registerElement&&detailPanel.value.getBoundingClientRect().top>=registerPanel.value.registerElement.getBoundingClientRect().bottom)detailPanel.value.scrollIntoView({block:'start'})})
function pageChange(name,value){pages.value[name]=value;return loadWorkspace()}
async function options(){try{await Promise.all([loadProductOptions(),loadBaseData()]);optionError.value=''}catch{optionError.value='筛选选项读取失败，请重试'}}
onMounted(options)
function edit(row=null){editing.value=row;editorOpen.value=true}
async function saved(result){editorOpen.value=false;if(selectedId.value===result.product_id)await refresh();else selectedId.value=result.product_id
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
const labels={product_code:'产品编号',product_name:'产品名称',product_model:'规格型号',category_path:'产品分类路径',manufacturing_processes:'制造工艺',delivery_state:'交付状态',supply_mode:'供应方式',lifecycle_status:'生命周期',product_type:'产品类型',unit:'基本单位',dn:'公称通径 DN',pressure:'公称压力',material:'阀体材质',connection:'连接方式',actuator:'驱动方式',technical_requirements:'标准技术说明',can_sell:'可销售',can_purchase:'可采购',can_manufacture:'可制造',can_stock:'可库存',stock_category:'库存类别',template_revision:'属性模板版本',attributes:'品类属性',is_active:'启用状态',remark:'备注'}
const display=value=>typeof value==='boolean'?(value?'是':'否'):value&&typeof value==='object'?JSON.stringify(value):value||'—'
const time=value=>value?new Date(value).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'—'
const changes=entry=>Object.entries(labels).filter(([key])=>entry.before_data?.[key]!==entry.after_data?.[key])
</script>
<template>
<ListWorkspace ref="registerPanel" title="产品管理" register-label="产品档案"
  :loading="loading" :error="error" :has-data="Boolean(data)" :total="data?.total" count-unit="项产品"
  :page="data?.page" :page-size="data?.page_size" :refresh="()=>refresh()"
  :export-action="exportProducts" :disabled="busy||exporting" :export-disabled="!data||Boolean(error)"
  :filters-active="filtersActive" :reset-filters="resetFilters" create-label="新增产品" :detail-active="Boolean(selectedId)"
  @create="edit()" @page-change="refresh">
<template #heading-actions><router-link v-if="isAdmin" :to="{name:'system.product-categories'}">分类与参数模板 →</router-link></template>
<template #dialogs><ProductEditor v-if="editorOpen" :product="editing" @close="editorOpen=false" @saved="saved"/></template>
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
<el-table :data="data?.items" row-key="product_id" :row-class-name="({row})=>row.product_id===selectedId?'crm-row-selected':''" @row-click="row=>selectedId=row.product_id">
<el-table-column label="产品名称 / 编号" min-width="220"><template #default="{row}"><el-button link class="crm-record-link" @click.stop="selectedId=row.product_id">{{row.product_name}}</el-button><span class="crm-secondary">{{row.product_code}}</span></template></el-table-column>
<el-table-column prop="product_model" label="规格型号" min-width="155" show-overflow-tooltip><template #header><ColumnFilter label="规格型号" :model-value="model" :allow-empty="false" :maxlength="100" @apply="({value})=>applyFilters({model:value})"/></template></el-table-column><el-table-column label="关键规格" min-width="160" show-overflow-tooltip><template #default="{row}">{{productSpecification(row)||'—'}}</template></el-table-column><el-table-column label="分类 / 类型" min-width="150"><template #header><ColumnFilter label="分类 / 类型" :active-override="Boolean(category||kind)" :summary="categorySummary" :width="320" @open="categoryDraft={category,kind}" @apply="applyCategory"><template #fields><div class="product-filter-field"><label>产品分类</label><ProductCategorySelect :teleported="false" v-model="categoryDraft.category" :scope="scope||undefined" filter unclassified label="筛选产品分类" placeholder="全部分类（含下级）"/></div><label class="product-filter-field">产品类型<select v-model="categoryDraft.kind" aria-label="筛选产品类型"><option value="">全部类型</option><option v-for="value in productOptions.types" :key="value" :value="value">{{value}}</option></select></label></template></ColumnFilter></template><template #default="{row}"><span :title="row.category_path">{{row.category}}</span><span v-if="row.classification_pending&&row.legacy_classification" class="crm-secondary">原：{{row.legacy_classification.name}} · 待分类</span><span class="crm-secondary">{{row.product_type}}</span></template></el-table-column><el-table-column prop="unit" label="基本单位" min-width="130"><template #header><ColumnFilter label="基本单位" :model-value="unit" :options="unitOptions" @apply="({value})=>applyFilters({unit:value})"/></template></el-table-column><el-table-column label="业务用途" min-width="155"><template #header><ColumnFilter label="业务用途" :model-value="usage" :options="usageOptions" @apply="({value})=>applyFilters({usage:value})"/></template><template #default="{row}">{{[['can_sell','销售'],['can_purchase','采购'],['can_manufacture','制造'],['can_stock','库存']].filter(([key])=>row[key]).map(([,label])=>label).join(' / ')||'—'}}</template></el-table-column><el-table-column label="状态" min-width="110"><template #header><ColumnFilter label="状态" :model-value="active" :options="stateOptions" @apply="({value})=>applyFilters({active:value})"/></template><template #default="{row}"><span class="crm-status" :data-tone="row.is_active?'success':'neutral'">{{row.lifecycle_status||(row.is_active?'启用':'停用')}}</span><span v-if="!row.unit_enabled" class="crm-secondary sales-warning">单位已停用</span></template></el-table-column>
<el-table-column prop="active_bom_count" label="启用 BOM 数" min-width="110" align="right"/><el-table-column label="更新时间" min-width="160"><template #default="{row}">{{time(row.updated_at)}}</template></el-table-column>
<el-table-column v-if="canWrite" label="操作" width="180" fixed="right"><template #default="{row}"><el-button link type="primary" :disabled="busy" @click.stop="edit(row)">编辑</el-button><el-button link :disabled="busy" @click.stop="changeState(row)">{{row.is_active?'停用':'启用'}}</el-button><el-tooltip :content="row.reference_count?'已被引用，请使用停用':'删除未引用的产品'"><span><el-button link type="danger" :disabled="busy||Number(row.reference_count)>0" @click.stop="remove(row)">删除</el-button></span></el-tooltip></template></el-table-column>
<template #empty><div class="crm-empty"><h3>{{filtersActive?'没有找到匹配的产品':'还没有产品档案'}}</h3><p>{{filtersActive?'尝试其他关键词，或重置筛选条件。':canWrite?'从下方新增产品，统一维护报价和 BOM 使用的产品资料。':'请联系具有产品维护权限的人员新增产品。'}}</p></div></template></el-table>
<template #detail>
<section v-if="selectedId" ref="detailPanel" class="crm-detail product-detail" aria-label="产品详情">
<div class="crm-detail-toolbar"><h2>产品详情</h2><el-button text @click="selectedId=''">收起</el-button></div>
<template v-if="detail">
<div class="crm-detail-identity">
  <div><h3>{{detail.product_name}}</h3><span class="crm-secondary">{{detail.product_code}} · {{detail.product_model||'定制品'}}</span></div>
  <div class="actions"><span class="crm-status" :data-tone="detail.is_active?'success':'neutral'">{{detail.is_active?'启用':'停用'}}</span>
    <el-button v-if="canWrite" :disabled="busy" @click="edit(detail)">编辑产品</el-button>
  </div>
</div>
<el-tabs v-model="tab"><el-tab-pane label="基本资料" name="basic"/><el-tab-pane label="品类属性" name="technical"/><el-tab-pane label="库存资料" name="inventory"/><el-tab-pane label="关联 BOM" name="boms"/><el-tab-pane label="关联业务" name="business"/><el-tab-pane label="变更记录" name="changes"/></el-tabs>
<div v-if="tab==='technical'"><p class="crm-secondary">{{detail.template_sources?.map(source=>source.name+' V'+source.revision).join(' → ')||'历史冻结模板'}} · 历史单据保留原始快照</p><ProductAttributes :schema="detail.attribute_schema" :model-value="detail.attributes" readonly/><details v-if="Object.keys(detail.retired_attributes||{}).length"><summary>暂存参数 {{Object.keys(detail.retired_attributes).length}} 项</summary><p v-for="[key,entry] in Object.entries(detail.retired_attributes)" :key="key">{{entry.definition.label}}：{{entry.value}}</p></details><p>{{detail.technical_requirements||'未填写标准技术说明'}}</p></div>
<div v-else-if="tab==='inventory'"><template v-if="detail.inventory"><dl class="product-info"><dt>物料编号</dt><dd>{{detail.inventory.item_code}}</dd><dt>库存类别</dt><dd>{{detail.stock_category}}</dd><dt>取得方式</dt><dd>{{detail.inventory.sourcing}}</dd><dt>数量小数位</dt><dd>{{detail.inventory.quantity_precision}}</dd><dt>批次管理</dt><dd>{{detail.inventory.batch_tracked?'启用':'不启用'}}</dd></dl><router-link :to="{name:'inventory.items',query:{record:detail.inventory.item_id,keyword:detail.inventory.item_code}}">维护货架、批次和数量精度 →</router-link></template><p v-else class="crm-secondary">尚未启用库存用途。编辑产品后可建立对应库存资料。</p></div>
<dl v-else-if="tab==='basic'" class="product-info"><template v-for="[key,label] in Object.entries(labels).filter(([key])=>tab==='technical'?['dn','pressure','material','connection','actuator','technical_requirements'].includes(key):!['dn','pressure','material','connection','actuator','technical_requirements','attributes'].includes(key))" :key="key"><dt>{{label}}</dt><dd>{{key==='manufacturing_processes'?detail.manufacturing_processes.map(code=>productOptions.processes.find(p=>p.code===code)?.name||code).join('、')||'—':display(detail[key])}}</dd></template><template v-if="tab==='basic'"><dt>创建信息</dt><dd>{{detail.created_by}} · {{time(detail.created_at)}}</dd><dt>最近修改</dt><dd>{{detail.updated_by}} · {{time(detail.updated_at)}}</dd><dt>业务引用</dt><dd>{{detail.reference_count}} 条；历史单据保留当时资料。</dd></template></dl>
<RequestState v-else :loading="workspace.loading.value" :error="workspace.error.value" :has-data="Boolean(workspace.data.value)" @retry="loadWorkspace">
<template v-if="tab==='boms'"><el-table :data="workspace.data.value?.boms"><el-table-column label="BOM / 版本" min-width="150"><template #default="{row}"><router-link :to="{name:'process.bom',query:{bom:row.bom_id}}">{{row.bom_code}} / V{{row.revision}}</router-link></template></el-table-column><el-table-column prop="status" label="状态"/><el-table-column label="适用客户" min-width="120"><template #default="{row}">{{row.customer_name||'通用'}}</template></el-table-column><el-table-column prop="valid_from" label="生效日期" min-width="120"/><el-table-column prop="valid_to" label="失效日期" min-width="120"/></el-table><el-pagination v-if="workspace.data.value?.boms_total>20" :current-page="workspace.data.value.boms_page" :total="workspace.data.value.boms_total" :page-size="20" layout="prev,pager,next" @current-change="pageChange('boms',$event)"/></template>
<template v-else-if="tab==='business'"><h3>报价明细</h3><el-table :data="workspace.data.value?.quotes"><el-table-column label="报价 / 版本" min-width="160"><template #default="{row}"><router-link :to="{name:'sales.quotes',query:{quote:row.quotation_id}}">{{row.quotation_number}} / V{{row.revision}}</router-link></template></el-table-column><el-table-column prop="title" label="报价主题" min-width="130"/><el-table-column prop="status" label="状态" width="90"/><el-table-column label="数量" width="90" align="right"><template #default="{row}">{{row.quantity}} {{row.unit}}</template></el-table-column></el-table><el-pagination v-if="workspace.data.value?.quotes_total>20" :current-page="workspace.data.value.quotes_page" :total="workspace.data.value.quotes_total" :page-size="20" layout="prev,pager,next" @current-change="pageChange('quotes',$event)"/>
<h3>销售订单</h3><el-table :data="workspace.data.value?.orders"><el-table-column label="订单编号" min-width="150"><template #default="{row}"><router-link :to="{name:'sales.orders',query:{order:row.order_id}}">{{row.order_id}}</router-link></template></el-table-column><el-table-column prop="customer" label="客户" min-width="140"/><el-table-column prop="status" label="状态" width="90"/><el-table-column prop="due_date" label="计划交付" min-width="120"/></el-table><el-pagination v-if="workspace.data.value?.orders_total>20" :current-page="workspace.data.value.orders_page" :total="workspace.data.value.orders_total" :page-size="20" layout="prev,pager,next" @current-change="pageChange('orders',$event)"/></template>
<template v-else-if="tab==='changes'"><article v-for="entry in workspace.data.value?.changes" :key="entry.change_id" class="product-change"><header><strong>{{entry.actor}}</strong><span>{{entry.action==='INSERT'?'新增':entry.action==='DELETE'?'删除':'修改'}} · {{time(entry.created_at)}}</span></header><p>{{entry.reason}}</p><dl class="product-info"><template v-for="[key,label] in changes(entry)" :key="key"><dt>{{label}}</dt><dd>{{display(entry.before_data?.[key])}} → {{display(entry.after_data?.[key])}}</dd></template></dl></article><el-pagination v-if="workspace.data.value?.changes_total>20" :current-page="workspace.data.value.changes_page" :total="workspace.data.value.changes_total" :page-size="20" layout="prev,pager,next" @current-change="pageChange('changes',$event)"/></template>
</RequestState>
</template>
<el-skeleton v-else-if="loading" :rows="3" animated aria-label="正在读取产品详情" />
<el-alert v-else-if="error" :title="error" type="error" :closable="false" role="alert">
  <el-button size="small" @click="refresh()">重新加载</el-button>
</el-alert>
<el-empty v-else-if="data" description="未找到该产品" />
</section>
</template>
</ListWorkspace>
</template>
<style scoped>
.product-filter-field{display:flex;flex-direction:column;gap:6px;margin-bottom:12px;font-size:12px;color:var(--muted)}.product-filter-field>input,.product-filter-field>select{box-sizing:border-box;width:100%;min-height:var(--control-height);border:1px solid var(--edge);border-radius:var(--radius-control);background:var(--surface);color:var(--text);padding:0 8px;font:400 var(--type-body) var(--font-ui)}.product-filter-field>input:focus-visible,.product-filter-field>select:focus-visible{outline:2px solid var(--accent);outline-offset:1px}.product-info{display:grid;grid-template-columns:110px minmax(0,1fr);gap:8px 12px;margin:12px 0;font-size:13px;line-height:1.7}.product-info dt{color:var(--muted)}.product-info dd{margin:0;white-space:pre-wrap;overflow-wrap:anywhere}.product-change{padding-block:12px;border-bottom:1px solid var(--edge)}.product-change header{display:flex;flex-wrap:wrap;gap:8px 12px;font-size:12px;color:var(--muted)}.product-change p{font-size:13px}.product-detail :deep(.el-pagination){margin-top:12px;justify-content:flex-end}
</style>
