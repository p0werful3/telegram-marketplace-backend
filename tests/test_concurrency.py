"""Run against local PostgreSQL with TEST_POSTGRESQL=1; SQLite cannot test row locks."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
import models
from test_marketplace import register, request, listing, seed_roles

pytestmark = pytest.mark.skipif(os.environ.get('TEST_POSTGRESQL') != '1', reason='requires local PostgreSQL')


def parallel(*calls):
    barrier = Barrier(len(calls))
    def run(call):
        barrier.wait(timeout=10)
        return call()
    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        return list(pool.map(run, calls))


def test_competing_approvals_and_duplicate_review(app_client):
    c, factory = app_client
    seller, a, b = [register(c, name) for name in ('seller', 'buyer_a', 'buyer_b')]
    seed_roles(factory, seller, seller)
    pid = request(c, seller, 'POST', '/products', json=listing(seller)).json()['product_id']
    orders = [request(c, buyer, 'POST', '/orders/buy', json={'buyer_id': buyer['id'], 'product_id': pid}).json()['order_id'] for buyer in (a, b)]
    results = parallel(*[lambda oid=oid: request(c, seller, 'POST', f'/orders/{oid}/decision', json={'seller_id': seller['id'], 'approve': True}) for oid in orders])
    assert all(r.status_code in (200, 400) for r in results)
    with factory() as db:
        accepted = db.query(models.Order).filter_by(product_id=pid, status='awaiting_buyer_confirmation').all()
        assert len(accepted) == 1
        oid, buyer_id = accepted[0].id, accepted[0].buyer_id
    buyer = next(u for u in (a,b) if u['id'] == buyer_id)
    assert request(c, buyer, 'POST', f'/orders/{oid}/buyer-confirm?buyer_id={buyer_id}').status_code == 200
    results = parallel(*[lambda: request(c, buyer, 'POST', f'/orders/{oid}/review', json={'buyer_id': buyer_id, 'rating': 5}) for _ in range(2)])
    assert sorted(r.status_code for r in results) == [200, 400]
    with factory() as db:
        assert db.query(models.Review).filter_by(order_id=oid).count() == 1
        assert db.get(models.User, seller['id']).rating_count == 1


def test_duplicate_purchase_requests(app_client):
    c, factory = app_client
    seller, buyer = register(c, 'seller'), register(c, 'buyer')
    seed_roles(factory, seller, seller)
    pid = request(c, seller, 'POST', '/products', json=listing(seller)).json()['product_id']
    results = parallel(*[lambda: request(c, buyer, 'POST', '/orders/buy', json={'buyer_id': buyer['id'], 'product_id': pid}) for _ in range(2)])
    assert sorted(r.status_code for r in results) == [200, 400]
    with factory() as db:
        assert db.query(models.Order).filter_by(product_id=pid, buyer_id=buyer['id']).count() == 1
