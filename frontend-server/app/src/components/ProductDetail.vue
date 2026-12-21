<script setup>
import {computed,ref,watch} from 'vue'
import axios from 'axios'
import ProductPrice from './ProductPrice.vue'
import {canWrite,isAdmin} from '../stores/auth.js'
import {useResource} from '../composables/useResource.js'
import {productOptions} from '../stores/productCatalog.js'
import {fields,purposes,display,changeRows} from '../utils/productWorkspace.js'
import {productReadiness} from '../utils/productReadiness.js'
import QualityPolicy from './QualityPolicy.vue'
import ProductReview from './ProductReview.vue'
import RequestState from './RequestState.vue'
import DocumentDrawer from './common/DocumentDrawer.vue'
const props=defineProps({detail:Object,busy:Boolean})
defineEmits(['edit','edit-spec','copy'])
const tab=defineModel('tab'),section=defineModel('section')
const processName=code=>productOptions.value.processes.find(p=>p.code===code)?.name||code
const date=v=>v?new Date(v).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'—'
const report=computed(()=>productReadiness(props.detail))
const panel=ref('')
const boms=useResource(async(id,signal)=>{
  const {data}=await axios.get('/api/boms',{params:{product:id,category:'已启用'},signal,timeout:15000})
  return {id,items:data.items.filter(b=>b.product_id===id&&b.status==='已启用')}
})
function loadBoms(){
  if(props.detail.active_bom_count>0)boms.load(props.detail.product_id)
}
watch([()=>props.detail.product_id,()=>props.detail.version,()=>props.detail.active_bom_count],()=>{panel.value='';loadBoms()},{immediate:true})
const activeBoms=computed(()=>boms.data.value?.id===props.detail.product_id?boms.data.value.items:[])
const related=computed(()=>tab.value==='business'?section.value:tab.value==='changes'?'changes':'')
const page=ref(1)
const workspace=useResource(async (id,key,p,signal)=>{
  try{return (await axios.get('/api/products/workspace',{params:{product_id:id,section:key,[key+'_page']:p},signal,timeout:15000})).data}
  catch(e){throw Error(e.response?.data?.error||'关联资料读取失败，请重试')}
})
function load(p=1){page.value=p;if(related.value)workspace.load(props.detail.product_id,related.value,p)}
watch([related,()=>props.detail.product_id,()=>props.detail.version],()=>load(),{immediate:true})
const items=computed(()=>workspace.data.value?.[related.value]||[])
const total=computed(()=>workspace.data.value?.[related.value+'_total']||0)
const links={
  boms:{label:'BOM / 版本',route:'process.bom',param:'bom',id:'bom_id',name:'bom_code'},
  quotes:{label:'报价 / 版本',route:'sales.quotes',param:'quote',id:'quotation_id',name:'quotation_number'},
  orders:{label:'销售订单',route:'sales.orders',param:'order',id:'order_id',name:'order_id'}
}
const link=computed(()=>links[section.value])
</script>
<template>
  <header class="document-title">
    <h2>{{detail.product_name}}</h2>
    <span class="crm-status" :data-tone="detail.is_active?'success':'neutral'">{{detail.lifecycle_status}}</span>
    <span class="crm-secondary">{{detail.product_code}}</span>
    <span class="technical-tag" :class="{warning:report.label==='待完善'}">技术资料 · {{report.label}}</span>
    <div class="workspace-actions">
      <el-button text @click="panel='review'">核对单与二维码</el-button>
      <el-button text @click="tab='business'">关联业务</el-button>
      <el-button text @click="tab='changes'">变更记录</el-button>
      <ProductPrice v-if="isAdmin" :id="detail.product_id" :key="detail.product_id"/>
      <el-button v-if="canWrite" :disabled="busy" @click="$emit('edit')">编辑产品</el-button>
      <el-button v-if="canWrite" text :disabled="busy" @click="$emit('copy')">复制新增</el-button>
    </div>
  </header>
  <section class="document-group product-section">
    <h3>产品资料</h3>
    <dl class="document-facts">
      <div v-for="key in ['category_path','product_type','unit','supply_mode','manufacturing_processes','delivery_state']" :key="key">
        <dt>{{fields[key]}}</dt><dd>{{display(key==='manufacturing_processes'?detail[key]?.map(processName):detail[key])}}</dd>
      </div>
      <div><dt>业务用途</dt><dd>{{display(purposes(detail))}}</dd></div>
      <div><dt>规格型号</dt><dd>{{display(detail.product_model)}}</dd></div>
    </dl>
  </section>
  <section class="document-group product-section">
    <div class="section-line">
      <h3>技术参数</h3>
      <span class="muted" v-if="report.total">已填写 {{report.count}} / {{report.total}} 项</span>
      <div class="workspace-actions">
        <el-button link @click="panel='sources'">模板来源{{Object.keys(detail.retired_attributes||{}).length?'与暂存参数':''}}</el-button>
        <el-button v-if="canWrite" link type="primary" :disabled="busy" @click="$emit('edit-spec')">编辑技术参数</el-button>
      </div>
    </div>
    <p v-if="!report.total" class="muted">当前产品尚未配置技术参数模板。</p>
    <div v-for="group in report.sections" :key="group.name" class="parameter-section">
      <h4>{{group.name}}</h4>
      <dl class="document-facts">
        <div v-for="field in group.items" :key="field.key">
          <dt>{{field.label}}<span v-if="field.unit && !field.label.includes(field.unit)">（{{field.unit}}）</span>
            <span v-if="field.required" class="required-hint">必填</span>
          </dt>
          <dd v-if="!field.missing">{{display(field.value)}}</dd>
          <dd v-else-if="field.required||field.identity" class="warning">{{field.required?'未填写':'关键项待补'}}</dd>
          <dd v-else class="muted" aria-label="未填写">—</dd>
        </div>
      </dl>
    </div>
    <dl class="document-facts"><div class="wide"><dt>标准技术说明</dt><dd>{{display(detail.technical_requirements)}}</dd></div></dl>
  </section>
  <section class="document-group product-section" v-if="detail.can_manufacture||detail.active_bom_count">
    <div class="section-line">
      <h3>生产资料</h3>
      <span class="muted">{{detail.active_bom_count?'启用 BOM '+detail.active_bom_count+' 个':'无启用 BOM'}} · {{detail.process_ready?'工艺已发布':'无有效工艺路线'}}</span>
      <el-button link type="primary" @click="section='boms';tab='business'">查看全部版本</el-button>
    </div>
    <template v-if="detail.active_bom_count">
      <RequestState :loading="boms.loading.value" :error="boms.error.value" :has-data="!!activeBoms.length" @retry="loadBoms">
        <div v-for="bom in activeBoms" :key="bom.bom_id" class="bom-line">
          <router-link :to="{name:'process.bom',query:{bom:bom.bom_id}}">{{bom.bom_code}} / V{{bom.revision}}</router-link>
          <span>{{bom.customer_name||'通用'}}</span>
          <span :class="{warning:!bom.in_effect}">{{bom.in_effect?'生效中':'不在有效期'}}</span>
          <span class="muted">{{bom.valid_from||'未指定'}} 至 {{bom.valid_to||'长期'}}</span>
        </div>
        <p v-if="activeBoms.length<detail.active_bom_count" class="muted">更多启用版本请在全部版本中核对。</p>
      </RequestState>
    </template>
  </section>
  <section class="document-group product-section">
    <h3>库存资料</h3>
    <template v-if="detail.inventory">
      <dl class="document-facts">
        <div><dt>物料编号</dt><dd>{{detail.inventory.item_code}}</dd></div><div><dt>库存类别</dt><dd>{{detail.stock_category}}</dd></div>
        <div><dt>取得方式</dt><dd>{{detail.inventory.sourcing}}</dd></div><div><dt>数量小数位</dt><dd>{{detail.inventory.quantity_precision}}</dd></div>
        <div><dt>批次管理</dt><dd>{{detail.inventory.batch_tracked?'启用':'不启用'}}</dd></div>
      </dl>
      <router-link :to="{name:'inventory.items',query:{record:detail.inventory.item_id,keyword:detail.inventory.item_code}}">维护货架、批次和数量精度 →</router-link>
    </template>
    <p v-else class="crm-secondary">尚未启用库存用途</p>
  </section>
  <section class="document-group product-section">
    <h3>管理与追溯</h3>
    <dl class="document-facts">
      <div><dt>创建信息</dt><dd>{{detail.created_by}} · {{date(detail.created_at)}}</dd></div>
      <div><dt>最近修改</dt><dd>{{detail.updated_by}} · {{date(detail.updated_at)}}</dd></div>
      <div><dt>业务引用</dt><dd>{{detail.reference_count}} 条</dd></div>
      <div><dt>备注</dt><dd>{{display(detail.remark)}}</dd></div>
    </dl>
  </section>
  <ProductReview v-if="panel==='review'" :detail="detail" :report="report" @close="panel=''"/>
  <QualityPolicy :product-id="detail.product_id"/>
  <DocumentDrawer :open="panel==='sources'" title="参数模板来源" @close="panel=''">
    <p class="muted">此处为当前产品使用的模板版本。历史单据保留原始快照。</p>
    <ol v-if="detail.template_sources?.length"><li v-for="(source,index) in detail.template_sources" :key="index">{{source.name}} · V{{source.revision}}</li></ol>
    <p v-else>历史冻结模板</p>
    <section v-if="Object.keys(detail.retired_attributes||{}).length" class="document-group">
      <h3>暂存参数</h3>
      <dl class="document-facts"><div v-for="[key,entry] in Object.entries(detail.retired_attributes)" :key="key">
        <dt>{{entry.definition.label}}</dt><dd>{{display(entry.value)}}</dd>
      </div></dl>
    </section>
  </DocumentDrawer>
  <DocumentDrawer wide :open="Boolean(related)" :title="detail.product_name + (tab==='business'?' · 关联业务':' · 变更记录')" @close="tab='basic'">
    <el-radio-group v-if="tab==='business'" v-model="section" aria-label="关联业务类型">
      <el-radio-button value="boms">产品 BOM</el-radio-button><el-radio-button value="quotes">报价明细</el-radio-button><el-radio-button value="orders">销售订单</el-radio-button>
    </el-radio-group>
    <RequestState :loading="workspace.loading.value" :error="workspace.error.value" :has-data="Boolean(workspace.data.value)" @retry="load(page)">
      <el-table v-if="tab==='business'" :key="section" :data="items" empty-text="暂无关联记录">
        <el-table-column :label="link.label" min-width="156"><template #default="{row}"><router-link :to="{name:link.route,query:{[link.param]:row[link.id]}}">{{row[link.name]}}{{row.revision?' / V'+row.revision:''}}</router-link></template></el-table-column>
        <el-table-column v-if="section==='quotes'" prop="title" label="报价主题" min-width="130"/>
        <el-table-column v-if="section==='orders'" prop="customer" label="客户" min-width="135"/>
        <el-table-column prop="status" label="状态" min-width="86"/>
        <template v-if="section==='boms'">
          <el-table-column label="适用客户" min-width="120"><template #default="{row}">{{row.customer_name||'通用'}}</template></el-table-column>
          <el-table-column prop="valid_from" label="生效日期" min-width="116"/><el-table-column prop="valid_to" label="失效日期" min-width="116"/>
        </template>
        <el-table-column v-else label="数量" align="right" min-width="90"><template #default="{row}">{{row.quantity}} {{row.unit}}</template></el-table-column>
        <el-table-column v-if="section==='orders'" prop="due_date" label="计划交付" min-width="114"/>
      </el-table>
      <template v-else>
        <p v-if="!items.length">暂无变更记录</p>
        <article v-for="entry in items" :key="entry.change_id">
          <strong>{{entry.actor}} · {{entry.action==='INSERT'?'新增':entry.action==='DELETE'?'删除':'修改'}}</strong> <time>{{date(entry.created_at)}}</time>
          <p v-if="entry.reason">{{entry.reason}}</p>
          <dl class="document-facts"><div v-for="diff in changeRows(entry,processName)" :key="diff.label"><dt>{{diff.label}}</dt><dd>{{diff.prev}} → {{diff.next}}</dd></div></dl>
        </article>
      </template>
      <el-pagination v-if="total>20" :current-page="workspace.data.value[related+'_page']" :total="total" :page-size="20" layout="prev,pager,next" @current-change="load"/>
    </RequestState>
  </DocumentDrawer>
