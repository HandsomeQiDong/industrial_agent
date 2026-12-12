import { reactive, ref, watch } from 'vue'
import axios from 'axios'

const defaults = () => ({theme:'light',compact_nav:null,agent_width:560,home_page:'overview.cockpit',nav_expanded:null})
export const preferences = reactive(defaults())
export const preferenceOwner = ref('')
export const preferenceState = reactive({status:'idle',error:'',version:'0',source:'default',storage:true})
export const homePages = ref([])
let generation=0, timer, suspended=false, baseline=defaults(), inFlight=false, pending=false, controller
const clone = value => JSON.parse(JSON.stringify(value))
const same = (a,b) => JSON.stringify(a)===JSON.stringify(b)
function validCache(value){return value&&['light','dark'].includes(value.theme)&&[null,true,false].includes(value.compact_nav)&&Number.isInteger(value.agent_width)&&value.agent_width>=360&&value.agent_width<=840&&typeof value.home_page==='string'&&(value.nav_expanded===null||(Array.isArray(value.nav_expanded)&&value.nav_expanded.length<=13&&value.nav_expanded.every(key=>'overview sales planning production procurement inventory quality process equipment events algorithms agent system'.split(' ').includes(key))))}
function changes() {return Object.fromEntries(Object.keys(defaults()).filter(key=>!same(preferences[key],baseline[key])).map(key=>[key,clone(preferences[key])]))}
function assign(value){suspended=true;Object.assign(preferences,defaults(),value);suspended=false}
function cache(){if(!preferenceOwner.value)return;try{localStorage.setItem('industrial.preferences.'+preferenceOwner.value,JSON.stringify({preferences:clone(preferences),baseline,version:preferenceState.version,conflict:preferenceState.status==='conflict'}));preferenceState.storage=true}catch{preferenceState.storage=false}}
export function resetPreferences(){cache();generation++;clearTimeout(timer);controller?.abort();preferenceOwner.value='';baseline=defaults();assign(defaults());homePages.value=[];pending=false;inFlight=false;Object.assign(preferenceState,{status:'idle',error:'',version:'0',source:'default'})}
function cloud(data){baseline=clone(data.preferences);preferenceState.version=data.version;preferenceState.source=data.source;homePages.value=data.home_pages;assign(data.preferences);preferenceState.status='saved';preferenceState.error='';cache()}
export async function hydratePreferences(user){
  resetPreferences();preferenceOwner.value=user.user_id
  if(user.must_change_password)return
  const epoch=generation;let saved
  try{saved=JSON.parse(localStorage.getItem('industrial.preferences.'+user.user_id));if(!validCache(saved?.preferences)||!validCache(saved?.baseline))saved=null;if(saved)assign(saved.preferences)}catch{preferenceState.storage=false}
  preferenceState.status='loading';controller=new AbortController()
  try{
    const {data}=await axios.get('/api/preferences',{signal:controller.signal,timeout:8000});if(epoch!==generation)return
    cloud(data)
    if(saved?.baseline&&!same(saved.preferences,saved.baseline)){
      assign(saved.preferences)
      if(saved.conflict||saved.version!==data.version){preferenceState.status='conflict';preferenceState.error='本机有未同步的偏好，云端也已变化，请选择保留哪一份。'}else{preferenceState.status='pending';timer=setTimeout(savePreferences,800)}
      cache()
    }
  }catch(error){if(epoch!==generation)return;baseline=saved?.baseline||defaults();preferenceState.version=saved?.version||'0';preferenceState.status='error';preferenceState.error='云端偏好暂不可用，当前使用本机设置；恢复连接后请重试。'}
}
export async function savePreferences(){
  clearTimeout(timer)
  if(!preferenceOwner.value||['loading','conflict','error'].includes(preferenceState.status))return
  if(inFlight){pending=true;return}
  const patch=changes();if(!Object.keys(patch).length){preferenceState.status='saved';cache();return}
  const epoch=generation,sent=clone(preferences);inFlight=true;pending=false;preferenceState.status='saving';controller=new AbortController()
  try{
    const {data}=await axios.patch('/api/preferences',{version:preferenceState.version,changes:patch},{signal:controller.signal,timeout:8000})
    if(epoch!==generation)return
    baseline=clone(data.preferences);preferenceState.version=data.version;preferenceState.source=data.source;homePages.value=data.home_pages
    // Changes made while the request was in flight remain pending.
    if(same(preferences,sent))assign(data.preferences)
    preferenceState.status=Object.keys(changes()).length?'pending':'saved';preferenceState.error='';cache()
  }catch(error){if(epoch!==generation)return;preferenceState.status=error.response?.status===409?'conflict':'error';preferenceState.error=error.response?.data?.error||'同步失败，偏好已尽量保存在本机，请恢复连接后重试。';cache()}
  finally{if(epoch===generation){inFlight=false;if(preferenceState.status==='pending'||pending){pending=false;if(!['error','conflict'].includes(preferenceState.status))timer=setTimeout(savePreferences,800)}}}
}
// Conflict resolution is explicit. Always fetch a fresh version before overwriting.
export async function resolvePreferences(keepLocal){
  if(!preferenceOwner.value||inFlight)return
  const epoch=generation,local=clone(preferences),previousStatus=preferenceState.status,previousVersion=preferenceState.version;preferenceState.status='loading';controller=new AbortController()
  try{const {data}=await axios.get('/api/preferences',{signal:controller.signal,timeout:8000});if(epoch!==generation)return;cloud(data);if(keepLocal){assign(local);if(previousStatus!=='conflict'&&previousVersion!==data.version){preferenceState.status='conflict';preferenceState.error='离线期间其他设备也修改了偏好，请选择采用云端或明确保留本机。';cache();return}preferenceState.status='pending';cache();await savePreferences()}}
  catch(error){if(epoch!==generation)return;preferenceState.status='error';preferenceState.error=error.response?.data?.error||'仍无法读取云端偏好，请稍后重试。'}
}
watch(preferences,()=>{
  if(suspended||!preferenceOwner.value)return
  cache();if(['loading','error','conflict'].includes(preferenceState.status))return
  preferenceState.status='pending';clearTimeout(timer);timer=setTimeout(savePreferences,800)
},{deep:true,flush:'sync'})
watch(()=>preferences.theme,value=>document.documentElement.classList.toggle('dark',value==='dark'),{immediate:true})
window.addEventListener('beforeunload',cache)
