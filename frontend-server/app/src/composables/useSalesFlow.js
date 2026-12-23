import axios from 'axios'
import {ref,watch} from 'vue'
import {ElMessage} from 'element-plus'

export const endpoint='/api/sales-flow'
export { SALES_STAGES as stages } from '../config/salesStages.js'
export const errorText=e=>e.response?.data?.error||'请求失败，请重试'
export const getSales=async(op,params={},signal)=>(await axios.get(endpoint,{params:{op,...params},signal,timeout:15000})).data
export const postSales=async(op,params)=>(await axios.post(endpoint,{...params,op},{timeout:20000})).data
export function useSalesFlow(op,params,delay=0){
 const data=ref(null),error=ref(''),loading=ref(false),version=ref(0),busy=ref(false)
 function refresh(){version.value++}
 watch([params,version],([query],_,cancel)=>{
   const controller=new AbortController()
   data.value=null;error.value='';loading.value=true
   const timer=setTimeout(async()=>{
     try{
       const result=await getSales(op,query,controller.signal)
       if(!controller.signal.aborted)data.value=result
     }catch(e){if(!controller.signal.aborted)error.value=errorText(e)}
     finally{if(!controller.signal.aborted)loading.value=false}
   },delay)
   cancel(()=>{clearTimeout(timer);controller.abort()})
 },{immediate:true})
 async function write(action,body,message){
   if(busy.value)return
   busy.value=true
   try{
     const result=await postSales(action,body)
     if(message)ElMessage.success(message)
     refresh()
     return result
   }catch(e){ElMessage.error(errorText(e))}
   finally{busy.value=false}
 }
 return {data,error,loading,busy,refresh,write}
}
