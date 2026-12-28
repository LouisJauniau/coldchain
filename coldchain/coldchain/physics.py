"""Physical model of a cold room: air, thermal mass (walls and goods), humidity, cooling unit, defrosts, door.

Two temperatures: the air, which reacts in minutes, and the mass (walls, shelves, goods), which reacts in
hours. The cooling unit is a thermostat with a dead band: it runs, stops, runs again. It also dries the air
(water condenses on its cold coil) and defrosts a few times a day: cooling off, a little heat, moist air.
An open door exchanges air with the corridor, which is warm and damp.

Humidity is computed as water vapour pressure, then turned into relative humidity at the air temperature.
This matters: corridor air at 20 C and 60 % that enters a room at 5 C is over-saturated, so the relative
humidity of the room goes UP towards 100 % when the door opens, although the corridor shows "60 %".

The constants of CHILLED come from a fit on real measurements (evaluation/calibrate.py): the cold storage room
of Hohenheim University, https://zenodo.org/records/15130001 (CC BY 4.0). The heat leak (tau_leak_h) cannot be
seen in that data, since the cooling never failed there; it is an assumption, set per room in catalog.py.
"""
import math
from dataclasses import dataclass, field

DEFROST_EVERY_S = 6 * 3600.0         # measured: one defrost every 6.0 h


def saturation(temp):
    """Saturation vapour pressure in Pa (Magnus formula, over water above 0 C, over ice below)."""
    if temp >= 0:
        return 611.2 * math.exp(17.62 * temp / (243.12 + temp))
    return 611.2 * math.exp(22.46 * temp / (272.62 + temp))


@dataclass
class Params:
    setpoint: float
    tau_leak_h: float                # hours: warming of the mass through the walls, cooling off
    ambient_temp: float = 20.0
    ambient_hum: float = 60.0
    tau_mass_min: float = 9.0        # minutes: exchange air <-> mass
    mass_ratio: float = 12.0         # heat capacity of the mass / heat capacity of the air
    cool_rate: float = 1.0           # C per minute taken from the air when the compressor runs
    dead_band: float = 0.25          # the compressor starts at setpoint + band, stops at setpoint - band
    tau_door_min: float = 20.0       # minutes: air exchange with the corridor, door open
    tau_door_hum_min: float = 4.0
    tau_coil_min: float = 6.0        # minutes: drying of the air by the running coil
    coil_delta: float = 8.0          # the coil is this much colder than the air
    tau_moist_min: float = 8.0       # minutes: moisture given back by goods and surfaces
    surface_hum: float = 95.0        # relative humidity those surfaces tend to
    defrost_min: float = 20.0
    defrost_heat: float = 0.10       # C per minute given to the air during a defrost


@dataclass
class Room:
    p: Params
    temp: float = None
    mass: float = None
    vapour: float = None
    running: bool = False
    capacity: float = 1.0            # share of the cooling left: 1 = healthy, 0 = dead
    door: bool = False
    defrost_phase: float = 0.0       # seconds: shifts the defrost schedule of this room
    defrosting: bool = field(default=False)

    def __post_init__(self):
        if self.temp is None:
            self.temp = self.p.setpoint
        if self.mass is None:
            self.mass = self.p.setpoint
        if self.vapour is None:
            self.vapour = 0.8 * saturation(self.temp)

    @property
    def hum(self):
        return min(100.0, 100.0 * self.vapour / saturation(self.temp))

    def step(self, now, dt_s, noise=0.0):
        """Advances the room by dt_s seconds (at most about 15 s per call, for the stability of the scheme)."""
        p, dt = self.p, dt_s / 60.0
        self.defrosting = (now + self.defrost_phase) % DEFROST_EVERY_S < p.defrost_min * 60
        if self.temp > p.setpoint + p.dead_band:
            self.running = True
        elif self.temp < p.setpoint - p.dead_band:
            self.running = False
        cooling = p.cool_rate * self.capacity if self.running and not self.defrosting else 0.0
        d_air = (self.mass - self.temp) / p.tau_mass_min - cooling
        d_mass = (self.temp - self.mass) / (p.tau_mass_min * p.mass_ratio) + (p.ambient_temp - self.mass) / (p.tau_leak_h * 60)
        sat = saturation(self.temp)
        d_vap = (p.surface_hum / 100 * sat - self.vapour) / p.tau_moist_min
        if cooling > 0:
            d_vap -= max(0.0, self.vapour - saturation(self.temp - p.coil_delta)) / p.tau_coil_min * self.capacity
        if self.defrosting:
            d_air += p.defrost_heat
        if self.door:
            d_air += (p.ambient_temp - self.temp) / p.tau_door_min
            d_vap += (p.ambient_hum / 100 * saturation(p.ambient_temp) - self.vapour) / p.tau_door_hum_min
        self.temp += d_air * dt + noise
        self.mass += d_mass * dt
        self.vapour = min(max(0.0, self.vapour + d_vap * dt), saturation(self.temp))   # the excess condenses
