<script setup>
import {computed,onMounted,ref} from 'vue'
import baseAxios from 'axios'
import {useNumberReservation} from '../../composables/useNumberReservation.js'
import AutoNumberField from '../AutoNumberField.vue'
import DictionarySelect from '../common/DictionarySelect.vue'
import EditorDraftNotice from '../EditorDraftNotice.vue'
import InventoryPicker from './InventoryPicker.vue'
import {useEditProtection} from '../../composables/useEditProtection.js'
import {loadBaseData} from '../../stores/baseData.js'
const props=defineProps({resource:String,record:Object})
const emit=defineEmits(['close','saved'])
const numbering=useNumberReservation(props.resource,Boolean(props.record),()=>emit('close'))
const axios=numbering.client(baseAxios)
const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai'}).format(new Date())
const configs={items:{key:'item_id',code:'item_code',title:'物料',defaults:{item_name:'',model:'',category:'原材料',sourcing:'外购',product_id:null,unit:'件',quantity_precision:0,batch_tracked:true,default_rack_id:null,is_active:true,remark:''}},racks:{key:'rack_id',code:'rack_code',title:'货架',defaults:{rack_name:'',is_active:true,remark:''}},batches:{key:'batch_id',code:'batch_code',title:'批次',defaults:{item_id:null,supplier_name:'',supplier_batch:'',furnace_number:'',received_date:today,remark:''}}}
const config=configs[props.resource],form=ref(Object.fromEntries(Object.entries(config.defaults).map(([k,v])=>[k,k==='is_active'?(props.record?.stock_is_active??props.record?.[k]??v):props.record?.[k]??v]))),busy=ref(false),error=ref(''),ready=ref(false)
const locked=computed(()=>Boolean(props.record?.used)),linked=computed(()=>Boolean(form.value.product_id))
const guard=useEditProtection({numbering,key:'inventory:'+props.resource+':'+(props.record?.[config.key]||'new'),version:props.record?.version||'',state:()=>form.value,restore:s=>{form.value={...form.value,...Object.fromEntries(Object.keys(config.defaults).filter(k=>k in s).map(k=>[k,s[k]]))}},busy,close:()=>emit('close')})
async function initialize(){try{await loadBaseData();ready.value=true}catch{error.value='单位读取失败，请重试'}}
onMounted(initialize)
function productSelected(row){if(row){form.value.item_name=row.product_name;form.value.model=row.product_model;form.value.unit=row.unit;form.value.sourcing='自制'}}
async function save(){if(busy.value||!ready.value)return;busy.value=true;error.value='';try{const body={...form.value};const response=props.record?await axios.put('/api/inventory/'+props.resource,{...body,[config.key]:props.record[config.key],version:props.record.version}):await axios.post('/api/inventory/'+props.resource,body);guard.markSaved();emit('saved',response.data)}catch(cause){error.value=cause.response?.data?.error||'保存失败，输入已保留'}finally{busy.value=false}}
</script>
<template><el-dialog v-if="numbering.ready.value" class="crm-editor-dialog inventory-master-editor" :model-value="true" :title="(record?'编辑':'新增')+config.title" width="min(820px,95vw)" top="4vh" :before-close="guard.requestClose"><form @submit.prevent="save"><EditorDraftNotice :guard="guard"/><div class="sales-form-scroll"><fieldset :disabled="busy"><legend>{{config.title}}资料</legend><AutoNumberField :label="config.title+'编号'" :value="record?.[config.code]"/>
<template v-if="resource==='items'">
<p class="wide inventory-hint">基础资料统一由产品主档维护。<router-link :to="{name:'process.products',query:{product:record?.product_id}}">前往产品档案 →</router-link></p>
<label>库存类别<input :value="form.category" readonly class="system-number" aria-label="库存类别"/></label>
<label><span>物料名称 <span class="required-mark">*</span></span><input v-model="form.item_name" aria-label="物料名称" required maxlength="100" :readonly="linked||locked" :class="{'system-number':linked||locked}"/></label>
<label>规格型号<input v-model="form.model" aria-label="规格型号" maxlength="100" :readonly="locked||linked" :class="{'system-number':locked||linked}"/></label>
<label><span>基本单位 <span class="required-mark">*</span></span><DictionarySelect v-model="form.unit" category="unit" label="基本单位" :disabled="locked||linked||!ready" :historical="record?.unit" required/></label>
<label><span>数量小数位 <span class="required-mark">*</span></span><select v-model="form.quantity_precision" aria-label="数量小数位" :disabled="locked"><option v-for="n in 7" :key="n" :value="n-1">{{n===1?'整数':n-1+' 位小数'}}</option></select></label>
<label>取得方式<select v-model="form.sourcing" aria-label="取得方式" disabled><option>外购</option><option>自制</option><option>外购/自制</option><option>仅存量</option></select></label>
<label>批次管理<select v-model="form.batch_tracked" aria-label="批次管理" :disabled="locked"><option :value="true">启用（出入库须指定批次）</option><option :value="false">不启用</option></select></label>
<label>默认货架<InventoryPicker v-model="form.default_rack_id" resource="racks" label="默认货架" :params="{active:'1'}"/></label>
<p v-if="locked" class="wide inventory-hint">已有库存单据：类别、规格、单位、精度和批次规则只读。新规格请另建物料。</p>
</template>
<label v-if="resource==='racks'"><span>货架名称 <span class="required-mark">*</span></span><input v-model="form.rack_name" aria-label="货架名称" required maxlength="100" placeholder="例如 A01、成品货架一"/></label>
<template v-if="resource==='batches'"><label><span>所属物料 <span class="required-mark">*</span></span><InventoryPicker v-model="form.item_id" label="批次所属物料" :disabled="Boolean(record)" :params="{active:'1',tracked:'1'}"/></label><label>来源单位<input v-model="form.supplier_name" aria-label="来源单位" maxlength="100" :readonly="locked" :class="{'system-number':locked}"/></label><label>供应商批号<input v-model="form.supplier_batch" aria-label="供应商批号" maxlength="100" :readonly="locked" :class="{'system-number':locked}"/></label><label>炉号<input v-model="form.furnace_number" aria-label="炉号" maxlength="100" :readonly="locked" :class="{'system-number':locked}"/></label><label><span>收货日期 <span class="required-mark">*</span></span><input v-model="form.received_date" aria-label="收货日期" type="date" required :readonly="locked" :class="{'system-number':locked}"/></label><p class="wide inventory-hint">系统批次号已自动分配；供应商批号、炉号按实物标签填写。阀体、铸件请先在物料档案中启用批次管理。</p></template>
<label v-if="resource!=='batches'">启用状态<select v-model="form.is_active" aria-label="启用状态"><option :value="true">启用</option><option :value="false">停用</option></select></label>
<label class="wide">备注<textarea v-model="form.remark" aria-label="备注" rows="2" maxlength="2000"/></label></fieldset></div><el-alert v-if="error" :title="error" type="error" :closable="false" role="alert"/><div class="sales-editor-actions"><el-button v-if="!ready" @click="initialize">重新读取单位</el-button><el-button :disabled="busy" @click="guard.requestClose">取消</el-button><el-button type="primary" native-type="submit" :loading="busy" :disabled="!ready||(resource==='items'&&form.category==='成品'&&!form.product_id)||(resource==='batches'&&!form.item_id)">保存{{config.title}}</el-button></div></form></el-dialog></template>
