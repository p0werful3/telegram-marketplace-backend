import pytest
import models
from test_marketplace import register, request, listing, seed_roles


def setup(c, factory):
    seller, buyer, admin = [register(c, n) for n in ('seller', 'buyer', 'admin')]
    seed_roles(factory, seller, admin)
    pid = request(c, seller, 'POST', '/products', json=listing(seller)).json()['product_id']
    return seller, buyer, admin, pid


@pytest.mark.parametrize('resolution', ['complete', 'cancel', 'return'])
def test_disputes_and_repeat_resolution(app_client, resolution):
    c, factory = app_client
    seller, buyer, admin, pid = setup(c, factory)
    oid = request(c, buyer, 'POST', '/orders/buy', json={'buyer_id': buyer['id'], 'product_id': pid}).json()['order_id']
    assert request(c, seller, 'POST', f'/orders/{oid}/decision', json={'seller_id': seller['id'], 'approve': True}).status_code == 200
    assert request(c, seller, 'POST', f'/orders/{oid}/buyer-dispute', json={'actor_id': seller['id']}).status_code == 403
    assert request(c, buyer, 'POST', f'/orders/{oid}/buyer-dispute', json={'actor_id': buyer['id'], 'comment': 'Test dispute'}).status_code == 200
    reports = request(c, admin, 'GET', f'/admin/reports?current_admin_id={admin["id"]}').json()
    rid = reports[0]['id']
    path = f'/admin/reports/{rid}/resolve?current_admin_id={admin["id"]}'
    assert request(c, buyer, 'POST', path, json={'action': resolution}).status_code == 403
    assert request(c, admin, 'POST', path, json={'action': resolution}).status_code == 200
    assert request(c, admin, 'POST', path, json={'action': 'complete'}).status_code == 409
    expected = {'complete': 'sold', 'cancel': 'active', 'return': 'reserved'}[resolution]
    assert c.get(f'/products/{pid}').json()['status'] == expected


def test_cart_bulk_cancel_archive_delete_and_roles(app_client):
    c, factory = app_client
    seller, buyer, admin, pid = setup(c, factory)
    assert request(c, buyer, 'POST', '/cart/add', json={'user_id': buyer['id'], 'product_id': pid}).status_code == 200
    assert request(c, buyer, 'POST', f'/orders/buy-all?user_id={buyer["id"]}').json()['created'] == 1
    with factory() as db:
        oid = db.query(models.Order).filter_by(product_id=pid).one().id
    assert request(c, buyer, 'DELETE', f'/orders/{oid}/cancel?buyer_id={buyer["id"]}').status_code == 200
    assert request(c, seller, 'DELETE', f'/products/{pid}?user_id={seller["id"]}').status_code == 200
    assert c.get('/products').json() == []
    assert request(c, seller, 'POST', f'/products/{pid}/restore?user_id={seller["id"]}').status_code == 200
    query = f'?current_admin_id={admin["id"]}'
    assert request(c, admin, 'DELETE', f'/admin/products/{pid}'+query).status_code == 400  # preserve trade history
    clean_pid = request(c, seller, 'POST', '/products', json=listing(seller)).json()['product_id']
    assert c.get(f'/products/{clean_pid}').status_code == 200  # creates ProductView
    assert request(c, buyer, 'POST', '/favorites', json={'user_id': buyer['id'], 'product_id': clean_pid}).status_code == 200
    with factory() as db:
        db.add(models.Notification(user_id=buyer['id'], title='Test', message='Test', related_product_id=clean_pid))
        db.commit()
    assert request(c, admin, 'DELETE', f'/admin/products/{clean_pid}'+query).status_code == 200
    assert c.get(f'/products/{clean_pid}').status_code == 404
    assert request(c, admin, 'POST', f'/admin/users/{buyer["id"]}/make-admin'+query).status_code == 200
    assert request(c, buyer, 'GET', f'/admin/users?current_admin_id={buyer["id"]}').status_code == 200
    assert request(c, buyer, 'POST', f'/admin/users/{seller["id"]}/make-admin?current_admin_id={buyer["id"]}').status_code == 403
    assert request(c, admin, 'POST', f'/admin/users/{buyer["id"]}/remove-admin'+query).status_code == 200
    assert request(c, buyer, 'GET', f'/admin/users?current_admin_id={buyer["id"]}').status_code == 403


def test_validation_and_cors(app_client):
    c, factory = app_client
    seller, buyer, admin, pid = setup(c, factory)
    for price in (-1, 'NaN', 'Infinity'):
        assert request(c, seller, 'POST', '/products', json={**listing(seller), 'price': price}).status_code in (400, 422)
    assert request(c, buyer, 'POST', '/products', content='broken').status_code == 422
    for origin, allowed in [('https://p0werful3.github.io', True), ('https://evil.example', False)]:
        response = c.options('/products', headers={'Origin': origin, 'Access-Control-Request-Method': 'POST', 'Access-Control-Request-Headers': 'authorization,content-type'})
        assert (response.headers.get('access-control-allow-origin') == origin) == allowed
