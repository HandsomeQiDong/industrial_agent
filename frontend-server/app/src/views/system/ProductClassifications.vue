<script setup>
import {computed, onMounted, ref, watch, nextTick} from 'vue'
import {useRoute, useRouter} from 'vue-router'
import axios from 'axios'
import {Search, Plus, ArrowLeft, Folder} from '@element-plus/icons-vue'
import {ElMessage} from 'element-plus'
import {useResource} from '../../composables/useResource.js'
import {usePageQuery} from '../../composables/usePageQuery.js'
import {currentUser} from '../../stores/auth.js'
import {loadProductOptions, categoryLabel} from '../../stores/productCatalog.js'
import {categoryTree, categorySelection, categoryReferences} from '../../utils/classificationDirectory.js'
import ProductCategoryEditor from '../../components/ProductCategoryEditor.vue'
import ProductReclassification from '../../components/ProductReclassification.vue'
import RequestState from '../../components/RequestState.vue'
import TableToolbar from '../../components/common/TableToolbar.vue'
import RowActions from '../../components/common/RowActions.vue'
import StatusLabel from '../../components/common/StatusLabel.vue'
import DocumentDrawer from '../../components/common/DocumentDrawer.vue'
import '../../assets/styles/sales-workspace.css'

const route=useRoute(), router=useRouter()
const categoryQuery=usePageQuery('category'), templateQuery=usePageQuery('template')
const templatesMode=computed(()=>route.query.classification==='templates')
const keyword=ref(''), templateKeyword=ref(''), scope=ref(''), tree=ref(null)
const editor=ref(null), bulk=ref(false), drawer=ref('')
const memoryKey='industrial.classification.'+currentUser.value.user_id
const remembered=ref('')
try { remembered.value=sessionStorage.getItem(memoryKey)||'' } catch { /* Storage may be disabled. */ }
const directory=useResource(()=>loadProductOptions(true),{retainData:true})
const {data:catalog, loading, error}=directory
const records=computed(()=>catalog.value?.category_records||[])
const nodes=computed(()=>categoryTree(records.value))
const selectedId=computed(()=>categorySelection(records.value,categoryQuery.value,remembered.value))
const selected=computed(()=>records.value.find(c=>c.category_id===selectedId.value))
const pending=computed(()=>selectedId.value==='unclassified')
const templates=computed(()=>catalog.value?.templates||[])
const template=computed(()=>templates.value.find(t=>t.template_id===templateQuery.value)||templates.value[0])
const current=computed(()=>templatesMode.value?template.value:selected.value)
const filteredTemplates=computed(()=>templates.value.filter(t=>[t.name,t.template_code].some(
  text=>text?.toLowerCase().includes(templateKeyword.value.trim().toLowerCase()))))
const linkedTemplates=computed(()=>selected.value?.template_ids.map(id=>templates.value.find(t=>t.template_id===id)).filter(Boolean)||[])
const references=computed(()=>selected.value&&categoryReferences(records.value,selected.value))
const parentName=computed(()=>records.value.find(c=>c.category_id===selected.value?.parent_id)?.name||'一级分类')
const typeNames={text:'文本',number:'数值',boolean:'是非',date:'日期',enum:'枚举'}
const kinds={common:'通用',category:'分类',process:'制造专项'}
const scopeText=values=>values.map(key=>catalog.value.scopes[key]||key).join('、')
function filterNode(value,data) {
  return (!scope.value||data.applicable_scopes.includes(scope.value)) &&
    [data.name,data.path,data.category_code].some(v=>v?.toLowerCase().includes(value.trim().toLowerCase()))
}
watch([keyword,scope,nodes,templatesMode],async()=>{
  await nextTick()
  tree.value?.filter(keyword.value)
})
watch(selectedId,id=>{
  if(!id)return
  remembered.value=id
  try { sessionStorage.setItem(memoryKey,id) } catch { /* Selection still lives in the URL. */ }
})
function switchMode(toTemplates,id) {
  router.replace({query:{...route.query,classification:toTemplates?'templates':undefined,
    template:toTemplates?id:undefined,category:selectedId.value||undefined}})
}

const preview=useResource(async(id,signal)=>(await axios.get('/api/products/template-preview',
  {params:{category_id:id},signal,timeout:15000})).data,{retainData:([id],last)=>last?.[0]===id})
const history=useResource(async(id,isTemplate,signal)=>(await axios.get('/api/products/category-history',
  {params:{[isTemplate?'template_id':'category_id']:id},signal,timeout:15000})).data)
