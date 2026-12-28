"""Checks the results against the log in Kafka, by an independent path.

    python -m coldchain.verify            (docker compose run --rm tools python -m coldchain.verify)

Kafka is the system of record. This tool reads the whole topic again with a plain consumer and plain Python (no
Spark), applies the same rules and compares, up to the last minute decided by the job:

    1. every sensor-minute: number of readings and average
    2. every incident: the monitor is run again on those minutes and must find the same ones, with the same dates

A difference is legitimate in one case only: a reading that reached Kafka after the watermark had passed its
minute was dropped by the job. Those are counted from the arrival times stamped by Kafka."""
import argparse
import json
import time
from collections import defaultdict
from datetime import datetime, timezone

from confluent_kafka import Consumer, TopicPartition

from . import config, db
from .detect import RoomMonitor
from .sinks import monitor_rows

LIMITS = ("temp_min", "temp_max", "hum_min", "hum_max", "hold_min", "tolerate_min")
WATERMARK_S = float(config.WATERMARK.split()[0]) * (60 if "minute" in config.WATERMARK else 1)


def read_topic():
    """Every message of the topic at this moment, as (arrival in s, key, value)."""
    c = Consumer({"bootstrap.servers": config.KAFKA_BOOTSTRAP, "group.id": f"verify-{time.time()}",
                  "enable.auto.commit": False, "broker.address.family": "v4"})
    parts = c.list_topics(config.TOPIC_READINGS, timeout=10).topics[config.TOPIC_READINGS].partitions
    ends, starts = {}, []
    for p in parts:
        low, high = c.get_watermark_offsets(TopicPartition(config.TOPIC_READINGS, p), timeout=10)
        if high > low:
            ends[p] = high
            starts.append(TopicPartition(config.TOPIC_READINGS, p, low))
    c.assign(starts)
    out = []
    while ends:
        batch = c.consume(10000, timeout=5.0)
        if not batch:
            break
        for m in batch:
            if m.error():
                continue
            if m.partition() in ends and m.offset() < ends[m.partition()]:
                out.append((m.timestamp()[1] / 1000.0, m.key(), m.value()))
            if m.offset() >= ends.get(m.partition(), 1 << 62) - 1:
                del ends[m.partition()]
    c.close()
    return out


def parse(key, raw, arrival):
    """(event_id, sensor, room, event time, temperature, humidity), or None: the rules of coldchain.pipeline.check."""
    try:
        e = json.loads(raw)
        t = datetime.fromisoformat(e["event_ts"].replace("Z", "+00:00")).timestamp()
        temp, hum = float(e["temperature"]), float(e["humidity"])
        if (e["event_id"] and e["room_id"] and key.decode() == e["sensor_id"] and -60 <= temp <= 80 and 0 <= hum <= 100
                and t - arrival <= config.FUTURE_TOLERANCE_S):
            return e["event_id"], e["sensor_id"], e["room_id"], t, temp, hum
    except (ValueError, TypeError, KeyError, AttributeError):
        pass
    return None


def main(argv=None):
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args(argv)
    with db.connect() as conn:                        # the end first, then Kafka: everything before it is in the topic
        end = conn.execute("SELECT max(minute) FROM room_minutes").fetchone()[0]
        end_min = int(end.timestamp() // 60)
        minutes_db = {(s, int(m.timestamp() // 60)): (n, t) for s, m, n, t in conn.execute(
            "SELECT sensor_id, minute, n_readings, temp FROM sensor_minutes WHERE minute <= %s", (end,))}
        inc_db = {(r, k, s, o): (d, c if c and c <= end else None) for r, k, s, o, d, c in conn.execute(
            "SELECT room_id, kind, sensor_id, opened_at, detected_at, closed_at FROM incidents")}
        limits = {r[0]: dict(zip(LIMITS, r[1:])) for r in conn.execute(f"SELECT room_id, {', '.join(LIMITS)} FROM rooms")}
    msgs = read_topic()
    seen, invalid, duplicates, late, newest = set(), 0, 0, defaultdict(int), 0.0
    agg = defaultdict(lambda: [0, 0.0, 0.0, 1e9, -1e9, 1e9, -1e9])
    for arrival, key, raw in sorted(msgs, key=lambda m: m[0]):
        r = parse(key, raw, arrival)
        if r is None:
            invalid += 1
            continue
        eid, sensor, room, t, temp, hum = r
        if (eid, t) in seen:                        # the same reading again: same id and same time
            duplicates += 1
            continue
        seen.add((eid, t))
        minute = int(t // 60)
        if t < newest - WATERMARK_S:                # older than the watermark when it arrived: the job may drop it
            late[sensor, minute] += 1
        newest = max(newest, t)
        if minute > end_min:
            continue
        x = agg[room, sensor, minute]
        x[0] += 1; x[1] += temp; x[2] += hum
        x[3] = min(x[3], temp); x[4] = max(x[4], temp); x[5] = min(x[5], hum); x[6] = max(x[6], hum)

    truth = {(s, m): (x[0], x[1] / x[0]) for (_, s, m), x in agg.items()}
    equal = explained = 0
    wrong = []
    for k in truth.keys() | minutes_db.keys():
        a, b = truth.get(k, (0, None)), minutes_db.get(k, (0, None))
        if a[0] == b[0] and abs((a[1] or 0) - (b[1] or 0)) < 1e-6:
            equal += 1
        elif 0 < a[0] - b[0] <= late.get(k, 0):
            explained += 1
        else:
            wrong.append((k, a, b))
    print(f"read {len(msgs)} messages of {config.TOPIC_READINGS}: {len(seen)} valid readings, {duplicates} duplicates, {invalid} invalid")
    print(f"sensor-minutes until {end:%Y-%m-%d %H:%M} UTC: {equal} equal (count and average), {explained} short by late readings, {len(wrong)} different")
    for k, a, b in sorted(wrong)[:10]:
        print(f"   {k[0]} {datetime.fromtimestamp(k[1] * 60, timezone.utc):%m-%d %H:%M}  kafka {a}  stored {b}  late {late.get(k, 0)}")

    per_room = defaultdict(lambda: defaultdict(dict))
    for (room, s, m), x in agg.items():
        per_room[room][m][s] = dict(temp=x[1] / x[0], hum=x[2] / x[0], min_temp=x[3], max_temp=x[4], min_hum=x[5], max_hum=x[6])
    records = []
    for room, by_min in per_room.items():
        mon = RoomMonitor(room)
        lim = limits.get(room, {})
        for m in sorted(by_min):
            records += [("incident", json.dumps(e)) for e in mon.step(m, dict(sorted(by_min[m].items())), lim)[1]]
        records += [("incident", json.dumps(e)) for e in mon.step(end_min, {}, lim)[1]]
    mine = {(i["room_id"], i["kind"], i["sensor_id"], i["opened_at"]): (i["detected_at"], i["closed_at"]) for i in monitor_rows(records)[1]}
    same = sum(mine.get(k) == v for k, v in inc_db.items())
    diff = [k for k in mine.keys() | inc_db.keys() if mine.get(k) != inc_db.get(k)]
    print(f"incidents: {len(inc_db)} stored, {len(mine)} recomputed from Kafka, {same} identical, {len(diff)} different")
    for k in sorted(diff, key=str)[:10]:
        print("  ", *map(str, k), " kafka:", *map(str, mine.get(k, ["absent"])), " stored:", *map(str, inc_db.get(k, ["absent"])))
    return 0 if not wrong and not diff else 1


if __name__ == "__main__":
    raise SystemExit(main())
