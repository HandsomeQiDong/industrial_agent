<script setup>
import AutoNumberField from './AutoNumberField.vue'
import { computed, ref } from 'vue'
import baseAxios from 'axios'
import {useNumberReservation} from '../composables/useNumberReservation.js'
import { ElMessageBox } from 'element-plus'
import { Plus, Delete, CopyDocument } from '@element-plus/icons-vue'
import CustomerPicker from './CustomerPicker.vue'
import ProductPicker from './ProductPicker.vue'
import InventoryPicker from './inventory/InventoryPicker.vue'
import EditorDraftNotice from './EditorDraftNotice.vue'
import { useEditProtection } from '../composables/useEditProtection.js'
import '../assets/styles/sales-workspace.css'
const props = defineProps({ bom: Object })
const emit = defineEmits(['close','saved'])
const numbering=useNumberReservation('boms',Boolean(props.bom),()=>emit('close'))
const axios=numbering.client(baseAxios)
const today = new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai'}).format(new Date())
const defaults = {product_id:null,product_code:'',product_name:'',product_model:'',base_quantity:'1',unit:'台',customer_id:null,valid_from:today,valid_to:'',remark:''}
const form = ref(Object.fromEntries(Object.keys(defaults).map(key=>[key,props.bom?.[key] ?? defaults[key]])))
const components = ref(JSON.parse(JSON.stringify(props.bom?.components || [])))
const busy = ref(false), error = ref('')
function id() {
  const bytes = crypto.getRandomValues(new Uint8Array(16)); bytes[6]=(bytes[6]&15)|64; bytes[8]=(bytes[8]&63)|128
  return [...bytes].map((n,i)=>([4,6,8,10].includes(i)?'-':'')+n.toString(16).padStart(2,'0')).join('')
}
function newLine(parent=null) {return {line_id:id(),item_id:null,parent_line_id:parent,material_code:'',material_name:'',model:'',kind:'外购件',quantity:'1',unit:'件',loss_percent:'0',fixed_loss:'0',remark:''}}
const guard = useEditProtection({numbering,key:'bom:'+(props.bom?.bom_id || 'new'),version:props.bom?.version || '',
  state:()=>({form:form.value,components:components.value}),
  restore:saved=>{if(saved.form && Array.isArray(saved.components)){form.value={...form.value,...saved.form};components.value=saved.components}},
  busy,close:()=>emit('close')})
