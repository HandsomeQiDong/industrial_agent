import axios from 'axios'
import { brand } from '../config/platform.js'
let fetchedAt=0, inFlight
export function applyBranding(data){Object.assign(brand,{company:data.company_name,shortName:data.short_name,platform:data.platform_name,logoUrl:data.logo_url,logoFailed:false});fetchedAt=Date.now()}
export function loadBranding(){
  if(inFlight)return inFlight
  if(Date.now()-fetchedAt<30000)return Promise.resolve()
  inFlight=axios.get('/api/branding',{timeout:8000}).then(({data})=>applyBranding(data)).catch(()=>{/* Existing platform identity remains usable if the API is unavailable. */}).finally(()=>{inFlight=null})
  return inFlight
}
