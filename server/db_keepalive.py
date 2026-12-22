#!/usr/bin/env python3
"""
Lightweight Oracle Autonomous Database keepalive probe.
Opens a fresh connection, updates a single heartbeat row in SETTINGS,
reads it back, commits, and closes cleanly to prevent 7-day auto-stop.
"""

import datetime
import os
import sys
import oracledb

from db import DB_DSN, DB_PASS, DB_USER, WALLET_DIR, WALLET_PASS


def run_keepalive():
    kwargs = {
        "user": DB_USER,
        "password": DB_PASS,
        "dsn": DB_DSN,
        "tcp_connect_timeout": 10,
    }
    if WALLET_DIR and os.path.isdir(WALLET_DIR):
        kwargs["config_dir"] = WALLET_DIR
        kwargs["wallet_location"] = WALLET_DIR
        if WALLET_PASS:
            kwargs["wallet_password"] = WALLET_PASS

    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn = None
    cur = None
    try:
        conn = oracledb.connect(**kwargs)
        conn.call_timeout = 15000
        cur = conn.cursor()
        cur.execute(
            """
            MERGE INTO settings t
            USING (SELECT :1 AS k, :2 AS v FROM dual) s
            ON (t.key = s.k)
            WHEN MATCHED THEN UPDATE SET t.value = s.v
            WHEN NOT MATCHED THEN INSERT (key, value) VALUES (s.k, s.v)
            """,
            ("db_keepalive_ts", now_utc),
        )
        conn.commit()
        cur.execute("SELECT value FROM settings WHERE key = :1", ("db_keepalive_ts",))
        row = cur.fetchone()
        val = row[0] if row else None
        print(f"DB keepalive OK: db_keepalive_ts={val}")
    finally:
        if cur is not None:
            try:
                cur.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


if __name__ == "__main__":
    try:
        run_keepalive()
    except Exception as exc:
        print(f"DB keepalive FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
