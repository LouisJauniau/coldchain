"""Every number of the document that comes from the filmed run, read from the database and from Kafka.
Writes donnees.tex (LaTeX macros), exemple.json (the reading followed in the document) and figures/series.json
(the curves, used by charts.py and by the video).

    .venv\\Scripts\\python docs\\tools\\data.py <folder of the film> <output of coldchain.verify>    (events.json: see video/sources/tournage)
"""
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coldchain import config, db

DOC = Path(__file__).resolve().parent.parent
PARIS = ZoneInfo("Europe/Paris")
ev = json.loads((Path(sys.argv[1]) / "events.json").read_text())
R = {k: datetime.fromtimestamp(v["reel"], timezone.utc) for k, v in ev.items()}
V = {k: datetime.fromtimestamp(v["simu"], timezone.utc) for k, v in ev.items()}
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
M = {}
conn = db.connect(autocommit=True)
q = lambda sql, *a: conn.execute(sql, a).fetchall()
hm = lambda t: f"{t.astimezone(PARIS).hour}\\,h\\,{t.astimezone(PARIS).minute:02d}"
num = lambda x, d=1: f"{x:.{d}f}".replace(".", ",")
ent = lambda n: f"{n:,}".replace(",", "\\,")
mi = lambda t, o: (t - o).total_seconds() / 60
d = R["debut"].astimezone(PARIS)
M["jour"] = f"{d.day} {MOIS[d.month - 1]} {d.year}"


def injected(kind, since):
    return q("SELECT started_at, ends_at FROM injected_problems WHERE kind = %s AND started_at >= %s ORDER BY 1 LIMIT 1", kind, since - timedelta(minutes=3))[0]


def found(room, kind, t, sensor=""):
    return q("SELECT detected_at FROM incidents WHERE room_id = %s AND kind = %s AND sensor_id = %s AND detected_at >= %s ORDER BY 1 LIMIT 1", room, kind, sensor, t)[0][0]


def curve(room, a, b, o):
    return [[round(mi(t + timedelta(minutes=1), o), 2), x, n, h, s] for t, x, n, h, s in
            q("SELECT minute, temp, normal_temp, hum, status FROM room_minutes WHERE room_id = %s AND minute BETWEEN %s AND %s ORDER BY 1", room, a, b)]


S = {}
o, e = injected("door_open", V["porte"])
w, a = found("R3", "DOOR_OPEN", o), found("R3", "TEMP_HIGH", o)
c = curve("R3", o - timedelta(minutes=30), o + timedelta(minutes=125), o)
S["porte"] = dict(debut=o.timestamp(), fin=mi(e, o), warn=mi(w, o), alert=mi(a, o), courbe=c)
at = lambda c, x: min(c, key=lambda p: abs(p[0] - x))
M["doorStart"], M["doorWarnD"], M["doorAlertD"], M["doorWarnTemp"] = hm(o), str(round(mi(w, o))), str(round(mi(a, o))), num(at(c, mi(w, o))[1])

o, e = injected("cooling_failure", V["froid"])
w, a = found("R4", "COOLING_FAILURE", o), found("R4", "TEMP_HIGH", o)
c = curve("R4", o - timedelta(minutes=60), o + timedelta(minutes=560), o)
lim = next(p[0] for p in c if p[0] > 0 and p[1] > 8)
dr = q("SELECT detected_at FROM incidents WHERE room_id = 'R4' AND kind = 'DOOR_OPEN' AND detected_at BETWEEN %s AND %s ORDER BY 1 LIMIT 1", o, w)
S["froid"] = dict(porte=mi(dr[0][0], o) if dr else None, debut=o.timestamp(), fin=mi(e, o), warn=mi(w, o), alert=mi(a, o), limite=lim, arret=mi(V["arret"], o), reprise=mi(V["reprise"], o), courbe=c)
g = round(lim - mi(w, o))
M["coolStart"], M["coolWarnD"], M["coolWarnTemp"] = hm(o), str(round(mi(w, o))), num(at(c, mi(w, o))[1])
M["coolDoorD"] = str(round(S["froid"]["porte"])) if dr else "0"
M["coolGain"] = f"{g // 60}\\,h\\,{g % 60:02d}"

for m, kind, room, sensor, inc in (("brokenD", "sensor_broken", "R1", "R1-S02", "SENSOR_OFF"), ("aheadD", "clock_ahead", "R2", "R2-S03", "SENSOR_SILENT"), ("driftD", "sensor_drift", "R3", "R3-S02", "SENSOR_OFF")):
    o, e = injected(kind, V["debut"])
    M[m] = str(round(mi(found(room, inc, o, sensor), o)))
