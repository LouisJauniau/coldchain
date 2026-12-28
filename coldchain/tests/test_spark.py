"""The Spark side on small streams of files: validation, windows, lateness, duplicates, silent room.
Needs Java and Linux: docker compose run --rm tests"""
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

pyspark = pytest.importorskip("pyspark")
if os.name == "nt":
    pytest.skip("run in the container: docker compose run --rm tests", allow_module_level=True)

from pyspark.sql import functions as F

from coldchain import pipeline

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
SCHEMA = "key string, value string, arrival timestamp"


@pytest.fixture(scope="module")
def spark():
    s = pipeline.spark_session(streaming=False)
    yield s
    s.stop()


def reading(sensor, at_s, temp=5.0, hum=80.0, eid=None, **over):
    ts = (T0 + timedelta(seconds=at_s)).isoformat().replace("+00:00", "Z")
    e = dict(event_id=eid or f"{sensor}-{at_s}", sensor_id=sensor, room_id=sensor[:2], event_ts=ts, temperature=temp, humidity=hum)
    e.update(over)
    return e


def message(e, arrival_s=100_000, key=None):
    v = e if isinstance(e, str) else json.dumps(e)
    return dict(key=key or (e["sensor_id"] if isinstance(e, dict) else "R1-S01"), value=v, arrival=(T0 + timedelta(seconds=arrival_s)).isoformat())


def raw(df):
    return df.select(F.col("key").cast("binary").alias("key"), F.col("value").cast("binary").alias("value"), F.lit("t").alias("topic"),
                     F.lit(0).alias("partition"), F.lit(0).cast("long").alias("offset"), F.col("arrival").alias("timestamp"))


class Stream:
    """A streaming query fed by one JSON file per micro-batch, results collected by batch."""

    def __init__(self, spark, tmp, make, mode):
        self.dir, self.n, self.out = tmp / "in", 0, []
        self.dir.mkdir()
        df = make(pipeline.valid_readings(pipeline.check(raw(spark.readStream.schema(SCHEMA).option("maxFilesPerTrigger", 1).json(str(self.dir))))))
        self.q = (df.writeStream.outputMode(mode).option("checkpointLocation", str(tmp / "ck"))
                  .foreachBatch(lambda b, i: self.out.extend(r.asDict() for r in b.collect())).start())

    def send(self, *messages):
        self.n += 1
        f = self.dir / f".{self.n}"
        f.write_text("\n".join(json.dumps(m) for m in messages))
        f.rename(self.dir / f"{self.n}.json")
        before = len(self.out)
        self.q.processAllAvailable()
        return self.out[before:]


def test_bad_messages_are_refused_with_a_reason(spark):
    bad = [message('{"sensor_id": "R1-S01", "temp'), message(reading("R1-S01", 0, event_ts="yesterday")), message(reading("R1-S01", 0, temp=None)),
           message(reading("R1-S01", 0, temp=300.0)), message(reading("R1-S01", 0, hum=120.0)), message(reading("R1-S01", 0), key="R9-S09"),
           message(reading("R1-S01", 86400), arrival_s=0), message(reading("R1-S01", 0, eid=None, event_id=None))]
    good = [message(reading("R1-S01", 0)), message(reading("R1-S01", 30), arrival_s=0)]          # 30 s ahead: tolerated
    df = spark.createDataFrame([(m["key"], m["value"], m["arrival"]) for m in bad + good], "key string, value string, arrival string")
    reasons = [r["reason"] for r in pipeline.check(raw(df.withColumn("arrival", F.to_timestamp("arrival")))).select("reason").collect()]
    assert all(reasons[:len(bad)]) and reasons[len(bad):] == [None, None]
    assert "future" in reasons[6]


def test_duplicates_count_once_and_late_readings_are_dropped(spark, tmp_path):
    s = Stream(spark, tmp_path, pipeline.per_sensor_minute, "update")
    assert s.send(message(reading("R1-S01", 10)), message(reading("R1-S01", 10)))[0]["n_readings"] == 1
    assert s.send(message(reading("R1-S01", 10)), message(reading("R1-S01", 40, temp=7.0)))[0]["n_readings"] == 2     # again, next batch
    s.send(message(reading("R1-S01", 600)))                                  # the watermark is now at 480 s
    assert s.send(message(reading("R1-S01", 20, temp=50.0, eid="late"))) == []
    s.q.stop()


def rooms(spark):
    return spark.createDataFrame([("R1", 2.0, 8.0, 0.0, 100.0, 15, 600)],
                                 "room_id string, temp_min double, temp_max double, hum_min double, hum_max double, hold_min int, tolerate_min int")


def test_operator_decides_on_closed_minutes_and_wakes_up_for_a_silent_room(spark, tmp_path):
    s = Stream(spark, tmp_path, lambda v: pipeline.monitored(pipeline.per_sensor_minute(v), rooms(spark)), "append")
    def got(rows):
        p = [(r["room_id"], r["what"], json.loads(r["payload"])) for r in rows]
        return ([(a, x["minute"] - int(T0.timestamp()) // 60) for a, w, x in p if w == "minute"], {(a, x["kind"]) for a, w, x in p if w == "incident"})
    both = [message(reading(f"{r}-S0{k}", 60 * m + 5)) for r in ("R1", "R2") for k in (1, 2) for m in range(10)]
    minutes, _ = got(s.send(*both))
    assert max(m for _, m in minutes) <= 7                                    # 2 minutes of lateness: 8 and 9 are still open
    minutes, incidents = got(s.send(*[message(reading("R2-S01", 60 * m + 5)) for m in range(10, 30)]))
    r1 = sorted(m for a, m in minutes if a == "R1")
    assert r1[-1] == sorted(m for a, m in minutes if a == "R2")[-1]           # R1 sent nothing and still gets its minutes
    assert ("R1", "ROOM_SILENT") in incidents and ("R2", "SENSOR_SILENT") in incidents
    s.q.stop()
