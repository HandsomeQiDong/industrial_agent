import { ref } from 'vue'
import axios from 'axios'
export const productOptions=ref({categories:[],types:[]})
let pending,loadedAt=0
export async function loadProductOptions(){
 if(pending)return pending
 if(loadedAt && Date.now()-loadedAt<60000)return productOptions.value
 pending=axios.get('/api/products/options',{timeout:10000}).then(({data})=>{if(!Array.isArray(data.categories)||!Array.isArray(data.types))throw Error('产品选项读取失败');productOptions.value=data;loadedAt=Date.now();return data}).finally(()=>pending=null)
 return pending
}
