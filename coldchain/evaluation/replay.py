"""Runs the monitor (coldchain.detect) on the real cold room, minute by minute, without Kafka nor Spark."""
import pandas as pd

from coldchain.detect import RoomMonitor

from . import real_data

# the room was used as a laboratory: opened up to 10 times a day, it really was above 8 C for hours. The range is
# only used for the excursions; doors, cooling and sensors do not depend on it
LIMITS = {"temp_min": 2.0, "temp_max": 8.0, "hum_min": 0, "hum_max": 100, "hold_min": 15, "tolerate_min": 600}


def minute_inputs(sensors=real_data.FIXED):
    r = real_data.readings(sensors)
    parts = []
    for k, d in r.items():
        g = d.resample("1min")
        x = pd.DataFrame({"temp": g["temperature"].mean(), "hum": g["humidity"].mean(), "min_temp": g["temperature"].min(),
                          "max_temp": g["temperature"].max(), "min_hum": g["humidity"].min(), "max_hum": g["humidity"].max()}).dropna()
        parts.append(x.assign(sensor=f"S0{k}"))
    return pd.concat(parts).sort_index()


def real_rows(start="2024-09-02 11:00"):
    """(DataFrame indexed by minute with the row of the monitor, list of the last state of each incident)."""
    x = minute_inputs()
    x = x[x.index >= pd.Timestamp(start, tz="UTC")]
    mon, rows, inc = RoomMonitor("REAL"), {}, {}
    for t, g in x.groupby(level=0):
        rec = {r["sensor"]: r for r in g.to_dict("records")}
        out, ev = mon.step(int(t.timestamp() // 60), rec, LIMITS)
        rows.update({pd.Timestamp(r["minute"] * 60, unit="s", tz="UTC"): r for r in out})
        for e in ev:
            inc[(e["kind"], e["sensor_id"], e["opened_at"])] = e
    return pd.DataFrame({"row": pd.Series(rows)}), list(inc.values())
