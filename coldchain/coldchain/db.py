"""Small database helpers (psycopg 3)."""
import json

import psycopg
import psycopg.sql

from . import config


def connect(autocommit=False, dbname=None):
    return psycopg.connect(**{**config.PG, "dbname": dbname or config.PG["dbname"]}, autocommit=autocommit, connect_timeout=5)


def create_database():
    """Creates the database PG_DB if it does not exist (used for rebuilds and tests beside the main one)."""
    name = config.PG["dbname"]
    with connect(autocommit=True, dbname="postgres") as conn:
        if conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone() is None:
            conn.execute(psycopg.sql.SQL("CREATE DATABASE {}").format(psycopg.sql.Identifier(name)))


def seed_rooms(conn, rooms):
    """Insert the rooms that are not there yet. Existing rows are left alone: an operator may have changed a range."""
    with conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO rooms (room_id, name, product_type, temp_min, temp_max, hum_min, hum_max, hold_min, tolerate_min)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (room_id) DO NOTHING""",
            [(r.room_id, r.name, r.product_type, r.temp_min, r.temp_max, r.hum_min, r.hum_max, r.hold_min, r.tolerate_min)
             for r in rooms])
    conn.commit()


def record_problem(conn, kind, started_at, ends_at=None, room_id=None, sensor_id=None, params=None):
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO injected_problems (kind, room_id, sensor_id, started_at, ends_at, params)
                       VALUES (%s, %s, %s, %s, %s, %s) RETURNING problem_id""",
                    (kind, room_id, sensor_id, started_at, ends_at, json.dumps(params or {})))
        (pid,) = cur.fetchone()
    conn.commit()
    return pid
