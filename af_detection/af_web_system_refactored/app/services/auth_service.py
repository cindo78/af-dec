# -*- coding: utf-8 -*-
"""账号、昵称、密码哈希与 Session 相关服务。"""
import hashlib
import re
import secrets
from typing import Optional, Dict, Any

from fastapi import HTTPException

from app.db.database import get_conn, now_str

ACCOUNT_RE = re.compile(r"^\d{11}$")
PASSWORD_RE = re.compile(r"^\d{6,}$")


def validate_account(account: str) -> str:
    account = (account or "").strip()
    if not ACCOUNT_RE.fullmatch(account):
        raise HTTPException(status_code=400, detail="账号必须是11位数字")
    return account


def validate_password(password: str) -> str:
    password = (password or "").strip()
    if not PASSWORD_RE.fullmatch(password):
        raise HTTPException(status_code=400, detail="密码必须是至少6位数字")
    return password


def validate_display_name(display_name: str) -> str:
    display_name = (display_name or "").strip()
    if not (1 <= len(display_name) <= 20):
        raise HTTPException(status_code=400, detail="用户名/昵称长度应为1到20个字符")
    return display_name


def hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    if salt is None:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120000)
    return dk.hex(), salt


def verify_password(password: str, password_hash: str, salt: str) -> bool:
    calc, _ = hash_password(password, salt)
    return secrets.compare_digest(calc, password_hash)


def public_user(row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "account": row["account"],
        "display_name": row["display_name"] or row["account"],
        "created_at": row["created_at"],
    }


def create_user(account: str, password: str, display_name: str) -> int:
    account = validate_account(account)
    password = validate_password(password)
    display_name = validate_display_name(display_name)
    password_hash, salt = hash_password(password)
    try:
        with get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO users(account, display_name, password_hash, salt, created_at) VALUES (?, ?, ?, ?, ?)",
                (account, display_name, password_hash, salt, now_str()),
            )
            return int(cur.lastrowid)
    except Exception as exc:
        if "UNIQUE" in str(exc).upper():
            raise HTTPException(status_code=400, detail="该账号已注册")
        raise


def authenticate(account: str, password: str) -> Optional[Dict[str, Any]]:
    account = validate_account(account)
    password = validate_password(password)
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE account=?", (account,)).fetchone()
        if row is None:
            return None
        if not verify_password(password, row["password_hash"], row["salt"]):
            return None
        return public_user(row)


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO sessions(token, user_id, created_at) VALUES (?, ?, ?)",
            (token, user_id, now_str()),
        )
    return token


def get_user_by_token(token: Optional[str]) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.account, u.display_name, u.created_at
            FROM sessions s JOIN users u ON s.user_id = u.id
            WHERE s.token=?
            """,
            (token,),
        ).fetchone()
        return public_user(row) if row else None


def delete_session(token: Optional[str]) -> None:
    if not token:
        return
    with get_conn() as conn:
        conn.execute("DELETE FROM sessions WHERE token=?", (token,))


def update_user(user_id: int, display_name: Optional[str] = None, password: Optional[str] = None) -> Dict[str, Any]:
    with get_conn() as conn:
        if display_name is not None and display_name.strip():
            conn.execute("UPDATE users SET display_name=? WHERE id=?", (validate_display_name(display_name), user_id))
        if password is not None and password.strip():
            password = validate_password(password)
            password_hash, salt = hash_password(password)
            conn.execute("UPDATE users SET password_hash=?, salt=? WHERE id=?", (password_hash, salt, user_id))
        row = conn.execute("SELECT id, account, display_name, created_at FROM users WHERE id=?", (user_id,)).fetchone()
        return public_user(row)
