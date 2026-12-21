<script setup>
import { computed,ref,watch } from 'vue'
import { ElMessage,ElMessageBox } from 'element-plus'
import { ArrowUp,ArrowDown,Document,Box,Van } from '@element-plus/icons-vue'
import axios from 'axios'
import { addDays,blankLine,calculate } from '../utils/quoteDocument.js'
import { useEditProtection } from '../composables/useEditProtection.js'
import EditableDocumentTable from './common/EditableDocumentTable.vue'
import IconButton from './common/IconButton.vue'
import EditorDraftNotice from './EditorDraftNotice.vue'

const props=defineProps({initial:Object,options:Object})
const emit=defineEmits(['close','saved'])
const form=ref(JSON.parse(JSON.stringify(props.initial)))
const busy=ref(false), error=ref('')
const guard=useEditProtection({
  key:'independentQuote:'+(props.initial.id||props.initial.customer_id||'new'),
  version:props.initial.version||'',busy,state:()=>form.value,
  restore:saved=>{form.value={...saved,quote_no:props.initial.quote_no}},
  close:()=>emit('close')
})
function changeDate(date){
  if(form.value.valid_until===addDays(form.value.quote_date,props.options.validity_days))
    form.value.valid_until=addDays(date,props.options.validity_days)
  form.value.quote_date=date
}
watch(form,()=>error.value='',{deep:true})
const amounts=computed(()=>{
  try{return calculate(form.value)}catch(e){return {issue:e.message,items:[]}}
})
const cols=[
  {key:'product_name',label:'产品名称',width:158,maxlength:100},
  {key:'model_spec',label:'型号 / 技术规格',width:165},
  {key:'unit',label:'单位',width:64,maxlength:20},
  ...[['quantity','数量',88],['unit_price','未税单价',100],['discount_rate','折扣率 %',80],
    ['net_amount','未税金额',100],['tax_rate','税率 %',74],['tax_amount','税额',85],['gross_amount','含税金额',105]]
    .map(([key,label,width])=>({key,label,width,numeric:true,inputmode:'decimal',readonly:key.endsWith('_amount')})),
  {key:'line_remark',label:'行备注',width:132,maxlength:200},
  {key:'move',label:'排序',width:70}
]
const totals=['net_amount','tax_amount','gross_amount']
function move(index,delta){
  const rows=form.value.items
  rows.splice(index+delta,0,rows.splice(index,1)[0])
}
async function submit(action){
  if(busy.value)return
  error.value=''
  const f=form.value
  const final=action==='finalize'
  if(!f.quote_date||!f.sales_owner_id){
    error.value='请填写报价日期和销售负责人';return
  }
  if(final&&(!f.quote_company_name.trim()||!f.valid_until)){
    error.value='定稿前请填写报价方和有效期';return
  }
  if(f.valid_until&&f.valid_until<f.quote_date){error.value='有效期至不能早于报价日期';return}
  let body
  try{body={...f,...calculate(f,final)}}catch(e){error.value=e.message;return}
  busy.value=true
  try{
    if(action==='preview'){
      const tab=window.open('about:blank','_blank')
      if(!tab){error.value='请允许浏览器打开预览窗口';return}
      tab.opener=null
      try{
        const result=await axios.post('/api/quotes/preview',body,{responseType:'blob'})
        const url=URL.createObjectURL(result.data)
        tab.location.replace(url)
        setTimeout(()=>URL.revokeObjectURL(url),120000)
      }catch(e){tab.close();throw e}
      return
    }
    if(final&&!await ElMessageBox.confirm('定稿后将锁定内容。如需修改，可复制为新报价单。','确认定稿',
        {confirmButtonText:'定稿',cancelButtonText:'继续编辑'}).catch(()=>false))return
    const path='/api/quotes'+(f.id?'/'+f.id:'')+(final?'/finalize':'')
    const {data}=await axios[f.id&&!final?'put':'post'](path,body)
    form.value=data
    guard.markSaved()
    ElMessage.success(final?'报价单已定稿':'草稿已保存')
    emit('saved',data)
  }catch(e){
    let payload=e.response?.data
    if(payload instanceof Blob)payload=await payload.text().then(JSON.parse).catch(()=>null)
    error.value=payload?.error||'请求失败，请核对网络后重试，输入已保留'
  }finally{busy.value=false}
}
</script>
<template>
<el-dialog :model-value="true" width="min(1550px,97vw)" top="3vh" class="quote-doc-dialog" :show-close="false"
 :close-on-click-modal="false" :before-close="()=>guard.requestClose()" aria-label="编辑报价单">
 <template #header>
  <div class="bar"><div><strong>{{form.id?'编辑报价单':'新建报价单'}}</strong> <span>{{form.quote_no}}</span></div>
   <div><el-button :disabled="busy" @click="guard.requestClose">取消</el-button>
    <el-button :disabled="busy" @click="submit('preview')">打印预览</el-button>
    <el-button :disabled="busy" @click="submit('save')">保存草稿</el-button>
    <el-button type="primary" :disabled="busy" @click="submit('finalize')">定稿</el-button></div>
  </div>
  <el-alert v-if="error" :title="error" type="error" :closable="false"/>
 </template>
 <EditorDraftNotice :guard="guard"/>
 <fieldset :disabled="busy">
 <section><h3><el-icon><Document/></el-icon>基本信息</h3>
  <div class="grid">
   <label>客户名称<input v-model="form.customer_name" placeholder="定稿必填" maxlength="100" @input="form.customer_id=null"/></label>
   <label>联系人<input v-model="form.contact_name" maxlength="50"/></label>
   <label>联系电话<input v-model="form.contact_phone" maxlength="30"/></label>
   <label>销售负责人<el-select v-model="form.sales_owner_id" filterable :disabled="busy">
    <el-option v-for="o in options.owners" :key="o.user_id" :value="o.user_id" :label="o.display_name||o.username"/>
    <el-option v-if="!options.owners.some(o=>o.user_id===form.sales_owner_id)" :value="form.sales_owner_id" :label="form.sales_owner"/>
   </el-select></label>
   <label>报价标题<input v-model="form.title" maxlength="100" placeholder="产品报价单"/></label>
   <label>报价方名称<input v-model="form.quote_company_name" maxlength="200"/></label>
   <label>报价日期<input type="date" :value="form.quote_date" @input="changeDate($event.target.value)"/></label>
   <label>有效期至<input type="date" v-model="form.valid_until" :min="form.quote_date"/></label>
  </div>
 </section>
 <section>
  <EditableDocumentTable v-model:rows="form.items" :columns="cols" :new-row="blankLine" :min-rows="0" add-at-top :disabled="busy">
   <template #heading><h3><el-icon><Box/></el-icon>产品明细</h3></template>
   <template #cell-model_spec="{row,index}"><textarea v-model="row.model_spec" :aria-label="'型号 / 技术规格 '+(index+1)" rows="2" maxlength="500"/></template>
   <template v-for="field in totals" :key="field" #[`cell-${field}`]="{index}">
     <span>{{amounts.items[index]?.[field]??'—'}}</span>
   </template>
   <template #cell-move="{index}">
    <IconButton :label="'上移第 '+(index+1)+' 行'" :disabled="busy||!index" @click="move(index,-1)"><el-icon><ArrowUp/></el-icon></IconButton>
    <IconButton :label="'下移第 '+(index+1)+' 行'" :disabled="busy||index===form.items.length-1" @click="move(index,1)"><el-icon><ArrowDown/></el-icon></IconButton>
   </template>
  </EditableDocumentTable>
  <p v-if="amounts.issue" class="issue">{{amounts.issue}}</p>
  <div class="grid summary">
    <label>未税合计<b>{{amounts.net_total??'—'}}</b></label><label>税额合计<b>{{amounts.tax_total??'—'}}</b></label>
    <label>运费 / 其他费用（含税）<input v-model="form.freight_amount" inputmode="decimal"/></label>
    <label>含税总额（CNY）<strong>{{amounts.gross_total??'—'}}</strong></label>
  </div>
  <p v-if="amounts.amount_in_words" class="words">人民币大写　{{amounts.amount_in_words}}</p>
 </section>
 <section><h3><el-icon><Van/></el-icon>商务条款</h3>
  <div class="grid">
   <label>付款条件<input v-model="form.payment_terms" maxlength="500"/></label>
   <label>交货地点<input v-model="form.delivery_place" maxlength="500"/></label>
   <label>交货周期 / 计划交付<input v-model="form.delivery_period" maxlength="200"/></label>
   <label>质保期<input v-model="form.warranty" maxlength="200"/></label>
   <label class="wide">报价说明 / 免责条款<textarea v-model="form.quote_note" rows="2" maxlength="4000"/></label>
   <label class="wide">内部备注（不打印）<textarea v-model="form.internal_remark" rows="2" maxlength="4000"/></label>
  </div>
 </section>
 </fieldset>
