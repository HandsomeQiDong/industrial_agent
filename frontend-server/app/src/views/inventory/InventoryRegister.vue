<script setup>
import ResponsibilityPanel from '../../components/ResponsibilityPanel.vue'
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import ColumnFilter from '../../components/common/ColumnFilter.vue'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import DocumentDrawer from '../../components/common/DocumentDrawer.vue'
import {computed,ref,watch,onBeforeUnmount} from 'vue'
import {useRouter} from 'vue-router'
import axios from 'axios'
import {ElMessage,ElMessageBox} from 'element-plus'
import {Search} from '@element-plus/icons-vue'
import {canWrite} from '../../stores/auth.js'
import {useRegister} from '../../composables/useRegister.js'
import {usePageQuery} from '../../composables/usePageQuery.js'
import {useQueryFilterReset} from '../../composables/useQueryFilterReset.js'
import {useResource} from '../../composables/useResource.js'
import ProductEditor from '../../components/ProductEditor.vue'
import InventoryMasterEditor from '../../components/inventory/InventoryMasterEditor.vue'
import InventoryDocumentEditor from '../../components/inventory/InventoryDocumentEditor.vue'
import InventoryPicker from '../../components/inventory/InventoryPicker.vue'
import ProductCategorySelect from '../../components/common/ProductCategorySelect.vue'
const props=defineProps({page:Object}),router=useRouter()
const pageKey=props.page.id.split('.')[1],resource=['items','racks','batches','ledger'].includes(pageKey)?pageKey:pageKey==='trace'?'batches':['movements','moves','counts'].includes(pageKey)?'documents':'balances'
const keyword=usePageQuery('keyword'),category=usePageQuery('category'),status=usePageQuery('status'),kind=usePageQuery('kind'),rack=usePageQuery('rack'),active=usePageQuery('active'),selected=usePageQuery('record', { record:true }),item=usePageQuery('item'),batch=usePageQuery('batch')
const productCategory=usePageQuery('product_category'),workOrder=usePageQuery('work_order'),purchase=usePageQuery('purchase'),sourceOrder=usePageQuery('order')
const fixedKind=pageKey==='moves'?'货架移位':pageKey==='counts'?'盘点调整':'',legacyCategory={raw:'原材料',wip:'半成品',finished:'成品'}[pageKey]||''
const filters=()=>({order:sourceOrder.value,purchase:purchase.value,work_order:workOrder.value,keyword:keyword.value,category:category.value||legacyCategory,status:status.value,kind:fixedKind||kind.value,rack:rack.value,active:active.value,item:item.value,batch:batch.value,product_category_id:resource==='items'?productCategory.value:undefined})
const {data,loading,error,refresh}=useRegister('/api/inventory/'+resource,filters,selected,{retainData:true})
const {filtersActive,resetFilters}=useQueryFilterReset({order:sourceOrder,purchase,work_order:workOrder,keyword,category,status,kind,rack,active,item,batch,product_category:productCategory})
const editor=ref(false),editing=ref(null),busy=ref(false),exporting=ref(false),detailTab=ref('ledger'),attachmentBusy=ref(false)
const workspace=useResource(async(identifier,signal)=>{const {data}=await axios.get('/api/inventory/workspace',{params:{[resource==='documents'?'document_id':'batch_id']:identifier},signal,timeout:15000});return data})
watch(selected,value=>{detailTab.value='ledger';if(value&&['documents','batches'].includes(resource))workspace.load(value)},{immediate:true})
const detail=computed(()=>{
  const result=workspace.data.value
  const id=result?.document?.document_id || result?.batch?.batch_id
  return id && id===selected.value ? result : null
})
const master=computed(()=>['items','racks','batches'].includes(resource)),isStock=resource==='balances'
const isArchive=['items','racks'].includes(resource)
const activeId=computed(()=>isArchive || ['documents','batches'].includes(resource) ? selected.value : '')
const archive=computed(()=>isArchive && data.value?.selected?.[keys[resource]]===selected.value ? data.value.selected : null)
const record=computed(()=>detail.value?.document)
const auxiliary=ref('')
const allocation=ref(null)
watch(selected,()=>{auxiliary.value='';allocation.value=null})
function showAllocation(row){allocation.value=row;auxiliary.value='投入分配'}
const keys={items:'item_id',racks:'rack_id',batches:'batch_id',documents:'document_id',balances:'balance_id',ledger:'ledger_id'}
const names={items:'物料',racks:'货架',batches:'批次',documents:'库存单据'}
const format=value=>value==null?'—':String(value).replace(/(\.\d*?[1-9])0+$|\.0+$/,'$1')
const time=value=>value?new Date(value).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'—'
const suggestion=ref(null)
async function edit(row=null){
 if(editor.value||busy.value)return
 suggestion.value=null
 if(!row&&resource==='documents'&&!fixedKind&&((kind.value==='生产入库'&&workOrder.value)||(kind.value==='销售出库'&&sourceOrder.value))){
   busy.value=true
   const params={kind:kind.value,work_order_id:workOrder.value,order_id:sourceOrder.value}
   try{
     const {data}=await axios.get('/api/inventory/requirements',{params,timeout:10000})
     if(params.kind!==kind.value||params.work_order_id!==workOrder.value||params.order_id!==sourceOrder.value)return
     if(data.draft){row=data.draft;ElMessage.info('已打开来源单据的现有草稿')}
     else suggestion.value=data
   }catch(e){ElMessage.error(e.response?.data?.error||'未能读取来源单据，请重试');return}
   finally{busy.value=false}
 }
 editing.value=row;editor.value=true
}
watch(()=>router.currentRoute.value.query.create,flag=>{
 if(flag!=='1'||pageKey!=='movements'||!canWrite.value)return
 const {create,...query}=router.currentRoute.value.query
 router.replace({query})
 edit()
},{immediate:true,flush:'post'})
function open(row){if(resource==='documents'||master.value)selected.value=row[keys[resource]];else if(isStock){router.push({name:'inventory.ledger',query:{item:row.item_id,batch:row.batch_id||undefined}})}}
async function saved(result){editor.value=false;await refresh();if(['documents','batches'].includes(resource)){const id=typeof result==='string'?result:result[keys[resource]];if(id===selected.value)await workspace.load(id);else selected.value=id}ElMessage.success('库存资料已保存')}
function editDocument(identifier=selected.value){if(typeof identifier!=='string')identifier=selected.value;const record=detail.value?.document?.document_id===identifier?detail.value.document:data.value?.items?.find(r=>r.document_id===identifier);if(record?.status==='草稿'){editing.value=record;editor.value=true}else ElMessage.warning('草稿已发生变化，请刷新列表后编辑')}
async function action(row,name){if(busy.value)return;busy.value=true
 try{let reason='';if(name==='reverse'){const answer=await ElMessageBox.prompt('冲销会按原明细反向记账，库存不足或已有后续引用时将被阻止。请填写原因。','冲销库存单据',{inputValidator:v=>Boolean(v?.trim())||'请填写冲销原因',confirmButtonText:'确认冲销',cancelButtonText:'取消'});reason=answer.value.trim()}else await ElMessageBox.confirm(name==='post'?'确认后将立即改变库存，请核对货架、批次和实际数量。':'仅删除草稿，不影响库存。',name==='post'?'确认库存单据':'删除草稿',{confirmButtonText:'确认',cancelButtonText:'取消',type:'warning'})
 await axios.patch('/api/inventory/documents',{document_id:row.document_id,version:row.version,action:name,reason});if(name==='delete'&&selected.value===row.document_id)selected.value='';else {await refresh();if(selected.value)await workspace.load(selected.value)}ElMessage.success(name==='reverse'?'单据已冲销':name==='post'?'单据已过账':'草稿已删除')
 }catch(cause){if(cause!=='cancel'&&cause!=='close')ElMessage.error(cause.response?.data?.error||'操作失败，请刷新后重试')}finally{busy.value=false}}
