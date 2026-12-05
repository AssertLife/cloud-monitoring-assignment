"""Persist scan summaries in SQLite locally or PostgreSQL on AWS."""
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
import json
import os
import sqlite3
import time
from uuid import uuid4

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS scan_history (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    scanned_at TEXT NOT NULL,
    report TEXT NOT NULL
)
"""
CREATE_INDEX = """
CREATE INDEX IF NOT EXISTS scan_owner_time ON scan_history (owner, scanned_at DESC, id DESC)
"""


class ScanStore:
    def __init__(self, database_url="", sqlite_path="history.sqlite3", secret_arn=""):
        self.database_url = database_url
        self.sqlite_path = sqlite_path
        self.secret_arn = secret_arn
        self._cached_secret = None
        self._cache_expiry = 0
        self._secrets_client = None

    @property
    def postgres(self):
        return bool(self.database_url or self.secret_arn)

    def _credentials(self):
        if time.monotonic() >= self._cache_expiry:
            if self._secrets_client is None:
                import boto3
                from botocore.config import Config
                self._secrets_client = boto3.client(
                    "secretsmanager", region_name=os.environ["AWS_REGION"],
                    config=Config(connect_timeout=2, read_timeout=2, retries={"max_attempts": 1}),
                )
            response = self._secrets_client.get_secret_value(SecretId=self.secret_arn)
            self._cached_secret = json.loads(response["SecretString"])
            self._cache_expiry = time.monotonic() + 300
        return self._cached_secret

    def _open_postgres(self):
        import psycopg

        if self.database_url:
            return psycopg.connect(
                self.database_url, connect_timeout=3, client_encoding="UTF8",
                options="-c statement_timeout=3000",
            )
        for attempt in range(2):
            secret = self._credentials()
            try:
                return psycopg.connect(
                    host=os.environ["DB_HOST"], dbname=os.environ["DB_NAME"],
                    user=secret["username"], password=secret["password"], connect_timeout=3,
                    sslmode="verify-full", sslrootcert=os.environ["DB_CA_FILE"],
                    client_encoding="UTF8", options="-c statement_timeout=3000",
                )
            except psycopg.OperationalError as exc:
                # libpq may omit SQLSTATE on connection startup. Refresh only on an auth failure.
                if attempt or "password authentication failed" not in str(exc).lower():
                    raise
                self._cache_expiry = 0

    @contextmanager
    def connection(self):
        connection = self._open_postgres() if self.postgres else sqlite3.connect(self.sqlite_path, timeout=3)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _execute(self, connection, statement, args=()):
        if self.postgres:
            statement = statement.replace("?", "%s")
        return connection.execute(statement, args)

    def initialize(self):
        with self.connection() as connection:
            if self.postgres:
                connection.execute("SELECT pg_advisory_xact_lock(314159265)")
            connection.execute(CREATE_TABLE)
            connection.execute(CREATE_INDEX)

    def ready(self):
        with self.connection() as connection:
            connection.execute("SELECT id FROM scan_history LIMIT 1").fetchone()

    def save(self, owner, result):
        scan_id = uuid4().hex
        timestamp = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        with self.connection() as connection:
            self._execute(connection, "INSERT INTO scan_history VALUES (?, ?, ?, ?)",
                          (scan_id, owner, timestamp, json.dumps(asdict(result))))
        return scan_id

    def latest(self, owner):
        with self.connection() as connection:
            rows = self._execute(connection, """
                SELECT id, scanned_at, report FROM scan_history
                WHERE owner = ? ORDER BY scanned_at DESC, id DESC LIMIT 20
            """, (owner,)).fetchall()
        return [self._entry(row) for row in rows]

    def get(self, owner, scan_id):
        with self.connection() as connection:
            row = self._execute(connection, """
                SELECT id, scanned_at, report FROM scan_history WHERE owner = ? AND id = ?
            """, (owner, scan_id)).fetchone()
        return self._entry(row) if row else None

    @staticmethod
    def _entry(row):
        return {"id": row[0], "scanned_at": row[1][:19].replace("T", " ") + " UTC", **json.loads(row[2])}