function readParameters(){
  if(!templatesMode.value&&selected.value)preview.load(selectedId.value)
  else preview.reset()
}
watch([catalog,templatesMode,selectedId],readParameters)
const fields=computed(()=>templatesMode.value?template.value?.attribute_schema:preview.data.value?.attribute_schema)
function readHistory(){
  history.load(templatesMode.value?template.value.template_id:selectedId.value,templatesMode.value)
}
function command(action) {
  if(action==='adjust')bulk.value=true
  if(action==='history'){drawer.value='history';readHistory()}
  if(action==='toggle')edit(selected.value,true)
}
watch([templatesMode,selectedId,templateQuery],()=>{
  drawer.value=''
  history.reset()
  editor.value=null
  bulk.value=false
})
function edit(row=null,toggleStatus=false) {
  editor.value=templatesMode.value?{mode:'template',template:row}:{
    category:row,toggleStatus,parentId:!row&&selected.value?.effective_active?selectedId.value:null
  }
}
async function saved(result) {
  editor.value=null
  const adjusted=bulk.value
  bulk.value=false
  await directory.load()
  if(error.value){ElMessage.warning('保存成功，目录刷新失败，请重新加载');return}
  if(!catalog.value)return
  if(result?.category_id){keyword.value='';scope.value='';categoryQuery.value=result.category_id}
  if(result?.template_id){templateKeyword.value='';templateQuery.value=result.template_id}
  ElMessage.success(adjusted?'产品分类已调整，历史单据未改写':'配置已保存，已有产品的冻结模板未改写')
}
onMounted(()=>directory.load())
</script>

