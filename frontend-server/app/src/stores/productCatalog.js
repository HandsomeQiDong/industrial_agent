import { ref } from 'vue'
import axios from 'axios'
export const productOptions=ref({categories:[],types:[],category_records:[],templates:[],processes:[],scopes:{}})
let pending,loadedAt=0
export async function loadProductOptions(force=false){
 if(pending)return pending
 if(!force&&loadedAt && Date.now()-loadedAt<60000)return productOptions.value
 pending=axios.get('/api/products/options',{timeout:10000}).then(({data})=>{if(!Array.isArray(data.categories)||!Array.isArray(data.types))throw Error('产品选项读取失败');productOptions.value=data;loadedAt=Date.now();return data}).finally(()=>pending=null)
 return pending
}
export function categoryLabel(category){
 if(category.path)return category.path
 const parts=[category.name],seen=new Set([category.category_id]);let parent=category.parent_id
 while(parent&&!seen.has(parent)){seen.add(parent);const row=productOptions.value.category_records.find(c=>c.category_id===parent);if(!row)break;parts.unshift(row.name);parent=row.parent_id}
 return parts.join(' / ')
}
export function productSpecification(product){return (product.attribute_schema||[]).filter(f=>f.identity).map(f=>product.attributes?.[f.key]).filter(v=>v!==undefined&&v!==null&&v!=='').map(v=>typeof v==='boolean'?(v?'是':'否'):v).join(' / ')}