let exportRequest
async function exportData(){if(exporting.value)return;exporting.value=true;exportRequest=new AbortController();try{const result=await axios.get('/api/inventory/export',{params:{resource,...filters()},responseType:'blob',signal:exportRequest.signal,timeout:120000});if(!result.headers['content-type']?.startsWith('text/csv'))throw Error('导出响应无效');const url=URL.createObjectURL(result.data),a=document.createElement('a');a.href=url;a.download=props.page.title+'.csv';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(cause){if(!axios.isCancel(cause)){let message='导出失败，请重试';if(cause.response?.data instanceof Blob){try{message=JSON.parse(await cause.response.data.text()).error||message}catch{}}ElMessage.error(message)}}finally{exporting.value=false}}
async function upload(event){const file=event.target.files?.[0];event.target.value='';if(!file||attachmentBusy.value)return;if(file.size>5242880){ElMessage.error('附件不能超过5MB');return}attachmentBusy.value=true;try{const content=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file)});await axios.post('/api/inventory/attachments',{batch_id:selected.value,file_name:file.name,content});await workspace.load(selected.value);ElMessage.success('附件已保存')}catch(cause){ElMessage.error(cause.response?.data?.error||'附件上传失败，请重试')}finally{attachmentBusy.value=false}}
function itemLabel(id){const i=detail.value?.items?.find(x=>x.item_id===id);return i?[i.item_name,i.model,i.unit].filter(Boolean).join(' · '):id}
function rackLabel(id){return detail.value?.racks?.find(x=>x.rack_id===id)?.rack_name||id||'—'}
function batchLabel(id){return detail.value?.batches?.find(x=>x.batch_id===id)?.batch_code||id||'—'}
onBeforeUnmount(()=>exportRequest?.abort())
</script>
<template><div class="crm-workspace inventory-workspace">
<ProductEditor v-if="editor&&resource==='items'&&!editing" force-stock initial-stock-category="原材料" @close="editor=false" @saved="saved"/>
<InventoryMasterEditor v-if="editor&&master&&(resource!=='items'||editing)" :resource="resource" :record="editing" @close="editor=false" @saved="saved"/>
<InventoryDocumentEditor v-if="editor&&resource==='documents'" :document="editing" :initial-kind="fixedKind||kind||'采购入库'" :initial-order="kind==='销售出库'?sourceOrder:''" :initial-work-order="kind.startsWith('生产')?workOrder:''" :suggestion="suggestion" :catalog="detail||undefined" @close="editor=false" @saved="saved"/>
<DocumentWorkspace :label="page.title" :record="master" :selected="activeId" :rows="data?.items" :id-key="keys[resource]"
  :ready="Boolean(archive || record || detail?.batch)" :loading="isArchive?loading:workspace.loading.value"
  :error="isArchive?error:workspace.error.value" :busy="busy || attachmentBusy"
  @select="selected=$event" @retry="isArchive?refresh():workspace.load(selected)">
