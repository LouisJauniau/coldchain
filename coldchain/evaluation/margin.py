"""How long before the limit is the operator warned? Cooling dead or dying, followed until the room leaves its range.

    python -m evaluation.margin            under a minute"""
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from coldchain.catalog import ROOMS
from coldchain.detect import RoomMonitor

from . import benchmark as b


def job(a):
    b.LENGTH.update(cooling=24 * 60, cooling_slow=24 * 60)      # here: each worker process has its own copy
    room, seed, fault = ROOMS[a[0]], a[1], a[2]
    mon, first, warned, crossed, run = RoomMonitor(room.room_id), None, None, None, 0
    for minute, readings, _ in b.simulate(room, seed, b.FAULT_AT + 24 * 60, fault):
        first = first or minute
        rows, ev = mon.step(minute, readings, b.limits(room))
        t = minute - first - b.FAULT_AT
        if t >= 0:
            if warned is None and any(e["kind"] == "COOLING_FAILURE" for e in ev):
                warned = t
            run = run + 1 if rows[-1]["temp"] is not None and rows[-1]["temp"] > room.temp_max else 0
            if run == 10:                            # out of range for good, not a defrost peak
                crossed = t - 9
                break
    return a, warned, crossed


if __name__ == "__main__":
    jobs = [(r, 880_000 + 1000 * i + 10 * k + r, f) for i, f in enumerate(("cooling", "cooling_slow")) for r in range(5) for k in range(10)]
    with ProcessPoolExecutor(8) as ex:
        res = list(ex.map(job, jobs, chunksize=2))
    print("room            failure        warned before the limit   margin median / smallest")
    for r, room in enumerate(ROOMS):
        for f in ("cooling", "cooling_slow"):
            x = [(w, c) for a, w, c in res if a[0] == r and a[2] == f]
            ok = [c - w for w, c in x if w is not None and c is not None and w < c]
            print(f"{room.name:15s} {f:14s} {len(ok):2d}/{len(x)}                     {np.median(ok):4.0f} / {min(ok):3.0f} min" if ok else f"{room.name:15s} {f:14s}  0/{len(x)}")
