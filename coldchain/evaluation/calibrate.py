"""Fits the constants of coldchain.physics on the real cold room, then checks them on days not used for the fit.

    python -m evaluation.calibrate            about one minute; prints the constants and draws the comparison

Fit: 5 September 07:00 to 7 September 07:00 (12 door openings and a closed night). Check: 9 September 07:00 to
11 September 07:00. The door log and the defrost times are given to the model; the temperatures are not."""
import sys

import numpy as np
import pandas as pd
from scipy.optimize import differential_evolution

from coldchain import config
from coldchain.physics import Params, Room

from . import real_data

NAMES = ["setpoint", "tau_mass_min", "mass_ratio", "cool_rate", "dead_band", "tau_door_min", "tau_door_hum_min",
         "tau_coil_min", "coil_delta", "tau_moist_min", "defrost_heat"]
BOUNDS = [(5.5, 7.0), (3, 60), (3, 60), (0.05, 1.5), (0.05, 0.5), (8, 90), (1, 15), (2, 30), (2, 14), (3, 60), (0, 0.3)]
AMBIENT = dict(ambient_temp=21.5, ambient_hum=62.0)      # first minutes of the recording, sensors still in the corridor
FIT = ("2024-09-05 07:00", "2024-09-07 07:00")
CHECK = ("2024-09-09 07:00", "2024-09-11 07:00")
DEFROST_REF = pd.Timestamp("2024-09-07 00:48", tz="UTC").timestamp()
STEP = 15


def observed():
    m = real_data.minutes([4, 6, 7])
    return m["temperature"].median(axis=1), m["humidity"].median(axis=1)


def simulate(x, start, end, first_temp):
    p = Params(tau_leak_h=30.0, **AMBIENT, **dict(zip(NAMES, x)))
    r = Room(p, temp=first_temp, mass=first_temp, defrost_phase=-(DEFROST_REF % 21600))
    t0, t1 = pd.Timestamp(start, tz="UTC").timestamp(), pd.Timestamp(end, tz="UTC").timestamp()
    door = [(a.timestamp(), b.timestamp()) for a, b in DOORS if b.timestamp() > t0 and a.timestamp() < t1]
    T, H, n = [], [], 60 // STEP
    st = sh = 0.0
    for k in range(int((t1 - t0) / STEP)):
        t = t0 + k * STEP
        r.door = any(a <= t < b for a, b in door)
        r.step(t, STEP)
        st += r.temp; sh += r.hum
        if k % n == n - 1:
            T.append(st / n); H.append(sh / n); st = sh = 0.0
    return np.array(T), np.array(H)


def smooth(x, k=10):
    return np.convolve(x, np.ones(k) / k, "same")


def errors(x, window, T, H):
    start, end = window
    idx = pd.date_range(start, end, freq="1min", tz="UTC", inclusive="left")
    ot, oh = T.reindex(idx).interpolate().bfill().ffill().values, H.reindex(idx).interpolate().bfill().ffill().values
    mt, mh = simulate(x, start, end, ot[0])
    et = np.sqrt(np.mean((mt - ot) ** 2))
    eh = np.sqrt(np.mean((smooth(mh) - smooth(oh)) ** 2))         # 10-minute means: the compressor phase is not modelled
    return et, eh, (idx, ot, oh, mt, mh)


DOORS = real_data.door_log()


def loss(x, T, H):
    et, eh, _ = errors(x, FIT, T, H)
    return et + eh / 15.0


if __name__ == "__main__":
    T, H = observed()
    r = differential_evolution(loss, BOUNDS, args=(T, H), workers=8, updating="deferred", popsize=10, maxiter=60,
                               seed=1, polish=False, tol=1e-4)
    for n, v in zip(NAMES, r.x):
        print(f"  {n:18s} {v:.3f}")
    fig = "--figure" in sys.argv
    for name, w in (("fit", FIT), ("check", CHECK)):
        et, eh, c = errors(r.x, w, T, H)
        print(f"{name:6s} {w[0]} .. {w[1]}   temperature error {et:.2f} C   humidity error {eh:.1f} points")
        if fig:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            f, ax = plt.subplots(2, 1, figsize=(14, 7), sharex=True)
            for a, o, m, lab in ((ax[0], c[1], c[3], "temperature (C)"), (ax[1], c[2], c[4], "relative humidity (%)")):
                a.plot(c[0], o, lw=1, label="measured"); a.plot(c[0], m, lw=1, label="model"); a.set_ylabel(lab); a.legend(); a.grid(alpha=.3)
                for s, e in DOORS:
                    if s >= c[0][0] and e <= c[0][-1]:
                        a.axvspan(s, e, color="orange", alpha=.2)
            f.tight_layout(); f.savefig(config.DATA / "real" / f"calibration_{name}.png", dpi=80)
