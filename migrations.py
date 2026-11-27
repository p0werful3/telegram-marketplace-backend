"""Legacy schema upgrade. Never run automatically on API startup. See README."""
from sqlalchemy import text
from database import engine

def run_safe_migrations() -> None:
    queries = [
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash VARCHAR",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_url VARCHAR",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS is_admin BOOLEAN DEFAULT FALSE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS is_superadmin BOOLEAN DEFAULT FALSE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS is_banned BOOLEAN DEFAULT FALSE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS rating_sum FLOAT DEFAULT 0",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS rating_count INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS verification_status VARCHAR DEFAULT 'unverified'",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS verification_full_name VARCHAR",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS verification_birth_date DATE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS verification_document_front_public_id VARCHAR",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS verification_document_front_format VARCHAR",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS verification_document_back_public_id VARCHAR",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS verification_document_back_format VARCHAR",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS verification_submitted_at TIMESTAMP WITH TIME ZONE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS verification_reviewed_at TIMESTAMP WITH TIME ZONE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS verified_at TIMESTAMP WITH TIME ZONE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS verification_rejection_reason VARCHAR",

        "ALTER TABLE products ADD COLUMN IF NOT EXISTS image_url VARCHAR",
        "ALTER TABLE products ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE",
        "ALTER TABLE products ADD COLUMN IF NOT EXISTS condition VARCHAR DEFAULT 'Новий'",
        "ALTER TABLE products ADD COLUMN IF NOT EXISTS city VARCHAR DEFAULT 'Київ'",
        "ALTER TABLE products ADD COLUMN IF NOT EXISTS status VARCHAR DEFAULT 'active'",
        "ALTER TABLE products ADD COLUMN IF NOT EXISTS currency VARCHAR DEFAULT 'USD'",
        "ALTER TABLE products ADD COLUMN IF NOT EXISTS views_count INTEGER DEFAULT 0",

        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS seller_username VARCHAR",
        "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS type VARCHAR DEFAULT 'info'",
        "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS is_read BOOLEAN DEFAULT FALSE",
        "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS related_order_id INTEGER",
        "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS related_product_id INTEGER",
        "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS seller_link VARCHAR",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS seller_id INTEGER",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS offered_price FLOAT",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS currency VARCHAR DEFAULT 'USD'",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS buyer_username VARCHAR",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS buyer_full_name VARCHAR",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS status VARCHAR DEFAULT 'pending'",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS seller_response_at TIMESTAMP WITH TIME ZONE",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS buyer_confirmation_at TIMESTAMP WITH TIME ZONE",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS dispute_at TIMESTAMP WITH TIME ZONE",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS completed_at TIMESTAMP WITH TIME ZONE",
        "ALTER TABLE reports ALTER COLUMN listing_id DROP NOT NULL",
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS report_type VARCHAR DEFAULT 'listing'",
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS reported_user_id INTEGER",
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS order_id INTEGER",
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS resolved_at TIMESTAMP WITH TIME ZONE",
    ]

    with engine.begin() as conn:
        for query in queries:
            conn.execute(text(query))

        conn.execute(text("UPDATE users SET is_admin=FALSE WHERE is_admin IS NULL"))
        conn.execute(text("UPDATE users SET is_superadmin=FALSE WHERE is_superadmin IS NULL"))
        conn.execute(text("UPDATE users SET is_banned=FALSE WHERE is_banned IS NULL"))
        conn.execute(text("UPDATE users SET rating_sum=0 WHERE rating_sum IS NULL"))
        conn.execute(text("UPDATE users SET rating_count=0 WHERE rating_count IS NULL"))
        conn.execute(text("UPDATE users SET verification_status='unverified' WHERE verification_status IS NULL OR verification_status=''"))

        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS reviews (
                    id SERIAL PRIMARY KEY,
                    order_id INTEGER UNIQUE NOT NULL REFERENCES orders(id),
                    seller_id INTEGER NOT NULL REFERENCES users(id),
                    buyer_id INTEGER NOT NULL REFERENCES users(id),
                    rating INTEGER NOT NULL,
                    comment VARCHAR,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
                )
                """
            )
        )

        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS product_views (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    product_id INTEGER NOT NULL REFERENCES products(id),
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                    UNIQUE(user_id, product_id)
                )
                """
            )
        )

        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS admin_logs (
                    id SERIAL PRIMARY KEY,
                    admin_id INTEGER NOT NULL REFERENCES users(id),
                    action VARCHAR NOT NULL,
                    target_type VARCHAR,
                    target_id INTEGER,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
                )
                """
            )
        )

        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS suggestions (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    title VARCHAR NOT NULL,
                    message VARCHAR NOT NULL,
                    status VARCHAR NOT NULL DEFAULT 'new',
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
                )
                """
            )
        )

        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS notifications (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    title VARCHAR NOT NULL,
                    message VARCHAR NOT NULL,
                    type VARCHAR NOT NULL DEFAULT 'info',
                    is_read BOOLEAN NOT NULL DEFAULT FALSE,
                    related_order_id INTEGER REFERENCES orders(id),
                    related_product_id INTEGER REFERENCES products(id),
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
                )
                """
            )
        )

        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS reports (
                    id SERIAL PRIMARY KEY,
                    reporter_id INTEGER NOT NULL REFERENCES users(id),
                    listing_id INTEGER REFERENCES products(id),
                    reported_user_id INTEGER REFERENCES users(id),
                    order_id INTEGER REFERENCES orders(id),
                    report_type VARCHAR NOT NULL DEFAULT 'listing',
                    reason VARCHAR NOT NULL,
                    comment VARCHAR,
                    status VARCHAR NOT NULL DEFAULT 'new',
                    resolved_at TIMESTAMP WITH TIME ZONE,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
                )
                """
            )
        )

        conn.execute(text("UPDATE products SET condition='Новий' WHERE condition IS NULL OR condition=''"))
        conn.execute(text("UPDATE products SET city='Київ' WHERE city IS NULL OR city=''"))
        conn.execute(text("UPDATE products SET currency='USD' WHERE currency IS NULL OR currency=''"))
        conn.execute(text("UPDATE orders SET currency='USD' WHERE currency IS NULL OR currency=''"))
        conn.execute(text("UPDATE reports SET report_type='listing' WHERE report_type IS NULL OR report_type=''"))

        conn.execute(
            text(
                """
                UPDATE products
                SET status = CASE
                    WHEN status IS NOT NULL AND status <> '' THEN status
                    WHEN is_active = TRUE THEN 'active'
                    ELSE 'archived'
                END
                """
            )
        )

        conn.execute(
            text(
                """
                UPDATE products
                SET is_active = CASE WHEN status = 'active' THEN TRUE ELSE FALSE END
                """
            )
        )

        conn.execute(
            text(
                """
                UPDATE orders o
                SET seller_id = COALESCE(o.seller_id, p.seller_id),
                    offered_price = COALESCE(o.offered_price, p.price),
                    buyer_username = COALESCE(o.buyer_username, u.username),
                    buyer_full_name = COALESCE(o.buyer_full_name, u.full_name),
                    status = COALESCE(NULLIF(o.status, ''), 'approved')
                FROM products p, users u
                WHERE o.product_id = p.id AND o.buyer_id = u.id
                """
            )
        )
