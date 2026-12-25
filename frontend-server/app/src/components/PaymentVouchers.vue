<script setup>
import { computed, onScopeDispose, ref, watch } from 'vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { canFinance, canSell } from '../stores/auth.js'
import { useResource } from '../composables/useResource.js'

const props = defineProps({ orderId:{type:String,required:true} })
const allowed = computed(() => canSell.value || canFinance.value)
const files = useResource(async (orderId,signal) => (await axios.get('/api/sales-orders/vouchers', {
  params:{order_id:orderId}, signal, timeout:15000
})).data)
watch(() => [props.orderId,allowed.value], ([id,ok]) => {
  if (id && ok) files.load(id)
  else files.reset()
}, {immediate:true})
const input = ref(null), busy = ref(false), previewBusy = ref(''), previewUrl = ref(''), previewType = ref(''), previewName = ref(''), previewId = ref('')
const deletingId = ref('')
let uploadRequest = null, previewRequest = null, deleteRequest = null, reader = null
const previewOpen = ref(false)
function closePreview(){
  if(previewUrl.value) URL.revokeObjectURL(previewUrl.value)
  previewUrl.value='';previewType.value='';previewName.value='';previewId.value=''
}
onScopeDispose(()=>{uploadRequest?.abort();previewRequest?.abort();deleteRequest?.abort();reader?.abort();closePreview()})
function readFile(file){
  return new Promise((resolve,reject)=>{
    reader=new FileReader()
    reader.onload=()=>resolve(String(reader.result).split(',',2)[1])
    reader.onerror=()=>reject(new Error('无法读取文件，请重新选择'))
    reader.onabort=()=>reject(new Error('文件读取已取消'))
    reader.readAsDataURL(file)
  })
}
async function upload(event){
  const file=event.target.files?.[0]
  event.target.value=''
  if(!file || busy.value || !allowed.value)return
  if(!file.size || file.size>5*1024*1024){ElMessage.error('请选择不超过 5 MB 的非空文件');return}
  if(!/\.(pdf|png|jpe?g)$/i.test(file.name)){ElMessage.error('请选择 PDF、PNG 或 JPG 文件');return}
  busy.value=true
  const controller=new AbortController();uploadRequest=controller
  try {
    const content=await readFile(file)
    if(controller.signal.aborted)return
    await axios.post('/api/sales-orders/vouchers',{order_id:props.orderId,file_name:file.name,content},
      {signal:controller.signal,timeout:30000})
    ElMessage.success('付款凭证已上传')
    await files.load(props.orderId)
  } catch(cause) {
    if(!controller.signal.aborted){
      ElMessage.error(cause.response?.data?.error || (cause.isAxiosError?'上传结果未确认，请先检查列表后再重试':cause.message||'上传失败'))
      if(cause.isAxiosError && !cause.response)await files.load(props.orderId)
    }
  } finally {if(uploadRequest===controller)uploadRequest=null;reader=null;busy.value=false}
}
async function preview(file){
  if(previewBusy.value)return
  previewBusy.value=file.id
  const controller=new AbortController();previewRequest=controller
  try {
    const response=await axios.get('/api/sales-orders/vouchers/file',{params:{id:file.id},responseType:'blob',signal:controller.signal,timeout:30000})
    if(controller.signal.aborted)return
    closePreview()
    previewType.value=file.file_type;previewName.value=file.file_name;previewId.value=file.id
    previewUrl.value=URL.createObjectURL(response.data);previewOpen.value=true
  } catch(cause) {
    if(!controller.signal.aborted)ElMessage.error('预览失败，请重试或下载查看')
  } finally {if(previewRequest===controller)previewRequest=null;previewBusy.value=''}
}
async function remove(file){
  if(deletingId.value || !allowed.value)return
  const orderId=props.orderId
  try {
    await ElMessageBox.confirm(`确定删除“${file.file_name}”吗？删除后将不再显示，删除记录会保留。`, '删除付款凭证', {
      type:'warning', confirmButtonText:'删除', cancelButtonText:'取消', confirmButtonClass:'el-button--danger'
    })
  } catch { return }
  if(deletingId.value || !allowed.value || orderId!==props.orderId)return
  deletingId.value=file.id
  const controller=new AbortController();deleteRequest=controller
  try {
    await axios.delete('/api/sales-orders/vouchers/file',{params:{id:file.id},signal:controller.signal,timeout:15000})
    if(controller.signal.aborted)return
    if(previewId.value===file.id){previewOpen.value=false;closePreview()}
    ElMessage.success('付款凭证已删除')
    if(orderId===props.orderId)await files.load(orderId)
  } catch(cause) {
    if(!controller.signal.aborted){
      ElMessage.error(cause.response?.data?.error || '删除结果未确认，请刷新列表后重试')
      if(orderId===props.orderId)await files.load(orderId)
    }
  } finally {if(deleteRequest===controller)deleteRequest=null;deletingId.value=''}
}
function formatTime(value){
  const date=new Date(value)
  return Number.isNaN(date.getTime())?'时间未知':new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}).format(date)
}
</script>
<template>
  <div class="voucher-heading"><h4>付款凭证</h4>
    <input ref="input" type="file" accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg" class="voucher-input" aria-label="选择付款凭证" @change="upload" />
  </div>
  <p v-if="!allowed" class="voucher-muted">当前账号无权查看付款凭证</p>
  <template v-else>
    <p class="voucher-muted">支持 PDF、PNG、JPG，单个文件不超过 5 MB。上传凭证不代表已确认收款。</p>
    <p v-if="files.loading.value" class="voucher-muted" role="status">正在读取付款凭证…</p>
    <p v-else-if="files.error.value" role="alert">{{files.error.value}} <el-button link type="primary" @click="files.load(orderId)">重试</el-button></p>
    <p v-else-if="!files.data.value?.items?.length" class="voucher-muted">暂无付款凭证</p>
    <ul v-else class="voucher-list">
      <li v-for="file in files.data.value.items" :key="file.id">
        <div class="voucher-info">
          <div class="voucher-name">{{file.file_name}}</div>
          <div class="voucher-muted">{{formatTime(file.uploaded_at)}} · {{file.uploaded_by}} · {{(file.size/1024).toFixed(1)}} KB</div>
        </div>
        <div class="voucher-actions"><el-button plain size="small" type="primary" :loading="previewBusy===file.id" @click="preview(file)">查看</el-button>
          <el-button tag="a" plain size="small" type="primary" :href="'/api/sales-orders/vouchers/file?id='+encodeURIComponent(file.id)" download>下载</el-button>
          <el-button plain size="small" type="primary" :loading="deletingId===file.id" :disabled="!!deletingId && deletingId!==file.id" @click="remove(file)">删除</el-button></div>
      </li>
    </ul>
    <button type="button" class="voucher-upload-row" :disabled="busy" @click="input?.click()">
      <span aria-hidden="true">＋</span>{{busy ? '上传中…' : '上传凭证'}}
    </button>
  </template>
  <el-dialog v-model="previewOpen" :title="previewName" append-to-body width="min(900px,95vw)" @closed="closePreview">
    <div class="voucher-preview"><img v-if="previewType.startsWith('image/')" :src="previewUrl" :alt="previewName" />
      <iframe v-else-if="previewType==='application/pdf'" :src="previewUrl" sandbox :title="previewName"></iframe></div>
    <template #footer><a v-if="previewId" :href="'/api/sales-orders/vouchers/file?id='+encodeURIComponent(previewId)" download>下载原文件</a> <el-button @click="previewOpen=false">关闭</el-button></template>
  </el-dialog>
