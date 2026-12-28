"""The real cold room: "Temperature and Humidity Time Series of Cold Storage Room Monitoring", E. Henrichs,
F. Stoll, C. Krupitzer (University of Hohenheim), 2025, https://zenodo.org/records/15130001, licence CC BY 4.0.

    python -m evaluation.real_data          downloads the two files needed (6 MB) into data/real

Nine sensors, one reading every 5 s from 2 to 11 September 2024, and the log of 56 door openings. Sensors 1 and 2
were carried in and out of the room, 3, 5 and 9 have long holes: sensors 4, 6, 7 and 8 are used here.
Times are kept as written in the files (local time of the experiment) and labelled UTC."""
import urllib.request
import zipfile

import pandas as pd

from coldchain import config

FOLDER = config.DATA / "real"
FILES = ["Preprocessed.zip", "experiment_actions.csv"]
URL = "https://zenodo.org/api/records/15130001/files/{}/content"
FIXED = [4, 6, 7, 8]


def download():
    FOLDER.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        if not (FOLDER / f).exists():
            print("downloading", f)
            urllib.request.urlretrieve(URL.format(f), FOLDER / f)


def readings(sensors=FIXED):
    """{sensor number: DataFrame(temperature, humidity) indexed by time}, 5-second readings, holes left out."""
    download()
    out = {}
    with zipfile.ZipFile(FOLDER / "Preprocessed.zip") as z:
        for k in sensors:
            name = next(n for n in z.namelist() if n.endswith(f"SENSOR0{k}_preprocessed.csv"))
            d = pd.read_csv(z.open(name), sep=";")
            t = pd.to_datetime(d["Date"] + " " + d["Time"], format="%d.%m.%Y %H:%M:%S", errors="coerce", utc=True)
            d = pd.DataFrame({"temperature": pd.to_numeric(d["Temperature"], errors="coerce").values,
                              "humidity": pd.to_numeric(d["Humidity"], errors="coerce").values}, index=t)
            d = d[d.index.notna()].dropna()
            out[k] = d[~d.index.duplicated()]
    return out


def door_log():
    """[(opened, closed)] for the 56 openings."""
    download()
    a = pd.read_csv(FOLDER / "experiment_actions.csv", sep=";")
    a = a[a["Action"] == "Door opened"]
    s = pd.to_datetime(a["Date"] + " " + a["Start Time"], utc=True)
    e = pd.to_datetime(a["Date"] + " " + a["End Time"], utc=True)
    return list(zip(s, e))


def minutes(sensors=FIXED):
    """One row per minute: mean temperature and humidity of each sensor. Columns (quantity, sensor)."""
    r = readings(sensors)
    m = {q: pd.DataFrame({k: d[q].resample("1min").mean() for k, d in r.items()}) for q in ("temperature", "humidity")}
    return pd.concat(m, axis=1)


if __name__ == "__main__":
    download()
    print(minutes().describe().round(2).to_string())
    print(len(door_log()), "door openings")
