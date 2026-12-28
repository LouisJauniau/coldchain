"""The Spark Structured Streaming job.

    python -m coldchain.pipeline

Five streaming queries read the topic sensor.readings, each with its own checkpoint. Two speeds:

  what is shown at once, and corrected if a late reading arrives (update mode)
    sensor_minutes  one row per sensor and minute
    room_windows    sliding window of 5 min every minute per room, joined with the table `rooms` (safe ranges)

  what is decided once, on minutes that cannot change any more (append mode: closed by the watermark)
    monitor         finished minutes of the sensors -> stateful operator, one per room (coldchain.monitor)
                    -> room_minutes and incidents: open door, cooling failure, out of range, faulty sensors

  and what must not be lost
    dlq             messages that are not valid readings -> topic sensor.readings.dlq, raw bytes kept, with the
                    reason and the origin (topic/partition/offset) in the headers
    lake            valid readings -> Parquet files per day (long-term storage, replayable)

Event time is event_ts, written by the sensor. Allowed lateness: 2 minutes. A reading sent twice (same event_id)
is counted once. A reading from the future is refused: it would push the watermark ahead of every other sensor.
"""
import argparse
import logging
import os
import signal
import sys
import time

from . import config

log = logging.getLogger("coldchain.pipeline")

READING_FIELDS = [("event_id", "string"), ("sensor_id", "string"), ("room_id", "string"),
                  ("event_ts", "string"), ("temperature", "double"), ("humidity", "double")]
PACKAGES = "org.apache.spark:spark-sql-kafka-0-10_2.13:4.3.0,org.postgresql:postgresql:42.7.15"


def spark_session(streaming=True):
    os.environ["PYSPARK_PYTHON"] = sys.executable
    from pyspark.sql import SparkSession
    b = (SparkSession.builder.appName("coldchain").master("local[4]")
         .config("spark.sql.session.timeZone", "UTC")
         .config("spark.sql.shuffle.partitions", "4")            # 5 rooms and 20 sensors: 200 tasks would be waste
         .config("spark.sql.streaming.stateStore.providerClass",
                 "org.apache.spark.sql.execution.streaming.state.RocksDBStateStoreProvider")   # needed by the operator
         .config("spark.sql.streaming.metricsEnabled", "true")
         .config("spark.driver.memory", "2g")
         .config("spark.ui.port", "4040").config("spark.ui.showConsoleProgress", "false"))
    if streaming:
        b = b.config("spark.jars.packages", PACKAGES)
    spark = b.getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark


def check(raw):
    """Parses the Kafka rows (key, value, topic, partition, offset, timestamp) and adds `reason`:
    null for a valid reading, else why the message goes to the dead-letter topic. Works on a stream
    or on a static DataFrame (the unit tests use the latter)."""
    from pyspark.sql import functions as F

    schema = ", ".join(f"{n} {t}" for n, t in READING_FIELDS)
    j = F.from_json(F.col("value").cast("string"), schema)
    parsed = raw.select(F.col("key").cast("string").alias("key"), "value", "topic", "partition", "offset",
                        F.col("timestamp").alias("kafka_ts"), j.alias("j"))
    p = parsed.select("*", F.try_to_timestamp("j.event_ts").alias("event_time"))   # try_: a bad date must not stop the job (ANSI mode)
    # Kafka stamps the messages itself (LogAppendTime, coldchain.setup): the one clock no sensor can falsify
    ahead = F.unix_micros("event_time") - F.unix_micros("kafka_ts")
    reason = (F.when(F.col("j").isNull() | F.col("j.event_id").isNull(), F.lit("not a JSON reading or no event_id"))
              .when(F.col("j.sensor_id").isNull() | F.col("j.room_id").isNull(), F.lit("missing sensor_id or room_id"))
              .when(F.col("event_time").isNull(), F.lit("missing or invalid event_ts"))
              .when(ahead > config.FUTURE_TOLERANCE_S * 1_000_000, F.lit("event_ts in the future: wrong clock"))
              .when(F.col("j.temperature").isNull() | ~F.col("j.temperature").between(-60, 80), F.lit("temperature missing or out of the sensor range"))
              .when(F.col("j.humidity").isNull() | ~F.col("j.humidity").between(0, 100), F.lit("humidity missing or out of range"))
              .when(F.col("key") != F.col("j.sensor_id"), F.lit("Kafka key differs from sensor_id")))
    return p.withColumn("reason", reason)