<ListWorkspace :title="page.title" :register-label="page.title" :loading="loading" :error="error"
  :has-data="Boolean(data)" :total="data?.total" :page="data?.page" :page-size="data?.page_size"
  :refresh="()=>refresh()" :disabled="busy||exporting||editor" :export-action="exportData"
  :filters-active="filtersActive" :reset-filters="resetFilters" @page-change="refresh"
  :create-label="canWrite&&(master||resource==='documents')?'新增'+(fixedKind||names[resource]):undefined" @create="edit()">
  <template #heading-actions>
    <span class="inventory-hint">主仓库<span v-if="isStock"> · 现存数量按物料、货架和批次统计</span></span>
  </template>
  <template #filters>
    <label class="crm-filter-field crm-search-field"><span>搜索{{names[resource]||'库存'}}</span><el-input v-model="keyword" clearable :prefix-icon="Search" placeholder="名称、编号、型号或批次" :aria-label="'搜索'+page.title"/></label>
    <label v-if="isStock" class="crm-filter-field"><span>货架</span><InventoryPicker v-model="rack" resource="racks" label="筛选货架"/></label>
    <label v-if="resource==='items'" class="crm-filter-field"><span>产品分类</span><ProductCategorySelect v-model="productCategory" filter unclassified label="筛选物料产品分类" placeholder="全部产品及物料分类"/></label>
  </template>
  <template #selection><el-tabs v-if="isStock&&!legacyCategory" :model-value="category||'全部'" @update:model-value="v=>category=v==='全部'?'':v"><el-tab-pane v-for="name in ['全部','原材料','半成品','成品']" :key="name" :name="name" :label="name"/></el-tabs></template>
