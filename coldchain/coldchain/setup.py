"""Creates the database, the Kafka topics, applies sql/schema.sql and seeds the rooms table. Safe to re-run:
    python -m coldchain.setup"""
from confluent_kafka.admin import AdminClient, NewTopic

from . import config, db
from .catalog import ROOMS

DAY_MS = 24 * 3600 * 1000
TOPICS = {
    # key = sensor_id: the readings of one sensor stay in order in one partition.
    # 3 partitions: the parallelism of the Spark source (one task per partition) on a laptop.
    # LogAppendTime: the broker stamps the messages, so a sensor with a wrong clock cannot fake its arrival time.
    config.TOPIC_READINGS: dict(partitions=config.READINGS_PARTITIONS,
                                cfg={"retention.ms": str(7 * DAY_MS), "message.timestamp.type": "LogAppendTime"}),
    # the messages that are not valid readings, kept longer: someone has to look at them
    config.TOPIC_DLQ: dict(partitions=1, cfg={"retention.ms": str(30 * DAY_MS)}),
}


def create_topics():
    admin = AdminClient({"bootstrap.servers": config.KAFKA_BOOTSTRAP, "broker.address.family": "v4"})
    existing = set(admin.list_topics(timeout=10).topics)
    new = [NewTopic(name, num_partitions=t["partitions"], replication_factor=1, config=t["cfg"])
           for name, t in TOPICS.items() if name not in existing]
    for name, fut in (admin.create_topics(new).items() if new else []):
        fut.result()
        print(f"[coldchain] topic {name} created")
    print(f"[coldchain] topics ready: {', '.join(TOPICS)}")


def main():
    db.create_database()
    create_topics()
    with db.connect(autocommit=True) as conn:
        conn.execute((config.ROOT / "sql" / "schema.sql").read_text(encoding="utf-8"))
        db.seed_rooms(conn, ROOMS)
    print(f"[coldchain] database {config.PG['dbname']} ready, {len(ROOMS)} rooms")


if __name__ == "__main__":
    main()
