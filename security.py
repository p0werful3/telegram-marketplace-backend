"""Signed sessions and explicit access policies for the existing API contract."""
import base64
import hashlib
import hmac
import json
import os
import time
from urllib.parse import parse_qsl

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from database import get_db
import models


def bot_token():
    primary = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    legacy = os.getenv("BOT_TOKEN", "").strip()
    if primary and legacy and primary != legacy:
        raise RuntimeError("BOT_TOKEN and TELEGRAM_BOT_TOKEN differ; configure one bot")
    return primary or legacy


def session_key():
    key = os.getenv("SESSION_SECRET", "")
    if len(key) < 32:
        raise HTTPException(503, "SESSION_SECRET must contain at least 32 characters")
    return key.encode()


def password_version(user):
    return hashlib.sha256((user.password_hash or "").encode()).hexdigest()


def issue_token(user):
    payload = json.dumps({"sub": user.id, "exp": int(time.time()) + 7 * 86400,
                          "pwd": password_version(user)}, separators=(",", ":")).encode()
    body = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    signature = hmac.new(session_key(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{signature}"


def authenticated_user(request: Request, db: Session):
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Please sign in", headers={"WWW-Authenticate": "Bearer"})
    try:
        body, signature = authorization[7:].split(".")
        expected = hmac.new(session_key(), body.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError()
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if payload["exp"] <= time.time():
            raise ValueError()
        user = db.get(models.User, int(payload["sub"]))
        if not user or not hmac.compare_digest(payload["pwd"], password_version(user)):
            raise ValueError()
    except (ValueError, TypeError, KeyError, UnicodeError):
        raise HTTPException(401, "Session expired; please sign in") from None
    if user.is_banned:
        raise HTTPException(403, "Користувача заблоковано")
    request.state.user = user
    return user


def validate_init_data(raw):
    token = bot_token()
    if not token:
        raise HTTPException(503, "Telegram login is not configured")
    try:
        if not raw or len(raw) > 16384:
            raise ValueError()
        pairs = parse_qsl(raw, keep_blank_values=True, strict_parsing=True)
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError()
        received = fields.pop("hash")
        check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
        secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, received):
            raise ValueError()
        age = time.time() - int(fields["auth_date"])
        if age < -30 or age > 3600:
            raise ValueError()
        user = json.loads(fields["user"])
        if not isinstance(user, dict) or type(user.get("id")) is not int or user["id"] <= 0:
            raise ValueError()
        return user
    except (ValueError, KeyError, TypeError):
        raise HTTPException(401, "Invalid or expired Telegram initData; reopen the Mini App") from None


# Existing caller IDs remain in the contract, but can only refer to the signed-in user.
# Resource ownership and administrator roles are additionally checked in main.py.
PUBLIC = {"root", "health", "readiness", "register_user", "login_user", "telegram_login",
          "telegram_start_sync", "telegram_webhook", "search_user_by_username", "get_user_reviews"}
PERSONALIZED = {"get_products", "get_product", "get_public_profile"}
PATH_OWNER = {"get_user", "update_user_profile", "get_user_stats", "get_user_notifications",
              "read_all_notifications", "get_my_products", "get_my_sold_products",
              "get_my_archived_products", "get_purchase_requests", "get_purchase_history",
              "get_cart", "get_favorites", "get_verification_status", "submit_verification"}
BODY_OWNER = {"create_product": "seller_id", "update_product": "seller_id",
              "add_to_cart": "user_id", "buy_product": "buyer_id", "decide_order": "seller_id",
              "buyer_report_missing_product": "actor_id", "seller_report_buyer_delay": "actor_id",
              "create_review": "buyer_id", "create_suggestion": "user_id",
              "create_report": "reporter_id", "add_to_favorites": "user_id"}
QUERY_OWNER = {"cancel_order": "buyer_id", "delete_product": "user_id",
               "restore_product": "user_id", "remove_cart_item": "user_id",
               "buy_all_from_cart": "user_id", "confirm_order_received": "buyer_id",
               "remove_from_favorites": "user_id"}


async def authorize_request(request: Request, db: Session = Depends(get_db)):
    name = request.scope["route"].name
    if name in PUBLIC:
        return
    if name in PERSONALIZED and request.query_params.get("current_user_id") is None:
        return
    user = authenticated_user(request, db)
    if name in PERSONALIZED:
        claimed = request.query_params.get("current_user_id")
    elif request.url.path.startswith("/admin/"):
        if not user.is_admin:
            raise HTTPException(403, "Немає доступу до адмінки")
        claimed = request.query_params.get("current_admin_id")
    elif name in PATH_OWNER:
        claimed = request.path_params.get("user_id")
    elif name in BODY_OWNER:
        try:
            body = await request.json()
        except (ValueError, UnicodeError):
            raise HTTPException(422, "Invalid JSON body") from None
        if not isinstance(body, dict):
            raise HTTPException(422, "Expected an object")
        claimed = body.get(BODY_OWNER[name])
    elif name in QUERY_OWNER:
        claimed = request.query_params.get(QUERY_OWNER[name])
    else:
        raise HTTPException(403, "Access policy is not configured")
    if str(claimed) != str(user.id):
        raise HTTPException(403, "Ці дані вам не належать")
