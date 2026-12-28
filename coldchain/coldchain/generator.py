"""Simulated warehouse: 20 sensors, one reading every 5 seconds each, written to Kafka.

    python -m coldchain.generator [--speed 30] [--history-hours 30] [--lead-hours 24]

Time. A cooling failure takes an hour to show and a defrost comes every six hours: nobody watches that live.
The simulator therefore has its own clock, and event_ts follows it. It never runs ahead of the real time:

    1. history   starts (history + lead) hours in the past and sends `history` hours at full speed, so that the
                 job has seen a normal day before anything happens
    2. lead      runs `speed` times faster than real time during the `lead` hours that are left
    3. live      has caught up with the present and runs at normal speed

If the topic already holds readings, the clock goes on from the last one. All durations of the injected
problems are in the simulator's time: a door left open 30 minutes lasts one minute at speed 30.

The physics are in coldchain.physics, calibrated on a real cold room. The transport is never perfect: 2 % of
the readings arrive 1 to 20 s late and 0.5 % are sent twice (--clean to switch that off).

Problems are injected while it runs through a small HTTP API on port 8765 (see coldchain.inject) and noted in the
table injected_problems with their start: the delay of the detection is measured against it.
"""
import argparse
import heapq
import json
import queue
import random
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from confluent_kafka import Consumer, Producer, TopicPartition

from . import config, db
from .catalog import build_rooms
from .simulator import RoomSimulator, SensorSimulator

ROOM_KINDS = ("door_open", "cooling_failure")
SENSOR_KINDS = {"sensor_drift": "drift", "sensor_stuck": "stuck", "sensor_broken": "broken", "sensor_silent": "silent"}
TRANSPORT_KINDS = ("duplicates", "network_delay", "clock_ahead")


def iso(ts):
    """Unix time -> ISO 8601 in UTC with milliseconds, the format of event_ts."""
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def last_event_time():
    """Event time of the last reading of the topic, or None if it is empty."""
    c = Consumer({"bootstrap.servers": config.KAFKA_BOOTSTRAP, "group.id": f"generator-{time.time()}",
                  "enable.auto.commit": False, "broker.address.family": "v4"})
    best = None
    try:
        for p in c.list_topics(config.TOPIC_READINGS, timeout=10).topics[config.TOPIC_READINGS].partitions:
            low, high = c.get_watermark_offsets(TopicPartition(config.TOPIC_READINGS, p), timeout=10)
            if high == low:
                continue
            c.assign([TopicPartition(config.TOPIC_READINGS, p, max(low, high - 50))])
            for _ in range(min(50, high - low)):
                m = c.poll(5.0)
                if m is None:
                    break
                try:
                    t = datetime.fromisoformat(json.loads(m.value())["event_ts"].replace("Z", "+00:00")).timestamp()
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
                if t <= m.timestamp()[1] / 1000 + config.FUTURE_TOLERANCE_S:       # a wrong clock does not count
                    best = t if best is None else max(best, t)
    finally:
        c.close()
    return best


