"""What decides: the monitor of one room. Plain Python, no Spark, no database.

RoomMonitor.step() takes one finished minute of a room (one line per sensor) and returns the state of the room
for that minute and the incidents that opened, changed or closed. The result depends only on the minutes given,
in order: the same log always gives the same incidents. The Spark job (coldchain.monitor) and the evaluation
(evaluation/) call this same class.

Order of the checks: first the sensors, then the room. A faulty sensor is set aside, so it raises a maintenance
message and not a false alarm on the room.

    SENSOR_SILENT     no reading for 5 minutes
    SENSOR_STUCK      exactly the same temperature and humidity for 20 minutes
    SENSOR_OFF        more than 1.5 C away from where this sensor usually is, relative to its room, for 15 minutes
    ROOM_SILENT       no sensor of the room answers for 5 minutes
    DOOR_OPEN         the humidity jumps: a small logistic model, trained on the door log of a real cold room.
                      That room was at 6 C, so freezers use a plain rule instead (1.5 C in 5 minutes), which has
                      only been tried on simulated freezers
    COOLING_FAILURE   warmer than normal and rising for 40 minutes, door closed; or warmer than normal for 90 minutes
                      and still not coming down (a well insulated room warms slowly, with pauses). "Normal" is
                      learned: the same moment of the last defrost cycles (6 h each), so a defrost is not a failure
    TEMP_HIGH, TEMP_LOW, HUM_HIGH, HUM_LOW
                      outside the safe range for longer than the room allows (hold_min); CRITICAL once the goods
                      have been exposed longer than they tolerate (tolerate_min)
"""
import math
from statistics import median

HISTORY_MIN = 1460           # one day of minutes, plus the margin used around a cycle
CYCLE_MIN = 360              # defrost period
SILENT_MIN = 5
STUCK_MIN = 20
OFF_C, OFF_MIN = 1.5, 15
LEARN_MIN = 30               # first minutes of a sensor: its offset is being learned
CLEAR_MIN = 10               # back to normal for this long before an incident is closed (no flicker)
COOL_ABOVE_C, COOL_SLOPE_C_PER_H, COOL_HOLD_MIN, COOL_SLOW_MIN = 0.3, 0.05, 40, 90
DOOR_EXCUSE_MIN = 45         # an open door explains warm air for this long, then the cooling is suspected as well
HUM_HOLD_MIN = 60
FREEZER_DOOR_RISE_C = 1.5     # in 5 minutes

# logistic model of the door, fitted by evaluation/train_door.py on the real cold room (humidity only)
DOOR_MODEL = {"intercept": -2.51, "fill": 11.628, "fill_min3": -5.437, "rise3": -2.19, "rise10": 0.657, "threshold": 0.8}

ACTIONS = {
    "DOOR_OPEN": "Close the door",
    "COOLING_FAILURE": "Send a technician: the cooling unit no longer holds the temperature",
    "TEMP_HIGH": "Find the cause, move the goods if it does not come down",
    "TEMP_LOW": "Move the goods to another room: risk of freezing",
    "HUM_HIGH": "Check the door and the drying of the air",
    "HUM_LOW": "Check the humidifier",
    "SENSOR_SILENT": "Check the battery and the network of the sensor",
    "SENSOR_STUCK": "Replace the sensor: frozen value",
    "SENSOR_OFF": "Calibrate or replace the sensor",
    "ROOM_SILENT": "Go and read the thermometer: the room is no longer watched",
}
QUARANTINE = "Quarantine the goods: out of range longer than they tolerate, the quality manager decides"


def slope_per_h(ys):
    """Least-squares slope of the points (one per minute, None = missing), in units per hour."""
    pts = [(i, y) for i, y in enumerate(ys) if y is not None]
    if len(pts) < 0.7 * len(ys):
        return None
    mx = sum(p[0] for p in pts) / len(pts)
    my = sum(p[1] for p in pts) / len(pts)
    return 60 * sum((x - mx) * (y - my) for x, y in pts) / sum((x - mx) ** 2 for x, _ in pts)


