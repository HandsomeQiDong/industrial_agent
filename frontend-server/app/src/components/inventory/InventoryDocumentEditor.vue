<script setup>
import {computed,ref,watch,onBeforeUnmount,toRaw} from 'vue'
import baseAxios from 'axios'
import {useResource} from '../../composables/useResource.js'
import {useNumberReservation} from '../../composables/useNumberReservation.js'
import {ElMessageBox} from 'element-plus'
import {quantityText} from '../../utils/display.js'
import InventoryPicker from './InventoryPicker.vue'
import EditableDocumentTable from '../common/EditableDocumentTable.vue'
import AutoNumberField from '../AutoNumberField.vue'
import EditorDraftNotice from '../EditorDraftNotice.vue'
import {useEditProtection} from '../../composables/useEditProtection.js'
const props=defineProps({suggestion:Object,initialOrder:String,initialPurchase:String,initialWorkOrder:String,document:Object,initialKind:{type:String,default:'采购入库'},catalog:{type:Object,default:()=>({items:[],racks:[],batches:[]})}})
const emit=defineEmits(['close','saved'])
const numbering=useNumberReservation('documents',Boolean(props.document),()=>emit('close'))
const axios=numbering.client(baseAxios)
import {executionId as id} from '../../utils/executionId.js'
const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai'}).format(new Date())
const newLine=()=>({line_id:id(),item_id:null,rack_id:null,batch_id:null,to_rack_id:null,quantity:'1',expected_quantity:null,expected_version:null,source_ledger_id:null,inputs:[],remark:''})
let documentId=props.document?.document_id||id()
const form=ref({purchase_id:props.document?.purchase_id||props.initialPurchase||null,kind:props.document?.kind||props.initialKind,business_date:props.document?.business_date||today,order_id:props.document?.order_id||props.initialOrder||null,work_order_id:props.document?.work_order_id||props.initialWorkOrder||null,remark:props.document?.remark||'',lines:(props.document?.lines||[newLine()]).map(row=>({...newLine(),...structuredClone(toRaw(row)),inputs:Array.isArray(row.inputs)?structuredClone(toRaw(row.inputs)):[]}))})
const inspectionProgress=useResource(async(identifier,signal)=>(await baseAxios.get('/api/fulfillment/progress',{params:{work_order_id:identifier},signal,timeout:10000})).data)
watch(()=>[form.value.kind,form.value.work_order_id],([kind,id])=>{if(kind==='生产入库'&&id)inspectionProgress.load(id);else inspectionProgress.data.value=null},{immediate:true})
const items=ref(Object.fromEntries((props.catalog.items||[]).map(i=>[i.item_id,i]))),stock=ref({}),busy=ref(false),error=ref(''),savedRecord=ref(props.document||null)
const materialHint=ref('')
if(!props.document&&props.suggestion){
 const {item,remaining}=props.suggestion
 const line=form.value.lines[0]
 line.quantity=String(remaining)
 if(item){
   items.value[item.item_id]=item
   line.item_id=item.item_id
   line.rack_id=item.default_rack_id||null
   queueMicrotask(()=>readStock(line))
 }
}
const kinds=['期初入库','采购入库','生产入库','其他入库','生产领料','生产退料','销售出库','其他出库','货架移位','盘点调整']
const production=computed(()=>['生产领料','生产退料','生产入库'].includes(form.value.kind)),counting=computed(()=>form.value.kind==='盘点调整'),moving=computed(()=>form.value.kind==='货架移位')
const columns=computed(()=>[...(form.value.kind==='生产退料'?[{key:'source',label:'原领料流水',width:260,required:true}]:[]),{key:'item',label:'物料',width:250,required:true,expand:true},{key:'model',label:'型号 / 单位',width:135,readonly:true},{key:'rack',label:moving.value?'来源货架':'货架',width:145,required:true},{key:'batch',label:'批次',width:190,required:form.value.lines.some(l=>itemFor(l)?.batch_tracked)},...(moving.value?[{key:'to_rack',label:'目标货架',width:145,required:true}]:[]),{key:'stock',label:'账面数量',width:105,numeric:true,readonly:true},{key:'quantity',label:counting.value?'实盘数量':'本次数量',width:110,required:true,numeric:true,inputmode:'decimal'}])
const guard=useEditProtection({numbering,key:'inventory:document:'+(props.document?.document_id||[props.initialKind,props.initialOrder,props.initialWorkOrder].filter(Boolean).join(':')),version:props.document?.version||'',state:()=>({...form.value,client_document_id:documentId}),restore:s=>{if(Array.isArray(s.lines)){const {client_document_id,...values}=s;form.value={...form.value,...values};if(!props.document&&/^[0-9a-f-]{36}$/i.test(client_document_id||''))documentId=client_document_id}},busy,close:()=>emit('close')})
function itemFor(row){return items.value[row.item_id]}
let stopped=false
watch(()=>form.value.lines.map(l=>l.item_id).filter(Boolean).join(','),async()=>{for(const identifier of [...new Set(form.value.lines.map(l=>l.item_id).filter(Boolean))]){if(items.value[identifier])continue;try{const {data}=await axios.get('/api/inventory/items',{params:{selected:identifier},timeout:10000});if(stopped)return;if(data.selected)items.value[identifier]=data.selected}catch{if(!stopped)error.value='物料资料读取失败，请重新打开后重试'}}},{immediate:true})
onBeforeUnmount(()=>{stopped=true})
function resetKind(){form.value.purchase_id=null;form.value.lines=[newLine()];form.value.work_order_id=null;form.value.order_id=null;stock.value={}}
async function chooseItem(row,item){if(!item)return;items.value[item.item_id]=item;row.batch_id=null;row.source_ledger_id=null;row.inputs=[];row.rack_id=item.default_rack_id||null;await readStock(row)}
const stockRequests=new Map()
const readingRows=ref(new Set())
async function readStock(row){row.expected_quantity=null;row.expected_version=null;stock.value[row.line_id]=null
 const ticket=Symbol();stockRequests.set(row.line_id,ticket);const cleared=new Set(readingRows.value);cleared.delete(row.line_id);readingRows.value=cleared
 if(!row.item_id||!row.rack_id||(itemFor(row)?.batch_tracked&&!row.batch_id))return
 const key=JSON.stringify([row.item_id,row.rack_id,row.batch_id]);readingRows.value=new Set([...readingRows.value,row.line_id])
 try{const {data}=await axios.get('/api/inventory/balances',{params:{item:row.item_id,rack:row.rack_id,batch:row.batch_id||undefined,zeros:'1'},timeout:10000});if(stopped||stockRequests.get(row.line_id)!==ticket||JSON.stringify([row.item_id,row.rack_id,row.batch_id])!==key)return;const found=data.items.find(b=>(b.batch_id||null)===(row.batch_id||null));stock.value[row.line_id]=found?.quantity??'0';row.expected_quantity=String(found?.quantity??'0');row.expected_version=found?.version||'0'
 }catch{if(!stopped)error.value='账面库存读取失败，请重新读取后再确认'}finally{if(stockRequests.get(row.line_id)===ticket){const next=new Set(readingRows.value);next.delete(row.line_id);readingRows.value=next}}
}
function allocation(row){row.inputs.push({issue_ledger_id:null,quantity:'1'})}
function refreshStocks(){return Promise.all(form.value.lines.map(readStock))}
async function importRequirements(){if(busy.value||!form.value.work_order_id)return;busy.value=true;error.value='';try{if(form.value.lines.some(l=>l.item_id))await ElMessageBox.confirm('将替换当前物料明细，按工单BOM顶层子件生成建议领料。实际批次和货架仍需核对。','带入建议领料',{confirmButtonText:'替换明细',cancelButtonText:'保留当前明细'});const {data}=await axios.get('/api/inventory/requirements',{params:{work_order_id:form.value.work_order_id},timeout:15000});const useful=data.items.filter(r=>Number(r.suggested)>0);if(useful.length>100)throw Error('建议用料超过100项，请分单领料');if(useful.length){form.value.lines=useful.map(({item,suggested})=>{items.value[item.item_id]=item;return {...newLine(),item_id:item.item_id,rack_id:item.default_rack_id||null,quantity:String(suggested)}})}materialHint.value=data.basis+(data.unlinked.length?'；以下子件未关联物料，未带入：'+data.unlinked.join('、'):'')+(useful.length?'':'；没有可带入的剩余建议数量')}catch(cause){if(cause!=='cancel'&&cause!=='close')error.value=cause.response?.data?.error||cause.message||'建议领料读取失败'}finally{busy.value=false}}
function copyRow(row){return {...structuredClone(row),line_id:id()}}
async function chooseSource(row,source){if(!source)return;row.source_ledger_id=source.ledger_id;row.item_id=source.item_id;row.batch_id=source.batch_id;row.rack_id=source.rack_id;try{const {data}=await axios.get('/api/inventory/items',{params:{selected:row.item_id}});items.value[row.item_id]=data.selected;await readStock(row)}catch{error.value='退料物料读取失败'}}
async function save(post=false){if(busy.value)return;error.value=''
 if(form.value.lines.some(l=>!l.item_id||!l.rack_id||itemFor(l)?.batch_tracked&&!l.batch_id)){error.value='请填写每行物料、货架及需要追溯的批次';return}
 if(counting.value&&form.value.lines.some(l=>l.expected_version===null)){error.value='请先读取每行账面数量，再核对实盘数';return}
 busy.value=true
 try{const body={...form.value,order_id:form.value.order_id||null,work_order_id:form.value.work_order_id||null,document_id:documentId};const response=savedRecord.value?await axios.put('/api/inventory/documents',{...body,version:savedRecord.value.version}):await axios.post('/api/inventory/documents',body);savedRecord.value=response.data
 if(post&&response.data.status!=='已过账')await axios.patch('/api/inventory/documents',{document_id:documentId,version:response.data.version,action:'post'})
 guard.markSaved();emit('saved',documentId)
 }catch(cause){error.value=(savedRecord.value?'草稿已保存；':'')+(cause.response?.data?.error||'保存或确认失败，输入已保留')}finally{busy.value=false}}
