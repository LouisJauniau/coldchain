"""The simulator can be stopped and started again: same sensors, but never the same event ids."""
import json
from types import SimpleNamespace

from coldchain.generator import Generator

T0 = 1_800_000_000


def ids(start):
    g = Generator(SimpleNamespace(interval=5.0, seed=1, sensors_per_room=4, clean=True, speed=30), start)
    for _ in range(3):
        g.tick()
    return {json.loads(value)["event_id"] for *_, value in g.outbox}, [s.temp_offset for s in g.sensors.values()]


def test_a_restart_gives_new_event_ids_and_the_same_sensors():
    (a, offsets_a), (b, offsets_b) = ids(T0), ids(T0 + 3600)
    assert len(a) == len(b) == 60
    assert not a & b
    assert offsets_a == offsets_b
