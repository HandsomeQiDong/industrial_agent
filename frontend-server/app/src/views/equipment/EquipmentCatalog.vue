<script setup>
import { computed, onMounted, provide, ref } from 'vue'
import axios from 'axios'
import { ElMessage } from 'element-plus'
import { Search } from '@element-plus/icons-vue'
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import RowActions from '../../components/common/RowActions.vue'
import StatusLabel from '../../components/common/StatusLabel.vue'
import EquipmentConfiguration from './EquipmentConfiguration.vue'
import { filterContext } from '../../composables/useQueryFilterReset.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useResource } from '../../composables/useResource.js'
const props=defineProps({kind:{type:String,required:true}})
const selected=usePageQuery('config_record',{record:true})
const title=computed(()=>props.kind==='category'?'设备分类':'生产位置')
const resource=useResource(async signal=>(await axios.get('/api/equipment/options',{signal,timeout:15000})).data,{retainData:true})
const options=computed(()=>resource.data.value)
const all=computed(()=>(options.value?.[props.kind==='category'?'categories':'locations']||[]).map(row=>({...row,id:row.category_id||row.location_id})))
const keyword=ref(''),status=ref(''),locationKind=ref(''),editorOpen=ref(false),editing=ref(null),parent=ref(null),editor=ref(null)
const filtered=computed(()=>Boolean(keyword.value||status.value||locationKind.value))
const tags=computed(()=>[
  keyword.value&&['keyword','搜索',keyword.value],
  status.value&&['status','状态',status.value==='active'?'启用':'停用'],
  locationKind.value&&['locationKind','位置类型',locationKind.value]
].filter(Boolean))
provide(filterContext,{tags,clear:key=>{({keyword,status,locationKind})[key].value=''}})
function reset(){keyword.value='';status.value='';locationKind.value=''}
function matches(row){return (!keyword.value||(row.name+' '+(row.path||'')+' '+(row.workshop||'')).toLowerCase().includes(keyword.value.toLowerCase()))&&(!status.value||row.is_active===(status.value==='active'))&&(!locationKind.value||row.kind===locationKind.value)}
const rows=computed(()=>all.value.filter(matches))
const tree=computed(()=>{
  const map=new Map(all.value.map(row=>[row.id,{...row,children:[]}]))
  const roots=[]
  for(const row of map.values()){
    if(map.has(row.parent_id))map.get(row.parent_id).children.push(row)
    else roots.push(row)
  }
  function prune(nodes){return nodes.map(row=>({...row,children:prune(row.children)})).filter(row=>matches(row)||row.children.length)}
  return prune(roots)
})
const visibleRows=computed(()=>{
 if(props.kind==='category')return rows.value
 const result=[]
 function visit(nodes){for(const row of nodes){result.push(row);visit(row.children)}}
 visit(tree.value)
 return result
})
const detail=computed(()=>all.value.find(row=>row.id===selected.value))
const childLocations=computed(()=>all.value.filter(row=>row.parent_id===selected.value))
function edit(row=null,up=null){editing.value=row;parent.value=up;editorOpen.value=true}
async function requestClose(){return !editorOpen.value||!editor.value?true:await editor.value.requestClose()}
defineExpose({requestClose})
async function refresh(){await resource.load()}
async function saved(){ElMessage.success(title.value+'已保存');await refresh()}
onMounted(refresh)

