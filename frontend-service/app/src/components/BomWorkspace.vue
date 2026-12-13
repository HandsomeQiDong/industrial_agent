<script setup>
import TableToolbar from './common/TableToolbar.vue'
import { computed, ref, watch } from 'vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useResource } from '../composables/useResource.js'
import { quantityText as number } from '../utils/display.js'
import RequestState from './RequestState.vue'
import BomOrderLink from './BomOrderLink.vue'
const props=defineProps({bom:Object})
const tab=ref('structure'),quantity=ref(props.bom.base_quantity),calculatedQuantity=ref(props.bom.base_quantity),page=ref(1),linking=ref(false),busy=ref(false)
const {data,loading,error,load}=useResource(async(q,p,signal)=>{
  const response=await axios.get('/api/boms/workspace',{params:{bom_id:props.bom.bom_id,quantity:q,orders_page:p},signal,timeout:15000})
  if(!Array.isArray(response.data?.rows))throw new Error('BOM展开接口响应无效')
  return response.data
})
function refresh(p=page.value){page.value=p;return load(calculatedQuantity.value,p)}
watch(()=>props.bom.version,()=>refresh(),{immediate:true})
function calculate(){calculatedQuantity.value=quantity.value;refresh(1)}
const tree=computed(()=>{
  const map=new Map((data.value?.rows || []).map(row=>[row.line_id,{...row,children:[]}]))
  const roots=[]
  for(const row of map.values()){const parent=map.get(row.parent_line_id);if(parent)parent.children.push(row);else roots.push(row)}
  return roots
})
const time=value=>value?new Date(value).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'—'
function csv(){
  const summary=tab.value==='summary'
  const fields=summary?[['material_code','物料编码'],['material_name','物料名称'],['model','规格型号'],['kind','类型'],['unit','单位'],['net_quantity','净用量'],['required_quantity','含损耗需求']]:[['path','层级'],['material_code','物料编码'],['material_name','物料名称'],['model','规格型号'],['kind','类型'],['quantity','标准用量'],['unit','单位'],['loss_percent','损耗率%'],['fixed_loss','固定损耗'],['net_quantity','净用量'],['required_quantity','含损耗需求']]
  const encode=value=>{let text=String(value??'');if(/^[=+\-@\t\r\n]/.test(text))text="'"+text;return '"'+text.replaceAll('"','""')+'"'}
  const rows=summary?data.value.materials:data.value.rows
  const content=[['BOM',props.bom.bom_code,'版本',props.bom.revision,'生产数量',data.value.production_quantity,props.bom.unit],fields.map(item=>item[1]),...rows.map(row=>fields.map(([key])=>row[key]))].map(row=>row.map(encode).join(',')).join('\r\n')
  const url=URL.createObjectURL(new Blob(['\uFEFF'+content],{type:'text/csv;charset=utf-8'}))
  const anchor=document.createElement('a');anchor.href=url;anchor.download=(props.bom.bom_code+'-V'+props.bom.revision+'-'+(summary?'用料汇总':'物料结构')).replace(/[<>:"/\\|?*\x00-\x1f]/g,'_')+'.csv';anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
async function unlink(order){
  if(busy.value)return
  busy.value=true
  try{
    await ElMessageBox.confirm('解除订单 '+order.order_id+' 与此 BOM 版本的关联？','解除关联',{confirmButtonText:'解除关联',cancelButtonText:'保留',type:'warning'})
    await axios.post('/api/boms/orders',{order_id:order.order_id,version:order.version,bom_id:null});await refresh();ElMessage.success('已解除关联')
  }catch(cause){if(cause!=='cancel'&&cause!=='close')ElMessage.error(cause.response?.data?.error || '解除失败，请刷新后重试')}finally{busy.value=false}
}
async function linked(){linking.value=false;await refresh(1);ElMessage.success('订单已关联此BOM版本')}
</script>
<template>
  <div class="bom-workspace">
    <dl class="bom-facts">
      <div><dt>基准产量</dt><dd>{{number(bom.base_quantity)}} {{bom.unit}}</dd></div>
      <div><dt>有效期</dt><dd>{{bom.valid_from}} 至 {{bom.valid_to || '长期'}}</dd></div>
      <div><dt>适用客户</dt><dd><router-link v-if="bom.customer_id" :to="{name:'sales.customers',query:{customer:bom.customer_id}}">{{bom.customer_name}}</router-link><span v-else>通用 BOM</span></dd></div>
      <div><dt>审核信息</dt><dd>{{bom.approved_by || '尚未审核'}}<small v-if="bom.approved_at">{{time(bom.approved_at)}}</small></dd></div>
    </dl>
    <p v-if="bom.remark" class="bom-remark">{{bom.remark}}</p>
    <el-tabs v-model="tab">
      <el-tab-pane label="物料结构" name="structure" />
      <el-tab-pane label="用料汇总" name="summary" />
      <el-tab-pane label="历史版本" name="history" />
      <el-tab-pane :label="'关联订单'+(data?'（'+data.orders_total+'）':'')" name="orders" />
    </el-tabs>
    <TableToolbar as="form" v-if="['structure','summary'].includes(tab)" class="bom-calculation" :loading="loading" :refresh="()=>refresh()" :export-action="csv" :export-disabled="!data" @submit.prevent="calculate">
      <label for="bom-production-quantity">生产数量</label><input id="bom-production-quantity" v-model="quantity" required inputmode="decimal" pattern="[0-9]+(\.[0-9]{1,6})?" /><span>{{bom.unit}}</span>
      <el-button native-type="submit" :loading="loading">展开计算</el-button>

    </TableToolbar>
    <RequestState :loading="loading" :error="error" @retry="refresh()">
      <template v-if="data">
        <template v-if="['structure','summary'].includes(tab)">
          <p class="bom-note" role="status">当前结果：{{number(data.production_quantity)}} {{bom.unit}} 母件。含损耗需求＝净用量 ×（1＋损耗率）＋固定损耗；固定损耗按每行每批计，下级按上级含损耗需求展开，用量向上取整至 6 位小数。</p>
          <el-table v-if="tab==='structure'" :data="tree" row-key="line_id" default-expand-all empty-text="草稿尚无子件，请编辑草稿添加">
            <el-table-column label="层级 / 物料" min-width="260"><template #default="{row}"><span>{{row.path}} · {{row.material_code}} {{row.material_name}}</span></template></el-table-column>
            <el-table-column prop="model" label="规格型号" min-width="120" />
            <el-table-column prop="kind" label="类型" width="85" />
            <el-table-column label="标准用量" min-width="110" align="right"><template #default="{row}">{{number(row.quantity)}} {{row.unit}}</template></el-table-column>
            <el-table-column label="损耗率" width="90" align="right"><template #default="{row}">{{number(row.loss_percent)}}%</template></el-table-column>
            <el-table-column label="固定损耗" width="100" align="right"><template #default="{row}">{{number(row.fixed_loss)}}</template></el-table-column>
            <el-table-column label="净用量" min-width="110" align="right"><template #default="{row}">{{number(row.net_quantity)}}</template></el-table-column>
            <el-table-column label="含损耗需求" min-width="125" align="right"><template #default="{row}"><strong>{{number(row.required_quantity)}}</strong> {{row.unit}}</template></el-table-column>
            <el-table-column prop="remark" label="说明" min-width="140" />
          </el-table>
          <template v-else>
            <p class="bom-note">仅汇总末级物料；编码、名称、规格、类型和单位相同才合并，自制组件不重复计入。</p>
            <el-table :data="data.materials" empty-text="暂无可汇总物料">
              <el-table-column prop="material_code" label="物料编码" min-width="130" />
              <el-table-column prop="material_name" label="物料名称" min-width="150" />
              <el-table-column prop="model" label="规格型号" min-width="120" />
              <el-table-column prop="kind" label="类型" width="90" />
              <el-table-column prop="unit" label="单位" width="75" />
              <el-table-column label="净用量" min-width="120" align="right"><template #default="{row}">{{number(row.net_quantity)}}</template></el-table-column>
              <el-table-column label="含损耗需求" min-width="140" align="right"><template #default="{row}"><strong>{{number(row.required_quantity)}}</strong></template></el-table-column>
            </el-table>
          </template>
          <p class="bom-note">以上为理论用料，不包含库存扣减、采购建议或单位换算。</p>
        </template>
        <template v-else-if="tab==='history'">
          <p class="bom-note">同一 BOM 编号保留独立版本，最多展示最近 100 个版本；订单绑定具体版本。</p>
          <el-table :data="data.versions" row-key="bom_id">
            <el-table-column label="版本" width="100"><template #default="{row}"><router-link :to="{query:{...$route.query,bom:row.bom_id}}">V{{row.revision}}{{row.bom_id===bom.bom_id?'（当前）':''}}</router-link></template></el-table-column>
            <el-table-column prop="status" label="状态" width="100" />
            <el-table-column label="变更原因" min-width="220"><template #default="{row}">{{row.change_reason || '首版'}}</template></el-table-column>
            <el-table-column prop="created_by" label="创建人" min-width="120" />
            <el-table-column label="创建时间" min-width="175"><template #default="{row}">{{time(row.created_at)}}</template></el-table-column>
          </el-table>
        </template>
        <template v-else>
          <div class="bom-orders-toolbar"><p class="bom-note">仅可新关联有效期内的启用版本；停用后已关联订单仍保留原版。</p><el-button :disabled="bom.status!=='已启用'||!bom.in_effect" @click="linking=true">关联订单</el-button></div>
          <el-table :data="data.orders" row-key="order_id" empty-text="此版本尚未关联订单">
            <el-table-column label="订单号" min-width="170"><template #default="{row}"><router-link :to="{name:'sales.orders',query:{order:row.order_id}}">{{row.order_id}}</router-link></template></el-table-column>
            <el-table-column prop="customer" label="客户" min-width="160" />
            <el-table-column label="产品 / 规格" min-width="160"><template #default="{row}">{{row.product}} {{row.product_model}}</template></el-table-column>
            <el-table-column label="数量" min-width="100" align="right"><template #default="{row}">{{number(row.quantity)}} {{row.unit}}</template></el-table-column>
            <el-table-column prop="status" label="状态" width="100" />
            <el-table-column label="操作" width="110"><template #default="{row}"><el-button v-if="!['已交付','已取消'].includes(row.status)" link :disabled="busy" @click="unlink(row)">解除关联</el-button><span v-else class="bom-note">关联已锁定</span></template></el-table-column>
          </el-table>
          <el-pagination v-if="data.orders_total>20" :total="data.orders_total" :page-size="20" :current-page="data.orders_page" layout="prev,pager,next" @current-change="refresh" />
        </template>
      </template>
    </RequestState>
    <BomOrderLink v-if="linking" :bom="bom" @close="linking=false" @saved="linked" />
  </div>
</template>
<style scoped>
.bom-facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(180px,100%),1fr));gap:12px 20px;margin:0 0 12px}.bom-facts dt{color:var(--muted);font-size:12px;margin-bottom:4px}.bom-facts dd{margin:0;overflow-wrap:anywhere}.bom-facts small{display:block;color:var(--muted);margin-top:4px}.bom-remark{white-space:pre-wrap;color:var(--muted)}
.bom-calculation{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:4px 0 12px}.bom-calculation input{width:150px;min-width:0;min-height:var(--control-height);border:1px solid var(--edge);background:var(--surface);color:var(--text);border-radius:var(--radius-control);padding:0 10px;font:inherit}.bom-note{font-size:12px;line-height:1.6;color:var(--muted);margin:12px 0}.bom-orders-toolbar{display:flex;gap:16px;align-items:center;justify-content:space-between;margin-bottom:12px}.bom-orders-toolbar .bom-note{margin:0}.el-pagination{margin-top:16px}
@media(max-width:900px){.bom-facts{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:540px){.bom-facts{grid-template-columns:1fr}.bom-orders-toolbar{align-items:flex-start;flex-direction:column}.bom-calculation input{width:120px}}
</style>

