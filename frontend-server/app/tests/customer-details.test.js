import test from 'node:test'
import assert from 'node:assert/strict'
import {hasValue,customerAddress,websiteHref,contactHref,openCustomerFromRow} from '../src/utils/customerDetails.js'
test('empty optional fields hide without losing zero',()=>{
 for(const value of [null,undefined,'','   '])assert.equal(hasValue(value),false)
 for(const value of [0,'0',false])assert.equal(hasValue(value),true)
})
test('readable full address does not duplicate administrative regions',()=>{
 assert.equal(customerAddress({country:'中国',province:'浙江省',city:'温州市',address:'浙江省温州市龙湾区永兴街道20号'}),'中国 浙江省温州市龙湾区永兴街道20号')
 assert.equal(customerAddress({province:'浙江省',city:'温州市',address:'永兴街道20号'}),'浙江省 温州市 永兴街道20号')
 assert.equal(customerAddress({}), '')
})
test('only web, phone and email links use their intended protocols',()=>{
 assert.equal(websiteHref('www.example.com'),'https://www.example.com/')
 for(const value of ['javascript:alert(1)','data:text/html,test','https://user:secret@example.com'])assert.equal(websiteHref(value),'')
 assert.equal(contactHref('phone','+86 (577) 1234-5678'),'tel:+8657712345678')
 assert.equal(contactHref('email','a@example.com'),'mailto:a%40example.com')
 assert.equal(contactHref('phone','javascript:alert(1)'), '')
})
test('row activation excludes text selection and embedded controls',()=>{
 const event=(interactive=false)=>({defaultPrevented:false,target:{closest:()=>interactive?{}:null}})
 assert.equal(openCustomerFromRow(event()),true)
 assert.equal(openCustomerFromRow(event(true)),false)
 assert.equal(openCustomerFromRow(event(),'选择的客户名称'),false)
 assert.equal(openCustomerFromRow({...event(),defaultPrevented:true}),false)
})