const assemblies = computed(()=>components.value.filter(line=>line.kind==='自制件'))
function add(parent=null) { if(components.value.length<200) components.value.push(newLine(parent)) }
function copy(line) { if(components.value.length<200) components.value.push({...line,line_id:id()}) }
async function remove(line) {
  const selected = new Set([line.line_id])
  let changed=true
  while(changed){changed=false;for(const row of components.value){if(selected.has(row.parent_line_id)&&!selected.has(row.line_id)){selected.add(row.line_id);changed=true}}}
  if(selected.size>1){try{await ElMessageBox.confirm(`将同时移除该行和 ${selected.size-1} 行下级子项。`,'移除子项',{confirmButtonText:'移除这些行',cancelButtonText:'保留',type:'warning'})}catch{return}}
  components.value=components.value.filter(row=>!selected.has(row.line_id))
}
async function save() {
  if(busy.value)return
  if(!props.bom && !form.value.product_id){error.value='新建BOM请先选择母件产品档案';return}
  busy.value=true;error.value=''
  try{
    const body={...form.value,valid_to:form.value.valid_to || null,components:components.value}
    const result=props.bom ? await axios.put('/api/boms',{...body,bom_id:props.bom.bom_id,version:props.bom.version}) : await axios.post('/api/boms',body)
    guard.markSaved();emit('saved',result.data.bom_id)
  }catch(cause){error.value=cause.response?.data?.error || 'BOM保存失败，请保留输入后重试'}finally{busy.value=false}
}
</script>
<template>
  <el-dialog v-if="numbering.ready.value" class="crm-editor-dialog bom-editor" :model-value="true" :title="bom ? '编辑 BOM 草稿' : '新增产品 BOM'" width="min(1200px,96vw)" top="4vh" :before-close="guard.requestClose">
    <form @submit.prevent="save">
      <EditorDraftNotice :guard="guard" />
      <p class="crm-form-intro">维护母件和子件用量。审核前可编辑；带 <span class="required-mark">*</span> 为必填项。</p>
      <div class="sales-form-scroll">
        <fieldset :disabled="busy" class="bom-head"><legend>母件资料</legend>
          <AutoNumberField label="BOM 编号 / 版本" :value="bom ? bom.bom_code+' / V'+bom.revision : numbering.number.value+' / V1'" />
          <label class="product-picker-field"><span>母件产品档案 <span v-if="!bom" class="required-mark">*</span></span><ProductPicker usage="manufacture" v-model="form.product_id" :snapshot="bom?.product_snapshot" :disabled="busy" @select="row=>{if(row){form.product_code=row.product_code;form.product_name=row.product_name;form.product_model=row.product_model||'';form.unit=row.unit}}"/><small v-if="bom&&!form.product_id">历史母件尚未关联产品，可核对后手工关联。</small></label>
          <label><span>母件物料编码 <span class="required-mark">*</span></span><input v-model="form.product_code" :readonly="Boolean(form.product_id)" :class="{'system-number':form.product_id}" required maxlength="50" aria-label="母件物料编码" /></label>
          <label><span>母件名称 <span class="required-mark">*</span></span><input v-model="form.product_name" :readonly="Boolean(form.product_id)" :class="{'system-number':form.product_id}" required maxlength="100" aria-label="母件名称" /></label>
          <label>规格型号<input v-model="form.product_model" :readonly="Boolean(form.product_id)" :class="{'system-number':form.product_id}" maxlength="100" aria-label="母件规格型号" /></label>
          <label><span>基准产量 <span class="required-mark">*</span></span><input v-model="form.base_quantity" required inputmode="decimal" pattern="[0-9]+(\.[0-9]{1,6})?" aria-label="基准产量" /></label>
          <label><span>母件单位 <span class="required-mark">*</span></span><input v-model="form.unit" :readonly="Boolean(form.product_id)" :class="{'system-number':form.product_id}" required maxlength="20" /></label>
          <label><span>适用客户（留空为通用）</span><CustomerPicker v-model="form.customer_id" :disabled="busy" :snapshot="bom?.customer_id ? {customer_name:bom.customer_name} : undefined" /><el-button v-if="form.customer_id" text size="small" @click="form.customer_id=null">改为通用 BOM</el-button></label>
          <label><span>生效日期 <span class="required-mark">*</span></span><input v-model="form.valid_from" required type="date" /></label>
          <label>失效日期<input v-model="form.valid_to" :min="form.valid_from" type="date" /></label>
        </fieldset>
        <fieldset :disabled="busy" class="bom-lines"><legend>子件明细</legend>
          <p class="bom-note">顶层用量对应上述基准产量；下级用量对应 1 单位上级自制件。自制件可继续添加下级，最多 10 层、200 行。</p>
          <el-table :data="components" row-key="line_id" empty-text="从下方新增子项，开始维护物料组成" class="bom-line-table">
            <el-table-column type="index" label="行" width="45" />
            <el-table-column label="上级 / 层级" min-width="165"><template #default="{row,$index}"><el-select :model-value="row.parent_line_id || ''" @update:model-value="value=>row.parent_line_id=value || null" :aria-label="'上级子项 '+($index+1)" :disabled="busy"><el-option value="" label="母件（顶层）" /><el-option v-for="parent in assemblies.filter(item=>item.line_id!==row.line_id)" :key="parent.line_id" :value="parent.line_id" :label="(parent.material_code || '未编码')+' '+parent.material_name" /></el-select></template></el-table-column>
            <el-table-column label="关联物料档案" min-width="230"><template #default="{row,$index}"><InventoryPicker v-model="row.item_id" :label="'关联子件物料 '+($index+1)" :params="{active:'1'}" :disabled="busy" @select="item=>{if(item){row.material_code=item.item_code;row.material_name=item.item_name;row.model=item.model;row.unit=item.unit;row.kind=item.category==='原材料'?'原材料':item.sourcing==='外购'?'外购件':'自制件'}}"/></template></el-table-column>
            <el-table-column label="物料编码 *" min-width="145"><template #default="{row,$index}"><input v-model="row.material_code" :readonly="Boolean(row.item_id)" :class="{'system-number':row.item_id}" required maxlength="50" :aria-label="'子件编码 '+($index+1)" /></template></el-table-column>
            <el-table-column label="物料名称 *" min-width="160"><template #default="{row,$index}"><input v-model="row.material_name" :readonly="Boolean(row.item_id)" :class="{'system-number':row.item_id}" required maxlength="100" :aria-label="'子件名称 '+($index+1)" /></template></el-table-column>
            <el-table-column label="规格型号" min-width="140"><template #default="{row,$index}"><input v-model="row.model" :readonly="Boolean(row.item_id)" :class="{'system-number':row.item_id}" maxlength="100" :aria-label="'子件规格 '+($index+1)" /></template></el-table-column>
            <el-table-column label="子件类型" min-width="110"><template #default="{row,$index}"><select v-model="row.kind" :aria-label="'子件类型 '+($index+1)"><option>原材料</option><option>外购件</option><option>自制件</option></select></template></el-table-column>
            <el-table-column label="标准用量 *" min-width="120"><template #default="{row,$index}"><input v-model="row.quantity" required inputmode="decimal" pattern="[0-9]+(\.[0-9]{1,6})?" :aria-label="'标准用量 '+($index+1)" /></template></el-table-column>
            <el-table-column label="单位 *" min-width="85"><template #default="{row,$index}"><input v-model="row.unit" :readonly="Boolean(row.item_id)" :class="{'system-number':row.item_id}" required maxlength="20" :aria-label="'子件单位 '+($index+1)" /></template></el-table-column>
            <el-table-column label="损耗率 %" min-width="105"><template #default="{row,$index}"><input v-model="row.loss_percent" required inputmode="decimal" pattern="[0-9]+(\.[0-9]{1,4})?" :aria-label="'损耗率 '+($index+1)" /></template></el-table-column>
            <el-table-column label="固定损耗" min-width="105"><template #default="{row,$index}"><input v-model="row.fixed_loss" required inputmode="decimal" pattern="[0-9]+(\.[0-9]{1,6})?" :aria-label="'固定损耗 '+($index+1)" /></template></el-table-column>
            <el-table-column label="说明" min-width="160"><template #default="{row,$index}"><input v-model="row.remark" maxlength="2000" :aria-label="'子项说明 '+($index+1)" /></template></el-table-column>
            <el-table-column label="操作" width="155" fixed="right"><template #default="{row}"><el-button v-if="row.kind==='自制件'" text size="small" :disabled="busy || components.length>=200" @click="add(row.line_id)">加下级</el-button><el-button text :icon="CopyDocument" size="small" aria-label="复制子项" :disabled="busy || components.length>=200" @click="copy(row)" /><el-button text type="danger" :icon="Delete" size="small" aria-label="移除子项" :disabled="busy" @click="remove(row)" /></template></el-table-column>
          </el-table>
          <button type="button" class="inline-create-record" :disabled="busy || components.length>=200" @click="add()"><el-icon><Plus /></el-icon> 新增子项</button>
          <p class="bom-note">共 {{components.length}} 行。优先选择物料档案；历史未关联子件保留原资料，核对后可手工关联，不自动按名称匹配。</p>
        </fieldset>
        <fieldset :disabled="busy"><legend>备注</legend><label class="wide"><textarea v-model="form.remark" rows="2" maxlength="10000" aria-label="BOM备注" /></label></fieldset>
      </div>
      <el-alert v-if="error" :title="error" type="error" :closable="false" role="alert" />
      <div class="sales-editor-actions"><el-button :disabled="busy" @click="guard.requestClose">取消</el-button><el-button type="primary" native-type="submit" :loading="busy" :disabled="!bom&&!form.product_id">保存草稿</el-button></div>
    </form>
  </el-dialog>
</template>
<style scoped>
.product-picker-field{grid-column:span 2}
.bom-head { grid-template-columns:repeat(3,minmax(0,1fr)); }
.bom-lines { display:block; }
.bom-note { color:var(--muted); font-size:13px; line-height:1.7; margin:0 0 12px; }
.bom-line-table { margin-bottom:12px; }
.bom-line-table :deep(.cell) { padding:8px; }
.bom-line-table input,.bom-line-table select { min-height:36px; font-size:13px; }
.inline-create-record { display:flex; justify-content:center; align-items:center; gap:8px; width:100%; min-height:44px; border:1px dashed var(--edge); border-radius:6px; background:var(--surface); color:var(--accent); cursor:pointer; font:inherit; }
.inline-create-record:hover { background:var(--soft); }
.inline-create-record:disabled { opacity:.5; cursor:not-allowed; }
@media(max-width:900px){.bom-head{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:540px){.product-picker-field{grid-column:auto}.bom-head{grid-template-columns:1fr}}
</style>

