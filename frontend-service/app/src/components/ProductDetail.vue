<script setup>
import {computed,ref,watch} from 'vue'
import axios from 'axios'
import {canWrite} from '../stores/auth.js'
import {useResource} from '../composables/useResource.js'
import {productOptions} from '../stores/productCatalog.js'
import {specs,keySpecs,specText,filled,fields,purposes,display,changeRows} from '../utils/productWorkspace.js'
import RequestState from './RequestState.vue'
const props=defineProps({detail:Object,busy:Boolean,expanded:Boolean,narrow:Boolean})
defineEmits(['close','expand','edit','copy'])
const tab=defineModel('tab'),section=defineModel('section')
const processName=code=>productOptions.value.processes.find(p=>p.code===code)?.name||code
const date=v=>v?new Date(v).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'—'
const attributes=computed(()=>specs(props.detail))
const present=computed(()=>attributes.value.filter(f=>filled(f.value)))
const empty=computed(()=>attributes.value.filter(f=>!filled(f.value)))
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
  <div class="crm-detail-toolbar">
    <div class="product-identity"><h2>{{detail.product_name}}</h2>
      <span class="crm-status" :data-tone="detail.is_active?'success':'neutral'">{{detail.lifecycle_status}}</span>
      <span class="crm-secondary">{{detail.product_code}} · {{detail.product_model||detail.product_type}}</span>
    </div>
    <div class="workspace-actions">
      <el-button v-if="canWrite" :disabled="busy" @click="$emit('edit')">编辑产品</el-button>
      <el-button v-if="canWrite" text :disabled="busy" @click="$emit('copy')">复制新增</el-button>
      <el-button v-if="!narrow" text @click="$emit('expand')">{{expanded?'还原':'最大化'}}</el-button>
      <el-button text @click="$emit('close')">{{narrow?'返回列表':'收起'}}</el-button>
    </div>
  </div>
  <dl v-if="keySpecs(detail).length" class="workspace-facts">
    <div v-for="f in keySpecs(detail)" :key="f.key"><dt>{{f.label}}</dt><dd>{{specText(f)}}</dd></div>
  </dl>
  <el-tabs v-model="tab" class="product-tabs">
    <el-tab-pane label="产品资料" name="basic"/><el-tab-pane label="技术参数" name="technical"/>
    <el-tab-pane label="关联业务" name="business"/><el-tab-pane label="变更记录" name="changes"/>
  </el-tabs>
  <div v-if="tab==='basic'">
    <dl class="product-info">
      <div v-for="key in ['category_path','product_type','unit','supply_mode','manufacturing_processes','delivery_state']" :key="key">
        <dt>{{fields[key]}}</dt><dd>{{display(key==='manufacturing_processes'?detail[key]?.map(processName):detail[key])}}</dd>
      </div>
      <div><dt>业务用途</dt><dd>{{display(purposes(detail))}}</dd></div>
      <div><dt>启用 BOM</dt><dd><el-button link type="primary" @click="section='boms';tab='business'">{{detail.active_bom_count}} 个</el-button></dd></div>
    </dl>
    <h3>库存资料</h3>
    <template v-if="detail.inventory">
      <dl class="product-info">
        <div><dt>物料编号</dt><dd>{{detail.inventory.item_code}}</dd></div><div><dt>库存类别</dt><dd>{{detail.stock_category}}</dd></div>
        <div><dt>取得方式</dt><dd>{{detail.inventory.sourcing}}</dd></div><div><dt>数量小数位</dt><dd>{{detail.inventory.quantity_precision}}</dd></div>
        <div><dt>批次管理</dt><dd>{{detail.inventory.batch_tracked?'启用':'不启用'}}</dd></div>
      </dl>
      <router-link :to="{name:'inventory.items',query:{record:detail.inventory.item_id,keyword:detail.inventory.item_code}}">维护货架、批次和数量精度 →</router-link>
    </template>
    <p v-else class="crm-secondary">尚未启用库存用途</p>
    <dl class="product-info meta">
      <div><dt>创建信息</dt><dd>{{detail.created_by}} · {{date(detail.created_at)}}</dd></div>
      <div><dt>最近修改</dt><dd>{{detail.updated_by}} · {{date(detail.updated_at)}}</dd></div>
      <div><dt>业务引用</dt><dd>{{detail.reference_count}} 条</dd></div>
      <div><dt>备注</dt><dd>{{display(detail.remark)}}</dd></div>
    </dl>
  </div>
  <div v-else-if="tab==='technical'">
    <p class="crm-secondary">{{detail.template_sources?.map(s=>s.name+' V'+s.revision).join(' → ')||'历史冻结模板'}} · 历史单据保留原始快照</p>
    <dl class="product-info"><div v-for="f in present" :key="f.key"><dt>{{f.label}}</dt><dd>{{specText(f)}}</dd></div></dl>
    <p v-if="!present.length">暂无已填参数</p>
    <details v-if="empty.length" :key="detail.product_id"><summary>未填写参数（{{empty.length}}）</summary><p>{{empty.map(f=>f.label).join('、')}}</p></details>
    <details v-if="Object.keys(detail.retired_attributes||{}).length" :key="'stash'+detail.product_id"><summary>暂存参数 {{Object.keys(detail.retired_attributes).length}} 项</summary><p v-for="[key,entry] in Object.entries(detail.retired_attributes)" :key="key">{{entry.definition.label}}：{{display(entry.value)}}</p></details>
    <h3>标准技术说明</h3><p class="description">{{detail.technical_requirements||'未填写'}}</p>
  </div>
  <template v-else>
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
          <dl class="product-info"><div v-for="diff in changeRows(entry,processName)" :key="diff.label"><dt>{{diff.label}}</dt><dd>{{diff.prev}} → {{diff.next}}</dd></div></dl>
        </article>
      </template>
      <el-pagination v-if="total>20" :current-page="workspace.data.value[related+'_page']" :total="total" :page-size="20" layout="prev,pager,next" @current-change="load"/>
    </RequestState>
  </template>
</template>
<style scoped>
.product-identity {min-width:0;overflow-wrap:anywhere}
.product-identity h2 {display:inline;margin-right:var(--s2)}
.product-identity .crm-secondary {margin-top:var(--s1)}
.product-info {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(270px,100%),1fr));gap:var(--s3) var(--s5);margin:var(--s4) 0}
.product-info>div {display:grid;grid-template-columns:minmax(80px,32%) minmax(0,1fr);gap:var(--s2);align-items:baseline}
dt {color:var(--muted);overflow-wrap:anywhere}
dd,.description,article p {margin:0;white-space:pre-wrap;overflow-wrap:anywhere}
.meta,article,h3 {padding-top:var(--s4);border-top:1px solid var(--edge);margin-top:var(--s4)}
summary {cursor:pointer;color:var(--muted);padding-block:var(--s2)}
.el-radio-group {margin-bottom:var(--s3)}
.el-pagination {margin-top:var(--s3);overflow-x:auto}
</style>
