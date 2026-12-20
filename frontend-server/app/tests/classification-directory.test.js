import test from 'node:test'
import assert from 'node:assert/strict'
import {categoryTree,categorySelection,categoryReferences} from '../src/utils/classificationDirectory.js'

const row=(category_id,parent_id=null,extra={})=>({
  category_id,parent_id,product_count:'2',inventory_count:'1',effective_active:true,...extra
})
const records=[row('old',null,{is_legacy:true}),row('off',null,{effective_active:false}),
  row('body','cast'),row('cast'),row('sub','body'),row('other')]

test('分类树保留停用项和嵌套目录，过滤历史占位，不更改原始数据',()=>{
  const roots=categoryTree(records)
  assert.deepEqual(roots.map(c=>c.category_id),['off','cast','other'])
  assert.equal(roots[1].children[0].children[0].category_id,'sub')
  assert.ok(!records[3].children)
})
test('显式分类优先于上次选择，失效时回退至有效根节点，支持未分类与空目录',()=>{
  assert.equal(categorySelection(records,'body','sub'),'body')
  assert.equal(categorySelection(records,'unclassified','body'),'unclassified')
  assert.equal(categorySelection(records,'off','cast'),'off')
  assert.equal(categorySelection(records,'gone','body'),'body')
  assert.equal(categorySelection(records,'old','gone'),'cast')
  assert.equal(categorySelection([],null,null),'')
})
test('停用确认与引用详情共用子树合计，排除同级和上级',()=>{
  assert.deepEqual(categoryReferences(records,records[3]),{products:6,inventory:3})
  assert.deepEqual(categoryReferences(records,records[2]),{products:4,inventory:2})
  assert.deepEqual(categoryReferences(records,records[4]),{products:2,inventory:1})
})
