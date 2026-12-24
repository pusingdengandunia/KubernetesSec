"""Zero-Trust Backend API reading credentials exclusively from Vault-rendered tmpfs files."""

from __future__ import annotations

import hmac
import logging
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import psycopg
from fastapi import FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field

SECRET_DIR = Path(os.getenv("SECRET_DIR", "/vault/secrets"))
DB_HOST = os.getenv("DB_HOST", "postgres.app.svc.cluster.local")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "appdb")

REQUIRED_SECRET_FILES = ("db_user", "db_password", "api_key")


def _read_secret(name: str) -> str:
    """Read a secret from tmpfs on demand so rotations take effect without hardcoded defaults."""
    path = SECRET_DIR / name
    if not path.is_file():
        raise RuntimeError(f"Required secret file missing: {name}")
    value = path.read_text(encoding="utf-8").strip()
    if not value:
        raise RuntimeError(f"Required secret file is empty: {name}")
    return value


class SecretRedactionFilter(logging.Filter):
    """Defense-in-depth filter to redact live secret values from log output."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = message
        for name in REQUIRED_SECRET_FILES:
            try:
                val = _read_secret(name)
            except RuntimeError:
                continue
            if len(val) >= 4 and val in redacted:
                redacted = redacted.replace(val, "[REDACTED]")
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("backend")
logger.addFilter(SecretRedactionFilter())

app = FastAPI(title="K8s Security Lab Backend", version="1.0.0", docs_url=None, redoc_url=None)


class ItemCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)


@contextmanager
def get_db_connection() -> Iterator[psycopg.Connection]:
    db_user = _read_secret("db_user")
    db_password = _read_secret("db_password")
    conn = psycopg.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=db_user,
        password=db_password,
        connect_timeout=5,
    )
    try:
        yield conn
    finally:
        conn.close()


def _ensure_schema(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                id SERIAL PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
    conn.commit()


@app.get("/healthz")
def healthz() -> dict[str, str]:
    """Liveness probe: checks process responsiveness without exposing internal state."""
    return {"status": "ok"}


@app.get("/readyz")
def readyz() -> dict[str, str]:
    """Readiness probe: confirms Vault secrets are present and PostgreSQL accepts connections."""
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        return {"status": "ready"}
    except Exception as exc:
        logger.warning("Readiness check failed: %s", exc.__class__.__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="dependencies_unavailable",
        ) from exc


@app.get("/api/status")
def api_status() -> dict[str, object]:
    secrets_present = {name: (SECRET_DIR / name).is_file() for name in REQUIRED_SECRET_FILES}
    db_connected = False
    try:
        with get_db_connection() as conn:
            _ensure_schema(conn)
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
            db_connected = True
    except Exception as exc:
        logger.warning("Database status check failed: %s", exc.__class__.__name__)
    return {
        "service": "backend",
        "secrets_present": secrets_present,
        "database_connected": db_connected,
        "db_host": DB_HOST,
        "db_name": DB_NAME,
    }


@app.get("/api/items")
def list_items() -> dict[str, list[dict[str, object]]]:
    try:
        with get_db_connection() as conn:
            _ensure_schema(conn)
            with conn.cursor() as cur:
                cur.execute("SELECT id, name, created_at FROM items ORDER BY id DESC LIMIT 50")
                rows = cur.fetchall()
    except Exception as exc:
        logger.error("Failed to query items: %s", exc.__class__.__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="database_error",
        ) from exc

    return {
        "items": [{"id": r[0], "name": r[1], "created_at": r[2].isoformat()} for r in rows],
    }


@app.post("/api/items", status_code=status.HTTP_201_CREATED)
def create_item(payload: ItemCreate) -> dict[str, object]:
    try:
        with get_db_connection() as conn:
            _ensure_schema(conn)
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO items (name) VALUES (%s) RETURNING id, name",
                    (payload.name,),
                )
                row = cur.fetchone()
            conn.commit()
    except Exception as exc:
        logger.error("Failed to create item: %s", exc.__class__.__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="database_error",
        ) from exc

    logger.info("Created item id=%s", row[0])
    return {"id": row[0], "name": row[1]}


@app.get("/api/external-check")
def external_check(x_api_key: str | None = Header(default=None)) -> dict[str, str]:
    """Protected endpoint validating a Vault-managed API key using constant-time comparison."""
    try:
        expected_key = _read_secret("api_key")
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="secret_unavailable",
        ) from exc

    if not x_api_key or not hmac.compare_digest(x_api_key, expected_key):
        logger.warning("Unauthorized attempt on /api/external-check")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_api_key",
        )
    return {"status": "authorized", "message": "API key verified against Vault-managed secret"}
