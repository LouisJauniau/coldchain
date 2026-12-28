"""Monitoring of the streaming queries: every progress report of Spark goes to pipeline_metrics.

What is kept per micro-batch: input rows and rates, batch duration, watermark, rows in the state,
rows dropped as too late (watermark), duplicates dropped, and how far the job is behind the end of the
Kafka topic (offsets behind latest, the consumer lag of the job).
"""
import json
import logging
from datetime import datetime, timezone

from pyspark.sql.streaming import StreamingQueryListener

from . import db

log = logging.getLogger("coldchain.metrics")


def _ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def summarize(p):
    """One progress report (dict) -> one row of pipeline_metrics."""
    ops = p.get("stateOperators") or []
    behind = [int(src.get("metrics", {}).get("maxOffsetsBehindLatest", 0) or 0) for src in p.get("sources") or []]
    watermark = (p.get("eventTime") or {}).get("watermark")
    return {
        "query_name": p.get("name") or p.get("id"),
        "run_id": p["runId"],
        "batch_id": p["batchId"],
        "ts": _ts(p["timestamp"]),
        "num_input_rows": p.get("numInputRows"),
        "input_rows_per_sec": _num(p.get("inputRowsPerSecond")),
        "processed_rows_per_sec": _num(p.get("processedRowsPerSecond")),
        "batch_ms": (p.get("durationMs") or {}).get("triggerExecution"),
        "watermark": _ts(watermark) if watermark and not watermark.startswith("1970") else None,
        "state_rows": sum(o.get("numRowsTotal", 0) for o in ops) if ops else None,
        "state_bytes": sum(o.get("memoryUsedBytes", 0) for o in ops) if ops else None,
        "dropped_by_watermark": sum(o.get("numRowsDroppedByWatermark", 0) for o in ops) if ops else None,
        "dropped_duplicates": sum((o.get("customMetrics") or {}).get("numDroppedDuplicateRows", 0) for o in ops) if ops else None,
        "offsets_behind_max": max(behind) if behind else None,
        "output_rows": _int((p.get("sink") or {}).get("numOutputRows")),
        "duration_ms": json.dumps(p.get("durationMs") or {}),
    }


def _int(x):
    return int(x) if isinstance(x, (int, float)) and x >= 0 else None


def _num(x):
    try:
        x = float(x)
        return x if x == x and x not in (float("inf"), float("-inf")) else None
    except (TypeError, ValueError):
        return None


class MetricsListener(StreamingQueryListener):
    def __init__(self):
        self.conn = None

    def _write(self, row):
        if self.conn is None or self.conn.closed or self.conn.broken:
            self.conn = db.connect(autocommit=True)
        cols = ", ".join(row)
        vals = ", ".join(f"%({k})s" for k in row)
        self.conn.execute(f"INSERT INTO pipeline_metrics ({cols}) VALUES ({vals}) ON CONFLICT DO NOTHING", row)

    def onQueryStarted(self, event):
        log.info("query %s started (run %s)", event.name, event.runId)

    def onQueryProgress(self, event):
        try:
            self._write(summarize(json.loads(event.progress.json)))
        except Exception as e:           # monitoring must never stop the pipeline
            log.warning("could not store progress: %s", e)
            self.conn = None

    def onQueryIdle(self, event):
        pass

    def onQueryTerminated(self, event):
        log.info("query %s terminated%s", event.id, f": {event.exception}" if event.exception else "")
