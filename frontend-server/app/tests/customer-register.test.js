import test from 'node:test'
import assert from 'node:assert/strict'
import axios from 'axios'
import {effectScope,ref,nextTick} from 'vue'
import {useRegister} from '../src/composables/useRegister.js'
import {useResource} from '../src/composables/useResource.js'
const flush=async()=>{await nextTick();await new Promise(setImmediate)}
test('URL paging survives record selection and resets only after filters change',async()=>{
 const adapter=axios.defaults.adapter,requests=[]
 axios.defaults.adapter=async config=>{
  requests.push({...config.params})
  return {data:{items:[],total:40,page:Math.min(config.params.page,2),page_size:20},status:200,statusText:'OK',headers:{},config}
 }
 const scope=effectScope(),page=ref('2'),selection=ref(''),keyword=ref('客户')
 try{
  const register=scope.run(()=>useRegister('/qa/customers',()=>({keyword:keyword.value}),selection,{page,retainData:true}))
  await flush();assert.equal(requests.at(-1).page,2)
  selection.value='customer-a';await flush();assert.equal(requests.at(-1).page,2)
  assert.equal(page.value,'2')
  keyword.value='新客户';await flush();assert.equal(requests.at(-1).page,1);assert.equal(page.value,'1')
  page.value='2';await flush();assert.equal(register.data.value.page,2)
  await register.refresh(99);assert.equal(page.value,'2');assert.equal(register.data.value.page,2)
 }finally{scope.stop();axios.defaults.adapter=adapter}
})
test('reset aborts stale business data and a late result cannot replace the next customer',async()=>{
 const scope=effectScope(),pending=[]
 try{
  const resource=scope.run(()=>useResource((id,signal)=>new Promise(resolve=>pending.push({id,signal,resolve}))))
  const old=resource.load('customer-a');resource.reset()
  assert.equal(pending[0].signal.aborted,true);assert.equal(resource.data.value,null)
  const next=resource.load('customer-b');pending[1].resolve({customerId:'customer-b'});await next
  pending[0].resolve({customerId:'customer-a'});await old
  assert.equal(resource.data.value.customerId,'customer-b')
 }finally{scope.stop()}
})
