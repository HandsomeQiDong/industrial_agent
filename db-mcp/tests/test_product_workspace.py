"""Product workspace regression checks for an isolated migrated test database."""
from uuid import uuid4

BATCH='/api/products/batch?action='

def test_import_preview_commit_and_duplicate_guard(client):
    name='产品导入'+uuid4().hex
    content='\ufeff产品名称,基本单位,规格型号,备注\r\n'+name+',台,DN50,"示例,备注"\r\n'
    def count():
        return client.get('/api/products',params={'keyword':name}).json()['total']
    preview=client.post(BATCH+'import',json={'content':content})
    assert preview.status_code==200,preview.text
    assert preview.json()['count']==1 and count()==0
    invalid=client.post(BATCH+'import',json={'content':content+name+'B,不存在的单位,DN80,\n','commit':True})
    assert invalid.status_code==422 and count()==0
    assert client.post(BATCH+'import',json={'content':content,'commit':True}).status_code==200
    assert client.post(BATCH+'import',json={'content':content,'commit':True}).status_code==422
    assert count()==1
    row=client.get('/api/products',params={'keyword':name,'lifecycle_status':'开发中'}).json()['items'][0]
    assert row['product_code'] and not row['is_active'] and row['remark']=='示例,备注'
    check={'product_name':name,'product_model':'DN50','unit':'台','lifecycle_status':'开发中'}
    assert client.post(BATCH+'check',json=check).json()['duplicate']==row['product_code']
    assert client.post(BATCH+'check',json={**check,'product_id':row['product_id'],'version':row['version']}).json()['duplicate'] is None
    response=client.get('/api/products/workspace',params={'product_id':row['product_id'],'section':'changes'})
    assert 'changes' in response.json() and 'orders' not in response.json()

def test_batch_edit_rollback_and_fields(client):
    name='批量产品'+uuid4().hex
    content='产品名称,基本单位\n'+name+'A,台\n'+name+'B,台'
    assert client.post(BATCH+'import',json={'content':content,'commit':True}).status_code==200
    def rows():
        return sorted(client.get('/api/products',params={'keyword':name}).json()['items'],key=lambda r:r['product_id'])
    records=[{'product_id':r['product_id'],'version':r['version']} for r in rows()]
    body={'records':records,'reason':'统一交付状态','delivery_state':'毛坯'}
    assert client.post(BATCH+'edit',json={**body,'unit':'个'}).status_code==422
    assert client.post(BATCH+'edit',json={**body,'reason':' '}).status_code==422
    stale=[records[0],{**records[1],'version':'0'}]
    assert client.post(BATCH+'edit',json={**body,'records':stale}).status_code==422
    assert all(not r['delivery_state'] for r in rows())
    assert client.post(BATCH+'edit',json=body).status_code==200
    assert all(r['delivery_state']=='毛坯' for r in rows())
