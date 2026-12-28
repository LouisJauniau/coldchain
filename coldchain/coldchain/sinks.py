"""foreachBatch sinks: write each micro-batch into TimescaleDB.

Every row has a business key made of event times only (sensor + minute, room + window, room + kind + start of the
incident) and is written with INSERT ... ON CONFLICT DO UPDATE, one transaction per micro-batch. Spark re-runs the
last uncommitted micro-batch after a crash: the same rows are written again over themselves. Delivery is therefore
at-least-once and the effect is exactly-once.

`written_at` is the only wall-clock value. The first insert sets it, a replay keeps it."""
import json
import threading
from datetime import datetime, timezone

from . import db

_local = threading.local()


def _db():
    """One connection per thread, reopened after an error: the queries call their sinks at the same time from
    different threads of the driver, a shared connection would mix their transactions."""
    c = getattr(_local, "conn", None)
    if c is None or c.closed or c.broken:
        c = _local.conn = db.connect()
    return c


def _us(us):
    # times travel as microseconds since 1970: PySpark would turn timestamps into naive local datetimes
    return None if us is None else datetime.fromtimestamp(us / 1e6, timezone.utc)


def _minute(m):
    return None if m is None else datetime.fromtimestamp(m * 60, timezone.utc)


def upsert(cur, table, key, rows, keep=("written_at",)):
    if not rows:
        return
    cols = list(rows[0])
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in cols if c not in key and c not in keep)
    cur.executemany(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(f'%({c})s' for c in cols)}) "
                    f"ON CONFLICT ({', '.join(key)}) DO UPDATE SET {updates}", rows)


def _write(table, key, times):
    def sink(batch_df, batch_id):
        rows = [r.asDict() for r in batch_df.collect()]          # a few hundred rows at most: aggregates, not readings
        if not rows:
            return
        for r in rows:
            for t in times:
                r[t] = _us(r[t])
        conn = _db()
        with conn.transaction(), conn.cursor() as cur:
            upsert(cur, table, key, rows)
    return sink


write_room_windows = _write("room_windows", ("room_id", "window_start"), ("window_start", "window_end", "last_event_ts"))
write_sensor_minutes = _write("sensor_minutes", ("sensor_id", "minute"), ("minute", "last_event_ts"))


def monitor_rows(records):
    """Output of the operator -> (rows of room_minutes, rows of incidents). An incident may change several times in
    one micro-batch: only its last state is kept."""
    minutes, incidents = {}, {}
    for what, payload in records:
        p = json.loads(payload)
        if what == "minute":
            p["arrived_at"] = _us(p.pop("arrived_us"))
            p["minute"] = _minute(p["minute"])
            minutes[p["room_id"], p["minute"]] = p
        else:
            p["opened_at"], p["closed_at"] = _minute(p["opened_at"]), _minute(p["closed_at"])
            # a decision about a minute is taken when that minute is over
            p["detected_at"] = _minute(p["detected_at"] + 1)
            p["critical_at"] = None if p["critical_at"] is None else _minute(p["critical_at"] + 1)
            incidents[p["room_id"], p["kind"], p["sensor_id"], p["opened_at"]] = p
    return list(minutes.values()), list(incidents.values())


def write_monitor(batch_df, batch_id):
    minutes, incidents = monitor_rows([(r["what"], r["payload"]) for r in batch_df.collect()])
    if not minutes and not incidents:
        return
    conn = _db()
    with conn.transaction(), conn.cursor() as cur:
        upsert(cur, "room_minutes", ("room_id", "minute"), minutes)
        upsert(cur, "incidents", ("room_id", "kind", "sensor_id", "opened_at"), incidents)
