"""Simulated rooms and sensors, used by the live generator and by the offline evaluation (same code, same rooms).

On top of the physics (coldchain.physics), a normal day contains what makes false alarms in real life:
    defrosts           every 6 hours, as measured on the real room
    normal openings    people come and go in working hours; durations as published for 500 vaccine refrigerators
                       (median 0.2 min, 95th percentile 3.3 min: Bonkoungou et al. 2026)
    humidity noise     the fast swings of the compressor cycle, as large and as short as measured
                       (standard deviation 3.6 points, almost no memory after 3 minutes)
    sensors that differ   each has its own lasting offset, and a resolution of 0.1 like the real ones
"""
import math
import random
from dataclasses import dataclass, field

from . import physics

OPENINGS_PER_HOUR = 3.0
WORK_HOURS = (7, 18)
MU, SIGMA = math.log(0.2), math.log(3.3 / 0.2) / 1.645     # lognormal, in minutes
MAX_NORMAL_OPENING_MIN = 5.0
HUM_NOISE, HUM_NOISE_TAU_MIN = 3.0, 1.2


class RoomSimulator:
    def __init__(self, room, rng, now, warmup_h=24):
        self.room = room
        self.rng = rng
        self.state = physics.Room(room.physics, defrost_phase=rng.uniform(0, physics.DEFROST_EVERY_S))
        self.hum_noise = 0.0
        self.door_until = 0.0            # normal opening in progress
        self.forced_door_until = 0.0     # injected: door left open
        self.fail_since = None           # injected: cooling failure
        self.fail_until = 0.0
        self.fail_ramp_s = 60.0
        for k in range(int(warmup_h * 360)):      # settle before the first reading
            self.state.step(now - warmup_h * 3600 + k * 10, 10)

    def step(self, now, dt):
        rng, s = self.rng, self.state
        hour = (now / 3600.0) % 24
        if WORK_HOURS[0] <= hour < WORK_HOURS[1] and rng.random() < OPENINGS_PER_HOUR * dt / 3600.0:
            self.door_until = now + 60 * min(MAX_NORMAL_OPENING_MIN, rng.lognormvariate(MU, SIGMA))
        s.door = now < self.door_until or now < self.forced_door_until
        if self.fail_since is not None and now >= self.fail_until:
            self.fail_since = None
        s.capacity = 1.0 if self.fail_since is None else max(0.0, 1.0 - (now - self.fail_since) / self.fail_ramp_s)
        while dt > 1e-9:                           # the scheme needs short steps
            h = min(dt, 10.0)
            s.step(now, h, noise=0.004 * math.sqrt(h) * rng.gauss(0, 1))
            dt -= h
        a = math.exp(-10.0 / 60 / HUM_NOISE_TAU_MIN)
        self.hum_noise = a * self.hum_noise + HUM_NOISE * math.sqrt(1 - a * a) * rng.gauss(0, 1)

    @property
    def temp(self):
        return self.state.temp

    @property
    def hum(self):
        # the swings vanish when the air is saturated, as in the measurements
        h = self.state.hum
        return min(100.0, max(0.0, h + self.hum_noise * min(1.0, (100.0 - h) / 15.0)))


@dataclass
class SensorSimulator:
    sensor_id: str
    room_id: str
    temp_offset: float
    hum_offset: float
    fault: str = ""                      # "", drift, stuck, broken, silent
    fault_since: float = 0.0
    fault_until: float = 0.0
    drift_per_h: float = 0.0
    broken_value: float = 35.0
    stuck_value: tuple = field(default=None)

    @classmethod
    def random(cls, sensor_id, room_id, rng):
        return cls(sensor_id, room_id, rng.gauss(0, 0.4), rng.gauss(0, 2.0))

    def read(self, room, now, rng):
        """(temperature, humidity) as the sensor reports them now, or None if it is silent."""
        if self.fault and now >= self.fault_until:
            self.fault, self.stuck_value = "", None
        if self.fault == "silent":
            return None
        if self.fault == "stuck" and self.stuck_value is not None:
            return self.stuck_value
        t = room.temp + self.temp_offset + rng.gauss(0, 0.03)
        h = min(100.0, max(0.0, room.hum + self.hum_offset + rng.gauss(0, 0.3)))
        if self.fault == "drift":
            t += self.drift_per_h * (now - self.fault_since) / 3600.0
        elif self.fault == "broken":
            t = self.broken_value + rng.gauss(0, 0.03)
        v = (round(t, 1), round(h, 1))
        if self.fault == "stuck":
            self.stuck_value = v
        return v


def make_sensors(room, rng):
    return [SensorSimulator.random(s, room.room_id, rng) for s in room.sensors]