</template>
<style scoped>
.section-line,.bom-line {display:flex;align-items:center;gap:var(--s2) var(--s3);flex-wrap:wrap}
.section-line h3 {margin:0;font-size:var(--type-body)}
.section-line .workspace-actions {margin-left:auto}
.bom-line {margin-top:var(--s3);overflow-wrap:anywhere}
.product-section .document-facts {grid-template-columns:repeat(4,minmax(0,1fr))}
.parameter-section {margin-top:var(--s4)}
.parameter-section h4 {font-size:var(--type-body);font-weight:550;margin:0 0 var(--s2)}
.parameter-section .document-facts {margin-top:0}
.warning,.required-hint {color:var(--el-color-warning-dark-2)}
.required-hint {margin-left:var(--s1);font-size:var(--type-small)}
.technical-tag {font-size:var(--type-small);border-left:1px solid var(--edge);padding-left:var(--s2)}
@container (max-width:1120px){.product-section .document-facts{grid-template-columns:repeat(3,minmax(0,1fr))}}
@container (max-width:820px){.product-section .document-facts{grid-template-columns:repeat(2,minmax(0,1fr))}.section-line .workspace-actions{margin-left:0}}
@container (max-width:460px){.product-section .document-facts{grid-template-columns:1fr}}
article p {white-space:pre-wrap;overflow-wrap:anywhere}
article {padding-top:var(--s4);border-top:1px solid var(--edge);margin-top:var(--s4)}
.el-radio-group {margin-bottom:var(--s3)}
.el-pagination {margin-top:var(--s3);overflow-x:auto}
</style>
