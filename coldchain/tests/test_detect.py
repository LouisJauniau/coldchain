"""The rules of the monitor, on simulated rooms (no Kafka, no Spark, no database)."""
import random

import pytest

from coldchain.catalog import ROOMS
from coldchain.detect import RoomMonitor
from coldchain.simulator import RoomSimulator, make_sensors

HOUR = 60
T0 = 1_800_000_000 // 86400 * 86400


def limits(room):
    return {k: getattr(room, k) for k in ("temp_min", "temp_max", "hum_min", "hum_max", "hold_min", "tolerate_min")}


def feed(room, minutes, change=None, seed=5):
    """Runs a monitor on a simulated room. change(minute, sim, sensors) injects a problem."""
    rng = random.Random(seed)
    sim, sensors = RoomSimulator(room, rng, T0), make_sensors(room, rng)
    sim.door_until = 0
    out = []
    for m in range(minutes):
        now = T0 + m * 60
        if change:
            change(m, now, sim, sensors)
        got = {}
        for k in range(6):
            sim.step(now + 10 * k, 10)
            sim.door_until = 0                       # nobody comes in: only what the test injects
            for s in sensors:
                v = s.read(sim, now + 10 * k, rng)
                if v:
                    got.setdefault(s.sensor_id, []).append(v)
        out.append((T0 // 60 + m, {k: dict(temp=sum(x[0] for x in v) / len(v), hum=sum(x[1] for x in v) / len(v),
                                           min_temp=min(x[0] for x in v), max_temp=max(x[0] for x in v),
                                           min_hum=min(x[1] for x in v), max_hum=max(x[1] for x in v)) for k, v in got.items()}))
    return out


def run(room, data, monitor=None):
    mon, rows, inc = monitor or RoomMonitor(room.room_id), [], {}
    for minute, readings in data:
        r, ev = mon.step(minute, readings, limits(room))
        rows += r
        inc.update({(e["kind"], e["sensor_id"], e["opened_at"]): e for e in ev})
    return rows, inc


def delay(inc, kind, at):
    return min(e["detected_at"] for (k, _, _), e in inc.items() if k == kind) - T0 // 60 - at


def test_a_quiet_day_with_its_defrosts_raises_no_room_alarm():
    for room in ROOMS:
        rows, inc = run(room, feed(room, 36 * HOUR))
        assert {k for k, _, _ in inc} <= {"DOOR_OPEN"} and len(inc) <= 1, room.name     # 0.3 a day is the measured rate


def test_open_door_is_seen_in_minutes_and_named():
    room = ROOMS[2]
    def door(m, now, sim, sensors):
        if m == 14 * HOUR:
            sim.forced_door_until = now + 1800
    rows, inc = run(room, feed(room, 16 * HOUR, door))
    assert delay(inc, "DOOR_OPEN", 14 * HOUR) <= 8
    assert any(r["action"] == "Close the door" for r in rows)


def test_cooling_failure_is_seen_before_the_limit_is_crossed():
    room = ROOMS[4]
    def fail(m, now, sim, sensors):
        if m == 14 * HOUR:
            sim.fail_since, sim.fail_until = now, now + 1e9
    rows, inc = run(room, feed(room, 20 * HOUR, fail))
    d = delay(inc, "COOLING_FAILURE", 14 * HOUR)
    assert 0 < d < 240
    assert rows[14 * HOUR + d]["temp"] < room.temp_max


@pytest.mark.parametrize("fault,kind,most", [("broken", "SENSOR_OFF", 16), ("stuck", "SENSOR_STUCK", 21), ("silent", "SENSOR_SILENT", 6)])
def test_a_faulty_sensor_is_named_and_does_not_alarm_the_room(fault, kind, most):
    room = ROOMS[3]
    def broken(m, now, sim, sensors):
        if m == 10 * HOUR:
            sensors[0].fault, sensors[0].fault_since, sensors[0].fault_until = fault, now, now + 1e9
    rows, inc = run(room, feed(room, 12 * HOUR, broken))
    assert delay(inc, kind, 10 * HOUR) <= most
    assert {s for k, s, _ in inc if k.startswith("SENSOR")} == {"R4-S01"}
    assert not any(k.startswith(("TEMP", "COOLING")) for k, _, _ in inc)


def test_a_silent_room_is_an_incident_and_gives_rows():
    room = ROOMS[2]
    data = feed(room, 2 * HOUR)
    mon = RoomMonitor(room.room_id)
    run(room, data, mon)
    rows, ev = mon.step(data[-1][0] + 10, {}, limits(room))
    assert len(rows) == 10 and rows[-1]["status"] == "NO DATA"
    assert "ROOM_SILENT" in {e["kind"] for e in ev}


def test_too_long_out_of_range_becomes_critical_then_closes():
    room = ROOMS[2]
    def hot(m, now, sim, sensors):
        if m == 2 * HOUR:
            sim.fail_since, sim.fail_until = now, now + 8 * 3600
    rows, inc = run(room, feed(room, 24 * HOUR, hot))
    e = next(e for (k, _, _), e in inc.items() if k == "TEMP_HIGH" and e["critical_at"])
    assert e["critical_at"] - e["opened_at"] + 1 == room.tolerate_min
    assert e["severity"] == "CRITICAL" and e["closed_at"] is not None and "Quarantine" in e["action"]


def test_same_log_same_incidents_wherever_the_state_was_saved():
    """A crash between any two minutes, state through JSON as Spark keeps it: same result."""
    import json
    room = ROOMS[2]
    def door(m, now, sim, sensors):
        if m == 90:
            sim.forced_door_until = now + 1800
    data = feed(room, 4 * HOUR, door)
    whole = run(room, data)
    mon, rows, inc = RoomMonitor(room.room_id), [], {}
    for minute, readings in data:
        mon = RoomMonitor(room.room_id, json.loads(json.dumps(mon.s)))
        r, ev = mon.step(minute, readings, limits(room))
        rows += r
        inc.update({(e["kind"], e["sensor_id"], e["opened_at"]): e for e in ev})
    assert (rows, inc) == whole
    assert mon.step(data[-1][0], data[-1][1], limits(room)) == ([], [])          # a minute given twice counts once
