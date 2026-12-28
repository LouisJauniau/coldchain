"""The warehouse: rooms, their limits, their sensors, and the constants of their physics.

The limits are seeded into the table `rooms`, the static side of the stream-static join. After the seed the
table is the reference: an operator may change a limit there and the job uses it at its next micro-batch.
The physical constants are only used by the simulator.

temp_min / temp_max    safe range of the air
hold_min               minutes out of range before an EXCURSION is raised (absorbs defrosts and short openings)
tolerate_min           minutes out of range after which the goods can no longer be trusted (CRITICAL)

For the vaccine room the tolerances are those of the WHO alarms (WHO/PQS/E006/TR06.4: 10 h above 8 C). For the
food rooms they are ASSUMPTIONS, to be set by the quality manager of the warehouse.
"""
from dataclasses import dataclass, replace

from .physics import Params

# fitted on the real cold room by evaluation/calibrate.py (errors on unseen days: 0.75 C and 4 points of humidity)
CHILLED = Params(setpoint=5.0, tau_leak_h=20.0, tau_mass_min=40.8, mass_ratio=3.2, cool_rate=0.058, dead_band=0.17,
                 tau_door_min=58.3, tau_door_hum_min=12.4, tau_coil_min=21.4, coil_delta=6.2, tau_moist_min=38.3,
                 surface_hum=95.0, defrost_min=20.0, defrost_heat=0.004)
# a freezer works against a larger difference with the corridor and defrosts with an electric heater: scaled by hand
FREEZER = replace(CHILLED, setpoint=-22.0, tau_leak_h=40.0, cool_rate=0.12, dead_band=0.3, defrost_min=20.0, defrost_heat=0.12)


@dataclass(frozen=True)
class Room:
    room_id: str
    name: str
    product_type: str
    temp_min: float
    temp_max: float
    hum_min: float
    hum_max: float
    hold_min: int
    tolerate_min: int
    physics: Params
    sensors: tuple = ()


AMBIENT_TEMP = 20.0          # warehouse corridor
AMBIENT_HUM = 60.0


def _sensors(room_no, n):
    return tuple(f"R{room_no}-S{k:02d}" for k in range(1, n + 1))


def build_rooms(sensors_per_room=4):
    rooms = [
        Room("R1", "Freezer A", "frozen food", -26.0, -18.0, 0, 100, 30, 120, replace(FREEZER, setpoint=-21.5)),
        Room("R2", "Freezer B", "ice cream", -29.0, -20.0, 0, 100, 30, 60, replace(FREEZER, setpoint=-24.0)),
        Room("R3", "Dairy", "dairy products", 1.0, 6.0, 0, 100, 15, 120, replace(CHILLED, setpoint=3.5)),
        Room("R4", "Fresh produce", "fruit and vegetables", 2.0, 8.0, 70, 100, 15, 240, replace(CHILLED, setpoint=5.0)),
        # better insulated: with the cooling off it stays under 10 C for more than 8 hours, as WHO asks of a vaccine room
        Room("R5", "Vaccines", "pharmaceuticals", 2.0, 8.0, 0, 100, 15, 600, replace(CHILLED, setpoint=5.0, tau_leak_h=60.0)),
    ]
    return [replace(r, sensors=_sensors(k, sensors_per_room)) for k, r in enumerate(rooms, 1)]


ROOMS = build_rooms()
