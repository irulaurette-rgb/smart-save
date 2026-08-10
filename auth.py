"""Authentication for Turizigame.

Two credential systems:

1. Website login  - signup / login issues a bearer token stored in the
   auth_tokens table. The frontend sends it as "Authorization: Bearer <token>".

2. Partner API keys - a partner (bank / aggregator / developer) registers for
   a 64-character API key and sends it as "X-API-Key: <key>".
"""

import re
import secrets
from datetime import datetime, timedelta
from functools import wraps
from typing import Any, Dict, List, Optional, Tuple

from flask import g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

import config
import db

EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
# Rwanda mobile numbers: +2507XXXXXXXX or 07XXXXXXXX (10 digits after 0/250).
PHONE_RE = re.compile(r'^(\+250|0)7[0-9]{8}$')
# Bank card number printed on the card (13-19 digits).
CARD_RE = re.compile(r'^[0-9]{13,19}$')
PASSWORD_MIN = 8


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def validate_signup(data: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """Validate a signup payload; returns (clean_payload, errors)."""
    errors: List[str] = []
    payload = {
        'full_name': (data.get('fullName') or '').strip(),
        'email': (data.get('email') or '').strip().lower(),
        'phone': (data.get('phone') or '').replace(' ', '').strip(),
        'momo_provider': (data.get('momoProvider') or '').strip(),
        'bank_name': (data.get('bankName') or '').strip(),
        'bank_card_number': (data.get('bankCardNumber') or '').replace(' ', '').strip(),
        'password': str(data.get('password') or ''),
    }

    if not payload['full_name']:
        errors.append('Full name is required.')
    elif len(payload['full_name']) > 150:
        errors.append('Full name is too long.')

    if not payload['email']:
        errors.append('Email is required.')
    elif len(payload['email']) > 150:
        errors.append('Email is too long.')
    elif not EMAIL_RE.fullmatch(payload['email']):
        errors.append('Please provide a valid email address.')

    if not payload['phone']:
        errors.append('Mobile money number is required.')
    elif not PHONE_RE.fullmatch(payload['phone']):
        errors.append('Mobile money number must be a valid Rwanda number (e.g. 0788xxxxxx or +250788xxxxxx).')

    if payload['momo_provider'] not in ('MTN MoMo', 'Airtel Money'):
        errors.append('Choose a mobile money provider.')

    if payload['bank_name'] not in ('BPR', 'GT Bank', 'Equity Bank'):
        errors.append('Choose a bank.')

    if not payload['bank_card_number']:
        errors.append('Bank card number is required.')
    elif not CARD_RE.fullmatch(payload['bank_card_number']):
        errors.append('Bank card number must be 13 to 19 digits.')

    if len(payload['password']) < PASSWORD_MIN:
        errors.append(f'Password must be at least {PASSWORD_MIN} characters.')

    return (payload, errors) if not errors else (None, errors)


# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------
def issue_token(user_id: int) -> str:
    """Create a login token for a user and store it in the database."""
    token = secrets.token_hex(32)
    expires_at = datetime.utcnow() + timedelta(days=config.TOKEN_TTL_DAYS)
    conn = db.get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            'INSERT INTO auth_tokens (user_id, token, expires_at) VALUES (%s, %s, %s)',
            (user_id, token, expires_at),
        )
        conn.commit()
        return token
    finally:
        cursor.close()
        conn.close()


def verify_token(token: str) -> Optional[Dict[str, Any]]:
    """Return the user dict for a valid, unexpired token, else None."""
    conn = db.get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT u.id, u.full_name, u.email, u.phone, u.momo_provider,
                   u.bank_name, u.bank_card_number
            FROM auth_tokens t
            JOIN users u ON u.id = t.user_id
            WHERE t.token = %s AND t.expires_at > UTC_TIMESTAMP()
            """,
            (token,),
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        conn.close()


def revoke_token(token: str) -> None:
    conn = db.get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute('DELETE FROM auth_tokens WHERE token = %s', (token,))
        conn.commit()
    finally:
        cursor.close()
        conn.close()


def _bearer_token() -> Optional[str]:
    header = request.headers.get('Authorization', '')
    if header.lower().startswith('bearer '):
        return header[7:].strip()
    return None


def require_auth(fn):
    """Route decorator: requires a valid login token (Authorization: Bearer ...)."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        token = _bearer_token()
        user = verify_token(token) if token else None
        if not user:
            return jsonify({'success': False, 'message': 'Please log in to continue.'}), 401
        g.user = user
        return fn(*args, **kwargs)
    return wrapper


# ---------------------------------------------------------------------------
# Partner API keys
# ---------------------------------------------------------------------------
def issue_api_key(partner_name: str) -> str:
    """Create a partner API key and store it in the database."""
    api_key = secrets.token_hex(32)
    conn = db.get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            'INSERT INTO api_keys (partner_name, api_key) VALUES (%s, %s)',
            (partner_name, api_key),
        )
        conn.commit()
        return api_key
    finally:
        cursor.close()
        conn.close()


def verify_api_key(api_key: str) -> Optional[str]:
    """Return the partner name for a valid API key, else None."""
    conn = db.get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            'SELECT partner_name FROM api_keys WHERE api_key = %s', (api_key,)
        )
        row = cursor.fetchone()
        if row:
            cursor.execute(
                'UPDATE api_keys SET last_used_at = NOW() WHERE api_key = %s', (api_key,)
            )
            conn.commit()
            return row[0]
        return None
    finally:
        cursor.close()
        conn.close()


def require_api_key(fn):
    """Route decorator: requires a valid partner API key (X-API-Key header)."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        api_key = (request.headers.get('X-API-Key') or '').strip()
        partner = verify_api_key(api_key) if api_key else None
        if not partner:
            return jsonify({'success': False, 'message': 'Invalid or missing API key.'}), 401
        g.partner = partner
        return fn(*args, **kwargs)
    return wrapper


# ---------------------------------------------------------------------------
# User helpers
# ---------------------------------------------------------------------------
def create_user(payload: Dict[str, Any]) -> int:
    """Insert a new user; returns the new user id. Raises on duplicate email."""
    conn = db.get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute('SELECT id FROM users WHERE email = %s', (payload['email'],))
        if cursor.fetchone():
            raise ValueError('An account with that email already exists.')
        cursor.execute(
            """
            INSERT INTO users
            (full_name, email, phone, momo_provider, bank_name, bank_card_number, password_hash)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                payload['full_name'], payload['email'], payload['phone'],
                payload['momo_provider'], payload['bank_name'],
                payload['bank_card_number'],
                generate_password_hash(payload['password']),
            ),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        cursor.close()
        conn.close()


def find_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    """Return a user row by email (with password_hash) or None."""
    conn = db.get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT id, full_name, email, phone, momo_provider, bank_name,
                   bank_card_number, password_hash
            FROM users WHERE email = %s
            """,
            (email,),
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        conn.close()


def check_password(user: Dict[str, Any], password: str) -> bool:
    return check_password_hash(user['password_hash'], password)