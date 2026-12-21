export const states = { DRAFT:'草稿', FINALIZED:'已定稿', VOID:'已作废' }
export const blankLine = () => ({
  product_name:'', model_spec:'', unit:'台', quantity:'1', unit_price:'',
  discount_rate:'0', tax_rate:'13', line_remark:''
})

export function addDays(day, days) {
  if (!day) return ''
  const d = new Date(day+'T00:00:00Z')
  d.setUTCDate(d.getUTCDate()+days)
  return d.toISOString().slice(0,10)
}

function scaled(value, places, label, max) {
  const s = String(value)
  const [whole, fraction=''] = s.split('.')
  if (!/^\d+(?:\.\d+)?$/.test(s) || fraction.length>places || s.length>30)
    throw Error(label+'须为非负数，最多 '+places+' 位小数')
  const result = BigInt(whole+fraction.padEnd(places,'0'))
  if (result>max) throw Error(label+'超出允许范围')
  return result
}
const limit=999999999999999999n
const round = (n,d) => (n+d/2n)/d
const money = cents => (cents/100n)+'.'+String(cents%100n).padStart(2,'0')
const missing = v => v==null || v===''

// Historical lines already contain their rounded amounts. Never reprice them.
export function storedGross(line) {
  if (missing(line.net_amount)||missing(line.tax_amount)) return null
  return money(scaled(line.net_amount,2,'未税金额',limit)+scaled(line.tax_amount,2,'税额',limit))
}

function words(cents) {
  const digits='零壹贰叁肆伍陆柒捌玖'
  const yuan=cents/100n
  let out='', zero=false
  for (let i=3;i>=0;i--) {
    const block=String(yuan/(10000n**BigInt(i))%10000n).padStart(4,'0')
    for (let j=0;j<4;j++) {
      if (block[j]==='0') { zero=!!out; continue }
      out+=(zero?'零':'')+digits[block[j]]+['仟','佰','拾',''][j]
      zero=false
    }
    if (block!=='0000') { out+=['','万','亿','万亿'][i]; zero=false }
  }
  const jiao=cents/10n%10n, fen=cents%10n
  return (out||'零')+'元'+(jiao?digits[jiao]+'角':yuan&&fen?'零':'')+(fen?digits[fen]+'分':jiao?'':'整')
}

export function calculate(doc,final=false) {
  let net=0n,tax=0n
  if (final && !doc.customer_name.trim()) throw Error('定稿前请填写客户名称')
  if (final && !doc.items.length) throw Error('定稿至少需要一条明细')
  const items=doc.items.map((row,index)=>{
    const label='第 '+(index+1)+' 行'
    const q=missing(row.quantity)?null:scaled(row.quantity,4,label+'数量',limit)
    const p=missing(row.unit_price)?null:scaled(row.unit_price,4,label+'未税单价',limit)
    const d=scaled(missing(row.discount_rate)?'0':row.discount_rate,2,label+'折扣率',10000n)
    const t=scaled(row.tax_rate,2,label+'税率',10000n)
    if (q===0n || (final && (!row.product_name.trim() || q===null || p===null)))
      throw Error(label+'请填写产品名称、大于零的数量和未税单价')
    // Keep the full discounted price until rounding the extended amount to cents.
    const n=round((q??0n)*(p??0n)*(10000n-d),10000000000n)
    const a=round(n*t,10000n)
    net+=n
    tax+=a
    return {...row,quantity:q===null?null:row.quantity,unit_price:p===null?null:row.unit_price,
      net_amount:money(n),tax_amount:money(a),gross_amount:money(n+a)}
  })
  const gross=net+tax+scaled(doc.freight_amount,2,'运费 / 其他费用',limit)
  if (gross>limit) throw Error('含税总额超出允许范围')
  return {items,net_total:money(net),tax_total:money(tax),gross_total:money(gross),amount_in_words:words(gross)}
}
