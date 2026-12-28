"""The stateful operator of the job: one RoomMonitor (coldchain.detect) per room, kept by Spark.

Input: the finished minutes of the sensors, closed by the watermark (append mode), so they will not change.
Output: one JSON per finished minute of a room ("minute") and per change of an incident ("incident").
The state (history of the room, offsets of its sensors, open incidents) lives in the state store and in the
checkpoint: after a crash the operator goes on from where it was, and a rebuild from Kafka gives the same incidents.

A room that stops talking sends no rows, so nothing would ever be computed for it: an event-time timer, moved
forward at each finished minute, wakes the operator up when the watermark has passed and no data came.
"""
import json

from pyspark.sql import Row
from pyspark.sql.streaming import StatefulProcessor

from .detect import RoomMonitor

OUTPUT = "room_id string, what string, payload string"
LIMITS = ("temp_min", "temp_max", "hum_min", "hum_max", "hold_min", "tolerate_min")


class RoomOperator(StatefulProcessor):
    def init(self, handle):
        self.handle = handle
        self.state = handle.getValueState("room", "json string")

    def _load(self, room_id):
        saved = json.loads(self.state.get()[0]) if self.state.exists() else {"monitor": None, "limits": {}}
        return RoomMonitor(room_id, saved["monitor"]), saved["limits"]

    def _save(self, monitor, limits):
        self.state.update((json.dumps({"monitor": monitor.s, "limits": limits}),))
        for t in list(self.handle.listTimers()):
            self.handle.deleteTimer(t if isinstance(t, int) else t[0])
        # the next minute of this room ends at (minute + 2) * 60 s: if the watermark gets there first, it is silent
        self.handle.registerTimer((monitor.s["minute"] + 2) * 60_000)

    @staticmethod
    def _rows(room_id, rows, events, arrived=None):
        for r in rows:
            yield Row(room_id=room_id, what="minute", payload=json.dumps({**r, "arrived_us": (arrived or {}).get(r["minute"])}))
        for e in events:
            yield Row(room_id=room_id, what="incident", payload=json.dumps(e))

    def handleInputRows(self, key, rows, timerValues):
        monitor, limits = self._load(key[0])
        minutes, arrived = {}, {}
        for r in rows:
            m = r["minute"]
            minutes.setdefault(m, {})[r["sensor_id"]] = {k: r[k] for k in ("temp", "hum", "min_temp", "max_temp", "min_hum", "max_hum")}
            arrived[m] = max(arrived.get(m, 0), r["arrived_us"])
            limits = {k: r[k] for k in LIMITS}
        out, events = [], []
        for m in sorted(minutes):
            a, b = monitor.step(m, dict(sorted(minutes[m].items())), limits)
            out += a
            events += b
        self._save(monitor, limits)
        yield from self._rows(key[0], out, events, arrived)

    def handleExpiredTimer(self, key, timerValues, expiredTimerInfo):
        monitor, limits = self._load(key[0])
        last_closed = timerValues.getCurrentWatermarkInMs() // 60_000 - 1
        out, events = monitor.step(last_closed, {}, limits)
        self._save(monitor, limits)
        yield from self._rows(key[0], out, events)

    def close(self):
        pass
