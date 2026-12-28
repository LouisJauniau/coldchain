"""Trains the door model on the real cold room and says how good it is on days it has not seen.

    python -m evaluation.train_door

Label: the door log of the experiment. Only the humidity of the room is used: with the temperature in the
model, every defrost looks like an open door. Each recorded day is left out in turn (train on the others,
test on it), so every opening is judged by a model that never saw its day."""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from coldchain import detect

from . import real_data
from .replay import real_rows

COLS = ["fill", "fill_min3", "rise3", "rise10"]


def table():
    rows, _ = real_rows()
    h = [r["hum"] for r in rows["row"]]
    f = [detect.door_features(h[max(0, i - 239):i + 1]) for i in range(len(h))]
    d = pd.DataFrame([x or dict.fromkeys(COLS) for x in f], index=rows.index, dtype=float)
    d["y"] = 0
    d["use"] = d[COLS].notna().all(axis=1)
    for s, e in real_data.door_log():
        d.loc[s:e - pd.Timedelta("1s"), "y"] = 1
        d.loc[e:e + pd.Timedelta("20min"), "use"] &= d.loc[e:e + pd.Timedelta("20min"), "y"] == 1     # drying after closing: neither
    return d


def fit(d):
    m = LogisticRegression(max_iter=2000, class_weight="balanced").fit(d[COLS].values, d["y"].values)
    return dict(zip(COLS, (float(x) for x in m.coef_[0])), intercept=float(m.intercept_[0]))


def score(d, model, thr, days):
    """Openings of 10 minutes or more caught (3 votes out of 4 minutes), delays, and false alarms on the given days."""
    p = np.array([detect.door_probability(r, model) if ok else 0.0 for r, ok in zip(d[COLS].to_dict("records"), d["all"])])
    on = pd.Series(pd.Series((p > thr).astype(int)).rolling(4).sum().values >= 3, d.index)
    delays, false = [], 0
    log = [(s, e) for s, e in real_data.door_log()]
    for s, e in log:
        if s.date() in days and e - s >= pd.Timedelta("10min"):
            x = on[s:e]
            delays.append((x.index[x][0] - s).total_seconds() / 60 if x.any() else None)
    last = None
    for t in on.index[on]:
        if t.date() in days and not any(s <= t <= e + pd.Timedelta("20min") for s, e in log):
            false += last is None or t - last > pd.Timedelta("30min")
            last = t
    return delays, false


if __name__ == "__main__":
    d = table()
    d["all"] = d[COLS].notna().all(axis=1)
    days = sorted(set(d.index.date))
    print("threshold  caught   median  90 %   false alarms per day   (each day judged by a model trained on the others)")
    for thr in (0.6, 0.7, 0.8, 0.85, 0.9, 0.95):
        dl, fa = [], 0
        for day in days:
            tr = d[d["use"] & (d.index.date != day)]
            a, b = score(d, fit(tr), thr, {day})
            dl += a; fa += b
        ok = [x for x in dl if x is not None]
        print(f"   {thr:.2f}    {len(ok)}/{len(dl)}   {np.median(ok):4.0f}   {np.percentile(ok, 90):4.0f} min   {fa / (len(d) / 1440):.2f}")
    print("model trained on every day, to copy into coldchain/detect.py:")
    print({k: round(v, 3) for k, v in fit(d[d["use"]]).items()})
