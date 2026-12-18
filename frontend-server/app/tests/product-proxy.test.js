import test from 'node:test'
import assert from 'node:assert/strict'
import configure from '../vite.config.js'

const config=configure({mode:'test'})
function matchProxy(proxy,url){
  const key=Object.keys(proxy).find(key=>key.startsWith('^')?new RegExp(key).test(url):url.startsWith(key))
  return proxy[key]
}

test('product duplicate checks and bulk operations reach the business backend in dev and preview',()=>{
  for(const proxy of [config.server.proxy,config.preview.proxy]){
    const productBackend=matchProxy(proxy,'/api/products').target
    for(const action of ['check','edit','import']){
      const route=matchProxy(proxy,'/api/products/batch?action='+action)
      assert.equal(route.target,productBackend)
      assert.equal(route.bypass,undefined,'product operations must not fall through to the professional service')
    }
    assert.equal(matchProxy(proxy,'/api/products/template-preview?processes=casting').target,productBackend)
    assert.equal(matchProxy(proxy,'/api/products/batch-extra').bypass,matchProxy(proxy,'/api').bypass)
  }
})
