"""Settings of the whole project, read from .env and from the environment (the environment wins)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def _load_dotenv():
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()


def env(name, default=None):
    return os.environ.get(name, default)


# ---- Kafka ------------------------------------------------------------------------------------------
KAFKA_BOOTSTRAP = env("KAFKA_BOOTSTRAP", "localhost:9092")
TOPIC_READINGS = env("TOPIC_READINGS", "sensor.readings")
TOPIC_DLQ = env("TOPIC_DLQ", TOPIC_READINGS + ".dlq")
READINGS_PARTITIONS = int(env("READINGS_PARTITIONS", "3"))

# ---- TimescaleDB (PostgreSQL) -----------------------------------------------------------------------
PG = dict(host=env("PG_HOST", "127.0.0.1"), port=int(env("PG_PORT", "5433")), dbname=env("PG_DB", "coldchain"),
          user=env("PG_USER", "coldchain"), password=env("PG_PASSWORD", ""))
JDBC_URL = f"jdbc:postgresql://{PG['host']}:{PG['port']}/{PG['dbname']}"

# ---- streaming queries ------------------------------------------------------------------------------
# Live averages of a room: sliding window of ROOM_WINDOW, a new one every ROOM_SLIDE. Not used to decide.
ROOM_WINDOW = env("ROOM_WINDOW", "5 minutes")
ROOM_SLIDE = env("ROOM_SLIDE", "1 minute")
# Allowed lateness (event time). The network delays of the simulator reach 90 s, so 2 minutes keep them all.
WATERMARK = env("WATERMARK", "2 minutes")
TRIGGER = env("TRIGGER", "5 seconds")
MAX_OFFSETS = int(env("MAX_OFFSETS", "50000"))      # bounds a micro-batch after a long stop
# A reading cannot be from the future: event_ts later than the arrival in Kafka by more than this is a wrong
# clock. Without this check one such reading pushes the watermark forward and everything after it is dropped.
FUTURE_TOLERANCE_S = int(env("FUTURE_TOLERANCE_S", "60"))

CHECKPOINTS = Path(env("CHECKPOINTS", str(DATA / "checkpoints")))
LAKE = Path(env("LAKE", str(DATA / "lake")))

# ---- generator control API --------------------------------------------------------------------------
CONTROL_HOST = env("CONTROL_HOST", "127.0.0.1")       # where coldchain.inject calls the generator
CONTROL_BIND = env("CONTROL_BIND", "127.0.0.1")       # where the generator listens (0.0.0.0 in a container)
CONTROL_PORT = int(env("CONTROL_PORT", "8765"))