</script>
<template>
<EquipmentConfiguration v-if="editorOpen&&options" ref="editor" :kind="kind" :record="editing" :parent="parent" :options="options" @close="editorOpen=false" @saved="saved"/>
<div class="equipment-catalog"><DocumentWorkspace record :label="title" :selected="selected" :rows="visibleRows" id-key="id" :ready="Boolean(detail)" :loading="resource.loading.value" :error="resource.error.value" @select="selected=$event" @retry="refresh">
  <ListWorkspace class="catalog-list" :title="title" :register-label="title+'列表'" :loading="resource.loading.value" :error="resource.error.value" :has-data="Boolean(options)" :total="rows.length" count-unit="项" :page-size="0" :refresh="refresh" :disabled="resource.loading.value||editorOpen" :filters-active="filtered" :reset-filters="reset" :create-label="'新增'+title" table-hint="" @create="edit()">
    <template #filters>
      <div class="crm-search-field"><label for="equipment-config-search">搜索{{title}}</label><el-input id="equipment-config-search" v-model="keyword" :prefix-icon="Search" clearable :placeholder="kind==='location'?'位置名称、路径或关联车间':'分类名称'"/></div>
      <div class="catalog-filter"><label for="config-status">状态</label><el-select id="config-status" v-model="status" clearable placeholder="全部状态"><el-option label="启用" value="active"/><el-option label="停用" value="inactive"/></el-select></div>
      <div v-if="kind==='location'" class="catalog-filter"><label for="config-kind">位置类型</label><el-select id="config-kind" v-model="locationKind" clearable placeholder="全部类型"><el-option v-for="k in ['工厂','车间','产线/工作中心','工位']" :key="k" :label="k" :value="k"/></el-select></div>
    </template>
    <p v-if="kind==='location'&&filtered" class="catalog-note">显示匹配位置及其上级路径，数量仅统计匹配项。</p>
    <el-table :data="kind==='location'?tree:rows" row-key="id" default-expand-all empty-text="没有匹配的配置">
      <el-table-column :label="kind==='category'?'分类名称':'位置名称'" min-width="190"><template #default="{row}"><el-button link class="crm-record-link" @click="selected=row.id">{{row.name}}</el-button></template></el-table-column>
      <el-table-column v-if="kind==='category'" label="参数模板" min-width="105"><template #default="{row}">{{row.attribute_schema.length}} 项参数</template></el-table-column>
      <el-table-column v-else prop="kind" label="位置类型" min-width="120"/>
      <el-table-column v-if="kind==='location'" label="关联车间" min-width="125"><template #default="{row}">{{row.workshop||'未关联'}}</template></el-table-column>
      <el-table-column label="状态" min-width="115"><template #default="{row}"><StatusLabel :tone="row.is_active?'success':'neutral'">{{row.is_active?'启用':'停用'}}</StatusLabel><small v-if="kind==='location'&&row.is_active&&!row.effective_active" class="crm-secondary">上级已停用</small></template></el-table-column>
      <el-table-column label="操作" :width="kind==='location'?115:80" fixed="right"><template #default="{row}">
        <RowActions :label="row.name" @command="edit(null,row)"><el-button link type="primary" :disabled="resource.loading.value" @click="edit(row)">编辑</el-button><template v-if="kind==='location'&&row.effective_active&&row.kind!=='工位'" #menu><el-dropdown-item command="child">新增下级位置</el-dropdown-item></template></RowActions>
      </template></el-table-column>
    </el-table>
  </ListWorkspace>
  <template #document>
    <header class="document-title"><h2>{{detail.name}}</h2><StatusLabel :tone="detail.is_active?'success':'neutral'">{{detail.is_active?'启用':'停用'}}</StatusLabel><div class="workspace-actions"><el-button type="primary" :disabled="resource.loading.value" @click="edit(detail)">编辑{{title}}</el-button></div></header>
    <dl class="document-facts">
      <div><dt>状态说明</dt><dd>{{detail.is_active?(kind==='location'&&!detail.effective_active?'上级位置已停用，暂不可用于新录入':'可用于新录入'):'不再用于新录入，历史资料保留'}}</dd></div>
      <div><dt>配置版本</dt><dd>{{detail.version}}</dd></div>
      <template v-if="kind==='location'">
        <div><dt>位置类型</dt><dd>{{detail.kind}}</dd></div>
        <div><dt>完整路径</dt><dd>{{detail.path}}</dd></div>
        <div><dt>上级位置</dt><dd>{{options.locations.find(l=>l.location_id===detail.parent_id)?.path||'根位置'}}</dd></div>
        <div><dt>关联组织车间</dt><dd>{{detail.workshop||'未关联'}}</dd></div>
      </template>
    </dl>
    <template v-if="kind==='category'">
      <h3 class="catalog-heading">参数模板 · {{detail.attribute_schema.length}} 项</h3>
      <p class="catalog-note">投用必填项在设备启用前检查。修改模板仅用于后续登记，已有设备保留登记时的模板。</p>
      <el-table :data="detail.attribute_schema" empty-text="尚未配置分类参数，可通过编辑添加">
        <el-table-column prop="label" label="参数名称" min-width="140"/>
        <el-table-column label="类型" min-width="90"><template #default="{row}">{{row.type==='number'?'数值':'文本'}}</template></el-table-column>
        <el-table-column label="单位" min-width="80"><template #default="{row}">{{row.unit||'—'}}</template></el-table-column>
        <el-table-column label="投用必填" min-width="100"><template #default="{row}">{{row.required?'是':'否'}}</template></el-table-column>
        <el-table-column prop="key" label="参数标识" min-width="140"/>
      </el-table>
    </template>
    <template v-else>
      <div class="catalog-links"><router-link :to="{name:'equipment.assets',query:{location:detail.id}}">查看此位置及下级设备</router-link></div>
      <div class="catalog-subheading"><h3 class="catalog-heading">下级位置 · {{childLocations.length}} 项</h3><el-button v-if="detail.effective_active&&detail.kind!=='工位'" text @click="edit(null,detail)">新增下级位置</el-button></div>
      <el-table :data="childLocations" empty-text="暂无下级位置"><el-table-column label="名称" min-width="150"><template #default="{row}"><el-button link @click="selected=row.id">{{row.name}}</el-button></template></el-table-column><el-table-column prop="kind" label="类型"/><el-table-column label="状态"><template #default="{row}">{{row.is_active?'启用':'停用'}}</template></el-table-column></el-table>
      <p class="catalog-note">组织架构维护人员及管理归属；生产位置维护设备的实际安装层级。</p>
    </template>
  </template>
</DocumentWorkspace></div>
</template>
<style scoped>
.catalog-filter{display:grid;gap:6px;width:130px}
.catalog-filter label,.catalog-note{font-size:12px;color:var(--muted)}
.catalog-note{line-height:1.7}
.catalog-list :deep(.crm-heading){display:none}
.catalog-list :deep(.crm-register){border:0;border-radius:0;padding:0;background:transparent}
.catalog-heading{font-size:14px;margin:20px 0 12px}
.equipment-catalog :deep(.document-sheet .document-body){border:0;border-radius:0;padding:0;background:transparent;box-shadow:none}
.catalog-links{margin:16px 0}
.catalog-subheading{display:flex;align-items:center;justify-content:space-between;gap:12px}
@media(max-width:600px){.catalog-filter{width:100%}}
</style>
