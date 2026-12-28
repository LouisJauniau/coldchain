"""Injects a problem into the running simulator. Durations are in the simulator's time (30 x faster by default).

    python -m coldchain.inject door_open --room R3 [--minutes 30]
    python -m coldchain.inject cooling_failure --room R5 [--minutes 240] [--ramp-minutes 120]     slow loss of cooling
    python -m coldchain.inject sensor_broken --sensor R1-S02          reads 35 C
    python -m coldchain.inject sensor_silent --sensor R4-S01          (or --room R4: the whole room)
    python -m coldchain.inject sensor_stuck --sensor R4-S03
    python -m coldchain.inject sensor_drift --sensor R3-S02 [--rate 1.5]      degrees per hour
    python -m coldchain.inject clock_ahead --sensor R2-S03 [--hours 24]       wrong clock
    python -m coldchain.inject duplicates --sensor R2-S01 [--copies 3]
    python -m coldchain.inject network_delay --room R4 [--max-delay-s 90]
    python -m coldchain.inject late_event --sensor R1-S02 [--late-minutes 10]
    python -m coldchain.inject poison [--payload "{...}"]
    python -m coldchain.inject repair [--room R5]
    python -m coldchain.inject status
"""
import argparse
import json
import sys
import urllib.error
import urllib.request

from . import config

KINDS = ["door_open", "cooling_failure", "sensor_broken", "sensor_silent", "sensor_stuck", "sensor_drift", "clock_ahead",
         "duplicates", "network_delay", "late_event", "poison", "repair", "status"]


def call(method, path, body=None):
    url = f"http://{config.CONTROL_HOST}:{config.CONTROL_PORT}{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())
    except urllib.error.URLError as e:
        sys.exit(f"simulator not reachable on {url} ({e.reason}): docker compose up -d generator")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", choices=KINDS)
    for name in ("room", "sensor", "payload"):
        ap.add_argument(f"--{name}")
    for name in ("minutes", "ramp-minutes", "copies", "max-delay-s", "late-minutes", "rate", "hours"):
        ap.add_argument(f"--{name}", type=float)
    a = {k: v for k, v in vars(ap.parse_args(argv)).items() if v is not None}
    res = call("GET", "/status") if a["kind"] == "status" else call("POST", "/scenario", a)
    print(json.dumps(res, indent=2))
    return 0 if res.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
