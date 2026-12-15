<script setup>
import { computed,ref } from 'vue'
import { ElMessageBox,ElMessage } from 'element-plus'
import axios from 'axios'
import {comparison,deliveryStates,supplyModes,display} from '../utils/productWorkspace.js'
import {productOptions} from '../stores/productCatalog.js'
import {useEditProtection} from '../composables/useEditProtection.js'
const props=defineProps({mode:String,rows:Array})
const emit=defineEmits(['close','saved'])
const reason=ref(''),content=ref(''),preview=ref([]),busy=ref(false),error=ref(''),different=ref(false)
const changes=ref({}),labels={delivery_state:'交付状态',supply_mode:'供应方式',remark:'备注'}
const titles={compare:'规格对比',edit:'批量修改',import:'批量导入产品'}
const comparisonRows=computed(()=>comparison(props.rows.map(r=>({...r,manufacturing_processes:r.manufacturing_processes.map(c=>productOptions.value.processes.find(p=>p.code===c)?.name||c)}))).filter(r=>!different.value||r.different))
const guard=useEditProtection({key:'product-batch',persistDraft:false,discardMessage:'批量输入不会保存为草稿，离开后需要重新选择或填写。',state:()=>[reason.value,changes.value,content.value],busy,close:()=>emit('close')})
const canSubmit=computed(()=>props.mode==='edit'?reason.value.trim()&&Object.keys(changes.value).length:preview.value.length)
function download(){
  const text='\uFEFF产品名称,规格型号,基本单位,产品类型,产品分类路径,制造工艺,交付状态,供应方式,标准技术说明,备注,参数:dn,参数:material\r\n'
  const url=URL.createObjectURL(new Blob([text],{type:'text/csv;charset=utf-8'})),a=document.createElement('a')
  a.href=url;a.download='产品导入模板.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
async function read(event){
  const file=event.target.files[0]
  if(!file)return
  event.target.value='';preview.value=[];content.value='';error.value='';busy.value=true
  try {
    if(file.size>1000000)throw Error('文件不能超过 1 MB')
    const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())
    const {data}=await axios.post('/api/products/batch?action=import',{content:text,commit:false})
    content.value=text;preview.value=data.rows
  }catch(e){error.value=e.response?.data?.error||(e instanceof TypeError?'请使用 UTF-8 编码的 CSV 文件':e.message)}
  finally{busy.value=false}
}
async function submit(){
  if(!canSubmit.value||busy.value)return
  const edit=props.mode==='edit'
  const message=edit?'将修改 '+props.rows.length+' 项产品的'+Object.keys(changes.value).map(k=>labels[k]+ '（'+(changes.value[k]||'清空')+'）').join('、'):'将新增 '+preview.value.length+' 项开发中产品，不覆盖已有档案。'
  busy.value=true;error.value=''
  try{
    await ElMessageBox.confirm(message,titles[props.mode],{confirmButtonText:'确认提交',cancelButtonText:'返回核对',type:'warning'})
    const body=edit?{records:props.rows.map(({product_id,version})=>({product_id,version})),reason:reason.value,...changes.value}:{content:content.value,commit:true}
    const {data}=await axios.post('/api/products/batch?action='+props.mode,body)
    guard.markSaved();ElMessage.success('已'+(edit?'修改':'导入')+' '+data.count+' 项产品');emit('saved')
  }catch(e){if(!['close','cancel'].includes(e))error.value=e.response?.data?.error||'请求未完成，请刷新核对后再试'}
  finally{busy.value=false}
}
</script>
<template>
<el-dialog :model-value="true" :title="titles[mode]" width="min(940px,96vw)" :before-close="guard.requestClose" :close-on-click-modal="false">
  <template v-if="mode==='compare'">
    <el-checkbox v-model="different">只看差异</el-checkbox>
    <el-table :data="comparisonRows" max-height="58vh" empty-text="所选产品规格一致">
      <el-table-column label="对比项" prop="label" width="132" fixed />
      <el-table-column v-for="(row,i) in rows" :key="row.product_id" min-width="170">
        <template #header>{{row.product_name}}<span class="crm-secondary">{{row.product_code}}</span></template>
        <template #default="scope"><span :class="{difference:scope.row.different}">{{scope.row.values[i]}}</span></template>
      </el-table-column>
    </el-table>
  </template>
  <fieldset v-else-if="mode==='edit'" :disabled="busy">
    <p>已选 {{rows.length}} 项产品。仅修改勾选的字段，留空将清除原值。</p>
    <details><summary>核对所选产品</summary><p v-for="r of rows" :key="r.product_id">{{r.product_code}} · {{r.product_name}} · {{r.product_model}}</p></details>
    <div v-for="(label,key) in labels" :key="key" class="batch-field">
      <label><input type="checkbox" :checked="key in changes" @change="$event.target.checked?changes[key]='':delete changes[key]"/> {{label}}</label>
      <el-input v-if="key==='remark'" v-model="changes.remark" :disabled="!('remark' in changes)||busy" maxlength="10000" placeholder="替换原备注"/>
      <el-select v-else :model-value="changes[key]" :disabled="!(key in changes)||busy" @update:model-value="changes[key]=$event" :aria-label="label" placeholder="请选择">
        <el-option label="清空" value=""/><el-option v-for="item in key==='delivery_state'?deliveryStates:supplyModes" :key="item" :value="item"/>
      </el-select>
    </div>
    <label>修改原因（必填）<el-input v-model="reason" maxlength="2000" type="textarea" :disabled="busy"/></label>
  </fieldset>
  <template v-else>
    <p>使用 UTF-8 CSV，每次最多 200 项、1 MB。产品名称和基本单位编码必填。分类填写完整路径，多个制造工艺用“、”分隔。参数列按“参数:编码”填写，布尔值使用“是”或“否”。</p>
    <p>系统自动编号，默认可销售、可制造，暂不开启库存。重复项或无效行会阻止整批导入。</p>
    <div class="actions"><el-button @click="download">下载模板</el-button><input type="file" accept=".csv" aria-label="选择产品 CSV" :disabled="busy" @change="read"/></div>
    <p v-if="busy" role="status">正在处理，请稍候…</p>
    <el-table v-if="preview.length" :data="preview" max-height="42vh">
      <el-table-column type="expand"><template #default="{row}">
        <div class="preview-details">
          <p>{{row.product_type}} · {{row.processes.map(c=>productOptions.processes.find(p=>p.code===c)?.name||c).join('、')||'未指定工艺'}} · {{row.delivery_state||'未指定交付状态'}} · {{row.supply_mode||'按用途供应'}}</p>
          <p>标准技术说明　{{row.technical_requirements||'—'}}</p><p>备注　{{row.remark||'—'}}</p>
        </div>
      </template></el-table-column>
      <el-table-column label="行" prop="line" width="58"/><el-table-column label="产品" prop="name" min-width="125"/>
      <el-table-column label="型号" prop="model"/><el-table-column label="单位" prop="unit"/>
      <el-table-column label="分类" prop="category" min-width="130"/><el-table-column label="参数" min-width="150"><template #default="{row}">{{Object.entries(row.attributes).map(([k,v])=>k+' · '+display(v)).join('，')}}</template></el-table-column>
    </el-table>
  </template>
  <el-alert v-if="error" type="error" :title="error" :closable="false" role="alert"/>
  <template #footer><el-button :disabled="busy" @click="guard.requestClose">{{mode==='compare'?'关闭':'取消'}}</el-button><el-button v-if="mode!=='compare'" type="primary" :disabled="!canSubmit" :loading="busy" @click="submit">{{mode==='edit'?'确认修改':'导入为开发中（'+preview.length+'）'}}</el-button></template>
</el-dialog>
</template>
<style scoped>
.preview-details {padding:var(--s3);white-space:pre-wrap;overflow-wrap:anywhere}
.difference { color:var(--accent); font-weight:600; }
fieldset { border:0; margin:0; padding:0; min-width:0; }
.batch-field { display:grid; grid-template-columns:104px minmax(0,1fr); align-items:center; margin-block:var(--s3); }
details { max-height:22vh; overflow:auto; }
summary { color:var(--accent); cursor:pointer; }
</style>
