"""The simulator must stay close to what was measured (real room, WHO rules)."""
from dataclasses import replace

from coldchain.catalog import CHILLED, ROOMS
from coldchain.physics import Room


def settle(p):
    r = Room(p, defrost_phase=9000)
    for k in range(24 * 360):
        r.step(k * 10, 10)
    return r


def test_door_open_30_min_like_the_real_room():
    """Real room, 30-minute openings from 6 C: +2.5 to +4.2 C, humidity to 98-100 %, more than 93 % within minutes."""
    r = settle(replace(CHILLED, setpoint=6.0))
    t0, r.door = r.temp, True
    hums = []
    for k in range(180):
        r.step(86400 + k * 10, 10)
        hums.append(r.hum)
    assert 2.0 < r.temp - t0 < 4.5
    assert hums[60] > 90 and max(hums) > 97


def test_vaccine_room_holds_8_hours_without_power():
    """WHO/PQS/E001/CR-FR01.1: a cold room must stay under 10 C for 8 hours after a power failure."""
    r = settle(ROOMS[4].physics)
    r.capacity = 0.0
    for k in range(8 * 360):
        r.step(86400 + k * 10, 10)
    assert ROOMS[4].temp_max - 2 < r.temp < 10


def test_defrost_warms_a_little():
    for room in ROOMS:
        r = settle(room.physics)
        temps = []
        for k in range(8 * 360):
            r.step(86400 + k * 10, 10)
            temps.append(r.temp)
        assert room.temp_min < min(temps) and max(temps) < room.temp_max and max(temps) - min(temps) > 0.3
