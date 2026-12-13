<script setup>
import DataActionButton from './common/DataActionButton.vue'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Bell, ArrowLeft } from '@element-plus/icons-vue'
import axios from 'axios'
import { useRouter } from 'vue-router'
import { useResource } from '../composables/useResource.js'
const router=useRouter(),open=ref(false),category=ref('product'),selected=ref(null),page=ref(1),busy=ref(false),writeError=ref('')
const types={product:'产品更新',system:'系统通知',business:'业务通知'}
const unread=ref({product:0,system:0,business:0})
const summaryError=ref(false)
const totalUnread=computed(()=>Object.values(unread.value).reduce((a,b)=>a+b,0))
let summaryRequest,timer,disposed=false
const {data,loading,error,load}=useResource(async(type,p,signal)=>{
  const result=await axios.get('/api/notifications',{params:{category:type,page:p},signal,timeout:15000})
  if(!Array.isArray(result.data?.items))throw Error('通知响应无效，请检查服务版本')
  unread.value=result.data.unread
  summaryError.value=false
  return result.data
})
function refresh(p=page.value){page.value=p;return load(category.value,p)}
async function summary(){
  if(document.hidden || loading.value || busy.value)return
  summaryRequest?.abort();const request=new AbortController();summaryRequest=request
  try{const response=await axios.get('/api/notifications',{params:{summary:1},signal:request.signal,timeout:15000});if(!disposed&&!request.signal.aborted&&response.data.unread){unread.value=response.data.unread;summaryError.value=false}}
  catch{if(!disposed&&!request.signal.aborted)summaryError.value=true}
}
watch(open,value=>{if(value){summaryRequest?.abort();selected.value=null;writeError.value='';refresh(1)}})
watch(category,()=>{summaryRequest?.abort();selected.value=null;writeError.value='';refresh(1)})
onMounted(()=>{summary();timer=setInterval(summary,60000);window.addEventListener('focus',summary);document.addEventListener('visibilitychange',summary)})
onBeforeUnmount(()=>{disposed=true;clearInterval(timer);summaryRequest?.abort();window.removeEventListener('focus',summary);document.removeEventListener('visibilitychange',summary)})
async function read(row){
  summaryRequest?.abort()
  selected.value=row;writeError.value=''
  if(row.read_at || busy.value)return
  busy.value=true
  try{await axios.post('/api/notifications/read',{notification_id:row.notification_id});row.read_at=new Date().toISOString();unread.value[row.category]=Math.max(0,unread.value[row.category]-1)}
  catch(cause){writeError.value=cause.response?.data?.error || '已读状态保存失败，请重试'}finally{busy.value=false}
}
async function readAll(){
  if(busy.value||loading.value)return
  summaryRequest?.abort();busy.value=true;writeError.value=''
  try{await axios.post('/api/notifications/read',{category:category.value});await refresh()}
  catch(cause){writeError.value=cause.response?.data?.error || '已读状态保存失败，请重试'}finally{busy.value=false}
}
const targets={'sales.orders':'order','sales.quotes':'quote','events.feed':'event','process.bom':'bom','planning.plans':'plan','planning.work-orders':'workOrder'}
async function go(){
  const row=selected.value
  if(!targets[row?.page_name]||!row.record_id)return
  const failure=await router.push({name:row.page_name,query:{[targets[row.page_name]]:row.record_id}})
  if(!failure)open.value=false
}
const time=value=>new Date(value).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false})
</script>
<template>
  <el-popover v-model:visible="open" trigger="click" placement="bottom-end" popper-class="notification-popover" :width="420" :z-index="2400">
    <template #reference><button class="notification-trigger" title="消息通知" :aria-label="totalUnread?'消息通知，有未读消息':'消息通知'" :aria-expanded="open"><el-icon><Bell /></el-icon><span v-if="totalUnread" class="notification-dot" aria-hidden="true" /></button></template>
    <section aria-label="消息通知中心" class="notification-center" @keydown.esc="open=false">
      <div class="notification-heading"><strong>消息通知</strong><span role="status">{{summaryError?'未读状态暂不可用':totalUnread?totalUnread+' 条未读':'暂无未读消息'}}</span><DataActionButton :loading="loading" :disabled="busy" :action="()=>{selected=null;return refresh()}" /></div>
      <el-tabs v-model="category" class="notification-tabs"><el-tab-pane v-for="(label,key) in types" :key="key" :name="key" :label="label+(unread[key]?' '+unread[key]:'')" :disabled="busy" /></el-tabs>
      <el-alert v-if="writeError" :title="writeError" type="error" :closable="false" role="alert"><el-button v-if="selected" size="small" :disabled="busy" @click="read(selected)">重试标记已读</el-button><el-button v-else size="small" :disabled="busy" @click="readAll">重试</el-button></el-alert>
      <article v-if="selected" class="notification-detail">
        <el-button text :icon="ArrowLeft" :disabled="busy" @click="selected=null;writeError=''">返回列表</el-button>
        <h3>{{selected.title}}</h3><time :datetime="selected.published_at">{{time(selected.published_at)}} · {{types[selected.category]}}</time>
        <p class="notification-body">{{selected.body}}</p>
        <el-button v-if="targets[selected.page_name]&&selected.record_id" type="primary" @click="go">打开相关业务</el-button>
        <span v-if="busy" role="status">正在保存已读状态…</span>
      </article>
      <template v-else>
        <div class="notification-actions"><span>{{data?data.total+' 条'+types[category]:types[category]}}</span><el-button text :disabled="!unread[category]||busy||loading||Boolean(error)" :loading="busy" @click="readAll">本类全部已读</el-button></div>
        <div v-if="loading" class="notification-state" role="status">正在读取通知…</div>
        <div v-else-if="error" class="notification-state" role="alert"><p>{{error}}</p><el-button @click="refresh()">重新加载</el-button></div>
        <template v-else-if="data">
          <ul v-if="data.items.length" class="notification-list"><li v-for="row in data.items" :key="row.notification_id"><button class="notification-row" :class="{'is-unread':!row.read_at}" :aria-label="row.title+(!row.read_at?'，未读':'，已读')" @click="read(row)"><span class="notification-row-title">{{row.title}}<i v-if="!row.read_at" aria-hidden="true" /></span><time :datetime="row.published_at">{{time(row.published_at)}}</time><span class="notification-preview">{{row.body}}</span></button></li></ul>
          <div v-else class="notification-state"><strong>暂无{{types[category]}}</strong><p>新的{{types[category]}}将在这里显示。</p></div>
          <el-pagination v-if="data.total>20" :current-page="data.page" :total="data.total" :page-size="20" layout="prev,pager,next" :disabled="busy" @current-change="refresh" />
        </template>
      </template>
    </section>
  </el-popover>