<template>
  <div class="crm-workspace classifications-workspace">
    <ProductCategoryEditor v-if="editor" v-bind="editor" @close="editor=null" @saved="saved"/>
    <ProductReclassification v-if="bulk" :category-id="selectedId" @close="bulk=false" @saved="saved"/>
    <RequestState :loading="loading" :error="error" :has-data="Boolean(catalog)" @retry="directory.load()">
      <div v-if="catalog" class="classification-layout">
        <aside class="directory">
          <header>
            <h3>{{templatesMode?'参数模板':'分类目录'}}</h3>
            <el-button :icon="Plus" link type="primary" :disabled="loading" @click="edit()">{{templatesMode?'新增参数模板':'新增分类'}}</el-button>
          </header>
          <TableToolbar :loading="loading" :refresh="()=>directory.load()">
            <el-input v-if="templatesMode" v-model="templateKeyword" :prefix-icon="Search" clearable placeholder="模板名称或编码" aria-label="搜索参数模板"/>
            <el-input v-else v-model="keyword" :prefix-icon="Search" clearable placeholder="名称、编码或路径" aria-label="搜索分类"/>
          </TableToolbar>
          <template v-if="!templatesMode">
            <el-select v-model="scope" clearable aria-label="筛选分类适用范围" placeholder="全部适用范围">
              <el-option v-for="[key,label] in Object.entries(catalog.scopes)" :key="key" :value="key" :label="label"/>
            </el-select>
            <el-tree ref="tree" :data="nodes" node-key="category_id" :props="{label:'name',children:'children'}"
              :indent="16" :default-expanded-keys="nodes.map(c=>c.category_id)" :current-node-key="pending?null:selectedId"
              highlight-current :expand-on-click-node="false" :filter-node-method="filterNode"
              :empty-text="keyword||scope?'没有匹配的分类':'暂无分类'" @node-click="node=>categoryQuery=node.category_id">
              <template #default="{data}">
                <el-icon aria-hidden="true"><Folder/></el-icon>
                <span class="node-label" :title="data.path">{{data.name}}</span>
                <small v-if="!data.effective_active">已停用</small>
              </template>
            </el-tree>
            <button class="directory-row" :aria-current="pending?'true':undefined" @click="categoryQuery='unclassified'">未分类</button>
          </template>
          <div v-else class="template-list">
            <button v-for="t in filteredTemplates" :key="t.template_id" class="directory-row"
              :aria-current="t===template?'true':undefined" @click="templateQuery=t.template_id">
              {{t.name}}<small>{{kinds[t.kind]}} · V{{t.revision}} · {{t.is_active?'启用':'停用'}}</small>
            </button>
            <p v-if="!filteredTemplates.length">{{templateKeyword?'没有匹配的模板':'暂无参数模板'}}</p>
          </div>
        </aside>

        <section class="detail">
          <header>
            <div class="identity">
              <h2 :title="!templatesMode&&selected?categoryLabel(selected):undefined">
                {{current?.name||(templatesMode?'参数模板':pending?'未分类产品':'产品及物料分类')}}
              </h2>
              <StatusLabel v-if="current" :tone="(templatesMode?template.is_active:selected.effective_active)?'success':'neutral'">
                {{templatesMode?(template.is_active?'启用':'停用'):selected.effective_active?'启用':selected.is_active?'上级已停用':'停用'}}
              </StatusLabel>
            </div>
            <div class="actions">
              <el-button v-if="templatesMode" :icon="ArrowLeft" link type="primary" @click="switchMode(false)">返回分类目录</el-button>
              <el-button v-else-if="!selected" link type="primary" @click="switchMode(true)">模板管理</el-button>
              <RowActions v-if="current" :label="current.name" :disabled="loading" @command="command">
                <el-button :disabled="loading" @click="edit(current)">{{templatesMode?'编辑模板':'编辑分类'}}</el-button>
                <template #menu>
                  <el-dropdown-item v-if="!templatesMode" command="adjust">调整产品分类</el-dropdown-item>
                  <el-dropdown-item command="history">查看版本记录</el-dropdown-item>
                  <el-dropdown-item v-if="!templatesMode" divided command="toggle">{{selected.is_active?'停用分类':'启用分类'}}</el-dropdown-item>
                </template>
              </RowActions>
              <el-button v-else-if="!templatesMode&&pending" :disabled="loading" @click="bulk=true">调整产品分类</el-button>
            </div>
          </header>
          <template v-if="current">
            <dl v-if="!templatesMode" class="facts">
              <div><dt>分类编号</dt><dd>{{selected.category_code}}</dd></div>
              <div><dt>上级分类</dt><dd>{{parentName}}</dd></div>
              <div><dt>适用范围</dt><dd>{{scopeText(selected.applicable_scopes)}}</dd></div>
              <div><dt>允许选择</dt><dd>{{selected.is_selectable===null?'自动（仅叶子分类）':selected.is_selectable?'允许':'仅作目录'}} · {{selected.selectable?'可选':'不可选'}}</dd></div>
              <div v-if="selected.description"><dt>分类说明</dt><dd>{{selected.description}}</dd></div>
            </dl>
            <template v-else>
              <p>{{template.template_code}} · {{kinds[template.kind]}} · V{{template.revision}}</p>
              <p v-if="template.description">{{template.description}}</p>
              <p v-if="template.kind==='process'">适用工艺：{{template.process_codes.map(code=>catalog.processes.find(p=>p.code===code)?.name||code).join('、')}}</p>
            </template>
            <header class="parameters">
              <h3>技术参数</h3>
              <el-button v-if="!templatesMode" link type="primary" @click="switchMode(true,linkedTemplates[0]?.template_id)">模板管理</el-button>
            </header>
            <div v-if="!templatesMode&&linkedTemplates.length" class="linked">
              关联模板
              <el-button v-for="t in linkedTemplates" :key="t.template_id" link type="primary" @click="switchMode(true,t.template_id)">
                {{t.name}} · V{{t.revision}}{{t.is_active?'':'（已停用）'}}
              </el-button>
            </div>
            <RequestState :loading="preview.loading.value" :error="preview.error.value" :has-data="Boolean(fields)" @retry="readParameters">
              <el-table :data="fields||[]" row-key="key" empty-text="尚无参数定义">
                <el-table-column prop="label" label="参数名称" min-width="132" show-overflow-tooltip/>
                <el-table-column label="数据类型" min-width="85"><template #default="{row}">{{typeNames[row.type]||row.type}}</template></el-table-column>
                <el-table-column label="单位" min-width="64"><template #default="{row}">{{row.unit||'—'}}</template></el-table-column>
                <el-table-column label="必填" min-width="86"><template #default="{row}">{{row.required?'是':row.required_when?'条件必填':'否'}}</template></el-table-column>
                <el-table-column label="关键规格" min-width="85"><template #default="{row}">{{row.identity?'是':'否'}}</template></el-table-column>
                <el-table-column v-if="templatesMode" prop="key" label="参数编码" min-width="130" show-overflow-tooltip/>
                <el-table-column v-if="templatesMode" label="可检索" width="75"><template #default="{row}">{{row.searchable?'是':'否'}}</template></el-table-column>
              </el-table>
            </RequestState>
            <p v-if="templatesMode">保存后生成新版本，已建档产品需在编辑时应用最新模板。</p>
            <template v-else>
              <p>含通用和上级分类参数，制造专项参数在选择工艺后加入。</p>
              <div class="references">
                <span>关联产品 <b>{{selected.product_count}}</b> 项</span>
                <span>库存物料 <b>{{selected.inventory_count}}</b> 项</span>
                <el-button link type="primary" @click="drawer='references'">查看详情 →</el-button>
              </div>
            </template>
          </template>
          <router-link v-else-if="pending&&!templatesMode" :to="{name:'process.products',query:{category:'unclassified'}}">查看待分类产品 →</router-link>
          <p v-else>{{templatesMode?'请在目录中新增参数模板':'请在目录中新增分类'}}</p>
        </section>
      </div>
    </RequestState>
    <DocumentDrawer :open="Boolean(drawer)" :title="(current?.name||'')+(drawer==='history'?' · 版本记录':' · 引用详情')" @close="drawer=''">
      <RequestState v-if="drawer==='history'" :loading="history.loading.value" :error="history.error.value" @retry="readHistory">
        <el-table :data="history.data.value||[]" empty-text="暂无版本记录">
          <el-table-column prop="revision" label="版本" width="65"/>
          <el-table-column prop="actor" label="修改人" min-width="90"/>
          <el-table-column prop="reason" label="修改原因" min-width="140"/>
          <el-table-column label="时间" min-width="150"><template #default="{row}">{{new Date(row.created_at).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false})}}</template></el-table-column>
        </el-table>
      </RequestState>
      <template v-else-if="drawer==='references'&&selected">
        <el-table :data="[{label:'直接引用',products:selected.product_count,inventory:selected.inventory_count},{label:'含下级分类',...references}]">
          <el-table-column label="统计范围" prop="label" min-width="110"/>
          <el-table-column label="产品" prop="products"/>
          <el-table-column label="库存物料" prop="inventory" min-width="100"/>
        </el-table>
        <router-link class="products-link" :to="{name:'process.products',query:{category:selectedId}}">查看分类及下级分类产品 →</router-link>
      </template>
    </DocumentDrawer>
  </div>