<el-table :data="data?.items||[]" :row-key="keys[resource]" highlight-current-row @row-click="open">
<template v-if="resource==='items'||isStock||resource==='batches'||resource==='ledger'">
  <el-table-column label="物料 / 型号" min-width="210"><template #default="{row}"><strong><router-link v-if="isStock" @click.stop :to="{name:'inventory.ledger',query:{item:row.item_id,batch:row.batch_id||undefined}}" :aria-label="'查看'+row.item_name+'的库存流水'">{{row.item_name}}</router-link><el-button v-else-if="resource==='items'" link class="crm-record-link" @click.stop="open(row)">{{row.item_name}}</el-button><template v-else>{{row.item_name}}</template></strong><span class="crm-secondary">{{row.model||'—'}}<template v-if="row.item_code"> · {{row.item_code}}</template></span></template></el-table-column></template>
<template v-if="resource==='items'">
  <el-table-column prop="product_category_path" label="产品分类" min-width="200" show-overflow-tooltip/>
  <el-table-column prop="category" label="库存属性" min-width="120"><template #header><ColumnFilter label="库存属性" :model-value="category" :options="['原材料','半成品','成品']" :allow-empty="false" @apply="category=$event.value"/></template></el-table-column>
  <el-table-column prop="sourcing" label="取得方式" width="100"/>
  <el-table-column prop="unit" label="基本单位" width="90"/>
  <el-table-column label="批次管理" width="100"><template #default="{row}">{{row.batch_tracked?'启用':'不启用'}}</template></el-table-column>
  <el-table-column prop="rack_name" label="默认货架" min-width="110"/></template>
<template v-if="resource==='racks'">
  <el-table-column label="货架名称 / 编号" min-width="230"><template #default="{row}"><el-button link class="crm-record-link" @click.stop="open(row)">{{row.rack_name}}</el-button><span class="crm-secondary">{{row.rack_code}}</span></template></el-table-column>
  <el-table-column prop="remark" label="备注" min-width="220"/></template>
<el-table-column v-if="resource==='items'||resource==='racks'" label="状态" min-width="100"><template #header><ColumnFilter label="状态" :model-value="active" :options="[{value:'1',label:'启用'},{value:'0',label:'停用'}]" :allow-empty="false" @apply="active=$event.value"/></template><template #default="{row}"><span class="crm-status" :data-tone="row.is_active?'success':'neutral'">{{row.is_active?'启用':'停用'}}</span></template></el-table-column>
<template v-if="resource==='batches'">
  <el-table-column label="系统批次号" min-width="175"><template #default="{row}"><el-button link type="primary" @click.stop="selected=row.batch_id">{{row.batch_code}}</el-button></template></el-table-column>
  <el-table-column prop="supplier_name" label="来源单位" min-width="140"/>
  <el-table-column prop="supplier_batch" label="供应商批号" min-width="130"/>
  <el-table-column prop="furnace_number" label="炉号" min-width="110"/>
  <el-table-column prop="received_date" label="收货日期" width="120"/></template>
