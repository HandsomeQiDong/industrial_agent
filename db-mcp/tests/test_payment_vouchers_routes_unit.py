"""Route contract tests with an in-memory fake; no database or network is used."""
import base64
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch
from uuid import uuid4


class FakeResult:
    def __init__(self, value): self.value=value
    def fetchone(self): return self.value
    def fetchall(self): return self.value


class FakeConnection:
    def __init__(self): self.files={}; self.orders={'O-1':'alice','O-2':'bob'}; self.queries=[]
    def __enter__(self): return self
    def __exit__(self, *_): pass
    def execute(self, sql, args=()):
        self.queries.append(sql)
        if 'FROM customers WHERE customer_id=(' in sql:
            return FakeResult({'ok':1} if self.orders.get(args[0]) in args[1] else None)
        if 'SELECT 1 FROM public.sales_order_headers' in sql:
            return FakeResult({'ok':1} if args[0] in self.orders else None)
        if 'INSERT INTO auth.sales_payment_vouchers' in sql:
            identifier=str(uuid4())
            order,name,kind,content,actor=args
            row={'id':identifier,'order_id':order,'file_name':name,'file_type':kind,'content':content,
                 'size':len(content),'uploaded_by':actor,'uploaded_at':'2026-12-25T00:00:00Z'}
            self.files[identifier]=row
            return FakeResult({key:value for key,value in row.items() if key not in ('order_id','content')})
        if 'SELECT order_id,file_name,file_type,content' in sql:
            row=self.files.get(str(args[0]))
            return FakeResult(row if row and not row.get('deleted_at') else None)
        if 'SELECT order_id FROM auth.sales_payment_vouchers' in sql:
            row=self.files.get(str(args[0]))
            return FakeResult(row if row and not row.get('deleted_at') else None)
        if 'UPDATE auth.sales_payment_vouchers' in sql:
            row=self.files[str(args[1])]
            row['deleted_at']='2026-12-25T00:00:00Z';row['deleted_by']=args[0]
            return FakeResult(None)
        if 'FROM auth.sales_payment_vouchers WHERE order_id' in sql:
            return FakeResult([{key:value for key,value in row.items() if key not in ('order_id','content','deleted_at','deleted_by')}
                               for row in self.files.values() if row['order_id']==args[0] and not row.get('deleted_at')])
        raise AssertionError(sql)


class FakeMcp:
    def __init__(self): self.routes={}
    def custom_route(self,path,methods):
        def decorate(fn): self.routes[path]=fn; return fn
        return decorate


class FakeRequest:
    def __init__(self,method,user,query=None,body=b''):
        self.method=method;self.state=types.SimpleNamespace(user=user);self.query_params=query or {}
        self.headers={'content-type':'application/json'};self.body=body
    async def stream(self): yield self.body


class VoucherRouteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fake_psycopg=types.ModuleType('psycopg');fake_psycopg.Error=type('DatabaseError',(Exception,),{})
        path=Path(__file__).resolve().parents[1]/'payment_vouchers.py'
        spec=importlib.util.spec_from_file_location('voucher_routes_isolated',path)
        cls.module=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{'psycopg':fake_psycopg}): spec.loader.exec_module(cls.module)
        async def run_inline(fn,*args): return fn(*args)
        cls.module.run_in_threadpool=run_inline

    def setUp(self):
        self.conn=FakeConnection();self.mcp=FakeMcp()
        self.module.register_payment_voucher_routes(self.mcp,lambda:self.conn)
        self.user={'role':'operator','sales_job':'sales','username':'alice','sales_owners':['alice']}

    def call(self,path,request):
        # All test doubles complete without suspending or starting an event loop.
        coroutine=self.mcp.routes[path](request)
        try:
            coroutine.send(None)
        except StopIteration as result:
            return result.value
        finally:
            coroutine.close()
        self.fail('route unexpectedly suspended')

    def test_upload_list_download_respects_order_and_does_not_mutate_ledger(self):
        content=b'%PDF-1.4\nfixture'
        payload={'order_id':'O-1','file_name':'凭证.pdf','content':base64.b64encode(content).decode()}
        result=self.call('/api/sales-orders/vouchers',FakeRequest('POST',self.user,body=json.dumps(payload).encode()))
        self.assertEqual(result.status_code,201)
        identifier=json.loads(result.body)['id']
        result=self.call('/api/sales-orders/vouchers',FakeRequest('GET',self.user,{'order_id':'O-1'}))
        item=json.loads(result.body)['items'][0]
        self.assertNotIn('content',item)
        result=self.call('/api/sales-orders/vouchers/file',FakeRequest('GET',self.user,{'id':identifier}))
        self.assertEqual(result.body,content)
        self.assertEqual(result.headers['x-content-type-options'],'nosniff')
        self.assertFalse(any('sales_entries' in sql for sql in self.conn.queries))
        other={**self.user,'sales_owners':['bob']}
        result=self.call('/api/sales-orders/vouchers/file',FakeRequest('GET',other,{'id':identifier}))
        self.assertEqual(result.status_code,400)

    def test_viewer_and_unauthorized_order_fail(self):
        viewer={'role':'viewer','username':'reader'}
        self.assertEqual(self.call('/api/sales-orders/vouchers',FakeRequest('GET',viewer,{'order_id':'O-1'})).status_code,403)
        payload={'order_id':'O-2','file_name':'x.pdf','content':base64.b64encode(b'%PDF-x').decode()}
        result=self.call('/api/sales-orders/vouchers',FakeRequest('POST',self.user,body=json.dumps(payload).encode()))
        self.assertEqual(result.status_code,400)
        self.assertEqual(self.conn.files,{})

    def test_oversized_request_stops_before_database_access(self):
        request=FakeRequest('POST',self.user,body=b'x'*(self.module.MAX_REQUEST_BYTES+1))
        result=self.call('/api/sales-orders/vouchers',request)
        self.assertEqual(result.status_code,413)
        self.assertEqual(self.conn.queries,[])

    def test_delete_requires_access_and_hides_file_while_preserving_audit(self):
        content=b'%PDF-1.4\nfixture'
        payload={'order_id':'O-1','file_name':'test.pdf','content':base64.b64encode(content).decode()}
        result=self.call('/api/sales-orders/vouchers',FakeRequest('POST',self.user,body=json.dumps(payload).encode()))
        identifier=json.loads(result.body)['id']
        path='/api/sales-orders/vouchers/file'
        other={**self.user,'sales_owners':['bob']}
        self.assertEqual(self.call(path,FakeRequest('DELETE',other,{'id':identifier})).status_code,400)
        self.assertEqual(self.call(path,FakeRequest('DELETE',{'role':'viewer','username':'reader'},{'id':identifier})).status_code,403)
        self.assertNotIn('deleted_at',self.conn.files[identifier])
        self.assertEqual(self.call(path,FakeRequest('DELETE',self.user,{'id':identifier})).status_code,204)
        self.assertEqual(self.conn.files[identifier]['deleted_by'],'alice')
        self.assertEqual(self.conn.files[identifier]['content'],content)
        self.assertEqual(self.call(path,FakeRequest('GET',self.user,{'id':identifier})).status_code,400)
        self.assertEqual(self.call(path,FakeRequest('DELETE',self.user,{'id':identifier})).status_code,400)
        result=self.call('/api/sales-orders/vouchers',FakeRequest('GET',self.user,{'order_id':'O-1'}))
        self.assertEqual(json.loads(result.body)['items'],[])
        self.assertFalse(any('sales_entries' in sql for sql in self.conn.queries))


if __name__=='__main__': unittest.main()
