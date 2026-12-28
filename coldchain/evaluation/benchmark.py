"""How good is the detection? Delay AND false alarms, against simpler methods, on two sources.

    python -m evaluation.benchmark             about a minute

1. Simulated rooms (coldchain.simulator, calibrated on real measurements): quiet days to count false alarms, and
   days with one injected fault to measure delays. The seeds differ from the ones used while designing the rules.
2. The real cold room of Hohenheim: 56 logged door openings and a closed week-end.

A false alarm is an incident on a quiet day. A delay is counted from the injection to the minute the incident is
raised. "Missed" means not raised before the end of the fault (door: 30 min, others: 6 h)."""
import random
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from coldchain.catalog import ROOMS
from coldchain.detect import RoomMonitor, slope_per_h
from coldchain.simulator import RoomSimulator, make_sensors

FAULT_AT = 30 * 60                      # minute of the injection: more than one day of history before it
KINDS = {"door": ("DOOR_OPEN",), "cooling": ("COOLING_FAILURE", "TEMP_HIGH"), "cooling_slow": ("COOLING_FAILURE", "TEMP_HIGH"),
         "broken": ("SENSOR_OFF",), "drift": ("SENSOR_OFF",), "stuck": ("SENSOR_STUCK",), "silent": ("SENSOR_SILENT",)}
LENGTH = {"door": 30}
SEED = int(next((a[7:] for a in sys.argv if a.startswith("--seed=")), 990_000))      # 990000: never used to choose a rule


def limits(room):
    return {k: getattr(room, k) for k in ("temp_min", "temp_max", "hum_min", "hum_max", "hold_min", "tolerate_min")}


def simulate(room, seed, minutes, fault=None):
    """Yields (minute, readings of each sensor, share of the minute the door was really open)."""
    rng = random.Random(seed)
    t0 = 1_800_000_000 // 86400 * 86400 + rng.randrange(0, 1440) * 60
    sim, sensors = RoomSimulator(room, rng, t0), make_sensors(room, rng)
    for m in range(minutes):
        now = t0 + m * 60
        if fault and m == FAULT_AT:
            end = now + 60 * LENGTH.get(fault, 360)
            if fault == "door":
                sim.forced_door_until = end
            elif fault.startswith("cooling"):
                sim.fail_since, sim.fail_until, sim.fail_ramp_s = now, end, 7200 if fault == "cooling_slow" else 60
            else:
                s = sensors[0]
                s.fault, s.fault_since, s.fault_until, s.drift_per_h = fault, now, end, 1.5
        got, opened = {s.sensor_id: [] for s in sensors}, 0
        for k in range(6):
            sim.step(now + k * 10, 10)
            opened += sim.state.door
            for s in sensors:
                v = s.read(sim, now + k * 10, rng)
                if v is not None:
                    got[s.sensor_id].append(v)
        yield (t0 // 60 + m, {k: {"temp": sum(x[0] for x in v) / len(v), "hum": sum(x[1] for x in v) / len(v),
                                  "min_temp": min(x[0] for x in v), "max_temp": max(x[0] for x in v),
                                  "min_hum": min(x[1] for x in v), "max_hum": max(x[1] for x in v)} for k, v in got.items() if v}, opened / 6)


def baselines(room, temps):
    """Boolean array per simple method: is the alarm on at each minute? temps: plain mean of the sensors."""
    t = np.array(temps)
    over = (t > room.temp_max) | (t < room.temp_min)
    run = np.zeros(len(t), int)
    for i in range(len(t)):
        run[i] = run[i - 1] + 1 if over[i] and i else int(over[i])
    slope = np.array([np.nan] * 5 + [slope_per_h(list(t[i - 5:i + 1])) / 60 for i in range(5, len(t))])
    with np.errstate(all="ignore"):
        eta = (room.temp_max - t) / slope
        trend = over | ((slope > 0.08) & (eta < 10) & (t > (room.temp_min + room.temp_max) / 2))
    base = pd.Series(t).rolling(720, min_periods=120).median().shift(60).values
    c = np.zeros(len(t))
    for i in range(1, len(t)):
        c[i] = max(0.0, c[i - 1] + (0.0 if np.isnan(base[i]) else t[i] - base[i] - 0.4))
    return {"limit crossed": over, "limit crossed 30 min": run >= 30, "old version (trend of 6 min)": trend, "CUSUM": c > 40}


