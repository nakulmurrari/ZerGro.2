import hashlib
import hmac
import os
import secrets
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

import psycopg

DATABASE_URL = os.getenv("DATABASE_URL")
DEFAULT_AUTH_DATABASE_PATH = (
    Path(tempfile.gettempdir()) / "zergro" / "auth.sqlite3"
    if os.getenv("VERCEL") == "1"
    else Path.home() / ".zergro" / "auth.sqlite3"
)
AUTH_DATABASE_PATH = Path(
    os.getenv(
        "AUTH_DATABASE_PATH",
        str(DEFAULT_AUTH_DATABASE_PATH),
    )
)

_ACCOUNTS = (
    {
        "user_id": "planner",
        "role": "demand_planner",
        "access_code": "140000",
        "identifier": "nakulmurrai41@gmail.com",
        "store_id": None,
        "display_name": "Demand Planner",
        "password_hash": "pbkdf2_sha256$310000$784b368896d5af01eaa201fb06bad35b$98510fa92256935869022641c5b90616406add3ad2e653a14cc50662ad813169",
    },
    {
        "user_id": "shop-S1",
        "role": "shop_network",
        "access_code": "150000",
        "identifier": "S1",
        "store_id": "S1",
        "display_name": "Shop S1",
        "password_hash": "pbkdf2_sha256$310000$7e6e6fdcc11518c2bcb07dc265c73380$da0f8383ca45a178ce62e4fe725b43dc91920400ff851757e6d0daf2d40b77ad",
    },
    {
        "user_id": "shop-S2",
        "role": "shop_network",
        "access_code": "150000",
        "identifier": "S2",
        "store_id": "S2",
        "display_name": "Shop S2",
        "password_hash": "pbkdf2_sha256$310000$ddb7ca74a07f0197dc6760a02f912b28$4d4e3ff3b3f8b8a99421bc3c913be50930e77df2960863fb0785beac5ebf7570",
    },
    {
        "user_id": "shop-S3",
        "role": "shop_network",
        "access_code": "150000",
        "identifier": "S3",
        "store_id": "S3",
        "display_name": "Shop S3",
        "password_hash": "pbkdf2_sha256$310000$aa2fa99ecd52bd41a94290c4a890f17b$4e1d07d9937349204718af37b5baac29336497adb4c5c5c45ff92972ab78f896",
    },
    {
        "user_id": "shop-S4",
        "role": "shop_network",
        "access_code": "150000",
        "identifier": "S4",
        "store_id": "S4",
        "display_name": "Shop S4",
        "password_hash": "pbkdf2_sha256$310000$b0723533a2b6f44bdb2a1ae3a59a86c5$4e98100ea9c1cca01e8f48ffdf1ff43cb83150dc1436222d13a9ec71cef1fa83",
    },
    {
        "user_id": "shop-S5",
        "role": "shop_network",
        "access_code": "150000",
        "identifier": "S5",
        "store_id": "S5",
        "display_name": "Shop S5",
        "password_hash": "pbkdf2_sha256$310000$b340356f6a720a9271b62aaf761e8ca0$5b28604c7edc93af2b52e0ea6b1f3b6944c1d4c8438a809246316ae5efd565e8",
    },
)


