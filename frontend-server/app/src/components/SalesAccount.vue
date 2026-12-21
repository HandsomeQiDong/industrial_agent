<script setup>
import {ref} from 'vue'
import {canSell as canWrite,canFinance as isAdmin,currentUser} from '../stores/auth.js'
import {useSalesFlow} from '../composables/useSalesFlow.js'
const props=defineProps({id:String,customer:Boolean})
const emit=defineEmits(['quote','updated'])
const {data,busy,error,refresh,write}=useSalesFlow(props.customer?'customer':'finance',()=>({id:props.id}))
const limit=ref(null)
async function setCredit(){
 if(await write('credit',{id:props.id,...limit.value},'已更新信用额度'))limit.value=null
}
const form=ref(null),uploading=ref(false),uploadError=ref('')
function upload(e){
 const file=e.target.files?.[0],record=form.value
 record.attachment=null
 uploadError.value=''
 if(!file)return
 if(file.size>5242880||file.type!=='application/pdf'){uploadError.value='请选择不超过 5 MB 的 PDF 文件';return}
 const reader=new FileReader()
 uploading.value=true
 reader.onload=()=>{record.attachment=reader.result.split(',')[1]}
 reader.onerror=()=>{uploadError.value='无法读取附件'}
 reader.onloadend=()=>{uploading.value=false}
 reader.readAsDataURL(file)
}
function open(){
 uploadError.value=''
 form.value=props.customer?{owner:currentUser.value.username,note:'',status:'跟进中',date:''}:
 {kind:'合同',seller:data.value.balance.seller||'',terms:data.value.balance.payment_terms||'',number:'',amount:data.value.balance.outstanding,date:new Date().toLocaleDateString('sv-SE'),note:''}
}
async function save(){
 if(await write(props.customer?'follow':'entry',{...form.value,id:props.id},'登记成功')){
   form.value=null
   emit('updated')
 }
}
</script>
<template>
<section class="account">
<p v-if="error">{{error}} <el-button link @click="refresh">重试</el-button></p>
<template v-if="data">
<div class="ledger">
 <strong>{{customer?'客户信用':'合同与收款'}}</strong>
 <template v-if="data.credit">
 <el-button v-if="customer&&isAdmin" link type="primary" @click="limit={limit:data.credit.credit_limit,reason:''}">调整信用额度</el-button>
 <span>已用额度 ¥{{data.credit.used}}</span>
 <span>剩余额度 {{data.credit.remaining??'未设上限'}}</span>
 <strong v-if="Number(data.credit.overdue)>0" class="late">逾期 ¥{{data.credit.overdue}}</strong>
 </template>
 <template v-if="data.balance"><strong>{{data.balance.total==null?'未定价':Number(data.balance.outstanding)===0?'已结清':Number(data.balance.paid)>0?'部分回款':'待回款'}}</strong><span>已回款 ¥{{data.balance.paid}}</span>
 <span>未收 {{data.balance.total==null?'未定价':'¥'+data.balance.outstanding}}</span><span>已开票 ¥{{data.balance.invoiced}}</span></template>
 <el-button v-if="customer?canWrite:isAdmin" type="primary" plain size="small" @click="open">{{customer?'登记跟进':'财务登记'}}</el-button>
</div>
<details v-if="customer&&data.history.length"><summary>客户变更记录</summary>
 <p v-for="(e,i) in data.history" :key="i">{{new Date(e.created_at).toLocaleString()}} · {{e.actor}} · {{e.action}} {{e.detail.before??'—'}} → {{e.detail.after??'—'}} {{e.detail.reason}}</p>
</details>
<div v-for="f in data.follows" :key="f.id" class="ledger">
 <span>{{new Date(f.created_at).toLocaleDateString()}} · {{f.owner_name}} · {{f.status}}</span>
 <span>{{f.note}}</span><span v-if="f.next_date">下次跟进 {{f.next_date}}</span>
 <el-button v-if="canWrite" link type="primary" @click="$emit('quote')">发起报价</el-button>
</div>
<div v-for="e in data.entries" :key="e.id" class="ledger">
 <router-link v-if="customer" :to="{name:'sales.orders',query:{order:e.order_id}}">{{e.order_id}}</router-link>
 <span>{{e.kind}} · {{e.number}}</span><b>¥{{e.amount}}</b><span>{{e.business_date}}</span><span>{{e.note}}</span><span v-if="e.seller">{{e.seller}} → {{e.buyer}} · {{e.terms}}</span>
 <a v-if="e.attached&&isAdmin" :href="'/api/sales-flow?op=contract&id='+e.id" download>下载合同</a>
</div>
</template>
<el-dialog v-if="limit" :model-value="true" append-to-body width="min(440px,95vw)" title="调整信用额度" @close="limit=null">
 <el-input placeholder="额度（元），留空表示不设上限" v-model="limit.limit" inputmode="decimal"/>
 <el-input placeholder="调整依据" v-model="limit.reason" maxlength="500"/>
 <template #footer><el-button type="primary" :disabled="busy||!limit.reason.trim()" @click="setCredit">确认调整</el-button></template>
</el-dialog>
<el-dialog v-if="form&&data" :model-value="true" append-to-body width="min(490px,95vw)" :title="customer?'登记跟进':'财务登记'" @close="form=null">
 <el-form label-position="top">
 <template v-if="customer">
 <el-form-item label="负责人"><el-select v-model="form.owner" filterable><el-option v-for="owner in data?.owners||[]" :key="owner" :value="owner"/></el-select></el-form-item>
 <el-form-item label="商机阶段"><el-select v-model="form.status"><el-option v-for="s in ['跟进中','已报价','赢单','失单']" :key="s" :value="s"/></el-select></el-form-item>
 </template>
 <template v-else>
 <el-form-item label="业务类型"><el-radio-group v-model="form.kind"><el-radio-button v-for="s in ['合同','收款计划','回款','发票']" :key="s" :value="s">{{s}}</el-radio-button></el-radio-group></el-form-item>
 <template v-if="form.kind==='合同'">
 <el-form-item label="买方">{{data.balance.customer}}</el-form-item>
 <el-form-item label="卖方"><el-input v-model="form.seller"/></el-form-item>
 <el-form-item label="付款条款"><el-input v-model="form.terms"/></el-form-item>
 <el-form-item label="合同附件"><input type="file" accept="application/pdf" :disabled="uploading" @change="upload"/><small>{{uploadError}}</small></el-form-item>
 </template>
 <el-form-item label="单据编号"><el-input v-model="form.number"/></el-form-item>
 <el-form-item label="金额（元）"><el-input v-model="form.amount" inputmode="decimal"/></el-form-item>
 </template>
 <el-form-item :label="customer?'下次跟进':form.kind==='收款计划'?'到期日':'业务日期'"><el-input type="date" v-model="form.date"/></el-form-item>
 <el-form-item :label="customer?'跟进内容':'条款 / 备注'"><el-input v-model="form.note" type="textarea" maxlength="2000"/></el-form-item>
 </el-form><template #footer><el-button @click="form=null">取消</el-button><el-button type="primary" :loading="busy||uploading" :disabled="form.kind==='合同'&&!!uploadError" @click="save">确认登记</el-button></template>
</el-dialog>
</section>
</template>
<style scoped>
.account{min-width:0;margin-block:12px}.ledger{display:flex;gap:16px;align-items:center;flex-wrap:wrap;padding-block:10px;border-bottom:1px solid var(--edge);overflow-wrap:anywhere}
.late{color:var(--el-color-danger)}a{color:var(--el-color-primary)}
</style>
