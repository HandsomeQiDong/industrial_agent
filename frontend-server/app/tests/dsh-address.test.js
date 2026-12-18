import test from 'node:test'
import assert from 'node:assert/strict'
import {normalizeDshAddress,resolveDshAddress} from '../src/config/dshAddress.js'

test('unconfigured public platform uses the same public host, never visitor loopback',()=>{
  const result=resolveDshAddress(null,'','http://47.102.49.127:5173/#/overview/cockpit')
  assert.equal(result.url,'http://47.102.49.127:3080/')
  assert.equal(result.source,'当前访问主机')
  assert.equal(result.error,'')
  assert.equal(resolveDshAddress(null,'','http://[::1]:5173/').url,'http://[::1]:3080/')
})
test('saved configuration takes precedence over environment and automatic address',()=>{
  assert.equal(resolveDshAddress('https://ai.example.com/dsh/','http://127.0.0.1:3080/','https://platform.example.com/').url,'https://ai.example.com/dsh/')
  assert.equal(resolveDshAddress(null,'http://localhost:3080/','http://47.102.49.127:5173/').source,'部署环境')
  assert.equal(resolveDshAddress(null,'http://localhost:3080/','http://47.102.49.127:5173/').loopback,true)
})
test('invalid schemes and embedded credentials never become iframe targets',()=>{
  for(const value of ['javascript:alert(1)','//example.com/','file:///tmp','https://user:pass@example.com/','https://example.com/?token=secret','https://example.com/#token','http://example.com:0/','http://bad host/','http:\\example.com/'])assert.throws(()=>normalizeDshAddress(value))
  assert.equal(resolveDshAddress('javascript:alert(1)','','http://localhost/').url,'')
  assert.equal(normalizeDshAddress('HTTP://EXAMPLE.COM:3080'),'http://example.com:3080/')
})
test('HTTPS platform reports mixed content before applying an HTTP address',()=>{
  assert.match(resolveDshAddress('http://ai.example.com/','','https://platform.example.com/').error,/HTTPS/)
})
