import hashlib
import hmac
import json
import os
import time
from urllib.parse import urlencode

import pytest
import main
import models
import security


def register(client, name):
    r = client.post('/auth/register', json={'username': name, 'full_name': name, 'password': 'test-password'})
    assert r.status_code == 200, r.text
    return r.json()


def headers(user):
    return {'Authorization': 'Bearer ' + user['access_token']}


def request(client, user, method, path, **kwargs):
    return client.request(method, path, headers=headers(user), **kwargs)


def init_data(user, age=0):
    fields = {'auth_date': str(int(time.time())-age), 'query_id': 'test', 'user': json.dumps(user)}
    key = hmac.new(b'WebAppData', os.environ['TELEGRAM_BOT_TOKEN'].encode(), hashlib.sha256).digest()
    fields['hash'] = hmac.new(key, '\n'.join(f'{k}={v}' for k,v in sorted(fields.items())).encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def test_auth_and_ownership(app_client):
    c, factory = app_client
    a, b = register(c,'alice'), register(c,'bob')
    assert c.post('/auth/login',json={'username':'alice','password':'wrong'}).status_code == 401
    assert c.post('/auth/login',json={'username':'alice','password':'test-password'}).status_code == 200
    for path in (f'/users/{a["id"]}', f'/users/{a["id"]}/stats', f'/users/{a["id"]}/purchases',
                 f'/users/{a["id"]}/verification', f'/users/{a["id"]}/notifications', f'/cart/{a["id"]}', f'/favorites/{a["id"]}'):
        assert c.get(path).status_code == 401
        assert request(c,b,'GET',path).status_code == 403
        assert request(c,a,'GET',path).status_code == 200
    assert request(c,b,'PUT',f'/users/{a["id"]}/profile',json={'username':'stolen','password':'new-password'}).status_code == 403
    assert request(c,b,'GET',f'/products?current_user_id={a["id"]}').status_code == 403
    assert request(c,b,'GET',f'/admin/users?current_admin_id={a["id"]}').status_code == 403
    assert c.get('/products',headers={'Authorization':'Bearer garbage'}).status_code == 200
    assert c.get(f'/users/{a["id"]}',headers={'Authorization':'Bearer garbage'}).status_code == 401
    changed = request(c,a,'PUT',f'/users/{a["id"]}/profile',json={'username':'alice','password':'changed-password'})
    assert changed.status_code == 200
    assert request(c,a,'GET',f'/users/{a["id"]}').status_code == 401
    assert request(c,changed.json(),'GET',f'/users/{a["id"]}').status_code == 200


def test_telegram_and_admin_impersonation(app_client):
    c, factory = app_client
    original = register(c,'powerfull_2')
    assert not original['is_admin'] and not original['is_superadmin']
    assert c.post('/auth/register',json={'username':'thief','password':'test','telegram_id':'12'}).status_code == 400
    forged = {'telegram_id':'12','username':'powerfull_2'}
    assert c.post('/auth/telegram',json=forged).status_code == 401
    assert c.post('/telegram/start-sync',json=forged).status_code == 401
    for raw in ('user={}', init_data({'id':12},age=4000), init_data({'id':12},age=-90), init_data({'id':12})+'&hash=forged'):
        assert c.post('/auth/telegram',json={'init_data':raw}).status_code == 401
    raw = init_data({'id':12,'username':'powerfull_2','first_name':'Verified'})
    signed = c.post('/auth/telegram',json={**forged,'init_data':raw}).json()
    assert signed['id'] != original['id']
    assert signed['telegram_id'] == '12' and not signed['is_admin']
    assert c.post('/auth/telegram',json={'init_data':raw}).json()['id'] == signed['id']
    assert c.post('/telegram/webhook',json={}).status_code == 403
    assert c.post('/telegram/webhook',headers={'X-Telegram-Bot-Api-Secret-Token':'test-webhook-secret'},json={'update_id':1}).status_code == 200


def seed_roles(factory, seller, admin):
    with factory() as db:
        db.get(models.User,seller['id']).verification_status = 'verified'
        u = db.get(models.User,admin['id'])
        u.is_admin = True
        u.is_superadmin = True
        db.commit()


def listing(seller):
    return {'seller_id':seller['id'], 'title':'Test phone', 'description':'Original marketplace test item',
            'price':50, 'currency':'EUR','category':'Смартфони','condition':'Б/У','city':'Прага',
            'image_urls':['https://res.cloudinary.com/demo/image/upload/sample.jpg']}


def test_complete_trade_reviews_admin_and_reports(app_client):
    c, factory = app_client
    seller,buyer,admin = [register(c,n) for n in ('seller','buyer','administrator')]
    assert request(c,seller,'POST','/products',json=listing(seller)).status_code == 403
    seed_roles(factory,seller,admin)
    r = request(c,seller,'POST','/products',json=listing(seller))
    assert r.status_code == 200,r.text
    pid = r.json()['product_id']
    assert request(c,buyer,'PUT',f'/products/{pid}',json=listing(seller)).status_code == 403
    assert request(c,seller,'PUT',f'/products/{pid}',json={**listing(seller),'price':60}).status_code == 200
    assert len(c.get('/products?q=phone&city=Прага&price_min=55&sort=price_asc').json()) == 1
    assert c.get('/products?q=missing').json() == []
    for path in ('/favorites','/cart/add'):
        assert request(c,buyer,'POST',path,json={'user_id':buyer['id'],'product_id':pid}).status_code == 200
    assert len(request(c,buyer,'GET',f'/favorites/{buyer["id"]}').json()) == 1
    assert request(c,buyer,'GET',f'/cart/{buyer["id"]}').json()['totals_by_currency']['EUR'] == 60
    oid = request(c,buyer,'POST','/orders/buy',json={'buyer_id':buyer['id'],'product_id':pid}).json()['order_id']
    assert request(c,buyer,'POST',f'/orders/{oid}/buyer-confirm?buyer_id={buyer["id"]}').status_code == 400
    assert request(c,buyer,'POST',f'/orders/{oid}/decision',json={'seller_id':seller['id'],'approve':True}).status_code == 403
    assert request(c,seller,'POST',f'/orders/{oid}/decision',json={'seller_id':seller['id'],'approve':True}).status_code == 200
    assert c.get(f'/products/{pid}').json()['status'] == 'reserved'
    assert request(c,buyer,'POST',f'/orders/{oid}/buyer-confirm?buyer_id={buyer["id"]}').status_code == 200
    assert c.get(f'/products/{pid}').json()['status'] == 'sold'
    review={'buyer_id':buyer['id'],'rating':5,'comment':'Good seller'}
    assert request(c,buyer,'POST',f'/orders/{oid}/review',json=review).status_code == 200
    assert request(c,buyer,'POST',f'/orders/{oid}/review',json=review).status_code == 400
    assert c.get(f'/users/{seller["id"]}/public-profile').json()['rating'] == 5
    assert len(c.get(f'/users/{seller["id"]}/reviews').json()) == 1
    assert request(c,seller,'GET',f'/users/{seller["id"]}/notifications').json()['unread_count'] > 0
    assert request(c,seller,'POST',f'/users/{seller["id"]}/notifications/read-all').status_code == 200
    assert request(c,buyer,'POST','/suggestions',json={'user_id':buyer['id'],'title':'Suggestion','message':'Existing function test'}).status_code == 200
    assert request(c,buyer,'POST','/reports',json={'reporter_id':buyer['id'],'listing_id':pid,'reason':'Спам'}).status_code == 200
    query=f'?current_admin_id={admin["id"]}'
    for path in ('/admin/summary','/admin/users','/admin/products','/admin/logs','/admin/suggestions','/admin/reports','/admin/verifications'):
        assert request(c,admin,'GET',path+query).status_code == 200
    assert request(c,admin,'POST',f'/admin/users/{buyer["id"]}/ban'+query).status_code == 200
    assert request(c,buyer,'GET',f'/cart/{buyer["id"]}').status_code == 403
    assert request(c,admin,'POST',f'/admin/users/{buyer["id"]}/unban'+query).status_code == 200
    assert len(request(c,admin,'GET','/admin/logs'+query).json()) == 2


def test_verification_with_cloudinary_stub(app_client,monkeypatch):
    c,factory=app_client
    seller,admin=register(c,'seller'),register(c,'admin')
    with factory() as db:
        db.get(models.User,admin['id']).is_admin=True
        db.commit()
    uploaded=[]
    monkeypatch.setattr(main,'upload_verification_asset',lambda *a: uploaded.append(a) or {'public_id':'test/front','format':'png'})
    monkeypatch.setattr(main,'_delete_cloudinary_verification_asset',lambda *a: None)
    data={'verification_full_name':'Test Seller','verification_birth_date':'1990-01-01','consent_accepted':'true'}
    path=f'/users/{seller["id"]}/verification/submit'
    assert request(c,seller,'POST',path,data=data,files={'document_front':('x.txt',b'text','text/plain')}).status_code == 400
    r=request(c,seller,'POST',path,data=data,files={'document_front':('test.png',b'fake-image-for-stub','image/png')})
    assert r.status_code == 200,r.text
    assert uploaded
    assert request(c,admin,'POST',f'/admin/verifications/{seller["id"]}/decision?current_admin_id={admin["id"]}',json={'action':'approve'}).status_code == 200
    assert request(c,seller,'GET',f'/users/{seller["id"]}/verification').json()['verification_status']=='verified'


def test_all_routes_have_access_policy():
    for route in main.app.routes:
        if not hasattr(route,'dependant'):
            continue
        assert route.name in security.PUBLIC | security.PERSONALIZED | security.PATH_OWNER | set(security.BODY_OWNER) | set(security.QUERY_OWNER) or route.path.startswith('/admin/')


def test_token_alias_conflict(monkeypatch):
    monkeypatch.setenv('BOT_TOKEN','different')
    with pytest.raises(RuntimeError):
        security.bot_token()
