import { computed, reactive, ref } from 'vue'
import axios from 'axios'
import { resolveDshAddress } from '../config/dshAddress.js'

export const dshConnection = reactive({ready:false,configured:null,version:'',error:''})
export const activeDshUrl = ref('')
export const desiredDsh = computed(() => resolveDshAddress(dshConnection.configured,import.meta.env.VITE_DSH_WEB_URL,location.href))
export const dshAddressPending = computed(() => dshConnection.ready && activeDshUrl.value !== desiredDsh.value.url)
export const activeDshError = computed(() => activeDshUrl.value ? resolveDshAddress(activeDshUrl.value,'',location.href).error : desiredDsh.value.error)
let epoch=0, request, inFlight, fetchedAt=0

export function resetDshConnection() {
  epoch++;request?.abort();inFlight=null;fetchedAt=0;activeDshUrl.value=''
  Object.assign(dshConnection,{ready:false,configured:null,version:'',error:''})
}
export function stageDshSettings(data) {
  if(dshConnection.version && BigInt(data.version)<BigInt(dshConnection.version))return
  Object.assign(dshConnection,{configured:data.dsh_web_url,version:data.version,error:''})
  // Initial load may choose an address. Later updates wait for explicit application.
  if (!dshConnection.ready) activeDshUrl.value=desiredDsh.value.url
  dshConnection.ready=true;fetchedAt=Date.now()
}
export function applyDshAddress() {
  if (desiredDsh.value.error) throw Error(desiredDsh.value.error)
  activeDshUrl.value=desiredDsh.value.url
}
export async function readDshSettings() {
  if(inFlight)return inFlight
  const current=epoch;request=new AbortController()
  inFlight=axios.get('/api/settings/dsh',{signal:request.signal,timeout:8000}).then(({data})=>{
    if(current===epoch)stageDshSettings(data)
    return data
  }).finally(()=>{if(current===epoch)inFlight=null})
  return inFlight
}
export async function refreshDshConnection() {
  if(Date.now()-fetchedAt<30000)return
  const current=epoch
  try {await readDshSettings()}
  catch(error) {
    if(current!==epoch)return
    dshConnection.error=error.response?.data?.error||'无法读取已保存的DSH配置，暂用部署环境或当前访问主机。'
    if(!dshConnection.ready){activeDshUrl.value=desiredDsh.value.url;dshConnection.ready=true}
  }
}
