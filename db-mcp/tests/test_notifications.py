from uuid import uuid4
import pytest
from pydantic import ValidationError
from test_business_integrity import service, read
from notifications import Publication, publish


def send(**changes):
    item=Publication.model_validate(dict(id=uuid4().hex,category='product',title='功能更新',body='更新内容',**changes))
    with service.get_connection() as conn:publish(conn,[item])
    return read('SELECT notification_id FROM auth.notifications WHERE notice_key LIKE %s',(item.id+':%',))[0]['notification_id']


def test_account_isolation_reads_and_counts(client):
    me=client.get('/api/auth/me').json()
    mine=send(recipient=me['username'])
    global_id=send()
    with service.get_connection() as conn:
        other=conn.execute('INSERT INTO auth.users(username,password_hash,must_change_password) VALUES(%s,%s,FALSE) RETURNING user_id',
            ('other-'+uuid4().hex,service.password_hash('test-only'))).fetchone()
        secret=conn.execute("INSERT INTO auth.notifications(notice_key,category,title,body,recipient_id) VALUES(%s,'business','私密业务','私密内容',%s) RETURNING notification_id",
            (uuid4().hex,other['user_id'])).fetchone()['notification_id']
    items=client.get('/api/notifications').json()
    assert str(mine) in [r['notification_id'] for r in items['items']]
    assert client.get('/api/notifications',params={'category':'business'}).json()['total']==0
    for _ in range(2):assert client.post('/api/notifications/read',json={'notification_id':str(global_id)}).status_code==200
    assert len(read('SELECT 1 FROM auth.notification_reads WHERE user_id=%s AND notification_id=%s',(me['user_id'],global_id)))==1
    assert client.post('/api/notifications/read',json={'notification_id':str(secret)}).status_code==200
    assert not read('SELECT 1 FROM auth.notification_reads WHERE user_id=%s AND notification_id=%s',(me['user_id'],secret))
    assert client.post('/api/notifications/read',json={'category':'product'}).status_code==200
    assert client.get('/api/notifications',params={'summary':1}).json()['unread']['product']==0
    assert not read('SELECT 1 FROM auth.notification_reads WHERE user_id=%s',(other['user_id'],))
    # A new request/session check sees persisted read state, not browser storage.
    assert all(item['read_at'] for item in client.get('/api/notifications').json()['items'])
    with pytest.raises(ValueError):service.query_table('notifications',schema='auth')


def test_publication_idempotence_and_atomicity(client):
    item=Publication(id=uuid4().hex,category='system',title='维护公告',body='计划维护')
    with service.get_connection() as conn:
        assert publish(conn,[item])==1
        assert publish(conn,[item])==0
    with pytest.raises(ValueError):
        with service.get_connection() as conn:publish(conn,[item.model_copy(update={'body':'不同内容'})])
    fresh=item.model_copy(update={'id':uuid4().hex})
    missing=item.model_copy(update={'id':uuid4().hex,'recipient':'not-existing-'+uuid4().hex})
    with pytest.raises(ValueError):
        with service.get_connection() as conn:publish(conn,[fresh,missing])
    assert not read('SELECT 1 FROM auth.notifications WHERE notice_key=%s',(fresh.id+':all',))
    with pytest.raises(ValidationError):Publication(id='bad',category='business',title='任务',body='内容')


def test_notification_validation_and_csrf(client):
    assert client.get('/api/notifications?category=invalid').status_code==422
    assert client.get('/api/notifications?page=0').status_code==422
    assert client.post('/api/notifications/read',json={}).status_code==422
    del client.headers['X-CSRF-Token']
    assert client.post('/api/notifications/read',json={'category':'system'}).status_code==403
    client.cookies.clear()
    assert client.get('/api/notifications').status_code==401


def test_pagination_and_future_delivery(client):
    before=client.get('/api/notifications?category=system').json()['total']
    with service.get_connection() as conn:
        publish(conn,[Publication(id=uuid4().hex,category='system',title='分页通知 '+str(n),body='分页正文') for n in range(25)])
        conn.execute("INSERT INTO auth.notifications(notice_key,category,title,body,published_at) VALUES(%s,'system','未来通知','尚未发布',NOW()+INTERVAL '1 day')",(uuid4().hex,))
    first=client.get('/api/notifications?category=system').json()
    last=client.get('/api/notifications?category=system&page=9999').json()
    assert first['total']==before+25 and len(first['items'])==20
    assert last['page']==(first['total']+19)//20
    assert not ({r['notification_id'] for r in first['items']}&{r['notification_id'] for r in last['items']})
    assert all(r['title']!='未来通知' for r in first['items']+last['items'])
