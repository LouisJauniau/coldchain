"""Sends the readings of the real cold room to Kafka, in the project's message format, in the order of their times.

    python -m evaluation.replay_kafka          then run the job on them (see README, "The real cold room")

Writes to TOPIC_READINGS and PG_DB as set in the environment: use names of their own, not the ones of the demo."""
import heapq
import json
import sys

from confluent_kafka import Producer

from coldchain import config, db

from . import real_data
from .replay import LIMITS

if __name__ == "__main__":
    if config.TOPIC_READINGS == "sensor.readings":
        sys.exit("set TOPIC_READINGS and PG_DB to other names first: these readings date from 2024")
    with db.connect() as conn:
        conn.execute("""INSERT INTO rooms (room_id, name, product_type, temp_min, temp_max, hum_min, hum_max, hold_min, tolerate_min)
                        VALUES ('REAL', 'Hohenheim', 'laboratory', %(temp_min)s, %(temp_max)s, %(hum_min)s, %(hum_max)s, %(hold_min)s, %(tolerate_min)s)
                        ON CONFLICT DO NOTHING""", LIMITS)
        conn.execute("DELETE FROM rooms WHERE room_id <> 'REAL'")
    p = Producer({"bootstrap.servers": config.KAFKA_BOOTSTRAP, "broker.address.family": "v4", "acks": "all", "enable.idempotence": True,
                  "compression.type": "lz4", "linger.ms": 50})
    def lines(k, d):
        d = d[d.index >= "2024-09-02 11:00"]
        for t, temp, hum in zip(d.index, d["temperature"], d["humidity"]):
            yield t, f"S0{k}", temp, hum
    n = 0
    for t, s, temp, hum in heapq.merge(*(lines(k, d) for k, d in real_data.readings().items())):
        v = {"event_id": f"{s}-{t.value}", "sensor_id": s, "room_id": "REAL", "event_ts": t.isoformat().replace("+00:00", "Z"),
             "temperature": temp, "humidity": hum}
        while True:
            try:
                p.produce(config.TOPIC_READINGS, key=s, value=json.dumps(v))
                break
            except BufferError:
                p.poll(0.1)
        n += 1
        if n % 1000 == 0:
            p.poll(0)
    p.flush()
    print(n, "real readings sent to", config.TOPIC_READINGS)
