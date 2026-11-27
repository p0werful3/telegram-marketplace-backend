import os
import sys
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# Never use the production .env. Each test gets an isolated in-memory database.
os.environ['DATABASE_URL'] = 'sqlite://'
os.environ['SESSION_SECRET'] = 'test-only-session-key-not-for-production-0123456789'
os.environ['TELEGRAM_BOT_TOKEN'] = '123456789:test-token-only'
os.environ['BOT_TOKEN'] = ''
os.environ['TELEGRAM_WEBHOOK_SECRET'] = 'test-webhook-secret'

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from database import Base, get_db
import main


@pytest.fixture
def app_client(monkeypatch):
    # Explicit local-only opt-in: never accept a production URL from the environment.
    postgres = os.environ.get('TEST_POSTGRESQL') == '1'
    schema = 'test_' + uuid4().hex
    if postgres:
        engine = create_engine('postgresql+psycopg2://marketplace_local@127.0.0.1:55439/marketplace',
                               execution_options={'schema_translate_map': {None: schema}})
        with engine.begin() as conn:
            conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    else:
        engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
        @event.listens_for(engine, 'connect')
        def foreign_keys(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    def db_override():
        with factory() as session:
            yield session
    main.app.dependency_overrides[get_db] = db_override
    monkeypatch.setattr(main, 'send_telegram_message', lambda *a, **k: True)
    try:
        with TestClient(main.app) as client:
            yield client, factory
    finally:
        main.app.dependency_overrides.clear()
        if postgres:
            with engine.begin() as conn:
                conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        engine.dispose()
