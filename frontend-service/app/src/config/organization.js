export const capabilities={'production.release':'生产下达','quality.release':'检验放行','inventory.post':'库存过账','purchase.confirm':'采购确认','cost.confirm':'成本确认','responsibility.edit':'责任分配'}
export const scopes=['本组织','本组织及下级','本人负责','全公司']
export const organizationTabs={units:'组织目录',employees:'人员档案',positions:'岗位与授权',memberships:'任职与兼岗',centers:'成本中心',resources:'资源归属'}
const f=(key,label,type='text',source,required=false)=>({key,label,type,source,required})
export const organizationForms={
 units:{key:'unit_id',name:'组织',fields:[f('name','组织名称','text',null,true),f('kind','组织类型','choice',['公司','部门','车间','班组'],true),f('parent_id','上级组织','select','units'),f('leader_id','负责人','select','employees'),f('sort_order','显示顺序','number'),f('active','启用','boolean')]},
 employees:{key:'employee_id',name:'员工',fields:[f('name','姓名','text',null,true),f('unit_id','主部门','select','units',true),f('user_id','关联登录账号（可选）','select','users'),f('employment','任职状态','choice',['在职','离职'],true),f('joined_date','入职日期','date',null,true),f('left_date','离职日期','date'),f('phone','联系电话')]},
 positions:{key:'position_id',name:'岗位',fields:[f('name','岗位名称','text',null,true),f('active','启用','boolean')]},
 memberships:{key:'membership_id',name:'任职',fields:[f('employee_id','员工','select','employees',true),f('unit_id','任职组织','select','units',true),f('position_id','岗位','select','positions',true),f('starts_on','任职开始','date',null,true),f('ends_on','任职结束','date'),f('active','任职有效','boolean')]},
 centers:{key:'center_id',name:'成本中心',fields:[f('code','成本中心编码','text',null,true),f('name','成本中心名称','text',null,true),f('unit_id','归属组织','select','units',true),f('active','启用','boolean')]},
 resources:{key:'link_id',name:'资源归属',fields:[f('resource_kind','资源类型','choice',['生产位置','货架','设备'],true),f('resource_id','关联资源','select','resource_options',true),f('unit_id','责任组织','select','units',true),f('owner_id','保管人','select','employees'),f('center_id','成本中心','select','centers'),f('active','归属有效','boolean')]}
}
export function organizationTree(units){
 const children=new Map(),items=units.map(u=>({...u,children:[]}))
 for(const u of items)children.set(u.unit_id,u)
 const roots=[]
 for(const u of items){const p=children.get(u.parent_id);if(p)p.children.push(u);else roots.push(u)}
 return roots
}
