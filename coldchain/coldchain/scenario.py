"""A scripted run of every problem, then a report: what was detected, how fast, and whether the results still match Kafka.

    docker compose run --rm tools python -m coldchain.scenario            about 15 minutes at speed 30
    docker compose run --rm tools python -m coldchain.scenario --report   only the report

Times are in the simulator's minutes after the start. Kill the job at any moment (docker compose kill pipeline, then
docker compose start pipeline): the report checks that nothing was lost or counted twice."""
import argparse
import time
from datetime import datetime

from . import inject, sql, verify

STEPS = [
    (0, dict(kind="cooling_failure", room="R4", minutes=400)),
    (0, dict(kind="sensor_silent", sensor="R4-S01", minutes=200)),
    (10, dict(kind="door_open", room="R3", minutes=30)),
    (10, dict(kind="sensor_broken", sensor="R1-S02", minutes=240)),
    (20, dict(kind="duplicates", sensor="R2-S01", minutes=120, copies=3)),
    (20, dict(kind="network_delay", room="R5", minutes=120, max_delay_s=90)),
    (30, dict(kind="late_event", sensor="R1-S03", late_minutes=10)),
    (30, dict(kind="poison", sensor="R5-S01")),
    (40, dict(kind="clock_ahead", sensor="R2-S03", minutes=60, hours=24)),
    (60, dict(kind="door_open", room="R2", minutes=30)),
    (60, dict(kind="sensor_drift", sensor="R3-S02", minutes=300, rate=1.5)),
    (60, dict(kind="sensor_stuck", sensor="R5-S04", minutes=120)),
]
END = 410


def clock():
    return datetime.fromisoformat(inject.call("GET", "/status")["clock"].replace("Z", "+00:00")).timestamp()


def wait_until(t):
    while (left := t - clock()) > 0:
        time.sleep(min(5.0, max(0.2, left / 60)))


def report():
    print("\n=== injected problems and their detection (minutes of simulated time) ===")
    sql.show("SELECT kind, room_id, sensor_id, to_char(started_at, 'MM-DD HH24:MI') AS began, incident, delay_min FROM v_detection ORDER BY started_at")
    print("\n=== transport problems absorbed ===")
    sql.show("""SELECT sum(dropped_duplicates) FILTER (WHERE query_name = 'monitor') AS duplicates_dropped,
                       sum(dropped_by_watermark) FILTER (WHERE query_name = 'monitor') AS late_rows_dropped,
                       sum(output_rows) FILTER (WHERE query_name = 'dlq') AS dead_letters,
                       count(DISTINCT run_id) FILTER (WHERE query_name = 'monitor') AS runs_of_the_job FROM pipeline_metrics""")
    print("\n=== results against Kafka ===")
    return verify.main([])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--report", action="store_true")
    if ap.parse_args().report:
        return report()
    t0 = clock()
    for at, cmd in STEPS:
        wait_until(t0 + 60 * at)
        res = inject.call("POST", "/scenario", cmd)
        print(f"[scenario] +{at:3d} min {cmd['kind']:16s} {cmd.get('room') or cmd.get('sensor')}  -> {'ok' if res.get('ok') else res}", flush=True)
    print("[scenario] all injected, waiting for the slow ones", flush=True)
    wait_until(t0 + 60 * END)
    return report()


if __name__ == "__main__":
    raise SystemExit(main())