</template>
<style scoped>
.notification-trigger{position:relative}.notification-dot{position:absolute;width:7px;height:7px;border-radius:50%;background:var(--danger);top:5px;right:5px;box-shadow:0 0 0 2px var(--surface)}
:global(.notification-popover.el-popover){width:min(420px,calc(100vw - 24px))!important;padding:0;max-height:calc(100dvh - 90px);overflow:auto;color:var(--text);scrollbar-width:thin}
.notification-heading{display:flex;align-items:center;gap:12px;padding:16px 18px 8px}.notification-heading strong{font-size:15px}.notification-heading span{margin-left:auto;color:var(--muted);font-size:12px}.notification-heading .el-button{padding:6px;margin:0}
.notification-tabs{padding:0 18px}.notification-tabs :deep(.el-tabs__header){margin:0}.notification-tabs :deep(.el-tabs__item){font-size:13px;padding:0 14px}.notification-actions{display:flex;align-items:center;justify-content:space-between;padding:4px 18px;color:var(--muted);font-size:12px}.notification-actions .el-button{font-size:12px}
.notification-list{list-style:none;padding:0;margin:0;max-height:380px;overflow:auto;scrollbar-width:thin}.notification-row{display:block;width:100%;text-align:left;padding:10px 16px;border:0;border-top:1px solid var(--edge);background:var(--surface);color:var(--text);font:inherit}.notification-row:hover{background:var(--soft)}.notification-row.is-unread{background:var(--nav-selected)}.notification-row-title{display:flex;align-items:baseline;gap:8px;font-size:14px;font-weight:600;overflow-wrap:anywhere}.notification-row-title i{flex:none;width:6px;height:6px;border-radius:50%;background:var(--danger)}
.notification-row time,.notification-detail time{display:block;font-size:12px;color:var(--muted);margin-top:6px}.notification-preview{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;color:var(--muted);font-size:13px;line-height:1.6;margin-top:8px}.notification-detail{padding:12px 18px 20px}.notification-detail>.el-button:first-child{padding-left:0}.notification-detail h3{font-size:16px;line-height:1.6;margin:10px 0 0;overflow-wrap:anywhere}.notification-body{white-space:pre-wrap;overflow-wrap:anywhere;font-size:14px;line-height:1.8;margin:18px 0 20px}.notification-state{text-align:center;padding:36px 20px;color:var(--muted);font-size:13px}.notification-state p{margin:8px 0}.el-pagination{padding:12px;justify-content:center}
</style>
