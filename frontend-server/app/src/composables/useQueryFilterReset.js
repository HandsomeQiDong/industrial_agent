import { computed, provide, toValue } from 'vue'
import { useRoute, useRouter } from 'vue-router'

export const filterContext=Symbol('workspace-filters')
const labels={keyword:'搜索',category:'分类',industry:'行业',contact:'联系人',owner:'负责人',order:'订单',customer:'客户',
  date_from:'报价起日',date_to:'报价止日',start_from:'开始日期自',start_to:'开始日期至',plan:'计划',mine:'仅我的',todo:'仅待办',
  status:'状态',kind:'类型',rack:'货架',active:'启用状态',item:'物料',batch:'批次',product_category:'产品分类',role:'角色',location:'位置',department:'责任部门',criticality:'关键等级',view:'视图'}
const aliases={active:{1:'启用',0:'停用'},role:{admin:'管理员',operator:'业务操作员',viewer:'只读用户'},view:{critical:'关键设备',inactive:'停用设备',mine:'我的设备'}}
function describe(key,value){
  if(key.endsWith('_empty'))return '未填写'
  if(typeof value==='boolean')return value?'是':'否'
  if(/^[a-f0-9-]{36}$/i.test(value))return '已指定'
  return aliases[key]?.[value]||value
}

// Reset a page's filter query in one navigation. Selection and unrelated view
// parameters survive; useRegister observes the changed filters and loads page 1.
export function useQueryFilterReset(filters, defaults = {}, customTags) {
  const route = useRoute(), router = useRouter()
  const filtersActive = computed(() => Object.entries(filters).some(([key,value]) =>
    toValue(value) !== (key in defaults ? toValue(defaults[key]) : '')))
  const categoryLabel=()=>({customers:'客户阶段',salesOrders:'订单状态',quotations:'报价状态',boms:'BOM 状态',productionPlans:'计划状态',workOrders:'工单状态',inventory:'库存属性',events:'事件分类',records:'状态'}[route.meta.view]||'分类')
  const tags=computed(()=>customTags?toValue(customTags):Object.entries(filters)
    .filter(([key,value])=>toValue(value)!==(key in defaults?toValue(defaults[key]):''))
    .map(([key,value])=>[key,key==='category'?categoryLabel():labels[key.replace(/_empty$/,'')]||key,describe(key,toValue(value))]))
  function clear(key){
    const query={...route.query}
    delete query[key]
    delete query.page
    return router.replace({query})
  }
  provide(filterContext,{tags,clear})
  function resetFilters() {
    const query = { ...route.query }
    for (const key of Object.keys(filters)) delete query[key]
    delete query.page
    return router.replace({ query })
  }
  return { filtersActive, resetFilters }
}
