"""BOM regression tests; same isolated database guard as the business suite."""
from decimal import Decimal
from datetime import timedelta
from uuid import uuid4

import psycopg
import pytest
from pydantic import ValidationError
from psycopg.types.json import Jsonb
from test_business_integrity import service, read, order_form, TODAY
from product_bom import BomForm, expand_bom


def line(**changes):
    return {'line_id': str(uuid4()), 'material_code': 'PART', 'material_name': '零件',
            'quantity': '2', 'unit': '件', **changes}


def form(**changes):
    return {'product_code': 'P-'+uuid4().hex, 'product_name': '测试球阀',
            'valid_from': TODAY.isoformat(), 'components': [line()], **changes}


def create(client, **changes):
    response=client.post('/api/boms', json=form(**changes))
    assert response.status_code==201, response.text
    return response.json()['bom_id']


def current(identifier):
    return read('SELECT *,xmin::text AS version FROM public.product_boms WHERE bom_id=%s',(identifier,))[0]


def action(client, identifier, action, **changes):
    return client.patch('/api/boms',json={'bom_id':identifier,'version':current(identifier)['version'],'action':action,**changes})


def enable(client, identifier):
    for state in ('approve','activate'):
        result=action(client,identifier,state)
        assert result.status_code==200,result.text


def test_multilevel_loss_rounding_and_unit_separation():
    assembly=line(material_code='ASM',kind='自制件',quantity='2',loss_percent='10',fixed_loss='1')
    child=line(parent_line_id=assembly['line_id'],material_code='RAW',unit='kg',quantity='3',loss_percent='5',fixed_loss='.5')
    duplicate=line(material_code='RAW',unit='kg',quantity='1')
    other_unit=line(material_code='RAW',unit='件',quantity='1')
    result=expand_bom({'base_quantity':'2','components':[assembly,child,duplicate,other_unit]},Decimal(10))
    assert [r['required_quantity'] for r in result['rows']]==['12.000000','38.300000','5.000000','5.000000']
    assert len(result['materials'])==2
    assert Decimal(result['materials'][0]['required_quantity'])==Decimal('43.3')
    fractional=expand_bom({'base_quantity':'3','components':[line(quantity='1')]},Decimal(1))
    assert fractional['rows'][0]['required_quantity']=='0.333334'


@pytest.mark.parametrize('change', ['cycle','material_cycle','self','missing','duplicate','depth','date'])
def test_structure_validation(change):
    a=line(material_code='ASSEMBLY-A',kind='自制件'); b=line(material_code='ASSEMBLY-B',kind='自制件',parent_line_id=a['line_id'])
    body=form(components=[a,b])
    if change=='cycle':a['parent_line_id']=b['line_id']
    if change=='material_cycle':b['material_code']=a['material_code'].lower()
    if change=='self':a['material_code']=body['product_code']
    if change=='missing':b['parent_line_id']=str(uuid4())
    if change=='duplicate':b['line_id']=a['line_id']
    if change=='depth':
        for n in range(9):body['components'].append(line(material_code='LEVEL-'+str(n),kind='自制件',parent_line_id=body['components'][-1]['line_id']))
    if change=='date':body['valid_to']=(TODAY-timedelta(days=1)).isoformat()
    with pytest.raises(ValidationError):BomForm.model_validate(body)


def test_http_list_workspace_and_optimistic_lock(client):
    identifier=create(client,base_quantity='2',components=[line(loss_percent='10')])
    listing=client.get('/api/boms',params={'selected':identifier}).json()
    assert listing['selected']['bom_id']==identifier
    assert all('components' not in item for item in listing['items'])
    result=client.get('/api/boms/workspace',params={'bom_id':identifier,'quantity':'5'})
    assert result.status_code==200,result.text
    assert result.json()['rows'][0]['required_quantity']=='5.500000'
    assert result.json()['production_quantity']=='5'
    assert client.get('/api/boms/workspace',params={'bom_id':identifier,'quantity':'0'}).status_code==422
    version=current(identifier)['version']
    service.update_table_row('product_boms',{'bom_id':identifier},{'remark':'MCP修改'})
    assert client.put('/api/boms',json={**form(),'bom_id':identifier,'version':version}).status_code==409
    assert current(identifier)['remark']=='MCP修改'