</template>
<style scoped>
.voucher-heading {display:flex;align-items:center;justify-content:space-between;gap:8px}.voucher-heading h4{margin:0;font-size:14px}.voucher-input{display:none}.voucher-muted{color:var(--muted);font-size:12px;line-height:1.6;overflow-wrap:anywhere}.voucher-list{padding:0;margin:0;list-style:none}.voucher-list li{padding:10px 0;border-top:1px solid var(--edge)}.voucher-name{overflow-wrap:anywhere}.voucher-actions{display:flex;align-items:center;gap:8px}.voucher-preview{text-align:center}.voucher-preview img{max-width:100%;max-height:70vh;object-fit:contain}.voucher-preview iframe{border:0;width:100%;height:70vh}
.voucher-list li{display:flex;align-items:center;flex-wrap:wrap;gap:8px 16px}.voucher-info{flex:1 1 180px;min-width:0}.voucher-actions{flex:none;margin-left:auto}.voucher-actions :deep(.el-button + .el-button){margin-left:0}
.voucher-upload-row{display:flex;align-items:center;justify-content:center;gap:var(--s2);width:100%;min-height:40px;padding:var(--s2);border:0;background:var(--nav-selected);color:var(--accent);font:inherit;cursor:pointer}
.voucher-upload-row:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}.voucher-upload-row:disabled{cursor:not-allowed;color:var(--el-disabled-text-color)}
@media (pointer:coarse){.voucher-upload-row{min-height:44px}}
</style>
