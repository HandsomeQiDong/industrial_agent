<script setup>
import {ref,watch,nextTick} from 'vue'
import {ElMessageBox,ElMessage} from 'element-plus'
import {canSell as canWrite,canApprove as isAdmin} from '../stores/auth.js'
import {endpoint,useSalesFlow,postSales,errorText} from '../composables/useSalesFlow.js'
const props=defineProps({quote:Object})
const emit=defineEmits(['control'])
const {data,busy,error,write,refresh}=useSalesFlow('quote',()=>({id:props.quote.quotation_id,v:props.quote.version}))
const shareId=ref(''),link=ref(''),dialog=ref(false),events=ref(false),recipient=ref(''),sending=ref(false)
defineExpose({ openEvents:()=>{events.value=true}, refresh })
watch(data,v=>emit('control',v))
const key=()=>({id:props.quote.quotation_id,version:props.quote.version})
function open(){
 recipient.value=props.quote.customer_current?.contact_name||props.quote.customer_snapshot?.customer_name||''
 link.value='';dialog.value=true
}
const linkField=ref(null),copying=ref(false)
async function copyLink(){
 if(copying.value||!link.value)return
 copying.value=true
 const text=link.value,payload={...key(),share:shareId.value}
 let copied=false
 try{
   if(window.isSecureContext&&navigator.clipboard?.writeText){
     try{await navigator.clipboard.writeText(text);copied=true}catch{/* Try the selected text below. */}
   }
   if(!copied){
     const area=linkField.value?.textarea
     if(area&&area.value===text){
       area.focus();area.select()
       try{copied=document.execCommand('copy')===true}catch{/* Leave selected for manual copy. */}
     }
   }
   ElMessage[copied?'success':'warning'](copied?'链接已复制，请通过可信渠道发给客户':'链接已生成，请手动复制文本框中的链接')
   await postSales('delivery',{...payload,copied}).catch(()=>ElMessage.warning('复制结果未能记录，链接仍可用'))
 }finally{copying.value=false;refresh()}
}
async function send(){
 if(sending.value)return
 sending.value=true
 try{
   const payload=key()
   const result=await postSales('send',{...payload,recipient:recipient.value})
   shareId.value=result.share
   link.value=location.origin+location.pathname+'#/quotation-receipt?token='+result.token
   await nextTick()
   await copyLink()
 }catch(e){ElMessage.error(errorText(e))}
 finally{sending.value=false;refresh()}
}
async function approve(){
 const result=await ElMessageBox.prompt('请确认调价依据并填写审批意见','特价审批',{inputPattern:/\S/,inputErrorMessage:'请填写审批意见'}).catch(()=>null)
 if(result)await write('approve',{...key(),reason:result.value},'审批已记录')
}
async function markSent(){
 const result=await ElMessageBox.prompt('请在实际发送给客户后填写发送方式，例如微信、邮件。','记录已发送',
  {inputPattern:/\S/,inputErrorMessage:'请填写发送方式',confirmButtonText:'确认已发送',cancelButtonText:'取消'}).catch(()=>null)
 if(result)await write('mark_sent',{...key(),channel:result.value.trim()},'已记录发送报价')
}
</script>
<template>
<div class="delivery-actions">
 <span v-if="error">{{error}} <el-button link @click="refresh">重试</el-button></span>
 <template v-if="data">
 <router-link v-if="data.missing.length" :to="{name:'process.bom'}">第 {{data.missing.join('、')}} 行无可用 BOM{{data.bom_blocked?'，待补齐后转单':''}}</router-link>
 <span v-if="data.credit_code" role="alert">{{data.credit_code==='CREDIT_LIMIT'?'超出客户剩余信用额度':'客户存在逾期应收'}}，请联系财务后再转单</span>
 <span v-if="data.unlinked?.length" role="alert">请为第 {{data.unlinked.join('、')}} 行关联产品档案</span>
 <span v-if="data.risks.length">{{data.pending?(quote.status==='草稿'?'特价或折扣超限，提交后需审批':'待特价审批'):'特价已批准'}} · 第 {{data.risks.join('、')}} 行</span>
 <el-button v-if="isAdmin&&data.pending&&['已报价','已接受'].includes(quote.status)" :disabled="busy" @click="approve">审批通过</el-button>
 <el-button v-if="canWrite&&quote.status==='已报价'" :disabled="data.pending||quote.expired||!!data.unlinked?.length" :title="quote.expired?'报价已过期':data.pending?'需先通过特价审批':''" type="primary" plain @click="open">发送给客户</el-button>
 <el-button v-if="canWrite&&quote.status==='已报价'" :disabled="busy||data.pending||quote.expired||!!data.unlinked?.length" @click="markSent">记录已发送</el-button>
 </template>
</div>
<el-dialog v-model="dialog" width="min(520px,95vw)" append-to-body title="发送给客户" :close-on-click-modal="false" @closed="link=''">
 <template v-if="!link">
 <label>接收方<el-input v-model="recipient" maxlength="200"/></label>
 <p>链接有效至 {{quote.valid_until}}，重新生成会使旧链接失效。持有链接的人可以查看和回复此报价。</p>
 </template>
 <el-input v-else ref="linkField" :model-value="link" readonly type="textarea" aria-label="客户确认链接" @focus="$event.target.select()"/>
 <template #footer><el-button @click="dialog=false">关闭</el-button><el-button v-if="!link" type="primary" :loading="sending" :disabled="!recipient.trim()" @click="send">生成并复制链接</el-button>
 <el-button v-else :loading="copying" @click="copyLink">复制链接</el-button>
 <a v-if="link" :href="endpoint+'?op=pdf&id='+shareId" download>下载 PDF</a></template>
</el-dialog>
<el-drawer v-model="events" append-to-body title="发送与反馈" size="min(480px,96vw)">
 <el-timeline><el-timeline-item v-for="(e,i) in data?.events" :key="i" :timestamp="new Date(e.created_at).toLocaleString()">
 <strong>{{e.action}} · {{e.actor}}</strong> {{e.detail.recipient}} {{e.detail.note}} {{e.detail.reason}} {{e.detail.channel}}
 <p v-for="price in (e.detail.prices||e.detail.changes)" :key="price[0]">第 {{price[0]}} 行 · 建议价 {{price[1]??'未维护'}} → 报价 {{price[2]}} · 折扣 {{price[3]}}%</p>
 <p v-if="e.detail.pdf_hash"><a :href="endpoint+'?op=pdf&id='+e.detail.share" download>下载 PDF · {{e.detail.pdf_hash.slice(0,12)}}</a></p>
 <router-link v-if="e.detail.order_id" :to="{name:'sales.orders',query:{order:e.detail.order_id}}">{{e.detail.order_id}}</router-link>
 </el-timeline-item></el-timeline>
</el-drawer>
</template>
<style scoped>
.delivery-actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap;color:var(--muted);margin-block:8px}
a{color:var(--el-color-primary)}p{line-height:1.65;margin-block:10px}
</style>