def test_lifecycle_shared_mcp_and_database(client):
    identifier=create(client,components=[])
    assert action(client,identifier,'approve').status_code==409
    with pytest.raises(ValueError):service.update_table_row('product_boms',{'bom_id':identifier},{'status':'已启用'})
    service.update_table_row('product_boms',{'bom_id':identifier},{'components':[line()]})
    enable(client,identifier)
    frozen=current(identifier)
    assert frozen['approved_at'] and frozen['approved_by'].startswith('user-')
    with pytest.raises(ValueError,match='冻结'):service.update_table_row('product_boms',{'bom_id':identifier},{'remark':'非法修改'})
    with pytest.raises(psycopg.errors.CheckViolation):
        with service.get_connection() as conn:conn.execute("UPDATE public.product_boms SET components='[]' WHERE bom_id=%s",(identifier,))
    assert client.request('DELETE','/api/boms',json={'bom_id':identifier,'version':frozen['version']}).status_code==409
    revision=action(client,identifier,'revise',change_reason='调整材料')
    assert revision.status_code==200,revision.text
    revised=current(revision.json()['bom_id'])
    assert revised['revision']==2 and str(revised['previous_version_id'])==identifier
    assert revised['status']=='草稿' and revised['components']==frozen['components']
    assert action(client,identifier,'revise',change_reason='重复修订').status_code==409
    assert action(client,str(revised['bom_id']),'revise',change_reason='草稿修订').status_code==409
    assert action(client,str(revised['bom_id']),'approve').status_code==200
    assert action(client,str(revised['bom_id']),'activate').status_code==409
    assert action(client,identifier,'disable').status_code==200
    assert action(client,str(revised['bom_id']),'activate').status_code==200
    copied=action(client,str(revised['bom_id']),'copy').json()['bom_id']
    assert current(copied)['bom_code']!=frozen['bom_code'] and current(copied)['revision']==1
    assert client.request('DELETE','/api/boms',json={'bom_id':copied,'version':current(copied)['version']}).status_code==200


def test_effectivity_and_incomplete_assembly(client):
    future=create(client,valid_from=(TODAY+timedelta(days=1)).isoformat())
    assert action(client,future,'approve').status_code==200
    assert action(client,future,'activate').status_code==409
    assembly=create(client,components=[line(kind='自制件')])
    assert action(client,assembly,'approve').status_code==409


def test_direct_sql_rejects_malformed_component(client):
    identifier=create(client)
    for component in [line(model=None),line(loss_percent=None),line(extra='unknown'),line(quantity='NaN'),line(parent_line_id='')]:
        with pytest.raises(psycopg.errors.CheckViolation):
            with service.get_connection() as conn:conn.execute('UPDATE public.product_boms SET components=%s WHERE bom_id=%s',(Jsonb([component]),identifier))
    duplicate=line()
    with pytest.raises(psycopg.errors.CheckViolation):
        with service.get_connection() as conn:conn.execute('UPDATE public.product_boms SET components=%s WHERE bom_id=%s',
            (Jsonb([duplicate,{**duplicate,'line_id':duplicate['line_id'].upper()}]),identifier))
    assembly=line(kind='自制件')
    with pytest.raises(psycopg.errors.CheckViolation):
        with service.get_connection() as conn:conn.execute('UPDATE public.product_boms SET components=%s WHERE bom_id=%s',
            (Jsonb([assembly,line(parent_line_id=assembly['line_id'])]),identifier))


def test_order_link_matching_history_and_terminal_lock(client,customer):
    identifier=create(client,customer_id=customer['customer_id'],product_model='DN50')
    enable(client,identifier)
    order=service.insert_table_row('orders',order_form(customer,product_model='DN50'))
    def link(bom_id):
        version=read('SELECT xmin::text AS version FROM public.orders WHERE order_id=%s',(order['order_id'],))[0]['version']
        return client.post('/api/boms/orders',json={'order_id':order['order_id'],'version':version,'bom_id':bom_id})
    assert link(identifier).status_code==200
    assert client.get('/api/boms/workspace',params={'bom_id':identifier}).json()['orders_total']==1
    with pytest.raises(ValueError):service.update_table_row('orders',{'order_id':order['order_id']},{'product_model':'DN80'})
    assert action(client,identifier,'disable').status_code==200
    service.update_table_row('orders',{'order_id':order['order_id']},{'quantity':4})
    service.update_table_row('orders',{'order_id':order['order_id']},{'status':'已取消'})
    assert link(None).status_code==409
    mismatched=service.insert_table_row('orders',order_form(customer,product_model='DN80'))
    with pytest.raises(ValueError):service.update_table_row('orders',{'order_id':mismatched['order_id']},{'bom_id':identifier})
    assert service.query_table('orders',{'order_id':order['order_id']})['data'][0]['bom_id']==identifier


def test_bom_auth_and_csrf(client):
    del client.headers['X-CSRF-Token']
    assert client.post('/api/boms',json=form()).status_code==403
    client.cookies.clear()
    assert client.get('/api/boms').status_code==401