<template v-if="isStock">
  <el-table-column prop="category" label="类别" width="90"/>
  <el-table-column prop="rack_name" label="货架" min-width="100"/>
  <el-table-column label="批次" min-width="170"><template #default="{row}"><router-link @click.stop v-if="row.batch_id" :to="{name:'inventory.trace',query:{record:row.batch_id}}">{{row.batch_code}}</router-link><span v-else>不管理批次</span></template></el-table-column>
  <el-table-column label="现存数量" min-width="110" align="right"><template #default="{row}">{{format(row.quantity)}}</template></el-table-column>
  <el-table-column prop="unit" label="单位" width="75"/></template>
<template v-if="resource==='documents'">
  <el-table-column label="单据编号" min-width="180"><template #default="{row}"><el-button link type="primary" @click.stop="selected=row.document_id">{{row.document_number}}</el-button></template></el-table-column>
  <el-table-column prop="kind" label="业务类型" min-width="120"><template v-if="!fixedKind" #header><ColumnFilter label="业务类型" :model-value="kind" :options="['期初入库','采购入库','生产入库','其他入库','生产领料','生产退料','销售出库','其他出库','货架移位','盘点调整']" :allow-empty="false" @apply="kind=$event.value"/></template></el-table-column>
  <el-table-column prop="business_date" label="业务日期" width="120"/>
  <el-table-column label="状态" width="100"><template #header><ColumnFilter label="状态" :model-value="status" :options="['草稿','已过账','已冲销']" :allow-empty="false" @apply="status=$event.value"/></template><template #default="{row}"><span class="crm-status" :data-tone="row.status==='已过账'?'success':'neutral'">{{row.status}}</span></template></el-table-column>
  <el-table-column label="来源" min-width="160"><template #default="{row}"><router-link @click.stop v-if="row.work_order_id" :to="{name:'planning.work-orders',query:{workOrder:row.work_order_id}}">{{row.work_order_number}}</router-link><router-link @click.stop v-else-if="row.order_id" :to="{name:'sales.orders',query:{order:row.order_id}}">{{row.order_id}}</router-link><span v-else>—</span></template></el-table-column>
  <el-table-column prop="created_by" label="制单人" width="110"/></template>
<template v-if="resource==='ledger'">
  <el-table-column label="单据 / 类型" min-width="180"><template #default="{row}"><router-link @click.stop :to="{name:'inventory.movements',query:{record:row.document_id}}">{{row.document_number}}</router-link><span class="crm-secondary">{{row.kind}}{{row.reverses_id?' · 冲销流水':''}}</span></template></el-table-column>
  <el-table-column prop="rack_name" label="货架" width="100"/>
  <el-table-column prop="batch_code" label="批次" min-width="160"/>
  <el-table-column label="变动数量" min-width="100" align="right"><template #default="{row}">{{Number(row.quantity)>0?'+':''}}{{format(row.quantity)}} {{row.unit}}</template></el-table-column>
  <el-table-column label="变动后数量" min-width="110" align="right"><template #default="{row}">{{format(row.balance_after)}}</template></el-table-column>
  <el-table-column label="实际记账时间" min-width="170"><template #default="{row}">{{time(row.created_at)}}</template></el-table-column></template>