</template>
<style scoped>
.classification-layout {
  display:grid; grid-template-columns:clamp(235px,24%,300px) minmax(0,1fr);
  border-top:1px solid var(--edge); padding-top:var(--s4);
}
.directory,.detail { min-width:0 }
.directory { border-right:1px solid var(--edge); padding-right:var(--s4) }
.detail { padding-left:var(--s5) }
header,.actions,.identity,.references,.linked { display:flex; align-items:center; flex-wrap:wrap; gap:var(--s2) }
header { justify-content:space-between; margin-bottom:var(--s3); min-height:var(--control-height) }
.identity { min-width:0; overflow-wrap:anywhere }
.detail h2,h3 { margin:0; font-size:15px; font-weight:600; color:var(--text) }
.detail h2 { font-size:17px }
.directory .el-select { margin:var(--s3) 0; width:100% }
.directory :deep(.el-tree),.template-list { max-height:56vh; overflow:auto; scrollbar-width:thin }
.directory :deep(.el-tree-node__content) { height:32px; padding-right:6px; border-radius:var(--radius-control) }
.directory :deep(.is-current>.el-tree-node__content),.directory-row[aria-current] {
  background:var(--nav-selected); color:var(--accent); font-weight:600;
}
.node-label { margin:0 6px; text-overflow:ellipsis; overflow:hidden; white-space:nowrap }
small,dt,p,.linked { color:var(--muted) }
small,p { font-size:var(--type-small) }
small { flex:none }
.directory-row { display:grid; gap:4px; width:100%; padding:8px; text-align:left; border:0; background:transparent;
  color:var(--text); border-radius:var(--radius-control); overflow-wrap:anywhere }
.directory-row:hover { background:var(--hover) }
.template-list,.directory>.directory-row { margin-top:var(--s2) }
.facts { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(145px,100%),1fr)); gap:var(--s4); margin:0 }
dd { margin:var(--s1) 0 0; overflow-wrap:anywhere }
.parameters,.references { margin-top:var(--s4); border-top:1px solid var(--edge); padding-top:var(--s3) }
.linked { margin-bottom:var(--s3) }
.linked .el-button { white-space:normal; margin:0; overflow-wrap:anywhere }
.references { gap:var(--s4) }
p,.products-link { display:block; margin:var(--s3) 0 0 }
@container (max-width:680px) {
  .classification-layout { grid-template-columns:minmax(0,1fr) }
  .directory { padding:0 0 var(--s3); border:0; border-bottom:1px solid var(--edge) }
  .directory :deep(.el-tree),.template-list { max-height:190px }
  .detail { padding:var(--s3) 0 0 }
}
</style>
