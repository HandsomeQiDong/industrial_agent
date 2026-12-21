<script setup>
import SalesSource from './SalesSource.vue'
import {ref} from 'vue'
import {useRouter} from 'vue-router'
import {canSell,canPlan,canWrite,isAdmin,currentUser} from '../stores/auth.js'
import {stages} from '../composables/useSalesFlow.js'
import {ElMessageBox} from 'element-plus'
const props=defineProps({doc:Object,busy:Boolean,write:Function})
const emit=defineEmits(['updated'])
const promise=ref(null),router=useRouter()
const params=ref(null)
const proposal=line=>line.history.find(h=>h.action==='计划建议')?.detail
async function suggest(){
 if(await props.write('suggest',params.value,'已记录计划建议'))params.value=null
}
async function adopt(line){
 if(!await ElMessageBox.confirm('按本次建议生成计划草稿，确认生产计划后更新预计交付。','采纳建议').catch(()=>false))return
 const res=await props.write('adopt',{id:line.line_id,proposal:proposal(line).id},'已生成草稿，请确认生产计划')
 if(res){emit('updated');router.push({name:'planning.plans',query:{plan:res.plan_id}})}
}
async function create(line){
 if(!await ElMessageBox.confirm('将按订单数量和当前有效 BOM 生成计划草稿，由计划员核定后生效。','生成计划草稿').catch(()=>false))return
 const res=await props.write('plan',{id:line.line_id},'已生成生产计划草稿')
 if(res){emit('updated');router.push({name:'planning.plans',query:{plan:res.plan_id}})}
}
async function change(){
 if(await props.write('commitment',promise.value,'已更新承诺日期')){promise.value=null;emit('updated')}
}
</script>
<template>
<section v-for="line in doc?.lines" :key="line.line_id" class="progress">
 <header><strong>{{line.line_number}}. {{line.product}} · {{line.stage_name}}</strong>
 <span>{{line.quantity}} {{line.unit}}</span><span class="risk">{{line.risks.join(' · ')}}</span></header>
 <p>承诺 {{line.due_date}}　{{line.history.some(h=>h.action==='人工承诺')?'人工承诺':''}}
 <el-button v-if="canSell&&line.stage<5" link type="primary" @click="promise={id:line.line_id,original:line.due_date,date:line.due_date,reason:''}">调整承诺</el-button></p>
 <p>系统建议 {{line.eta||'待评估'}} · {{line.basis}} <small v-if="line.stage<3&&!line.eta">{{line.causes.join(' · ')}}</small></p>
 <p><SalesSource :to="{name:'inventory.stock',query:{keyword:line.product}}">现存 {{line.stock??'无记录'}} · 已占用 {{line.reserved}} · 本单 {{line.allocated}} · 本单可用 {{line.available}}</SalesSource>
 <SalesSource v-if="line.manufacture" :to="{name:'process.bom',query:line.bom?{bom:line.bom}:{keyword:line.product}}">{{line.bom?'查看 BOM':'待补 BOM'}}</SalesSource>
 <SalesSource v-if="line.manufacture" :to="{name:'process.routes',query:{product:line.product_id}}">{{line.process_ready?'查看工艺路线':'待补工艺路线'}}</SalesSource>
 <SalesSource :to="{name:'planning.plans',query:{order:line.line_id}}">已确认排产 {{line.planned}}</SalesSource></p>
 <template v-if="canWrite&&currentUser?.sales_job!=='finance'&&line.manufacture&&!line.plan_count&&line.stage<5">
 <el-button :disabled="busy||!Number.isInteger(line.quantity)" @click="params={id:line.line_id,capacity:'',hours:'',setup:'0'}">评估产能</el-button>
 <el-button v-if="canPlan" :disabled="busy||!line.bom||!Number.isInteger(line.quantity)" type="primary" plain @click="create(line)">生成生产计划草稿</el-button>
 <small v-if="!line.bom"> 请先启用匹配产品、型号、单位和客户的 BOM</small>
 <small v-else-if="!Number.isInteger(line.quantity)"> 计划要求整数，请核对生产单位，不能将重量取整</small>
 <p v-if="proposal(line)">CLSP · {{proposal(line).status}} · 缺口 {{proposal(line).gap}} {{line.unit}} · {{proposal(line).start}} 至 {{proposal(line).finish||'无可行完工日'}}
 <el-button v-if="(isAdmin||currentUser?.sales_job==='planner')&&proposal(line).finish" :disabled="busy||!line.bom" @click="adopt(line)">采纳并生成草稿</el-button></p>
 </template>
 <p><SalesSource v-for="p in line.plans" :key="p.plan_id" :to="{name:'planning.plans',query:{plan:p.plan_id}}">{{p.plan_number}} · {{p.status}}</SalesSource>
 <SalesSource v-for="w in line.works" :key="w.work_order_id" :to="{name:'planning.work-orders',query:{workOrder:w.work_order_id}}">{{w.work_order_number}} · {{w.status}}</SalesSource></p>
 <p>合格报工 {{line.good}} · 报废 {{line.scrap}} · 成品入库 {{line.received}} · 已出库 {{line.shipped}} · 已签收 {{line.signed}}
 <SalesSource :to="{name:'sales.deliveries',query:{order:line.line_id}}">查看发运与签收</SalesSource></p>
 <p v-for="s in line.shipments" :key="s.document_id"><SalesSource :to="{name:'inventory.movements',query:{record:s.document_id}}">{{s.document_number}} · {{s.status}}</SalesSource>{{s.tracking_number}} {{s.signed_date}} {{s.batches}}</p>
 <details><summary>履约记录（{{line.history.length}}）</summary>
 <p v-for="(h,i) in line.history" :key="i">{{new Date(h.created_at).toLocaleString()}} · {{h.actor}} · {{h.action}} · {{h.action==='履约阶段'?stages[h.detail.after]:h.action==='人工承诺'?h.detail.before+' → '+h.detail.after:h.detail.status}} {{h.detail.reason}} {{h.detail.id}}</p></details>