@contextmanager
def _sqlite_connection() -> Iterator[sqlite3.Connection]:
    AUTH_DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(AUTH_DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _seed_sqlite(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS auth_users (
            user_id TEXT PRIMARY KEY,
            role TEXT NOT NULL,
            access_code TEXT NOT NULL,
            identifier TEXT NOT NULL,
            store_id TEXT,
            display_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            UNIQUE (role, identifier)
        );
        CREATE TABLE IF NOT EXISTS auth_sessions (
            token_hash TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES auth_users(user_id) ON DELETE CASCADE,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )
    for account in _ACCOUNTS:
        connection.execute(
            """
            INSERT INTO auth_users
                (user_id, role, access_code, identifier, store_id, display_name, password_hash, active)
            VALUES
                (:user_id, :role, :access_code, :identifier, :store_id, :display_name, :password_hash, 1)
            ON CONFLICT(user_id) DO UPDATE SET
                role = excluded.role,
                access_code = excluded.access_code,
                identifier = excluded.identifier,
                store_id = excluded.store_id,
                display_name = excluded.display_name,
                password_hash = excluded.password_hash,
                active = 1
            """,
            account,
        )
    connection.execute(
        "DELETE FROM auth_users WHERE user_id NOT IN (?, ?, ?, ?, ?, ?)",
        tuple(account["user_id"] for account in _ACCOUNTS),
    )


def _seed_postgres(connection: psycopg.Connection[Any]) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS auth_users (
                user_id TEXT PRIMARY KEY,
                role TEXT NOT NULL,
                access_code TEXT NOT NULL,
                identifier TEXT NOT NULL,
                store_id TEXT,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                active BOOLEAN NOT NULL DEFAULT TRUE,
                UNIQUE (role, identifier)
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS auth_sessions (
                token_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES auth_users(user_id) ON DELETE CASCADE,
                expires_at TIMESTAMPTZ NOT NULL,
                created_at TIMESTAMPTZ NOT NULL
            )
            """
        )
        for account in _ACCOUNTS:
            cursor.execute(
                """
                INSERT INTO auth_users
                    (user_id, role, access_code, identifier, store_id, display_name, password_hash, active)
                VALUES
                    (%(user_id)s, %(role)s, %(access_code)s, %(identifier)s, %(store_id)s,
                     %(display_name)s, %(password_hash)s, TRUE)
                ON CONFLICT (user_id) DO UPDATE SET
                    role = EXCLUDED.role,
                    access_code = EXCLUDED.access_code,
                    identifier = EXCLUDED.identifier,
                    store_id = EXCLUDED.store_id,
                    display_name = EXCLUDED.display_name,
                    password_hash = EXCLUDED.password_hash,
                    active = TRUE
                """,
                account,
            )
        cursor.execute(
            "DELETE FROM auth_users WHERE user_id NOT IN (%s, %s, %s, %s, %s, %s)",
            tuple(account["user_id"] for account in _ACCOUNTS),
        )


def initialize_auth_database() -> None:
    if DATABASE_URL:
        with psycopg.connect(DATABASE_URL) as connection:
            _seed_postgres(connection)
        return

    with _sqlite_connection() as connection:
        _seed_sqlite(connection)


def _verify_password(password: str, encoded_hash: str) -> bool:
    try:
        algorithm, rounds, salt_hex, expected_hex = encoded_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(rounds),
        )
        return hmac.compare_digest(actual.hex(), expected_hex)
    except (ValueError, TypeError):
        return False


def authenticate_user(
    role: str,
    access_code: str,
    identifier: str,
    password: str,
) -> dict[str, Any] | None:
    normalized_identifier = (
        identifier.strip().upper()
        if role == "shop_network"
        else identifier.strip().casefold()
    )
    query = """
        SELECT user_id, role, identifier, store_id, display_name, password_hash
        FROM auth_users
        WHERE role = %s AND access_code = %s AND identifier = %s AND active = TRUE
    """
    if DATABASE_URL:
        with psycopg.connect(DATABASE_URL) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    query,
                    (role, access_code, normalized_identifier),
                )
                row = cursor.fetchone()
    else:
        query = query.replace("%s", "?").replace("TRUE", "1")
        with _sqlite_connection() as connection:
            row = connection.execute(
                query,
                (role, access_code, normalized_identifier),
            ).fetchone()

    if row is None or not _verify_password(password, row["password_hash"] if isinstance(row, sqlite3.Row) else row[5]):
        return None

    if isinstance(row, sqlite3.Row):
        user_id, user_role, user_identifier, store_id, display_name = (
            row["user_id"],
            row["role"],
            row["identifier"],
            row["store_id"],
            row["display_name"],
        )
    else:
        user_id, user_role, user_identifier, store_id, display_name = row[:5]

    return {
        "user_id": user_id,
        "role": user_role,
        "identifier": user_identifier,
        "store_id": store_id,
        "name": display_name,
    }


def create_session(user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=8)
    if DATABASE_URL:
        with psycopg.connect(DATABASE_URL) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO auth_sessions (token_hash, user_id, expires_at, created_at) VALUES (%s, %s, %s, %s)",
                    (token_hash, user_id, expires_at, now),
                )
    else:
        with _sqlite_connection() as connection:
            connection.execute(
                "INSERT INTO auth_sessions (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
                (token_hash, user_id, expires_at.isoformat(), now.isoformat()),
            )
    return token


def revoke_session(token: str) -> None:
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    if DATABASE_URL:
        with psycopg.connect(DATABASE_URL) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM auth_sessions WHERE token_hash = %s",
                    (token_hash,),
                )
    else:
        with _sqlite_connection() as connection:
            connection.execute(
                "DELETE FROM auth_sessions WHERE token_hash = ?",
                (token_hash,),
            )