watch(()=>form.value.work_order_id,()=>{for(const row of form.value.lines){row.source_ledger_id=null;row.inputs=[]}})
</script>
<template><el-dialog v-if="numbering.ready.value" class="crm-editor-dialog inventory-document-editor" :model-value="true" :title="document?'编辑库存草稿':'新增库存单据'" width="min(1300px,97vw)" top="3vh" :before-close="guard.requestClose"><form @submit.prevent="save(false)"><EditorDraftNotice :guard="guard"/><div class="inventory-document-scroll"><fieldset class="inventory-document-head" :disabled="busy"><legend>单据信息</legend><p v-if="form.kind==='生产入库'&&inspectionProgress.data.value">{{inspectionProgress.data.value.inspection_required?'已启用强制检验，入库数量须在本工单本批次放行范围内。':'当前产品检验仅提示，请确认质量后办理入库。'}}</p><p v-if="form.kind==='生产入库'&&inspectionProgress.error.value" role="alert">检验进度读取失败，可重新选择工单后重试。保存过账时仍会核对放行规则。</p><p v-if="form.purchase_id">已关联采购订单，确认入库时校验订单物料与剩余数量。</p><AutoNumberField label="单据编号" :value="savedRecord?.document_number"/><label><span>业务类型 <span class="required-mark">*</span></span><select v-model="form.kind" aria-label="业务类型" :disabled="Boolean(savedRecord)" @change="resetKind"><option v-for="kind in kinds" :key="kind">{{kind}}</option></select></label><label><span>业务日期 <span class="required-mark">*</span></span><input v-model="form.business_date" type="date" required aria-label="业务日期" :max="today"/></label><label>仓库<input value="主仓库" aria-label="仓库" readonly class="system-number"/></label><label v-if="production"><span>生产工单 <span class="required-mark">*</span></span><InventoryPicker v-model="form.work_order_id" resource="work-orders" label="选择生产工单"/></label><label v-if="form.kind==='销售出库'"><span>销售订单 <span class="required-mark">*</span></span><InventoryPicker v-model="form.order_id" resource="orders" label="选择销售订单"/></label></fieldset>
<p v-if="suggestion&&form.kind===initialKind">{{suggestion.customer}} · {{suggestion.order_id}} · {{suggestion.product}} · 剩余 {{quantityText(suggestion.remaining)}} {{suggestion.unit}} {{suggestion.item?'请核对货架与批次':'请先核对成品物料档案'}}</p>
<el-alert v-if="form.kind==='生产入库'&&form.lines.some(l=>!l.inputs.length)" type="warning" :closable="false" title="追溯信息未完善，请展开明细分配投入批次。启用强制追溯后，未分配的单据不能过账。"/>
<div class="inventory-section-heading"><h3>物料明细 <small>{{form.lines.length}} 行</small></h3><el-button v-if="form.kind==='生产领料'" text type="primary" :disabled="busy||!form.work_order_id" @click="importRequirements">从工单 BOM 带入建议领料</el-button><span>按货架与批次记账 · 基本单位</span></div><p v-if="materialHint" class="inventory-hint">{{materialHint}}</p>
<EditableDocumentTable v-model:rows="form.lines" :columns="columns" :new-row="newLine" :copy-row="copyRow" :disabled="busy" label="库存物料明细" add-label="添加物料" row-noun="物料" details-label="追溯与备注" :detail-status="r=>r.inputs.length?'已分配 '+r.inputs.length+' 项投入':'展开追溯与备注'" :detail-filled="r=>Boolean(r.inputs.length||r.source_ledger_id||r.remark)">
<template #cell-source="{row,index}"><InventoryPicker v-model="row.source_ledger_id" resource="ledger" :label="'原领料流水 '+(index+1)" :params="{kind:'生产领料',work_order:form.work_order_id||'未选择'}" :disabled="busy||!form.work_order_id" @select="source=>chooseSource(row,source)"/></template>
<template #cell-item="{row,index}"><InventoryPicker v-model="row.item_id" :label="'物料 '+(index+1)" :params="{active:'1'}" :disabled="busy||form.kind==='生产退料'" :snapshot="items[row.item_id]" @select="item=>chooseItem(row,item)"/></template>
<template #cell-model="{row}">{{itemFor(row)?.model||'—'}} / {{itemFor(row)?.unit||'—'}}</template>
<template #cell-rack="{row,index}"><InventoryPicker v-model="row.rack_id" resource="racks" :label="'货架 '+(index+1)" :params="{active:'1'}" :disabled="busy" @select="readStock(row)"/></template>
<template #cell-batch="{row,index}"><InventoryPicker v-if="itemFor(row)?.batch_tracked" v-model="row.batch_id" resource="batches" :label="'批次 '+(index+1)" :params="{item:row.item_id}" :disabled="busy||form.kind==='生产退料'" @select="readStock(row)"/><span v-else class="inventory-hint">{{row.item_id?'不管理批次':'先选择物料'}}</span></template>
<template #cell-to_rack="{row,index}"><InventoryPicker v-model="row.to_rack_id" resource="racks" :label="'目标货架 '+(index+1)" :params="{active:'1'}" :disabled="busy"/></template>
<template #cell-stock="{row}"><span>{{quantityText(stock[row.line_id]??row.expected_quantity)}}</span></template>
<template #cell-quantity="{row,index}"><input v-model="row.quantity" :aria-label="(counting?'实盘数量 ':'本次数量 ')+(index+1)" required inputmode="decimal" pattern="[0-9]+(\.[0-9]{1,6})?" :disabled="busy"/></template>
<template #details="{row,index}"><div class="inventory-line-details"><template v-if="form.kind==='生产退料'"><p>选择原领料流水后带出物料和批次，退料不得超过扣除产出分配后的剩余领料量。</p></template>
<template v-if="form.kind==='生产入库'"><h4>投入批次分配</h4><p>选择本次产出实际使用的领料流水，数量按投入物料单位填写。未分配时保存为追溯信息未完善。</p><div v-for="(allocation,idx) in row.inputs" :key="idx" class="inventory-allocation"><InventoryPicker v-model="allocation.issue_ledger_id" resource="ledger" :label="'投入领料流水 '+(idx+1)" :params="{kind:'生产领料',work_order:form.work_order_id||'未选择'}" :disabled="busy||!form.work_order_id"/><input v-model="allocation.quantity" :disabled="busy" :aria-label="'投入数量 '+(idx+1)" required inputmode="decimal" pattern="[0-9]+(\.[0-9]{1,6})?"/><el-button text type="danger" :disabled="busy" @click="row.inputs.splice(idx,1)">移除分配</el-button></div><el-button text type="primary" :disabled="busy||!form.work_order_id||row.inputs.length>=100" @click="allocation(row)">添加投入批次</el-button></template>
<label>行备注<input v-model="row.remark" :aria-label="'行备注 '+(index+1)" maxlength="500" :disabled="busy"/></label></div></template>
</EditableDocumentTable>
<p v-if="counting" class="inventory-hint">账面数量发生变化时将阻止过账。重新读取后请再次复核实盘数量。</p><el-button v-if="counting" text :disabled="busy||readingRows.size>0" :loading="readingRows.size>0" @click="refreshStocks">重新读取账面数量</el-button>
<label class="inventory-document-remark">单据备注<textarea v-model="form.remark" aria-label="单据备注" rows="2" maxlength="2000" :disabled="busy"/></label></div><el-alert v-if="error" :title="error" type="error" :closable="false" role="alert"/><footer class="inventory-editor-footer"><span class="inventory-hint">{{form.lines.length}} 行 · 保存草稿不影响库存</span><el-button :disabled="busy" @click="guard.requestClose">取消</el-button><el-button native-type="submit" :loading="busy">保存草稿</el-button><el-button type="primary" :loading="busy" :disabled="counting&&readingRows.size>0||production&&!form.work_order_id||form.kind==='销售出库'&&!form.order_id" @click="save(true)">{{moving?'确认移位':counting?'确认盘点':form.kind.includes('入库')||form.kind==='生产退料'?'确认入库':'确认出库'}}</el-button></footer></form></el-dialog></template>