</section>
<el-dialog v-if="params" title="CLSP 产能评估" :model-value="true" append-to-body width="min(480px,95vw)" @close="params=null">
 <p>按整行自制量、零期初库存和单一产能池测算至承诺日。请扣除已有任务占用，仅填写每日可用工时。</p>
 <el-form label-position="top">
 <el-form-item label="每日净产能（小时）"><el-input v-model="params.capacity" inputmode="decimal"/></el-form-item>
 <el-form-item label="单位工时"><el-input v-model="params.hours" inputmode="decimal"/></el-form-item>
 <el-form-item label="每日准备工时"><el-input v-model="params.setup" inputmode="decimal"/></el-form-item>
 </el-form><template #footer><el-button type="primary" :loading="busy" @click="suggest">生成参考建议</el-button></template>
</el-dialog>
<el-dialog v-if="promise" :model-value="true" title="调整承诺交付" width="min(430px,95vw)" append-to-body @close="promise=null">
 <el-input type="date" v-model="promise.date" aria-label="新承诺日期"/>
 <el-input type="textarea" v-model="promise.reason" placeholder="填写变更原因" maxlength="500"/>
 <template #footer><el-button type="primary" :disabled="!promise.reason.trim()||!promise.date||promise.original===promise.date||busy" @click="change">确认变更</el-button></template>
</el-dialog>
</template>
<style scoped>
.progress{padding:16px 0;border-bottom:1px solid var(--edge);overflow-wrap:anywhere}.progress header,.progress p{display:flex;flex-wrap:wrap;gap:14px;margin:8px 0;align-items:center}
a,summary{color:var(--el-color-primary);cursor:pointer}.risk{color:var(--el-color-danger)}
</style>