co = {}
for s, t, x in q("""WITH m AS (SELECT minute, percentile_cont(0.5) WITHIN GROUP (ORDER BY temp) AS med FROM sensor_minutes WHERE room_id = 'R3' AND minute BETWEEN %s AND %s GROUP BY 1)
                    SELECT s.sensor_id, time_bucket('10 minutes', s.minute), avg(s.temp - m.med) FROM sensor_minutes s JOIN m USING (minute) WHERE s.room_id = 'R3' GROUP BY 1, 2 ORDER BY 2""",
                 o - timedelta(minutes=120), min(e, V["fin"] - timedelta(minutes=5))):
    co.setdefault(s, []).append([round(mi(t, o) + 5, 1), round(float(x), 3)])
S["derive"] = dict(capteur="R3-S02", vu=float(M["driftD"]), courbes=co)

k = R["arret"]
lots = q("SELECT ts, num_input_rows, batch_ms FROM pipeline_metrics WHERE query_name = 'monitor' AND ts BETWEEN %s AND %s ORDER BY ts", k - timedelta(minutes=2), k + timedelta(minutes=4))
S["crash"] = dict(reprise=mi(R["reprise"], k), lots=[[round(mi(t, k), 3), n, ms] for t, n, ms in lots])
print("batches after the crash", [(round(mi(t, k), 2), n, ms) for t, n, ms in lots if t > k][:6])
r = q("""SELECT sum(dropped_duplicates) FILTER (WHERE query_name = 'monitor'), sum(dropped_by_watermark) FILTER (WHERE query_name = 'monitor'),
                sum(output_rows) FILTER (WHERE query_name = 'dlq'), max(state_rows) FILTER (WHERE query_name = 'monitor') FROM pipeline_metrics""")[0]
M["dup"], M["late"], M["dlq"] = ent(r[0]), str(r[1]), ent(r[2])
M["nbPannes"] = str(q("SELECT count(*) FROM injected_problems WHERE started_at >= %s", V["debut"])[0][0])

b = max((x for x in lots if x[0] > k), key=lambda x: x[1])
M["catchPhrase"] = f"{ent(b[1])} messages en attente sont lus d'un coup et traités en {round(b[2] / 1000)} secondes, puis le rythme normal revient."
txt = Path(sys.argv[2]).read_text(encoding="utf-8")
eg, court, faux = map(int, re.search(r"UTC: (\d+) equal .*?, (\d+) short by late readings, (\d+) different", txt).groups())
inc, _, pareil, diff = map(int, re.search(r"incidents: (\d+) stored, (\d+) recomputed from Kafka, (\d+) identical, (\d+) different", txt).groups())
assert (court, faux, diff, r[1]) == (1, 0, 0, 1), "the sentences below no longer hold"
M["verPhrase"] = (f"Résultat, malgré l'arrêt brutal : sur {ent(eg + court)} moyennes d'une minute, {ent(eg)} sont identiques. La dernière diffère, "
                  f"car il lui manque la mesure envoyée exprès avec dix minutes de retard. Les {inc} incidents sont tous identiques, à la minute près.")

# ---- the reading followed in the document: R3-S02, ten minutes after the door was opened
from confluent_kafka import Consumer, TopicPartition
c = Consumer({"bootstrap.servers": config.KAFKA_BOOTSTRAP, "group.id": "doc", "enable.auto.commit": False, "broker.address.family": "v4"})
c.assign(c.offsets_for_times([TopicPartition(config.TOPIC_READINGS, p, int((R["porte"] + timedelta(seconds=20)).timestamp() * 1000)) for p in range(3)], timeout=10))
while not ((m := c.poll(5)) and m.key() == b"R3-S02"):
    pass
c.close()
x = json.loads(m.value())
et = datetime.fromisoformat(x["event_ts"].replace("Z", "+00:00"))
(DOC / "exemple.json").write_text('{"event_id": "%s",\n "sensor_id": "%s", "room_id": "%s",\n "event_ts": "%s",\n "temperature": %s, "humidity": %s}\n'
                                  % tuple(x[f] for f in ("event_id", "sensor_id", "room_id", "event_ts", "temperature", "humidity")))
S["exemple"] = x
n, avg, t = q("SELECT n_readings, temp, minute FROM sensor_minutes WHERE sensor_id = 'R3-S02' AND minute = date_trunc('minute', %s::timestamptz)", et)[0]
M["exPart"], M["exOff"], M["exTemp"], M["exHum"], M["exTime"] = str(m.partition()), ent(m.offset()), num(x["temperature"]), num(x["humidity"]), hm(et)
M["exWinA"], M["exWinN"], M["exWinAvg"] = hm(t), str(n), num(avg, 2)

(DOC / "donnees.tex").write_text("% written by tools/data.py\n" + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in M.items()), encoding="utf-8")
(DOC / "figures" / "series.json").write_text(json.dumps(S))
for k, v in M.items():
    print(f"{k:12s} {v}")
