<script setup>
import {ref,computed,watch} from 'vue'
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import {stages,useSalesFlow} from '../../composables/useSalesFlow.js'
import {canWrite,canPlan,currentUser,isAdmin} from '../../stores/auth.js'
import SalesSettings from '../../components/SalesSettings.vue'
const empty=()=>({q:'',owner:'',start:'',end:'',phase:''})
const filters=ref(empty()),page=ref(1),settings=ref(false)
const active=computed(()=>Object.values(filters.value).some(Boolean))
watch(filters,()=>page.value=1,{deep:true})
const {data,error,loading,busy,refresh,write}=useSalesFlow('tracking',()=>({...filters.value,page:page.value}),250)
</script>
<template>
<ListWorkspace title="订单跟踪" register-label="履约跟踪" :has-data="!!data" :loading="loading" :error="error" :refresh="refresh"
 :total="data?.total||0" count-unit="张订单" :page="page" :page-size="50" :filters-active="active"
 :reset-filters="()=>filters=empty()" @page-change="page=$event">
 <template #filters>
   <label class="crm-search-field">订单 / 客户<el-input v-model="filters.q" clearable placeholder="订单编号或客户名称"/></label>
   <label class="crm-search-field">负责人<el-input v-model="filters.owner" clearable placeholder="销售负责人"/></label>
   <label class="crm-search-field">履约阶段<el-select v-model="filters.phase" clearable placeholder="全部阶段" style="width:134px">
    <el-option v-for="(s,n) in stages" :key="s" :label="s" :value="String(n)"/></el-select></label>
   <label class="crm-search-field">承诺交期从<el-date-picker type="date" format="YYYY-MM-DD" value-format="YYYY-MM-DD" placeholder="年-月-日" v-model="filters.start"/></label>
   <label class="crm-search-field">至<el-date-picker type="date" format="YYYY-MM-DD" value-format="YYYY-MM-DD" placeholder="年-月-日" v-model="filters.end"/></label>
 </template>
 <template #toolbar-actions><el-button v-if="isAdmin" @click="settings=true">销售规则</el-button></template>
 <el-table :data="data?.items||[]" row-key="order_id" empty-text="暂无符合条件的订单">
   <el-table-column type="expand"><template #default="{row}">
    <div v-for="line in row.lines" :key="line.line_id" class="tracking-line">
     <b>{{line.line_number}}. {{line.product}} {{line.product_model}}</b><span>{{line.quantity}} {{line.unit}}</span>
     <span>{{line.stage_name}} · 合格 {{line.good}} · 出库 {{line.shipped}} · 签收 {{line.signed}}</span>
     <span>{{line.eta}} {{line.basis}}</span>
     <router-link v-if="canPlan" :to="{name:'planning.plans',query:{order:line.line_id}}">{{line.plan_count?'查看计划':'编制计划'}}</router-link>
    </div>
   </template></el-table-column>
   <el-table-column fixed="left" label="订单 / 客户" min-width="215"><template #default="{row}">
    <router-link :to="{name:'sales.orders',query:{order:row.order_id,tab:'progress'}}">{{row.order_id}}</router-link><div>{{row.customer}}</div>
   </template></el-table-column>
   <el-table-column label="数量" min-width="106"><template #default="{row}"><div>{{row.unit?row.quantity+' '+row.unit:row.items_count+' 项产品'}}</div></template></el-table-column>
   <el-table-column label="履约阶段" min-width="160"><template #default="{row}">
    <strong>{{row.stage}}</strong></template></el-table-column>
   <el-table-column label="风险" min-width="170"><template #default="{row}"><span v-if="!row.risks.length">—</span><div class="risk" v-for="risk in row.risks" :key="risk">{{risk}}</div>
   </template></el-table-column>
   <el-table-column label="计划 / 工单" min-width="120"><template #default="{row}">
    <router-link :to="{name:'planning.plans',query:{order:row.lines[0].line_id}}" v-if="canPlan&&!row.plans&&row.phase===0&&row.items_count===1">编制计划 →</router-link>
    <span v-else>{{row.plans}} 项 / {{row.works}} 份</span>
   </template></el-table-column>
   <el-table-column label="承诺交付" prop="due_date" width="115"/>
   <el-table-column label="系统建议" min-width="175"><template #default="{row}"><span :title="row.lines.map(l=>l.product+' · '+l.basis).join(' / ')">{{row.eta||row.lines.find(l=>!l.eta&&l.stage!==6)?.basis||'已取消'}}</span></template></el-table-column>
   <el-table-column label="实际交付" width="115"><template #default="{row}">{{row.signed_date||row.actual_delivery_date||'—'}}</template></el-table-column>
   <el-table-column prop="owner_name" label="销售负责人" min-width="108"/>
   <el-table-column label="最近更新" width="158"><template #default="{row}">{{new Date(row.updated_at).toLocaleString('zh-CN',{hour12:false})}}</template></el-table-column>
   <el-table-column v-if="canWrite&&currentUser?.sales_job!=='planner'" label="操作" width="92"><template #default="{row}"><el-button link type="primary" :disabled="busy" @click="write('remind',{id:row.order_id},'已发送站内提醒，同一订单每天一次')">提醒销售</el-button></template></el-table-column>
 </el-table>
</ListWorkspace>
<SalesSettings v-if="settings" @close="settings=false"/>
</template>
<style scoped>
.tracking-line{padding:10px 20px;display:flex;flex-wrap:wrap;gap:16px}
.risk{color:var(--el-color-warning-dark-2)}
a{color:var(--el-color-primary)}
</style>