def valid_readings(checked):
    from pyspark.sql import functions as F
    return (checked.where(F.col("reason").isNull())
            .select("j.event_id", "j.sensor_id", "j.room_id", "event_time", "j.temperature", "j.humidity",
                    "kafka_ts", "partition", "offset"))


def clean(valid):
    """Allowed lateness, then the same reading twice counts once."""
    return valid.withWatermark("event_time", config.WATERMARK).dropDuplicatesWithinWatermark(["event_id"])


def per_sensor_minute(valid):
    from pyspark.sql import functions as F
    return (clean(valid).groupBy(F.window("event_time", "1 minute"), "room_id", "sensor_id")
            .agg(F.count("*").cast("int").alias("n_readings"),
                 F.avg("temperature").alias("temp"), F.min("temperature").alias("min_temp"), F.max("temperature").alias("max_temp"),
                 F.avg("humidity").alias("hum"), F.min("humidity").alias("min_hum"), F.max("humidity").alias("max_hum"),
                 F.max("event_time").alias("last_event_ts"), F.max("kafka_ts").alias("arrived")))


def monitored(minutes, rooms):
    """Finished minutes + safe ranges -> the stateful operator, one instance per room."""
    from pyspark.sql import functions as F

    from .monitor import OUTPUT, RoomOperator
    m = (minutes.select("room_id", "sensor_id", F.window_time("window").alias("event_time"),
                        (F.unix_seconds("window.start") / 60).cast("long").alias("minute"),
                        "temp", "hum", "min_temp", "max_temp", "min_hum", "max_hum",
                        F.unix_micros("arrived").alias("arrived_us"))
         .join(rooms, "room_id", "left"))
    return m.groupBy("room_id").transformWithState(RoomOperator(), OUTPUT, "append", "EventTime")


def build(spark):
    """Returns the DataFrames of the five queries (no query is started here)."""
    from pyspark.sql import functions as F

    raw = (spark.readStream.format("kafka")
           .option("kafka.bootstrap.servers", config.KAFKA_BOOTSTRAP)
           .option("subscribe", config.TOPIC_READINGS)
           .option("startingOffsets", "earliest")            # first start only; afterwards the checkpoint decides
           .option("maxOffsetsPerTrigger", config.MAX_OFFSETS)
           .load())
    checked = check(raw)
    valid = valid_readings(checked)

    dlq = (checked.where(F.col("reason").isNotNull())
           .select(F.col("key").cast("binary").alias("key"), "value",
                   F.array(F.struct(F.lit("error").alias("key"), F.col("reason").cast("binary").alias("value")),
                           F.struct(F.lit("origin").alias("key"),
                                    F.concat_ws("/", "topic", "partition", "offset").cast("binary").alias("value"))
                           ).alias("headers")))
    lake = valid.withColumn("day", F.to_date("event_time"))

    # The static side of the joins: read from the database at every micro-batch (no cache), so a limit changed by an
    # operator is used from the next micro-batch on, and a new room is known at once.
    rooms = (spark.read.format("jdbc")
             .option("url", config.JDBC_URL).option("dbtable", "rooms")
             .option("user", config.PG["user"]).option("password", config.PG["password"])
             .option("driver", "org.postgresql.Driver").load()
             .select("room_id", "temp_min", "temp_max", "hum_min", "hum_max", "hold_min", "tolerate_min"))

    minutes = per_sensor_minute(valid)
    sensor_minutes = minutes.select(
        "room_id", "sensor_id", F.unix_micros("window.start").alias("minute"), "n_readings", "temp", "min_temp", "max_temp",
        "hum", F.unix_micros("last_event_ts").alias("last_event_ts"))
    room_windows = (clean(valid)
                    .groupBy(F.window("event_time", config.ROOM_WINDOW, config.ROOM_SLIDE), "room_id")
                    .agg(F.count("*").cast("int").alias("n_readings"),
                         F.approx_count_distinct("sensor_id").cast("int").alias("n_sensors"),
                         F.avg("temperature").alias("avg_temp"), F.min("temperature").alias("min_temp"),
                         F.max("temperature").alias("max_temp"), F.avg("humidity").alias("avg_hum"),
                         F.max("event_time").alias("last_event_ts"))
                    .join(rooms, "room_id", "left")               # unknown room -> no limits, in_range unknown
                    .select("room_id", F.unix_micros("window.start").alias("window_start"),
                            F.unix_micros("window.end").alias("window_end"), "n_readings", "n_sensors",
                            "avg_temp", "min_temp", "max_temp", "avg_hum",
                            F.unix_micros("last_event_ts").alias("last_event_ts"), "temp_min", "temp_max",
                            F.col("avg_temp").between(F.col("temp_min"), F.col("temp_max")).alias("in_range")))
    return {"dlq": dlq, "lake": lake, "sensor_minutes": sensor_minutes, "room_windows": room_windows,
            "monitor": monitored(per_sensor_minute(valid), rooms)}


