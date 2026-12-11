export const customerStatuses = ['潜在客户', '合作客户', '暂停合作', '流失客户']
export const customerGroups = [
  { title: '客户资料', fields: [
    { key: 'customer_code', label: '客户编号', required: true, max: 50 },
    { key: 'customer_name', label: '客户全称', required: true, max: 200 },
    { key: 'short_name', label: '客户简称', max: 100 },
    { key: 'tax_id', label: '统一社会信用代码 / 税号', max: 50 },
    { key: 'status', label: '客户阶段', type: 'status' },
    { key: 'industry', label: '所属行业', max: 100 },
    { key: 'source', label: '客户来源', max: 100 },
    { key: 'owner_name', label: '销售负责人', max: 100 },
  ] },
  { title: '主要联系人', fields: [
    { key: 'contact_name', label: '联系人姓名', max: 100 },
    { key: 'contact_title', label: '联系人职务', max: 100 },
    { key: 'phone', label: '联系电话', type: 'tel', max: 50 },
    { key: 'email', label: '电子邮箱', type: 'email', max: 254 },
    { key: 'website', label: '企业网站', max: 500 },
  ] },
  { title: '地址信息', fields: [
    { key: 'country', label: '国家 / 地区', max: 100 },
    { key: 'province', label: '省 / 州', max: 100 },
    { key: 'city', label: '城市', max: 100 },
    { key: 'postal_code', label: '邮政编码', max: 20 },
    { key: 'address', label: '详细地址', type: 'textarea' },
    { key: 'billing_address', label: '账单地址', type: 'textarea' },
    { key: 'shipping_address', label: '收货地址', type: 'textarea' },
  ] },
  { title: '商务信息', fields: [
    { key: 'payment_terms', label: '付款条件', max: 100 },
    { key: 'credit_limit', label: '信用额度（元）', type: 'money' },
    { key: 'annual_revenue', label: '年营业收入（元）', type: 'money' },
    { key: 'employee_count', label: '员工人数', type: 'number' },
    { key: 'remark', label: '备注', type: 'textarea' },
  ] },
]
