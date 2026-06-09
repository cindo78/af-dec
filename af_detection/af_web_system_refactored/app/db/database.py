# -*- coding: utf-8 -*-
"""SQLite 数据库封装与表结构初始化。"""
import json
import sqlite3
from datetime import datetime
from typing import Any, Dict

from app.core.config import DB_PATH


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def json_dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)


def json_loads(s: str, default: Any = None) -> Any:
    if s is None:
        return default
    try:
        return json.loads(s)
    except Exception:
        return default


def row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return dict(row)


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    try:
        rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
        return {r[1] for r in rows}
    except Exception:
        return set()


def _add_column_if_missing(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    if column not in _columns(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def init_db() -> None:
    """初始化数据库。包含对旧版 users/shares 表的轻量迁移。"""
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account TEXT UNIQUE,
                display_name TEXT,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                diagnosis TEXT NOT NULL,
                label INTEGER NOT NULL,
                confidence REAL NOT NULL,
                signal_length INTEGER NOT NULL,
                fs INTEGER NOT NULL,
                n_windows INTEGER NOT NULL,
                af_segments_json TEXT NOT NULL,
                windows_json TEXT NOT NULL,
                signal_preview_json TEXT NOT NULL,
                advice TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS shares (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                report_id INTEGER,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                anonymous INTEGER NOT NULL DEFAULT 0,
                likes INTEGER NOT NULL DEFAULT 0,
                is_hidden INTEGER NOT NULL DEFAULT 0,
                is_deleted INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(report_id) REFERENCES reports(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                share_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                content TEXT NOT NULL,
                is_deleted INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY(share_id) REFERENCES shares(id) ON DELETE CASCADE,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS share_likes (
                share_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (share_id, user_id),
                FOREIGN KEY(share_id) REFERENCES shares(id) ON DELETE CASCADE,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                actor_id INTEGER,
                type TEXT NOT NULL,
                share_id INTEGER,
                comment_id INTEGER,
                content TEXT NOT NULL,
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(actor_id) REFERENCES users(id) ON DELETE SET NULL,
                FOREIGN KEY(share_id) REFERENCES shares(id) ON DELETE CASCADE,
                FOREIGN KEY(comment_id) REFERENCES comments(id) ON DELETE CASCADE
            );
            """
        )

        # 兼容旧版本表结构。
        _add_column_if_missing(conn, "users", "account", "TEXT")
        _add_column_if_missing(conn, "users", "display_name", "TEXT")
        # 如果旧版 users 有 username 字段，将 username 迁移为 account/display_name。
        user_cols = _columns(conn, "users")
        if "username" in user_cols:
            conn.execute("UPDATE users SET account=username WHERE account IS NULL OR account='' ")
            conn.execute("UPDATE users SET display_name=username WHERE display_name IS NULL OR display_name='' ")
        conn.execute("UPDATE users SET display_name=account WHERE display_name IS NULL OR display_name='' ")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_account ON users(account)")

        _add_column_if_missing(conn, "shares", "is_hidden", "INTEGER NOT NULL DEFAULT 0")
        _add_column_if_missing(conn, "shares", "is_deleted", "INTEGER NOT NULL DEFAULT 0")
        _add_column_if_missing(conn, "shares", "updated_at", "TEXT")
        _add_column_if_missing(conn, "comments", "is_deleted", "INTEGER NOT NULL DEFAULT 0")
