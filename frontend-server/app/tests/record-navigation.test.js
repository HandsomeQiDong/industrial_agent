import test from 'node:test'
import assert from 'node:assert/strict'
import { createSSRApp } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { usePageQuery } from '../src/composables/usePageQuery.js'

async function setup(path) {
  const history = createMemoryHistory()
  const router = createRouter({ history, routes: [{ path:'/list', component:{} }, { path:'/home', component:{} }] })
  const app = createSSRApp({})
  app.use(router)
  await router.push(path)
  const record = app.runWithContext(() => usePageQuery('order', { record:true, clear:['line','tab'] }))
  const keyword = app.runWithContext(() => usePageQuery('keyword'))
  function navigate(action) {
    return new Promise((resolve,reject) => {
      const stop = router.afterEach((to,from,failure) => {
        stop()
        if (failure) reject(failure)
        else resolve(to.fullPath)
      })
      action()
    })
  }
  return {router,history,record,keyword,navigate}
}

test('filters replace the list entry and adjacent records share a single detail entry', async () => {
  const {router,record,keyword,navigate} = await setup('/list?category=open')
  await navigate(()=>{keyword.value='valve'})
  await navigate(()=>{record.value='A'})
  await navigate(()=>{record.value='B'})
  assert.equal(await navigate(()=>router.back()), '/list?category=open&keyword=valve')
  assert.equal(record.value,'')
  assert.equal(await navigate(()=>router.forward()), '/list?category=open&keyword=valve&order=B')
})

test('returning from a direct link clears detail-only parameters without leaving the module', async () => {
  const {router,record,navigate} = await setup('/home')
  await router.push('/list?order=A&line=2&tab=progress&customer=C')
  assert.equal(await navigate(()=>{record.value=''}), '/list?customer=C')
  assert.equal(await navigate(()=>router.back()), '/home')
})

test('return to the matching list history entry allows forward navigation to reopen the detail', async () => {
  const {router,history,record,navigate} = await setup('/list?keyword=shaft')
  await navigate(()=>{record.value='A'})
  // Memory history omits the back URL kept by web and hash history.
  Object.defineProperty(history,'state',{value:{back:'/list?keyword=shaft'}})
  assert.equal(await navigate(()=>{record.value=''}), '/list?keyword=shaft')
  assert.equal(await navigate(()=>router.forward()), '/list?keyword=shaft&order=A')
})