</el-dialog>
</template>
<style scoped>
:global(.el-dialog.quote-doc-dialog){padding:0;overflow:hidden;border-radius:10px;display:flex;flex-direction:column;max-height:94dvh}
:global(.quote-doc-dialog .el-dialog__body){background:var(--canvas);overflow:auto;min-height:0}
:global(.quote-doc-dialog .el-dialog__header){padding:14px 20px;border-bottom:1px solid var(--edge)}
.bar,h3{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.bar{justify-content:space-between}.bar strong{font-size:18px;margin-right:12px}.bar span,.words{font-size:13px;color:var(--muted)}
fieldset{padding:14px;border:0;margin:0;min-width:0;display:grid;gap:12px}
section{padding:16px 20px;border:1px solid var(--edge);background:var(--surface);min-width:0;border-radius:10px}
h3{font-size:15px;color:var(--text);margin:0}h3 .el-icon,.summary strong{color:var(--accent);font-size:18px}
.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px 20px;margin-top:14px}
label{display:grid;gap:5px;min-width:0;font-size:13px;color:var(--text)}
.wide{grid-column:span 2}
label input,textarea{font:inherit;min-height:32px;box-sizing:border-box;width:100%;min-width:0;border:1px solid var(--edge);border-radius:4px;background:var(--surface);color:var(--text);padding:6px 9px;resize:vertical}
input:focus,textarea:focus{outline:1px solid var(--accent)}
.summary{font-variant-numeric:tabular-nums}.summary b{font-size:16px;line-height:32px}.words{text-align:right;margin:6px 0 0}
.issue{color:var(--el-color-danger)}
@media(max-width:900px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:560px){.grid{grid-template-columns:1fr}.wide{grid-column:auto}section{padding:12px}}
</style>