def episodes(on, first):
    """Starts of the alarms after minute `first`; two alarms less than an hour apart count once."""
    out, last = [], -10**9
    for i in np.flatnonzero(on):
        if i >= first and i - last > 60:
            out.append(i)
        last = i
    return out


def job(a):
    room_no, seed, fault = a
    room = ROOMS[room_no]
    minutes = 4 * 1440 if fault is None else FAULT_AT + LENGTH.get(fault, 360)
    mon, lim, temps, inc, first, door = RoomMonitor(room.room_id), limits(room), [], {}, None, []
    for minute, readings, opened in simulate(room, seed, minutes, fault):
        first = first or minute
        door.append(opened)
        temps.append(np.mean([r["temp"] for r in readings.values()]))
        for e in mon.step(minute, readings, lim)[1]:
            inc[(e["kind"], e["sensor_id"], e["opened_at"])] = e
    inc = [(e["kind"], e["detected_at"] - first, e["closed_at"] and e["closed_at"] - first) for e in inc.values()]
    simple = baselines(room, temps)
    if fault is None:
        days = (minutes - 1440) / 1440
        return a, {"days": days, "ours": ["DOOR_OPEN, really open" if k == "DOOR_OPEN" and sum(door[d - 6:d + 1]) >= 1 else k for k, d, c in inc if d >= 1440], **{n: len(episodes(on, 1440)) for n, on in simple.items()}}
    hit = [d for k, d, c in inc if k in KINDS[fault] and (d >= FAULT_AT)]
    wrong = [k for k, d, c in inc if d >= FAULT_AT and k not in KINDS[fault] and not (fault == "door" and k == "TEMP_HIGH")]
    return a, {"ours": min(hit) - FAULT_AT if hit else None, "wrong": wrong,
               **{n: (np.flatnonzero(on[FAULT_AT:])[0] if on[FAULT_AT:].any() else None) for n, on in simple.items()}}


def text(delays):
    ok = [d for d in delays if d is not None]
    return f"{np.median(ok):4.0f} / {np.percentile(ok, 90):3.0f} min, {len(ok)}/{len(delays)}" if ok else f"never, 0/{len(delays)}"


