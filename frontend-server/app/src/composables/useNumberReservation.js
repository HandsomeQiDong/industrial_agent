import {onMounted,onBeforeUnmount,provide,ref} from 'vue'
import axios from 'axios'
import {ElMessage,ElMessageBox} from 'element-plus'

// One reservation per editor/draft. Rendering waits for the definitive server number.
export function useNumberReservation(kind,existing,close,config={}){
  const ready=ref(Boolean(existing)),number=ref('')
  let reservation=null,prior=null,stopped=false,discardPrior=()=>{}
  const request=new AbortController()
  provide('reserved-number',number)
  onBeforeUnmount(()=>{stopped=true;request.abort()})
  async function prepare(){
    if(existing)return
    try{
      const {data}=await axios.post('/api/number-reservations',{kind,...(prior?{token:prior.token}:{})},{...config,signal:request.signal,timeout:15000})
      if(stopped)return
      if(!data?.number||!data?.token)throw Error('编号接口响应无效')
      reservation=data;number.value=data.number;ready.value=true
    }catch(cause){
      if(stopped)return
      if(prior&&cause.response?.status===409){
        try{await ElMessageBox.confirm('该草稿编号无效或已经使用，请先核对是否已保存成功。清除本地草稿后才能重新新增。','核对草稿编号',{confirmButtonText:'清除草稿并重新新增',cancelButtonText:'保留草稿',type:'warning'});if(stopped)return;discardPrior();prior=null;await prepare();return}catch{/* Keep the original draft unless explicitly discarded. */}
      }else ElMessage.error(cause.response?.data?.error||'编号获取失败，请重新点击新增重试')
      close()
    }
  }
  onMounted(prepare)
  return {ready,number,attachDraft(value,discard){if(!existing&&value?.token){prior=value;discardPrior=discard||discardPrior}},snapshot:()=>reservation,
    client(base){return new Proxy(base,{get(target,key){
      if(key==='post')return (url,body,config={})=>{
        if(!existing&&!reservation)return Promise.reject(Error('正式编号尚未取得'))
        return target.post(url,body,!existing?{...config,headers:{...config.headers,'X-Number-Reservation':reservation.token}}:config)
      }
      return typeof target[key]==='function'?target[key].bind(target):target[key]
    }})}
  }
}
