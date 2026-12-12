"""Share a single MCP application lifespan across the integration suites."""
from uuid import uuid4
import pytest
from starlette.testclient import TestClient


@pytest.fixture(scope='session')
def service():
    from test_business_integrity import service as instance
    return instance


@pytest.fixture
def customer(service):
    return service.insert_table_row('customers', {'customer_code':'C-'+uuid4().hex,
        'customer_name':'原始客户-'+uuid4().hex[:8]})


@pytest.fixture(scope='session')
def http(service):
    with TestClient(service.create_app()) as client:
        yield client


@pytest.fixture
def client(http, service):
    token,csrf,name=uuid4().hex,uuid4().hex,'user-'+uuid4().hex
    with service.get_connection() as conn:
        user=conn.execute('INSERT INTO auth.users(username,password_hash,must_change_password) VALUES(%s,%s,FALSE) RETURNING user_id',
            (name,service.password_hash('test-password'))).fetchone()
        conn.execute("INSERT INTO auth.sessions(token_hash,user_id,csrf_token,expires_at) VALUES(%s,%s,%s,NOW()+INTERVAL '1 hour')",
            (service.token_hash(token),user['user_id'],csrf))
    http.cookies.set('delivery_session',token)
    http.headers['X-CSRF-Token']=csrf
    return http
