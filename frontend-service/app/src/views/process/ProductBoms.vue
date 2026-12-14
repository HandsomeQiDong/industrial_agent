<script setup>
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import ColumnFilter from '../../components/common/ColumnFilter.vue'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import { canWrite } from '../../stores/auth.js'
import { computed, nextTick, ref, watch } from 'vue'
import { Search } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import axios from 'axios'
import { useRegister } from '../../composables/useRegister.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
import StatusLabel from '../../components/common/StatusLabel.vue'
import { quantityText } from '../../utils/display.js'
import BomEditor from '../../components/BomEditor.vue'
import BomWorkspace from '../../components/BomWorkspace.vue'
const keyword=usePageQuery('keyword'),category=usePageQuery('category'),selectedId=usePageQuery('bom'),customer=usePageQuery('customer')
const {data,loading,error,refresh}=useRegister('/api/boms',()=>({keyword:keyword.value,category:category.value,customer:customer.value}),selectedId,{retainData:true})
const detail=computed(()=>data.value?.selected)
const editorOpen=ref(false),editing=ref(null),busy=ref(false),detailPanel=ref(null)
let revealed=''
watch([selectedId,detail],async([id,bom])=>{if(!id){revealed='';return}if(bom?.bom_id!==id||revealed===id)return;await nextTick();if(selectedId.value===id){detailPanel.value?.scrollIntoView({block:'nearest',inline:'nearest'});revealed=id}},{immediate:true})
function edit(bom=null){editing.value=bom;editorOpen.value=true}
async function saved(id){editorOpen.value=false;if(selectedId.value===id)await refresh();else selectedId.value=id;ElMessage.success('BOM草稿已保存')}
function tone(status){return {'草稿':'neutral','已审核':'warning','已启用':'success','已停用':'neutral'}[status] || 'info'}
const actions=computed(()=>{
  if(!detail.value)return []
  const state=detail.value.status
  if(state==='草稿')return [['approve','审核']]
  if(state==='已启用')return [['disable','停用'],['revise','修订']]
  return [['activate','启用'],['revise','修订']]
})
async function act(action,label){
  if(busy.value||loading.value||error.value||!detail.value)return
  const bom=detail.value;busy.value=true
  try{
    const body={bom_id:bom.bom_id,version:bom.version,action}
    if(action==='revise'){
      const {value}=await ElMessageBox.prompt('填写本次变更原因，原版本将保留，新版本以草稿保存。','修订 BOM',{inputValidator:value=>Boolean(value?.trim())&&value.length<=2000 || '请输入1至2000字的变更原因',confirmButtonText:'创建新版本',cancelButtonText:'取消'})
      body.change_reason=value
    }else if(action!=='copy'){
      const text={approve:'审核后冻结母件与子件内容，后续变更通过修订生成新版本。',activate:'仅有效期内的已审核BOM可用于订单；同产品、规格和客户已有启用版本时，须先停用原版本。',disable:'停用后不能用于新关联，已关联订单仍保留该版本。'}[action]
      await ElMessageBox.confirm(text,label+' BOM',{confirmButtonText:label,cancelButtonText:'取消',type:action==='disable'?'warning':'info'})
    }
    const result=await axios.patch('/api/boms',body)
    if(result.data.bom_id===selectedId.value)await refresh();else selectedId.value=result.data.bom_id
    ElMessage.success(action==='copy'?'已复制为新BOM草稿':action==='revise'?'新版本草稿已创建':label+'成功')
  }catch(cause){if(cause!=='cancel'&&cause!=='close')ElMessage.error(cause.response?.data?.error || '操作失败，请刷新后重试')}finally{busy.value=false}
}
async function remove(){
  if(busy.value||loading.value||error.value||!detail.value)return
  const bom=detail.value;busy.value=true
  try{
    await ElMessageBox.confirm('删除 '+bom.bom_code+' / V'+bom.revision+' 的草稿？','删除 BOM',{confirmButtonText:'删除草稿',cancelButtonText:'取消',type:'warning'})
    await axios.delete('/api/boms',{data:{bom_id:bom.bom_id,version:bom.version}});selectedId.value='';await refresh();ElMessage.success('草稿已删除')
  }catch(cause){if(cause!=='cancel'&&cause!=='close')ElMessage.error(cause.response?.data?.error || '删除失败')}finally{busy.value=false}
}
const { filtersActive, resetFilters } = useQueryFilterReset({keyword,category,customer})
</script>
<template>
  <ListWorkspace title="产品 BOM" register-label="BOM档案"
    :loading="loading" :error="error" :has-data="Boolean(data)" :total="data?.total" count-unit="个版本"
    :page="data?.page" :page-size="data?.page_size" :refresh="()=>refresh()" :disabled="busy"
    :filters-active="filtersActive" :reset-filters="resetFilters" create-label="新增 BOM"
    :detail-active="Boolean(selectedId)" resizable-detail @create="edit()" @page-change="refresh">
    <template #dialogs><BomEditor v-if="editorOpen" :bom="editing" @close="editorOpen=false" @saved="saved" /></template>
    <template #filters>
      <div class="crm-search-field"><label for="bom-search">搜索 BOM</label>
        <el-input id="bom-search" v-model="keyword" :prefix-icon="Search" clearable placeholder="编号、物料编码、名称或规格" aria-label="搜索BOM" />
      </div>
    </template>
          <el-table :data="data?.items" row-key="bom_id" :row-class-name="({row})=>row.bom_id===selectedId?'crm-row-selected':''" @row-click="row=>selectedId=row.bom_id">
            <template #empty><div class="crm-empty"><h3>{{filtersActive?'没有匹配的BOM':'还没有产品BOM'}}</h3><p>{{filtersActive?'调整条件或重置筛选。':canWrite?'从下方新增母件与子件，保存草稿后审核启用。':'请联系具有 BOM 维护权限的人员新增档案。'}}</p></div></template>
            <el-table-column label="BOM编号 / 版本" min-width="155"><template #default="{row}"><el-button link type="primary" class="crm-record-link" @click.stop="selectedId=row.bom_id">{{row.bom_code}}</el-button><span class="crm-secondary">V{{row.revision}}</span></template></el-table-column>
            <el-table-column label="母件 / 物料编码" min-width="175"><template #default="{row}"><span>{{row.product_name}}</span><span class="crm-secondary">{{row.product_code}}</span></template></el-table-column>
            <el-table-column prop="product_model" label="规格型号" min-width="120" />
            <el-table-column label="状态" min-width="110"><template #header><ColumnFilter label="状态" :model-value="category" :options="['草稿','已审核','已启用','已停用']" @apply="({value})=>category=value" /></template><template #default="{row}"><StatusLabel :tone="tone(row.status)">{{row.status}}</StatusLabel><span v-if="!row.in_effect" class="crm-secondary">有效期外</span></template></el-table-column>
            <el-table-column label="基准产量" min-width="110" align="right"><template #default="{row}">{{quantityText(row.base_quantity)}} {{row.unit}}</template></el-table-column>
            <el-table-column prop="line_count" label="子项行数" width="95" align="right" />
            <el-table-column label="适用客户" min-width="140"><template #default="{row}">{{row.customer_name || '通用'}}</template></el-table-column>
          </el-table>
      <template #detail><section v-if="selectedId" ref="detailPanel" class="crm-detail bom-detail" aria-label="BOM详情">
        <div class="crm-detail-toolbar"><h2>{{detail ? detail.bom_code + ' / V' + detail.revision : 'BOM详情'}}</h2><StatusLabel v-if="detail" :tone="tone(detail.status)">{{detail.status}}</StatusLabel><el-button text @click="selectedId=''">收起</el-button></div>
        <template v-if="detail">
          <p class="bom-identity">{{detail.product_code}} · {{detail.product_name}} {{detail.product_model}} <router-link v-if="detail.product_id" :to="{name:'process.products',query:{product:detail.product_id}}">查看产品档案 →</router-link><span v-else class="crm-secondary">历史母件未关联产品档案</span></p>
          <div v-if="canWrite" class="bom-actions" role="group" aria-label="BOM操作"><el-button v-if="detail.status==='草稿'" :disabled="busy || loading || Boolean(error)" @click="edit(detail)">编辑草稿</el-button><el-button v-for="[action,label] in actions" :key="action" :type="action==='approve'||action==='activate'?'primary':undefined" :disabled="busy || loading || Boolean(error)" @click="act(action,label)">{{label}}</el-button><el-button :disabled="busy || loading || Boolean(error)" @click="act('copy','复制')">复制为新 BOM</el-button><el-button v-if="detail.status==='草稿'" type="danger" plain :disabled="busy || loading || Boolean(error)" @click="remove">删除草稿</el-button></div>
          <BomWorkspace :key="detail.bom_id" :bom="detail" />
        </template>
        <el-skeleton v-else-if="loading" :rows="4" animated aria-label="正在读取 BOM 详情" />
        <el-alert v-else-if="error" :title="error" type="error" :closable="false" role="alert"><el-button size="small" @click="refresh()">重新加载</el-button></el-alert>
        <el-empty v-else description="未找到该BOM" />
      </section></template>
  </ListWorkspace>
</template>
<style scoped>
.bom-detail { min-width:0; padding:0; border:0; }
.bom-detail .crm-detail-toolbar { justify-content:flex-start; flex-wrap:wrap; gap:var(--s2); min-height:var(--control-height); margin-bottom:var(--s2); }
.crm-detail-toolbar h2 { overflow-wrap:anywhere; }
.crm-detail-toolbar .el-button { margin-left:auto; }
.bom-identity { margin:0 0 var(--s3); color:var(--muted); overflow-wrap:anywhere; }
.bom-actions { display:flex; flex-wrap:wrap; gap:var(--s2); padding-bottom:var(--s3); border-bottom:1px solid var(--edge); margin-bottom:var(--s3); }
.bom-actions :deep(.el-button+.el-button) { margin-left:0; }
</style>