class Generator:
    def __init__(self, a, start):
        self.a = a
        self.interval = a.interval
        # the start is part of the seed: a restarted simulator must not give the event ids of the first run again
        self.rng = random.Random(f"{a.seed}-{start}")
        self.v = start                                   # the simulator's clock
        self.rooms = {r.room_id: r for r in build_rooms(a.sensors_per_room)}
        # same offsets and same defrost hours at every start: a sensor does not change when the simulator restarts
        self.sim = {rid: RoomSimulator(r, random.Random(f"{a.seed}-{rid}"), start) for rid, r in self.rooms.items()}
        self.sensors, self.phase = {}, {}
        for r in self.rooms.values():
            for s in r.sensors:
                own = random.Random(f"{a.seed}-{s}")
                self.sensors[s] = SensorSimulator.random(s, r.room_id, own)
                self.phase[s] = own.uniform(0, self.interval)      # the sensors are not synchronised
        self.transport = {}                              # sensor -> {kind: (until, value)}
        self.outbox = []                                 # (release time, n, key, value): what is still on its way
        self.n = 0
        self.producer = Producer({
            "bootstrap.servers": config.KAFKA_BOOTSTRAP, "broker.address.family": "v4",
            "acks": "all", "enable.idempotence": True,    # no loss, and no duplicate created by a producer retry
            "linger.ms": 20, "compression.type": "lz4"})
        self.commands = queue.Queue()
        self.sent = self.failed = self.duplicates = self.delayed = 0
        self.active = []                                 # (kind, target, until)
        self.mode = "history"
        self.db = None

    # ---- Kafka -------------------------------------------------------------------------------------
    def _delivered(self, err, msg):
        if err:
            self.failed += 1
            print(f"[generator] delivery failed: {err}", flush=True)
        else:
            self.sent += 1

    def produce(self, key, value):
        while True:
            try:
                self.producer.produce(config.TOPIC_READINGS, key=key, value=value, on_delivery=self._delivered)
                return
            except BufferError:            # local queue full at full speed: let it drain
                self.producer.poll(0.05)

    def post(self, release, key, value):
        self.n += 1
        heapq.heappush(self.outbox, (release, self.n, key, value))

    def flush_until(self, v):
        while self.outbox and self.outbox[0][0] <= v:
            _, _, key, value = heapq.heappop(self.outbox)
            self.produce(key, value)
        self.producer.poll(0)

    # ---- one step of the simulator's clock -----------------------------------------------------------
    def event(self, s, at):
        v = s.read(self.sim[s.room_id], at, self.rng)
        return None if v is None else {"event_id": str(uuid.UUID(int=self.rng.getrandbits(128), version=4)),
                                       "sensor_id": s.sensor_id, "room_id": s.room_id, "event_ts": iso(at),
                                       "temperature": v[0], "humidity": v[1]}

    def tick(self):
        """Simulates the next `interval` seconds and posts one reading per sensor."""
        for sim in self.sim.values():
            sim.step(self.v, self.interval)
        rng, clean = self.rng, self.a.clean
        for sid, s in self.sensors.items():
            at = self.v + self.phase[sid]
            ev = self.event(s, at)
            if ev is None:
                continue
            tr = {k: x for k, (until, x) in self.transport.get(sid, {}).items() if at < until}
            if "clock_ahead" in tr:
                ev["event_ts"] = iso(at + 3600 * tr["clock_ahead"])
            value = json.dumps(ev).encode()
            delay = 0.0
            if "network_delay" in tr:
                delay = rng.uniform(5, tr["network_delay"])
            elif not clean and rng.random() < 0.02:
                delay = rng.uniform(1, 20)
            self.delayed += delay > 0
            self.post(at + delay, sid, value)
            copies = int(tr["duplicates"]) if "duplicates" in tr else 2 if not clean and rng.random() < 0.005 else 1
            for _ in range(copies - 1):    # the same reading again (same event_id), as a sensor that missed its ack
                self.duplicates += 1
                self.post(at + delay + rng.uniform(0.2, 3.0), sid, value)
        self.v += self.interval

    # ---- injected problems ---------------------------------------------------------------------------
    def _record(self, kind, minutes=None, room_id=None, sensor_id=None, params=None):
        try:
            if self.db is None or self.db.closed:
                self.db = db.connect()
            start = datetime.fromtimestamp(self.v, timezone.utc)
            return db.record_problem(self.db, kind, start, start + timedelta(minutes=minutes) if minutes else None,
                                     room_id, sensor_id, params)
        except Exception as e:             # the simulator goes on without the database
            print(f"[generator] could not note the problem in the database: {e}", flush=True)
            self.db = None

    def apply(self, cmd):
        kind, now = cmd.get("kind"), self.v
        room_id, sensor_id = cmd.get("room"), cmd.get("sensor")
        if room_id and room_id not in self.rooms:
            raise ValueError(f"unknown room {room_id}")
        if sensor_id and sensor_id not in self.sensors:
            raise ValueError(f"unknown sensor {sensor_id}")
        minutes = float(cmd.get("minutes") or {"door_open": 30, "cooling_failure": 240}.get(kind, 120))
        until = now + 60 * minutes
        params = {k: v for k, v in cmd.items() if k not in ("kind", "room", "sensor")}
        if kind in ROOM_KINDS:
            if not room_id:
                raise ValueError(f"{kind} needs a room")
            sim = self.sim[room_id]
            if kind == "door_open":
                sim.forced_door_until = until
            else:
                sim.fail_since, sim.fail_until, sim.fail_ramp_s = now, until, 60 * float(cmd.get("ramp_minutes", 1))
        elif kind in SENSOR_KINDS or kind in TRANSPORT_KINDS:
            targets = [sensor_id] if sensor_id else list(self.rooms[room_id].sensors) if room_id else []
            if not targets:
                raise ValueError(f"{kind} needs a sensor or a room")
            for sid in targets:
                s = self.sensors[sid]
                if kind in SENSOR_KINDS:
                    s.fault, s.fault_since, s.fault_until, s.stuck_value = SENSOR_KINDS[kind], now, until, None
                    s.drift_per_h = float(cmd.get("rate", 1.5))
                else:
                    x = {"duplicates": cmd.get("copies", 3), "network_delay": cmd.get("max_delay_s", 90),
                         "clock_ahead": cmd.get("hours", 24)}[kind]
                    self.transport.setdefault(sid, {})[kind] = (until, float(x))
        elif kind == "late_event":
            sid = sensor_id or "R1-S02"
            s = self.sensors[sid]
            ev = self.event(s, now - 60 * float(cmd.get("late_minutes", 10)))
            if ev is None:
                raise ValueError(f"{sid} is silent")
            ev["temperature"] = round(ev["temperature"] + 30.0, 1)          # visible if it were counted
            self.post(now, sid, json.dumps(ev).encode())
            self._record(kind, None, s.room_id, sid, {**params, "event_id": ev["event_id"], "event_ts": ev["event_ts"]})
            return {"ok": True, "event": ev}
        elif kind == "poison":
            sid = sensor_id or "R5-S01"
            raw = cmd.get("payload", '{"sensor_id": "' + sid + '", "temperature": 4.2,')     # truncated JSON
            self.post(now, sid, raw.encode())
            self._record(kind, None, self.sensors[sid].room_id, sid, {"payload": raw})
            return {"ok": True, "payload": raw}
        elif kind == "repair":
            for rid, sim in self.sim.items():
                if room_id in (None, rid):
                    sim.forced_door_until, sim.fail_since = 0.0, None
            for sid, s in self.sensors.items():
                if room_id in (None, s.room_id):
                    s.fault = ""
                    self.transport.pop(sid, None)
            self.active = [x for x in self.active if room_id and not x[1].startswith(room_id)]
            return {"ok": True}
        else:
            raise ValueError(f"unknown kind {kind}")
        target = sensor_id or room_id
        self.active.append((kind, target, until))
        pid = self._record(kind, minutes, room_id or self.sensors[sensor_id].room_id, sensor_id, params)
        print(f"[generator] {kind} on {target} for {minutes:g} min of simulated time (problem {pid})", flush=True)
        return {"ok": True, "problem_id": pid, "from": iso(now), "until": iso(until),
                "real_seconds": round(60 * minutes / self.speed_now())}

    def speed_now(self):
        return self.a.speed if self.mode == "lead" else 1.0

    def status(self):
        return {"clock": iso(self.v), "behind_real_time_h": round((time.time() - self.v) / 3600, 2), "mode": self.mode,
                "speed": self.speed_now(), "sent": self.sent, "failed": self.failed, "duplicates": self.duplicates,
                "delayed": self.delayed,
                "rooms": {rid: {"temp": round(s.temp, 2), "hum": round(s.hum, 1), "door": s.state.door,
                                "cooling": round(s.state.capacity, 2)} for rid, s in self.sim.items()},
                "active": [{"kind": k, "target": t, "until": iso(u)} for k, t, u in self.active if u > self.v]}

    # ---- main loop -----------------------------------------------------------------------------------
    def run(self):
        lead = self.a.lead_hours * 3600
        while self.v < time.time() - lead:                # 1. history, at full speed
            self.tick()
            self.flush_until(self.v)
        self.producer.flush(30)
        print(f"[generator] history sent: {self.sent} readings up to {iso(self.v)}", flush=True)
        self.mode = "lead"
        w0, v0, report = time.time(), self.v, time.time()
        while True:
            now = time.time()
            target = v0 + self.a.speed * (now - w0) if self.mode == "lead" else now
            if self.mode == "lead" and target >= now:     # 3. the simulator has caught up with the present
                self.mode, target = "live", now
                print("[generator] caught up with the present: normal speed from now on", flush=True)
            while not self.commands.empty():
                cmd, reply = self.commands.get()
                try:
                    reply.put(self.apply(cmd))
                except Exception as e:
                    reply.put({"ok": False, "error": str(e)})
            while self.v < target:
                self.tick()
            self.flush_until(target)
            if now >= report + 10:
                temps = " ".join(f"{rid}={s.temp:.1f}" for rid, s in self.sim.items())
                self.active = [x for x in self.active if x[2] > self.v]
                print(f"[generator] {iso(self.v)[:19]} x{self.speed_now():g} sent={self.sent} {temps} "
                      f"active={', '.join(f'{k}:{t}' for k, t, _ in self.active) or 'none'}", flush=True)
                report = now
            time.sleep(0.05)


