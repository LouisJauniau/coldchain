"""Builds infra/grafana/dashboards/coldchain.json (the dashboard is provisioned from that file).

    python infra/grafana/build_dashboard.py
"""
import json
from pathlib import Path

DS = {"type": "grafana-postgresql-datasource", "uid": "coldchain-pg"}
OUT = Path(__file__).parent / "dashboards" / "coldchain.json"
_id = [0]


def nid():
    _id[0] += 1
    return _id[0]


def target(sql, ref="A", fmt="time_series"):
    return {"refId": ref, "datasource": DS, "rawSql": " ".join(sql.split()), "format": fmt,
            "rawQuery": True, "editorMode": "code"}


def pos(x, y, w, h):
    return {"x": x, "y": y, "w": w, "h": h}


def row(title, y):
    return {"type": "row", "id": nid(), "title": title, "gridPos": pos(0, y, 24, 1), "collapsed": False, "panels": []}


def timeseries(title, y, x, w, h, targets, unit="", overrides=None, repeat=None, desc="", stack=False,
               draw="line", min_=None, max_=None, thresholds=None):
    p = {"type": "timeseries", "id": nid(), "title": title, "description": desc, "datasource": DS,
         "gridPos": pos(x, y, w, h), "targets": targets,
         "fieldConfig": {"defaults": {"unit": unit, "custom": {
             "drawStyle": draw, "lineWidth": 2, "fillOpacity": 0 if draw == "line" else 80, "showPoints": "never",
             "spanNulls": 90000, "stacking": {"mode": "normal" if stack else "none"},
             "thresholdsStyle": {"mode": "dashed" if thresholds else "off"}}},
             "overrides": overrides or []},
         "options": {"legend": {"displayMode": "list", "placement": "bottom", "showLegend": True},
                     "tooltip": {"mode": "multi", "sort": "none"}}}
    d = p["fieldConfig"]["defaults"]
    if min_ is not None:
        d["min"] = min_
    if max_ is not None:
        d["max"] = max_
    if thresholds:
        d["thresholds"] = {"mode": "absolute", "steps": thresholds}
    if repeat:
        p.update(repeat=repeat, repeatDirection="h", maxPerRow=3)
    return p


def table(title, y, x, w, h, sql, overrides=None, desc=""):
    return {"type": "table", "id": nid(), "title": title, "description": desc, "datasource": DS,
            "gridPos": pos(x, y, w, h), "targets": [target(sql, fmt="table")],
            "fieldConfig": {"defaults": {"custom": {"align": "auto", "cellOptions": {"type": "auto"}}},
                            "overrides": overrides or []},
            "options": {"showHeader": True, "cellHeight": "sm", "footer": {"show": False}}}