def start(dfs, only=None, once=False):
    """once: read the topic up to its present end, then stop (rebuilds)."""
    from . import sinks
    every = (lambda t: {"availableNow": True}) if once else (lambda t: {"processingTime": t})
    ck = config.CHECKPOINTS
    w = {"dlq": lambda d: d.format("kafka").option("kafka.bootstrap.servers", config.KAFKA_BOOTSTRAP)
                           .option("topic", config.TOPIC_DLQ).trigger(**every(config.TRIGGER)),
         "lake": lambda d: d.format("parquet").partitionBy("day").option("path", str(config.LAKE / "readings"))
                            .trigger(**every("1 minute")),           # fewer, larger files
         "sensor_minutes": lambda d: d.outputMode("update").foreachBatch(sinks.write_sensor_minutes).trigger(**every(config.TRIGGER)),
         "room_windows": lambda d: d.outputMode("update").foreachBatch(sinks.write_room_windows).trigger(**every(config.TRIGGER)),
         "monitor": lambda d: d.outputMode("append").foreachBatch(sinks.write_monitor).trigger(**every(config.TRIGGER))}
    return [w[n](df.writeStream.queryName(n).option("checkpointLocation", str(ck / n))).start()
            for n, df in dfs.items() if only is None or n in only]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="*", choices=["dlq", "lake", "sensor_minutes", "room_windows", "monitor"])
    ap.add_argument("--until-caught-up", action="store_true", help="stop when the end of the topic is reached (rebuilds)")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s", stream=sys.stdout)
    logging.getLogger("py4j").setLevel(logging.WARNING)
    spark = spark_session()
    from .metrics import MetricsListener
    spark.streams.addListener(MetricsListener())
    queries = start(build(spark), args.only, args.until_caught_up)
    log.info("started %s (watermark %s, trigger %s); Spark UI on http://localhost:4040",
             ", ".join(q.name for q in queries), config.WATERMARK, config.TRIGGER)

    stopping = []
    for s in (signal.SIGINT, signal.SIGTERM):              # SIGTERM: docker compose stop
        signal.signal(s, lambda n, _: stopping.append(signal.Signals(n).name))
    failed = None
    try:
        if args.until_caught_up:
            for q in queries:
                q.awaitTermination()
            stopping.append("end of the topic")
        while not stopping and failed is None:
            failed = next((q for q in queries if not q.isActive), None)
            time.sleep(0.5)
        if failed is not None:
            log.error("query %s stopped: %s", failed.name, failed.exception())
        else:
            log.info("stopping (%s); the checkpoints keep the progress", stopping[0])
    finally:
        for q in queries:
            try:
                q.stop()
            except Exception:
                log.warning("query %s did not stop cleanly", q.name)
        spark.stop()
    sys.exit(1 if failed is not None else 0)


if __name__ == "__main__":
    main()