class ControlHandler(BaseHTTPRequestHandler):
    gen = None

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send(*(200, self.gen.status()) if self.path == "/status" else (404, {"error": "GET /status or POST /scenario"}))

    def do_POST(self):
        if self.path != "/scenario":
            return self._send(404, {"error": "POST /scenario"})
        try:
            cmd = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        except ValueError:
            return self._send(400, {"error": "body must be JSON"})
        reply = queue.Queue()
        self.gen.commands.put((cmd, reply))          # applied by the main loop, so no lock is needed
        try:
            res = reply.get(timeout=60)
        except queue.Empty:
            return self._send(504, {"error": "generator did not answer (still sending the history?)"})
        self._send(200 if res.get("ok") else 400, res)

    def log_message(self, *args):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--speed", type=float, default=float(config.env("SPEED", "30")))
    ap.add_argument("--history-hours", type=float, default=float(config.env("HISTORY_HOURS", "30")))
    ap.add_argument("--lead-hours", type=float, default=float(config.env("LEAD_HOURS", "24")))
    ap.add_argument("--interval", type=float, default=5.0, help="seconds between two readings of one sensor")
    ap.add_argument("--sensors-per-room", type=int, default=4)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--clean", action="store_true", help="no background delays or duplicates")
    a = ap.parse_args()
    if a.speed <= 1:
        a.lead_hours = 0.0
    first = time.time() - 3600 * (a.history_hours + a.lead_hours)
    last = last_event_time()
    start = first if last is None else max(first, last + a.interval)
    start = start // a.interval * a.interval
    gen = Generator(a, start)
    ControlHandler.gen = gen
    server = ThreadingHTTPServer((config.CONTROL_BIND, config.CONTROL_PORT), ControlHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"[generator] {len(gen.sensors)} sensors in {len(gen.rooms)} rooms, one reading every {a.interval:g} s, "
          f"clock from {iso(start)}{' (after the last reading of the topic)' if last else ''}, then x{a.speed:g}", flush=True)
    try:
        gen.run()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        gen.producer.flush(10)
        print(f"[generator] stopped: {gen.sent} messages sent, {gen.failed} failed", flush=True)


if __name__ == "__main__":
    main()