<el-table-column v-if="canWrite&&master" label="操作" width="85" fixed="right"><template #default="{row}"><el-button link type="primary" :disabled="busy" @click.stop="edit(row)">编辑</el-button></template></el-table-column>
<el-table-column v-if="canWrite&&resource==='documents'" label="操作" width="175" fixed="right"><template #default="{row}"><template v-if="row.status==='草稿'"><el-button link type="primary" :disabled="busy" @click.stop="editDocument(row.document_id)">编辑</el-button><el-button link type="primary" :disabled="busy" @click.stop="action(row,'post')">确认</el-button><el-button link type="danger" :disabled="busy" @click.stop="action(row,'delete')">删除</el-button></template><el-button v-else-if="row.status==='已过账'" link :disabled="busy" @click.stop="action(row,'reverse')">冲销</el-button></template></el-table-column>
<template #empty><div class="crm-empty"><h3>{{filtersActive?'没有找到匹配的记录':'还没有'+(names[resource]||'库存记录')}}</h3><p>{{filtersActive?'尝试其他关键词，或重置筛选。':isStock?'先维护物料与货架，再通过期初或入库单建立库存。':resource==='ledger'?'单据确认后，系统会在这里记录实际库存变动。':'从下方新增，开始登记真实业务资料。'}}</p></div></template>
</el-table>
</ListWorkspace>
<template #document>
<template v-if="archive">
  <header class="document-title">
    <h2>{{archive.item_name || archive.rack_name}}</h2>
    <span class="crm-status" :data-tone="archive.is_active?'success':'neutral'">{{archive.is_active?'启用':'停用'}}</span>
    <span class="crm-secondary">{{archive.item_code || archive.rack_code}}</span>
    <div class="workspace-actions">
      <router-link v-if="archive.product_id" :to="{name:'process.products',query:{product:archive.product_id}}">产品档案 →</router-link>
      <router-link v-if="archive.item_id" :to="{name:'inventory.ledger',query:{item:archive.item_id}}">库存流水 →</router-link>
      <el-button v-if="canWrite" :disabled="loading||!!error" @click="edit(archive)">编辑{{names[resource]}}</el-button>
    </div>
  </header>
  <section class="document-group">
    <h3>{{names[resource]}}资料</h3>
    <dl class="document-facts">
      <template v-if="resource==='items'">
        <div><dt>规格型号</dt><dd>{{archive.model||'—'}}</dd></div>
        <div><dt>产品分类</dt><dd>{{archive.product_category_path}}</dd></div>
        <div><dt>库存属性</dt><dd>{{archive.category}}</dd></div>
        <div><dt>取得方式</dt><dd>{{archive.sourcing}}</dd></div>
        <div><dt>基本单位</dt><dd>{{archive.unit}}</dd></div>
        <div><dt>数量小数位</dt><dd>{{archive.quantity_precision}}</dd></div>
        <div><dt>批次管理</dt><dd>{{archive.batch_tracked?'启用':'不启用'}}</dd></div>
        <div><dt>默认货架</dt><dd>{{archive.rack_name||'—'}}</dd></div>
      </template>
      <div class="wide"><dt>备注</dt><dd>{{archive.remark||'—'}}</dd></div>
    </dl>
  </section>
