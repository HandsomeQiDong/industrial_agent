<script setup>
import {watch,ref} from 'vue'
import axios from 'axios'
import {usePageQuery} from '../../composables/usePageQuery.js'
import {useResource} from '../../composables/useResource.js'
import {canWrite} from '../../stores/auth.js'
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import InventoryPicker from '../../components/inventory/InventoryPicker.vue'
import InventoryDocumentEditor from '../../components/inventory/InventoryDocumentEditor.vue'
const work=usePageQuery('work_order'),editor=ref(false)
const {data,loading,error,load}=useResource(async(id,signal)=>(await axios.get('/api/inventory/requirements',{params:{work_order_id:id},signal,timeout:15000})).data)
watch(work,id=>{if(id)load(id);else data.value=null},{immediate:true})
</script>
<template><ListWorkspace title="物料需求计划" register-label="工单用料需求" :loading="loading" :error="error" :has-data="!!data" :total="data?.items.length||0" :refresh="work?()=>load(work):undefined" count-unit="种物料">
 <template #filters><label>生产工单<InventoryPicker v-model="work" resource="work-orders" label="选择工单核对缺料"/></label></template>
 <template #toolbar-actions><el-button v-if="canWrite&&work&&data" @click="editor=true">办理生产领料</el-button></template>
 <p class="muted">按所选工单独立核对，不预占库存。账面库存未扣除其他工单需求，在途采购为已确认未收货数量，尚未按交期分配，也未计入在制及安全库存。</p>
 <p v-if="data?.unlinked.length" role="alert">以下子件尚未关联物料，未纳入计算 {{data.unlinked.join('、')}}</p>
 <el-table :data="data?.items||[]" row-key="item.item_id" empty-text="请选择生产工单，读取真实用料需求"><el-table-column prop="item.item_name" label="物料" min-width="200"/><el-table-column prop="item.model" label="规格"/><el-table-column prop="required" label="理论需求" align="right"/><el-table-column prop="net_issued" label="已领未退" align="right"/><el-table-column prop="suggested" label="剩余需求" align="right"/><el-table-column prop="on_hand" label="账面库存" align="right"/><el-table-column prop="shortage" label="账面缺口" align="right"/><el-table-column prop="in_transit" label="采购在途" align="right"/><el-table-column prop="net_shortage" label="扣在途后缺口" align="right"/><el-table-column prop="item.unit" label="单位"/></el-table>
 <router-link v-if="data" :to="{name:'procurement.orders',query:{work_order:work}}">建立或查看采购订单 →</router-link><p v-if="data" class="muted">{{data.basis}}。不同单位不合计。</p>
</ListWorkspace><InventoryDocumentEditor v-if="editor" initial-kind="生产领料" :initial-work-order="work" @close="editor=false" @saved="editor=false;load(work)"/></template>