def door_features(hums):
    """Features of the last minute of a list of room humidities (at least 30 minutes, oldest first), or None.
    "fill" is the share of the room left under 100 % that is now filled: comparable between a dry and a damp room."""
    known = sorted(h for h in hums[-240:] if h is not None)
    if len(known) < 30 or None in hums[-11:]:
        return None
    base = min(known[int(0.3 * len(known))], 95.0)
    fill = [(h - base) / (100.0 - base) for h in hums[-11:]]
    return {"fill": fill[-1], "fill_min3": min(fill[-3:]), "rise3": fill[-1] - fill[-4], "rise10": fill[-1] - fill[0]}


def door_probability(f, model=None):
    m = model or DOOR_MODEL
    z = m["intercept"] + sum(m[k] * f[k] for k in ("fill", "fill_min3", "rise3", "rise10"))
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))


class RoomMonitor:
    def __init__(self, room_id, state=None):
        self.room_id = room_id
        self.s = state or {"minute": None, "temps": [], "normal": [], "hums": [], "sensors": {}, "open": {},
                           "cool_run": 0, "above_run": 0, "door_votes": [], "out": {}}

    # ---- incidents ---------------------------------------------------------------------------------
    def _incident(self, events, minute, kind, active, since, sensor=None, value=None, limit=None, critical=False, clear=CLEAR_MIN):
        """Opens, updates or closes the incident of this kind. `since` is the minute the problem began."""
        key = f"{kind}|{sensor or ''}"
        inc = self.s["open"].get(key)
        if inc is None:
            if not active:
                return
            inc = self.s["open"][key] = {"kind": kind, "sensor_id": sensor, "opened_at": since, "detected_at": minute,
                                         "worst": value, "limit": limit, "critical_at": None, "last_active": minute}
        if active:
            inc["last_active"] = minute
            if value is not None and (inc["worst"] is None or (value < inc["worst"] if kind.endswith("LOW") else value > inc["worst"])):
                inc["worst"] = value
            if critical and inc["critical_at"] is None:
                inc["critical_at"] = minute
        closed = not active and minute - inc["last_active"] >= clear
        action = QUARANTINE if inc["critical_at"] is not None else ACTIONS[kind]
        events.append({"room_id": self.room_id, "kind": kind, "sensor_id": sensor or "", "opened_at": inc["opened_at"],
                       "detected_at": inc["detected_at"], "closed_at": inc["last_active"] + 1 if closed else None,
                       "severity": "CRITICAL" if inc["critical_at"] is not None else
                                   "MAINTENANCE" if kind.startswith("SENSOR") else "WARNING",
                       "critical_at": inc["critical_at"], "worst": inc["worst"], "limit_value": inc["limit"],
                       "minutes": inc["last_active"] + 1 - inc["opened_at"], "action": action})
        if closed:
            del self.s["open"][key]

    def is_open(self, *kinds):
        return any(i["kind"] in kinds for i in self.s["open"].values())

    # ---- sensors -----------------------------------------------------------------------------------
    def _sensors(self, minute, readings, events):
        """Updates the sensors; returns the corrected (temperatures, humidities) of the healthy ones and those set aside."""
        S = self.s["sensors"]
        for sid, r in readings.items():
            s = S.setdefault(sid, {"off_t": 0.0, "off_h": 0.0, "n": 0, "seen": minute, "same": 0, "off_run": 0, "prev": None})
            s["seen"] = minute
            flat = r["min_temp"] == r["max_temp"] and r["min_hum"] == r["max_hum"]
            now = [r["min_temp"], r["min_hum"]]
            s["same"] = (s["same"] + 1 if s["prev"] == now else 1) if flat else 0
            s["prev"] = now if flat else None
        faulty = {i["sensor_id"] for i in self.s["open"].values() if i["kind"] in ("SENSOR_STUCK", "SENSOR_OFF")}
        good = [sid for sid in readings if sid not in faulty] or list(readings)
        med_t = median(readings[k]["temp"] - S[k]["off_t"] for k in good) if good else None
        med_h = median(readings[k]["hum"] - S[k]["off_h"] for k in good) if good else None
        quiet = not self.is_open("DOOR_OPEN", "COOLING_FAILURE", "TEMP_HIGH", "TEMP_LOW")
        for sid, s in S.items():
            if sid in readings:
                dt, dh = readings[sid]["temp"] - med_t - s["off_t"], readings[sid]["hum"] - med_h - s["off_h"]
                learning = s["n"] < LEARN_MIN
                far = not learning and abs(dt) > OFF_C and len(readings) >= 3
                s["off_run"] = s["off_run"] + 1 if far else 0
                if (learning and abs(dt) < 8) or (quiet and not far and sid not in faulty):
                    s["n"] += 1
                    a = 1.0 / min(s["n"], 720)                 # mean of the first minutes, then a slow average (12 h)
                    s["off_t"] += a * dt
                    s["off_h"] += a * dh
                self._incident(events, minute, "SENSOR_OFF", s["off_run"] >= OFF_MIN or (far and sid in faulty),
                               minute - s["off_run"] + 1, sid, round(abs(dt), 2), OFF_C)
                self._incident(events, minute, "SENSOR_STUCK", s["same"] >= STUCK_MIN, minute - s["same"] + 1, sid)
            self._incident(events, minute, "SENSOR_SILENT", minute - s["seen"] >= SILENT_MIN and bool(readings), s["seen"] + 1, sid, clear=0)
        aside = {i["sensor_id"] for i in self.s["open"].values() if i["kind"] in ("SENSOR_STUCK", "SENSOR_OFF")}
        ok = [k for k in readings if k not in aside]
        return ([readings[k]["temp"] - S[k]["off_t"] for k in ok], [readings[k]["hum"] - S[k]["off_h"] for k in ok], sorted(aside))

    # ---- room --------------------------------------------------------------------------------------
    def normal_temp(self):
        """Temperature expected now: the slow normal of the last 12 h, or the same phase of the last defrost cycles
        if it is higher (8 minutes of margin on the schedule). None until two cycles have been seen."""
        n = self.s["normal"]
        cycles = []
        for k in range(1, 5):
            c = len(n) - k * CYCLE_MIN
            w = [x for x in n[max(0, c - 8):c + 9] if x is not None] if c >= 0 else []
            if w:
                cycles.append(max(w))
        slow = [x for x in n[-720:-60] if x is not None]
        if len(cycles) < 2 or len(slow) < 120:
            return None
        return max(median(cycles), median(slow))

    def step(self, minute, readings, limits):
        """minute: minutes since 1970. readings: {sensor: {temp, hum, min_temp, max_temp, min_hum, max_hum}}.
        limits: {temp_min, temp_max, hum_min, hum_max, hold_min, tolerate_min}. Returns (rows, events): one row per
        minute, the missing minutes since the last call included (a silent room is a result too)."""
        last = self.s["minute"]
        if last is not None and minute <= last:
            return [], []                                      # already done
        rows, events = [], []
        for m in range(minute if last is None else last + 1, minute + 1):
            row, ev = self._minute(m, readings if m == minute else {}, limits)
            rows.append(row)
            events += ev
        return rows, events

    @staticmethod
    def _advice(kinds, room_kinds, slope):
        """The one thing to do first in this room."""
        if any(kinds[k]["critical_at"] is not None for k in room_kinds):
            return QUARANTINE
        if "TEMP_HIGH" in kinds and "DOOR_OPEN" not in kinds:
            if slope is not None and slope < -0.5:
                return "Wait: too warm, but the temperature is coming down"
            return "Move the goods to another room" + (" and send a technician" if "COOLING_FAILURE" in kinds else "")
        return next((ACTIONS[k] for k in ("ROOM_SILENT", "TEMP_LOW", "DOOR_OPEN", "COOLING_FAILURE", "HUM_HIGH", "HUM_LOW") if k in kinds), "")

    def _minute(self, minute, readings, lim):
        s, events = self.s, []
        s["minute"] = minute
        temps, hums, aside = self._sensors(minute, readings, events)
        seen = [x["seen"] for x in s["sensors"].values()]
        last = max(seen) if seen else minute
        self._incident(events, minute, "ROOM_SILENT", minute - last >= SILENT_MIN, last + 1, clear=0)
        temp = median(temps) if temps else None
        hum = min(100.0, max(0.0, median(hums))) if hums else None

        # door
        s["hums"] = (s["hums"] + [None if hum is None else round(hum, 2)])[-240:]
        s["temps"] = (s["temps"] + [None if temp is None else round(temp, 3)])[-60:]
        if lim.get("temp_max") is not None and lim["temp_max"] < 0:
            before = s["temps"][-6] if len(s["temps"]) >= 6 else None
            p = None if temp is None or before is None else float(temp - before > FREEZER_DOOR_RISE_C)
        else:
            f = door_features(s["hums"])
            p = None if f is None else door_probability(f)
        was_open = self.is_open("DOOR_OPEN")
        s["door_votes"] = (s["door_votes"] + [int(p is not None and p > DOOR_MODEL["threshold"])])[-4:]
        door = sum(s["door_votes"]) >= 3 or (was_open and bool(s["door_votes"][-1]))
        door = door and (was_open or not self.is_open("COOLING_FAILURE"))     # without cooling the air gets damp too
        self._incident(events, minute, "DOOR_OPEN", door, minute - 3 + s["door_votes"].index(1) + (4 - len(s["door_votes"])) if any(s["door_votes"]) else minute,
                       value=None if hum is None else round(hum, 1), clear=5)

        # cooling unit
        normal = self.normal_temp()
        slope = slope_per_h(s["temps"][-30:]) if len(s["temps"]) >= 30 else None
        above = temp is not None and normal is not None and temp - normal > COOL_ABOVE_C
        rising = above and slope is not None and slope > COOL_SLOPE_C_PER_H
        door_inc = s["open"].get("DOOR_OPEN|")
        excused = door_inc is not None and minute - door_inc["opened_at"] < DOOR_EXCUSE_MIN
        s["cool_run"] = 0 if not rising else s["cool_run"] + (0 if excused else 1)     # the door pauses the count
        s["above_run"] = s.get("above_run", 0) + 1 if above and not excused else 0     # after a door, start again
        slope_60 = slope_per_h(s["temps"]) if s["above_run"] >= COOL_SLOW_MIN else None
        slow = slope_60 is not None and slope_60 > 0
        failing = s["cool_run"] >= COOL_HOLD_MIN or slow or (self.is_open("COOLING_FAILURE") and above and slope is not None and slope > -0.2)
        self._incident(events, minute, "COOLING_FAILURE", failing, minute - (s["above_run"] if slow else s["cool_run"]) + 1,
                       value=None if temp is None else round(temp, 2), limit=None if normal is None else round(normal, 2), clear=15)

        # safe range
        if temp is not None and lim.get("temp_max") is not None:
            for kind, bad, value, limit, hold, tol in (
                    ("TEMP_HIGH", temp > lim["temp_max"], temp, lim["temp_max"], lim["hold_min"], lim["tolerate_min"]),
                    ("TEMP_LOW", temp < lim["temp_min"], temp, lim["temp_min"], lim["hold_min"], min(60, lim["tolerate_min"])),
                    ("HUM_HIGH", hum > lim["hum_max"], hum, lim["hum_max"], HUM_HOLD_MIN, None),
                    ("HUM_LOW", hum < lim["hum_min"], hum, lim["hum_min"], HUM_HOLD_MIN, None)):
                run = s["out"].get(kind, 0) + 1 if bad else 0
                s["out"][kind] = run
                start = self.s["open"].get(f"{kind}|", {}).get("opened_at", minute - run + 1)
                self._incident(events, minute, kind, run >= hold or (bad and self.is_open(kind)), start,
                               value=round(value, 2), limit=limit, critical=tol is not None and bad and minute - start + 1 >= tol)

        # what "normal" learns from: not from a day of failure
        healthy = temp is not None and not self.is_open("DOOR_OPEN", "COOLING_FAILURE", "TEMP_HIGH", "TEMP_LOW")
        s["normal"] = (s["normal"] + [round(temp, 2) if healthy else None])[-HISTORY_MIN:]

        kinds = {i["kind"]: i for i in s["open"].values()}
        room_kinds = [k for k in kinds if not k.startswith("SENSOR")]
        status = ("NO DATA" if temp is None else
                  "CRITICAL" if any(kinds[k]["critical_at"] is not None for k in room_kinds) else
                  "ALERT" if any(k.startswith(("TEMP", "HUM")) for k in room_kinds) else
                  "WARNING" if room_kinds else "OK")
        action = self._advice(kinds, room_kinds, slope)
        row = {"room_id": self.room_id, "minute": minute, "temp": None if temp is None else round(temp, 3),
               "hum": None if hum is None else round(hum, 2), "normal_temp": None if normal is None else round(normal, 3),
               "slope_per_h": None if slope is None else round(slope, 3), "door_prob": None if p is None else round(p, 3),
               "n_sensors": len(temps), "set_aside": aside, "status": status, "action": action,
               "temp_min": lim.get("temp_min"), "temp_max": lim.get("temp_max")}
        return row, events