</template>
<template v-else-if="record">
  <header class="document-title">
    <h2>{{record.kind}} · {{record.document_number}}</h2>
    <span class="crm-status" :data-tone="record.status==='已过账'?'success':'neutral'">{{record.status}}</span>
    <div class="workspace-actions">
      <template v-if="canWrite && record.status==='草稿'">
        <el-button :disabled="busy" @click="editDocument()">编辑草稿</el-button>
        <el-button :disabled="busy" type="primary" @click="action(record,'post')">确认过账</el-button>
        <el-button :disabled="busy" text type="danger" @click="action(record,'delete')">删除草稿</el-button>
      </template>
      <el-button v-if="canWrite && record.status==='已过账'" :disabled="busy" @click="action(record,'reverse')">冲销</el-button>
      <el-button @click="auxiliary='操作记录'">操作记录</el-button>
    </div>
  </header>
  <dl class="document-facts">
    <div><dt>业务日期</dt><dd>{{record.business_date}}</dd></div>
    <div><dt>制单人</dt><dd>{{record.created_by}}</dd></div>
    <div v-if="record.work_order_id"><dt>生产工单</dt><dd><router-link :to="{name:'planning.work-orders',query:{workOrder:record.work_order_id}}">{{record.work_order_number||record.work_order_id}}</router-link></dd></div>
    <div v-if="record.order_id"><dt>销售订单</dt><dd><router-link :to="{name:'sales.orders',query:{order:record.order_id}}">{{record.order_id}}</router-link></dd></div>
    <div v-if="record.reason"><dt>冲销原因</dt><dd>{{record.reason}}</dd></div>
    <div v-if="record.remark"><dt>备注</dt><dd>{{record.remark}}</dd></div>
  </dl>
  <ResponsibilityPanel kind="库存单据" :record-id="record.document_id" :editable="record.status==='草稿'"/><el-table :data="detail.document.lines"><el-table-column label="物料" min-width="220"><template #default="{row}">{{itemLabel(row.item_id)}}</template></el-table-column><el-table-column label="货架" min-width="100"><template #default="{row}">{{rackLabel(row.rack_id)}}<template v-if="row.to_rack_id"> → {{rackLabel(row.to_rack_id)}}</template></template></el-table-column><el-table-column label="批次" min-width="170"><template #default="{row}"><router-link v-if="row.batch_id" :to="{name:'inventory.trace',query:{record:row.batch_id}}">{{batchLabel(row.batch_id)}}</router-link><span v-else>—</span></template></el-table-column><el-table-column label="数量" align="right" width="110"><template #default="{row}">{{format(row.quantity)}}</template></el-table-column><el-table-column label="追溯分配" min-width="130"><template #default="{row}"><el-button v-if="row.inputs?.length" link type="primary" @click="showAllocation(row)">{{row.inputs.length}} 项投入</el-button><span v-else>{{record.kind==='生产入库'?'未分配投入':'—'}}</span></template></el-table-column><el-table-column prop="remark" label="备注"/></el-table>
  <DocumentDrawer :open="Boolean(auxiliary)" :title="auxiliary+' · '+record.document_number" wide @close="auxiliary=''">
    <el-table v-if="auxiliary==='投入分配'" :data="allocation?.inputs">
      <el-table-column prop="issue_ledger_id" label="投入领料流水" min-width="260"/>
      <el-table-column label="投入数量" align="right"><template #default="{row}">{{format(row.quantity)}}</template></el-table-column>
    </el-table>
    <el-table v-else :data="detail.changes"><el-table-column prop="actor" label="操作人"/><el-table-column label="操作" min-width="180"><template #default="{row}">{{row.before_status?row.before_status+' → ':''}}{{row.after_status||'删除草稿'}}</template></el-table-column><el-table-column prop="reason" label="原因"/><el-table-column label="时间" min-width="170"><template #default="{row}">{{time(row.created_at)}}</template></el-table-column></el-table>
  </DocumentDrawer>
</template>
<template v-if="detail?.batch"><div class="document-title"><h2>{{detail.batch.item_name}} · {{detail.batch.batch_code}}</h2><span>{{detail.batch.model}} · {{detail.batch.unit}}</span>
  <div class="workspace-actions">
    <el-button @click="detailTab='upstream'">向前追溯投入</el-button>
    <el-button @click="detailTab='downstream'">向后追溯产出</el-button>
    <el-button @click="detailTab='attachments'">质保与检验资料</el-button>
  </div>
</div><dl class="document-facts">
  <div><dt>来源单位</dt><dd>{{detail.batch.supplier_name||'—'}}</dd></div>
  <div><dt>供应商批号</dt><dd>{{detail.batch.supplier_batch||'—'}}</dd></div>
  <div><dt>炉号</dt><dd>{{detail.batch.furnace_number||'—'}}</dd></div>
  <div><dt>收货日期</dt><dd>{{detail.batch.received_date}}</dd></div></dl><el-alert v-if="detail.unallocated_receipts" :title="'追溯信息未完善：'+detail.unallocated_receipts+' 条生产入库尚未分配投入批次。'" type="warning" :closable="false"/>