def simulated(n_quiet=10, n_fault=8):
    jobs = [(r, SEED + 100 * k + r, None) for r in range(5) for k in range(n_quiet)]
    jobs += [(r, SEED + 10_000 * (1 + i) + 100 * k + r, f) for i, f in enumerate(KINDS) for r in range(5) for k in range(n_fault)]
    with ProcessPoolExecutor(8) as ex:
        res = list(ex.map(job, jobs, chunksize=4))
    quiet = [r for a, r in res if a[2] is None]
    days = sum(r["days"] for r in quiet)
    print(f"SIMULATED ROOMS: {days:.0f} quiet room-days, {len(jobs) - len(quiet)} faults")
    print("\nfalse alarms per room and per day (a door alarm while someone really holds the door open is listed, not counted)")
    kinds = {}
    for r in quiet:
        for k in r["ours"]:
            kinds[k] = kinds.get(k, 0) + 1
    print(f"  {'monitor (this project)':32s} {sum(v for k, v in kinds.items() if 'really' not in k) / days:6.3f}   {kinds}")
    names = [n for n in quiet[0] if n not in ("days", "ours")]
    for n in names:
        print(f"  {n:32s} {sum(r[n] for r in quiet) / days:6.3f}")
    print("\ndelay of detection (median / 90 %, caught)")
    for f in ("cooling", "cooling_slow", "door"):
        rs = [r for a, r in res if a[2] == f]
        print(f"  {f}")
        print(f"     {'monitor (this project)':32s} {text([r['ours'] for r in rs])}")
        for n in names:
            print(f"     {n:32s} {text([r[n] for r in rs])}")
        for room_no, room in enumerate(ROOMS):
            mine = [r for a, r in res if a[2] == f and a[0] == room_no]
            print(f"        monitor, {room.name:14s} {text([r['ours'] for r in mine])}      limit crossed: {text([r['limit crossed'] for r in mine])}")
    print("  faulty sensors (monitor; the simple methods do not look at sensors)")
    for f in ("broken", "drift", "stuck", "silent"):
        rs = [r for a, r in res if a[2] == f]
        raised = sum(r["limit crossed"] is not None for r in rs)
        wrong = [k for r in rs for k in r["wrong"]]
        print(f"     {f:8s} {text([r['ours'] for r in rs])}   other incidents raised: {len(wrong)} {sorted(set(wrong))}   (limit on the plain mean: {raised} false room alarms)")
    for f in ("cooling", "cooling_slow", "door"):
        wrong = [k for a, r in res if a[2] == f for k in r["wrong"]]
        print(f"     during '{f}', incidents of another kind: { {k: wrong.count(k) for k in sorted(set(wrong))} }")


def real():
    from . import real_data
    from .replay import real_rows
    rows, inc = real_rows()
    log = real_data.door_log()
    ts = lambda m: pd.Timestamp(m * 60, unit="s", tz="UTC")
    first, last = rows.index[0], rows.index[-1]
    print(f"\nREAL COLD ROOM: {(last - first).total_seconds() / 86400:.1f} days, {len(log)} door openings")
    doors = [e for e in inc if e["kind"] == "DOOR_OPEN"]
    for lo, hi in ((1, 9), (10, 14), (15, 29), (30, 99)):
        dl, n, already = [], 0, 0
        for s, e in log:
            if lo <= (e - s).total_seconds() / 60 <= hi and s >= first:
                n += 1
                d = [ts(x["detected_at"]) for x in doors if ts(x["detected_at"]) >= s and ts(x["opened_at"]) <= e]
                if d and min(d) <= e:
                    dl.append((min(d) - s).total_seconds() / 60)
                elif any(ts(x["detected_at"]) < s and (x["closed_at"] is None or ts(x["closed_at"]) > s) for x in doors):
                    already += 1                  # opened again before the previous alarm was over
        if n:
            print(f"  openings of {lo}-{hi} min: seen {len(dl)}/{n}" + (f", median delay {np.median(dl):.0f} min" if dl else "")
                  + (f", {already} more while the previous alarm was still on" if already else ""))
    near = lambda x: any(ts(x["opened_at"]) <= e + pd.Timedelta("20min") and ts(x["detected_at"]) >= s for s, e in log)
    print("  door alarms away from any opening:", sum(not near(x) for x in doors))
    a, b = pd.Timestamp("2024-09-06 20:00", tz="UTC"), pd.Timestamp("2024-09-09 06:00", tz="UTC")
    print("  closed week-end (58 h):", [(x["kind"], str(ts(x["detected_at"]))[5:16]) for x in inc if a <= ts(x["detected_at"]) <= b] or "no alarm at all")
    for k in sorted({x["kind"] for x in inc}):
        print(f"  {k}: {sum(x['kind'] == k for x in inc)}", [(x["sensor_id"], str(ts(x["detected_at"]))[5:16], x["minutes"]) for x in inc if x["kind"] == k and k != "DOOR_OPEN"][:12])


if __name__ == "__main__":
    if "--real" not in sys.argv:
        simulated()
    if "--simulated" not in sys.argv:
        real()