def stat(title, y, x, w, h, sql, unit="none", steps=None, desc="", decimals=None):
    d = {"unit": unit, "thresholds": {"mode": "absolute", "steps": steps or [{"color": "blue", "value": None}]},
         "color": {"mode": "thresholds"}}
    if decimals is not None:
        d["decimals"] = decimals
    return {"type": "stat", "id": nid(), "title": title, "description": desc, "datasource": DS,
            "gridPos": pos(x, y, w, h), "targets": [target(sql, fmt="table")],
            "fieldConfig": {"defaults": d, "overrides": []},
            "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                        "colorMode": "background", "graphMode": "none", "textMode": "value", "justifyMode": "center"}}


def by_name(name, props):
    return {"matcher": {"id": "byName", "options": name}, "properties": props}


def color(c):
    return {"id": "color", "value": {"mode": "fixed", "fixedColor": c}}


LIMIT_STYLE = [color("red"), {"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [10, 10]}},
               {"id": "custom.lineWidth", "value": 1}, {"id": "custom.fillOpacity", "value": 0}]

STATUS_MAPPING = [{"type": "value", "options": {
    "OK": {"color": "green", "index": 0}, "WARNING": {"color": "orange", "index": 1}, "ALERT": {"color": "red", "index": 2},
    "CRITICAL": {"color": "dark-red", "index": 3}, "MAINTENANCE": {"color": "blue", "index": 4}, "NO DATA": {"color": "purple", "index": 5}}}]
STATUS_CELL = [{"id": "custom.cellOptions", "value": {"type": "color-background"}}, {"id": "mappings", "value": STATUS_MAPPING}]


def width(w):
    return {"id": "custom.width", "value": w}


panels = []
y = 0

# ---- what to do now -----------------------------------------------------------------------------------
panels.append(table(
    "Rooms: what to do now", y, 0, 24, 8,
    """SELECT name AS "Room", status AS "Status", coalesce(nullif(action, ''), 'Nothing') AS "What to do",
              round(temp::numeric, 1) AS "Temperature (°C)", round(normal_temp::numeric, 1) AS "Usual now (°C)",
              temp_min || ' to ' || temp_max AS "Safe range (°C)",
              min_above + min_below AS "Out of range 24 h (min)", tolerate_min AS "Tolerated (min)",
              round(mkt::numeric, 1) AS "MKT 24 h (°C)", n_sensors AS "Sensors used"
       FROM v_room_now ORDER BY room_id""",
    overrides=[by_name("Status", [*STATUS_CELL, width(100)]), by_name("Room", [width(120)]), by_name("What to do", [width(430)]),
               *[by_name(n, [width(w), {"id": "decimals", "value": 1}]) for n, w in (("Temperature (°C)", 130), ("Usual now (°C)", 125), ("MKT 24 h (°C)", 115))],
               *[by_name(n, [width(w)]) for n, w in (("Safe range (°C)", 120), ("Out of range 24 h (min)", 170), ("Tolerated (min)", 115), ("Sensors used", 110))]],
    desc="Decided on finished minutes: about 2 minutes of stream time behind the readings, never corrected afterwards. "
         "MKT: mean kinetic temperature, the single temperature that would age the goods as much."))
y += 8
W = 4
panels.append(stat("Time of the stream", y, 0, W, 3, "SELECT extract(epoch FROM stream_time) * 1000 FROM v_stream_clock", unit="time:DD/MM HH:mm",
                   desc="Event time of the last decision. The simulator runs faster than real time until it catches up with the present."))
panels.append(stat("Last result written", y, W, W, 3, "SELECT extract(epoch FROM now() - last_write) FROM v_stream_clock", unit="s", decimals=0,
                   steps=[{"color": "green", "value": None}, {"color": "orange", "value": 60}, {"color": "red", "value": 180}],
                   desc="Real seconds since the job last wrote a decision. Grows when the job or the sensors are stopped."))
panels.append(stat("Open incidents", y, 2 * W, W, 3, "SELECT count(*) FROM incidents WHERE closed_at IS NULL AND severity <> 'MAINTENANCE'",
                   steps=[{"color": "green", "value": None}, {"color": "red", "value": 1}]))
panels.append(stat("Sensors to repair", y, 3 * W, W, 3, "SELECT count(DISTINCT sensor_id) FROM incidents WHERE closed_at IS NULL AND severity = 'MAINTENANCE'",
                   steps=[{"color": "green", "value": None}, {"color": "blue", "value": 1}]))
panels.append(stat("Readings dropped as too late", y, 4 * W, W, 3,
                   "SELECT coalesce(sum(dropped_by_watermark), 0) FROM pipeline_metrics WHERE query_name = 'monitor'",
                   steps=[{"color": "green", "value": None}, {"color": "orange", "value": 1}],
                   desc="More than 2 minutes behind the newest reading when they arrived"))
panels.append(stat("Dead letters", y, 5 * W, W, 3, "SELECT coalesce(sum(output_rows), 0) FROM pipeline_metrics WHERE query_name = 'dlq'",
                   steps=[{"color": "green", "value": None}, {"color": "orange", "value": 1}],
                   desc="Messages that are not valid readings, or come from the future (wrong clock), kept in sensor.readings.dlq"))
y += 3

panels.append(table(
    "Incidents", y, 0, 24, 9,
    """SELECT CASE WHEN i.closed_at IS NULL THEN 'open' ELSE 'closed' END AS "State", i.severity AS "Severity", r.name AS "Room",
              replace(lower(i.kind), '_', ' ') AS "Problem", i.sensor_id AS "Sensor", i.action AS "What to do", i.opened_at AS "Began", i.detected_at AS "Detected",
              i.closed_at AS "Ended", i.minutes AS "Minutes", round(i.worst::numeric, 1) AS "Worst value", i.limit_value AS "Limit"
       FROM incidents i JOIN rooms r USING (room_id)
       WHERE i.detected_at BETWEEN $__timeFrom()::timestamptz AND $__timeTo()::timestamptz OR i.closed_at IS NULL
       ORDER BY i.closed_at IS NULL DESC, i.detected_at DESC LIMIT 100""",
    overrides=[by_name("Severity", [*STATUS_CELL, width(120)]), by_name("State", [width(70)]), by_name("What to do", [width(420)]),
               by_name("Room", [width(120)]), by_name("Sensor", [width(80)]), by_name("Began", [width(160)]),
               by_name("Detected", [width(160)]), by_name("Ended", [width(160)])],
    desc="One line per problem, not per window: it opens, gets worse, closes. Rebuilt identically from Kafka."))
y += 9

# ---- one panel per room --------------------------------------------------------------------------------
panels.append(row("Temperature per room", y)); y += 1
panels.append(timeseries(
    "${room:text}: temperature (°C)", y, 0, 8, 8, [
        target("""SELECT minute AS time, temp AS "room", CASE WHEN status <> 'OK' THEN temp END AS "incident open",
                         normal_temp AS "usual at this moment" FROM room_minutes
                  WHERE room_id IN (${room:sqlstring}) AND $__timeFilter(minute) ORDER BY 1""", "A"),
        target("""SELECT minute AS time, temp_min AS "lower limit", temp_max AS "upper limit" FROM room_minutes
                  WHERE room_id IN (${room:sqlstring}) AND $__timeFilter(minute) ORDER BY 1""", "B")],
    unit="celsius", repeat="room",
    overrides=[by_name("lower limit", LIMIT_STYLE), by_name("upper limit", LIMIT_STYLE),
               by_name("room", [color("blue")]),
               by_name("incident open", [color("orange"), {"id": "custom.lineWidth", "value": 4}, {"id": "custom.spanNulls", "value": False}]),
               by_name("usual at this moment", [color("text"), {"id": "custom.lineWidth", "value": 1}])],
    desc="Median of the healthy sensors. The usual temperature is learned from the last defrost cycles."))
y += 8
panels.append(row("Humidity per room", y)); y += 1
panels.append(timeseries(
    "${room:text}: humidity (%)", y, 0, 8, 6, [
        target("""SELECT minute AS time, hum AS "humidity" FROM room_minutes
                  WHERE room_id IN (${room:sqlstring}) AND $__timeFilter(minute) ORDER BY 1""", "A")],
    unit="humidity", repeat="room", max_=100, overrides=[by_name("humidity", [color("green")])],
    desc="Jumps towards 100 % when the door opens: damp air of the corridor meets the cold."))
y += 6

# ---- measured against the truth -----------------------------------------------------------------------
panels.append(row("Detection and sensors", y)); y += 1
panels.append(table(
    "Injected problems: how long until they were detected", y, 0, 12, 8,
    """SELECT kind AS "Injected", room_id AS "Room", sensor_id AS "Sensor", started_at AS "Began", ends_at AS "Ends",
              coalesce(replace(lower(incident), '_', ' '), 'not detected (yet)') AS "Detected as", delay_min AS "Delay (min)"
       FROM v_detection ORDER BY started_at DESC LIMIT 30""",
    desc="The start is known because the simulator wrote it down. Delays in stream time."))
panels.append(timeseries(
    "Sensor minus the median of its room (°C)", y, 12, 12, 8,
    [target("""WITH m AS (SELECT room_id, minute, percentile_cont(0.5) WITHIN GROUP (ORDER BY temp) AS med FROM sensor_minutes
                          WHERE room_id IN (${room:sqlstring}) AND $__timeFilter(minute) GROUP BY 1, 2)
               SELECT time_bucket('10 minutes', s.minute) AS time, s.sensor_id AS metric, avg(s.temp - m.med) AS value
               FROM sensor_minutes s JOIN m USING (room_id, minute) WHERE $__timeFilter(s.minute) GROUP BY 1, 2 ORDER BY 1""")],
    unit="celsius", min_=-3, max_=3,
    desc="Each sensor has its own lasting offset: the monitor learns it. What counts is a sensor that moves away from its usual offset."))
y += 8

# ---- pipeline health ----------------------------------------------------------------------------------
panels.append(row("Pipeline health (last 30 minutes of real time)", y)); y += 1
health = y


def metric(col, title, unit, x, yy, where="", desc="", draw="line"):
    return timeseries(title, yy, x, 8, 7, [target(
        f"""SELECT ts AS time, query_name AS metric, {col} AS value FROM pipeline_metrics
            WHERE $__timeFilter(ts) {where} ORDER BY 1""")], unit=unit, desc=desc, draw=draw)


panels.append(metric("input_rows_per_sec", "Input rows per second", "short", 0, y))
panels.append(metric("batch_ms", "Micro-batch duration", "ms", 8, y, desc="The trigger is 5 s: above 5000 ms the job falls behind"))
panels.append(metric("offsets_behind_max", "Kafka lag at the end of each micro-batch", "short", 16, y,
                     desc="While the job is down there is no batch, so no point: a crash shows as a gap, then a large first batch."))
y += 7
panels.append(metric("state_rows", "Rows in the state store", "short", 0, y, "AND state_rows IS NOT NULL",
                     desc="Open windows, event ids kept for deduplication, one state per room; bounded by the watermark"))
panels.append(timeseries("Rows dropped or diverted per micro-batch", y, 8, 8, 7, [
    target("""SELECT ts AS time, dropped_by_watermark AS "late", dropped_duplicates AS "duplicates" FROM pipeline_metrics
              WHERE query_name = 'monitor' AND $__timeFilter(ts) ORDER BY 1""", "A"),
    target("""SELECT ts AS time, output_rows AS "dead letters" FROM pipeline_metrics
              WHERE query_name = 'dlq' AND $__timeFilter(ts) ORDER BY 1""", "B")], unit="short", draw="bars"))
panels.append(timeseries("Real time from the last reading of a minute to its decision", y, 16, 8, 7, [
    target("""SELECT time_bucket('10 seconds', written_at) AS time, percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM written_at - arrived_at)) AS "median"
              FROM room_minutes WHERE $__timeFilter(written_at) AND arrived_at IS NOT NULL GROUP BY 1 ORDER BY 1""", "A")],
    unit="s", desc="Includes the 2 minutes of allowed lateness, which last 4 s when the simulator runs 30 times faster"))
y += 7

for p in panels:                       # these live in real time, whatever the range chosen for the rooms
    if p["gridPos"]["y"] >= health:
        p["timeFrom"] = "30m"

dashboard = {
    "uid": "coldchain", "title": "Cold rooms", "tags": ["coldchain"], "timezone": "browser",
    "editable": False, "refresh": "5s", "schemaVersion": 41, "version": 1, "graphTooltip": 1,
    "time": {"from": "now-36h", "to": "now"},
    "timepicker": {"refresh_intervals": ["5s", "10s", "30s", "1m", "5m"]},
    "templating": {"list": [{
        "name": "room", "label": "Room", "type": "query", "datasource": DS,
        "query": "SELECT room_id AS __value, room_id || ' ' || name AS __text FROM rooms ORDER BY room_id",
        "definition": "SELECT room_id AS __value, room_id || ' ' || name AS __text FROM rooms ORDER BY room_id",
        "refresh": 1, "multi": True, "includeAll": True,
        "current": {"selected": True, "text": ["All"], "value": ["$__all"]}, "sort": 1}]},
    "annotations": {"list": [{
        "name": "Injected problems", "enable": False, "iconColor": "purple", "datasource": DS,
        "target": {"refId": "Anno", "format": "table", "rawQuery": True, "editorMode": "code",
                   "rawSql": "SELECT started_at AS time, ends_at AS timeend, "
                             "kind || coalesce(' ' || room_id, '') || coalesce(' ' || sensor_id, '') AS text "
                             "FROM injected_problems WHERE kind IN ('door_open', 'cooling_failure') AND $__timeFilter(started_at)"}}]},
    "panels": panels,
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(dashboard, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"wrote {OUT} ({len(panels)} panels)")