<h3>批次流转与交付</h3><p class="inventory-hint">显示本批次及已关联生产链的出入库记录；业务日期与实际记账时间分别保留。</p><el-table :data="detail.ledger.slice(0,200)"><el-table-column label="单据 / 类型" min-width="190"><template #default="{row}"><router-link @click.stop :to="{name:'inventory.movements',query:{record:row.document_id}}">{{row.document_number}}</router-link><span class="crm-secondary">{{row.kind}} · {{row.status}}</span></template></el-table-column><el-table-column label="物料 / 批次" min-width="190"><template #default="{row}">{{row.item_snapshot.item_name}}<span class="crm-secondary">{{row.batch_code}}</span></template></el-table-column><el-table-column prop="rack_name" label="货架"/><el-table-column label="变动数量" align="right"><template #default="{row}">{{format(row.quantity)}} {{row.item_snapshot.unit}}</template></el-table-column><el-table-column label="工单 / 客户订单" min-width="180"><template #default="{row}">{{row.work_order_number||row.order_id||'—'}}<span class="crm-secondary">{{row.customer}}</span></template></el-table-column><el-table-column label="实际记账时间" min-width="170"><template #default="{row}">{{time(row.created_at)}}</template></el-table-column></el-table><p v-if="detail.ledger.length>200" class="inventory-hint">仅展示最近200条，请在库存流水按物料或批次查询、导出完整记录。</p>
<DocumentDrawer :open="detailTab!=='ledger'" wide @close="detailTab='ledger'"
  :title="({upstream:'向前追溯投入',downstream:'向后追溯产出',attachments:'质保与检验资料'}[detailTab]||'批次资料')+' · '+detail.batch.batch_code">
<template v-if="detailTab==='upstream'||detailTab==='downstream'"><p class="inventory-hint">分配数量按投入物料基本单位记录；仅展示有效领料与生产入库之间已明确登记的关系。</p><el-table :data="detail[detailTab].slice(0,200)" empty-text="暂无已登记的投入产出关系"><el-table-column label="投入批次" min-width="170"><template #default="{row}"><router-link @click.stop v-if="row.input_batch" :to="{name:'inventory.trace',query:{record:row.input_batch}}">{{row.input_batch_code}}</router-link><span v-else>不管理批次</span></template></el-table-column><el-table-column prop="input_name" label="投入物料" min-width="130"/><el-table-column label="分配数量" align="right" width="120"><template #default="{row}">{{format(row.quantity)}} {{row.input_unit}}</template></el-table-column><el-table-column prop="work_order_number" label="生产工单" min-width="170"/><el-table-column label="产出批次" min-width="170"><template #default="{row}"><router-link @click.stop v-if="row.output_batch" :to="{name:'inventory.trace',query:{record:row.output_batch}}">{{row.output_batch_code}}</router-link><span v-else>不管理批次</span></template></el-table-column><el-table-column label="生产入库单" min-width="170"><template #default="{row}"><router-link @click.stop :to="{name:'inventory.movements',query:{record:row.receipt_document_id}}">{{row.receipt_number}}</router-link></template></el-table-column></el-table><p v-if="detail[detailTab].length>200" class="inventory-hint">关系超过200条，请按中间批次继续追溯。</p></template>
<template v-else-if="detailTab==='attachments'"><label v-if="canWrite" class="inventory-upload">{{attachmentBusy?'正在保存附件…':'上传质保书或检验资料'}}<input type="file" accept="application/pdf,image/png,image/jpeg" :disabled="attachmentBusy" aria-label="上传批次资料" @change="upload"/></label><p class="inventory-hint">支持PDF、PNG、JPEG，单文件不超过5MB；资料按账号权限下载并保留上传人。</p><el-table :data="detail.attachments" empty-text="尚未上传批次资料"><el-table-column label="文件" min-width="230"><template #default="{row}"><a :href="'/api/inventory/attachments?attachment_id='+row.attachment_id">{{row.file_name}}</a></template></el-table-column><el-table-column prop="created_by" label="上传人"/><el-table-column label="大小" width="100"><template #default="{row}">{{Math.ceil(row.size/1024)}} KB</template></el-table-column><el-table-column label="上传时间" min-width="170"><template #default="{row}">{{time(row.created_at)}}</template></el-table-column></el-table></template>
</DocumentDrawer>
</template>
</template>
</DocumentWorkspace>
</div></template>
