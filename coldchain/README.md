# Cold rooms: watching a refrigerated warehouse in real time

20 sensors in 5 cold rooms send a temperature and a humidity every 5 seconds. The project answers the question an
operator has at 3 in the morning: **is something wrong, what is it, and what do I do first?** Close the door, send a
technician, move the goods, quarantine them, or only change a sensor.

```
simulator ──> Kafka ──> Spark Structured Streaming ──> TimescaleDB ──> Grafana
(physics        │            ├─ shown at once:  averages per sensor and per room (corrected by late readings)
 calibrated     │            ├─ decided once:   one stateful operator per room, on finished minutes -> incidents
 on a real      │            ├─ dead letters:   sensor.readings.dlq
 cold room)     │            └─ long term:      Parquet files, one folder per day
                └── the log everything can be rebuilt from
```

## Run it

Docker is the only requirement. Copy `.env.example` to `.env` and choose the two passwords.

```
docker compose up -d --build
```

| What | Where |
|---|---|
| Dashboard | http://localhost:3000/d/coldchain |
| Topics and messages | http://localhost:8080 |
| Spark UI | http://localhost:4040 |

The simulator first sends 30 hours of history (about a minute to catch up), then runs **30 times faster than real time**
for about 50 minutes, then at normal speed. A door left open for half an hour lasts one minute of your time. Every date
on the dashboard is the time of the simulation, never in the future.

Break something:

```
docker compose run --rm tools python -m coldchain.inject door_open --room R3
docker compose run --rm tools python -m coldchain.inject cooling_failure --room R4
docker compose run --rm tools python -m coldchain.inject sensor_broken --sensor R1-S02
docker compose run --rm tools python -m coldchain.inject --help
```

Everything at once, with a report (15 minutes): `docker compose run --rm tools python -m coldchain.scenario`

Crash the job and restart it: `docker compose kill pipeline`, then `docker compose start pipeline`. Then check that nothing was
lost or counted twice: `docker compose run --rm tools python -m coldchain.verify`

Stop: `docker compose down` (add `-v` to delete the data). Tests: `docker compose run --rm tests`

## What is detected

The rules are in one file of plain Python, [coldchain/detect.py](coldchain/detect.py). Spark and the evaluation run the same one.

| Incident | How | First thing to do |
|---|---|---|
| `DOOR_OPEN` | the humidity jumps (small logistic model trained on a real cold room); in freezers, +1.5 °C in 5 min | close the door |
| `COOLING_FAILURE` | warmer than *usual at this moment of the defrost cycle* and still rising, door closed | send a technician |
| `TEMP_HIGH`, `TEMP_LOW` | out of the safe range longer than the room allows; `CRITICAL` when the goods no longer tolerate it | move, then quarantine the goods |
| `SENSOR_OFF`, `SENSOR_STUCK`, `SENSOR_SILENT` | against the usual offset of that sensor in its room | repair the sensor; the room is judged without it |
| `ROOM_SILENT` | no sensor answers | go and read the thermometer |

A room can be above its limit and still `WARNING`: a defrost or a short opening does that every day. The alarm comes after
`hold_min` minutes, set per room in the table `rooms`, and a changed limit is used at the next micro-batch.

## How good it is

Measured, not claimed: `python -m evaluation.benchmark` and `python -m evaluation.margin`, results in `evaluation/results_*.txt`.

**Simulated rooms**, 150 quiet room-days and 280 injected faults, random draws never used to choose a rule:

| Method | False alarms per room and day | Cooling failure: median delay, caught within 6 h | Open door: median delay, caught |
|---|---|---|---|
| **this project** | **0.34** | 57 min, 39/40 | 4 min, 38/40 |
| limit crossed | 0.24 | 130 min, 32/40 | 10 min, 40/40 |
| limit crossed for 30 min | 0.01 | 175 min, 32/40 | never |
| trend over 6 min (previous version) | 2.41 | 98 min, 36/40 | 3 min, 40/40 |
| CUSUM | 1.34 | 53 min, 40/40 | 20 min, 40/40 |

CUSUM sees cooling failures slightly better, with four times more false alarms and no idea of the cause. Not counted above: about 2 door alarms
per room and day for people who really hold the door open more than 3 minutes. Faulty sensors are all found (40/40 of each kind): silent in 4 min,
stuck in 19, broken in 14, drifting by 1.5 °C per hour in 77. A quarter of the cooling failures are also announced
as an open door at some point (20 of 80, 12 of them in the vaccine room): without cooling the air gets damp too.

Followed until the room leaves its range, a cooling failure is announced **before the limit in 85 cases out of 100**: 20/20 for the vaccines (8 h of
margin, median), 13/20 for Freezer A.

**The real cold room**: 36 of the 42 openings of 10 minutes or more are seen, in 4 minutes (median), with 0.33 false alarm per day, each day being
judged by a model that has not seen it. No alarm at all during the closed week-end. The death of a sensor, on 11 September 2024 at 03:32, is reported at 03:38.

## The three questions of a streaming system

**When is a result final?** Allowed lateness is 2 minutes of event time. The averages are shown at once and corrected when a late
reading arrives (update mode). Decisions are taken once, on minutes closed by the watermark (append mode), so an incident is
never taken back. A reading that comes later is dropped and counted.

**How big does the state get?** The event ids and open windows of the last minutes (about 1 600 rows), plus one state per room
(one day of minutes, about 15 kB). It depends on the number of rooms, not on how long the job has been running.

**What if it runs twice?** Each micro-batch is written in one transaction with upserts on keys made of event times. A batch replayed
after a crash rewrites the same rows: at-least-once delivery, exactly-once effect. Two exceptions, on purpose: the dead-letter
topic can receive a message twice after a crash (it carries its origin, topic/partition/offset), and `written_at` is the wall clock.

`verify` proves it by another path: it reads the topic with a plain consumer, without Spark, recomputes every average and every
incident, and compares. One limit: a reading that the live job dropped as too late may be accepted by a rebuild, which reads
bigger batches.

## Choices

- **Two speeds.** Showing early and deciding late are different needs. Early warnings computed on provisional averages could not
  be reproduced (794 live, 2 after a rebuild, in the previous version of this project).
- **`transformWithState`** (Spark 4) because an incident has a memory that no window has: the offsets of the sensors, the last
  defrosts, since when the door is open. Its event-time timers are the only way to react to a room that sends *nothing*.
- **Kafka stamps the arrival** (`LogAppendTime`), and a reading dated after its arrival goes to the dead letters. One sensor with a clock one
  day ahead used to push the watermark forward and silence the whole warehouse.
- **TimescaleDB**: upserts, joins and views of PostgreSQL, plus time partitions, compression (415 MB to 68 MB for 90 days) and
  retention. The state of the rooms is read in 7 ms with 90 days of history.
- **`rooms` is joined at every micro-batch** (stream-static join), not cached: an operator can change a limit while the job runs.
- **Key = `sensor_id`**, 3 partitions: the readings of one sensor stay in order.

## The real cold room

`evaluation/` uses 9 days of measurements of a real cold storage room (University of Hohenheim, 617 613 readings of 4 fixed sensors, 56
logged door openings; Henrichs, Stoll, Krupitzer 2025, https://zenodo.org/records/15130001, CC BY 4.0): to calibrate the physics, to
train the door model, and to test the whole chain on something that was not simulated. On Linux or macOS drop the `$env:` lines and use `export`.

```
pip install -r requirements.txt -r requirements-dev.txt
$env:TOPIC_READINGS = "real.readings"; $env:PG_DB = "real"
python -m coldchain.setup; python -m evaluation.replay_kafka
docker compose run --rm -e TOPIC_READINGS=real.readings -e PG_DB=real -e CHECKPOINTS=/tmp/ck -e LAKE=/tmp/lake pipeline python -m coldchain.pipeline --until-caught-up
python -m coldchain.verify
```

## Limits

- The freezers are simulated with constants scaled by hand, and their door rule was never tried on a real freezer. Same for the cooling
  failures: the real data contains none, so those delays come from the simulator only.
- The real room was opened up to ten times a day. On such days its slow recovery is sometimes taken for a cooling failure (4 times in 9 days).
- One broker, one Spark process: the state survives a crash of the job, not the loss of the machine. No alert is sent out (mail, phone).
- Limits and tolerated durations of the food rooms are assumptions, to be set by the quality manager. Those of the vaccines follow WHO.

## Personal data

None: the messages describe rooms and machines. Door openings do say when someone is at work, so a real deployment should tell the staff,
limit who sees the detail and delete it: the per-sensor detail is dropped after 90 days here.

## Files

```
coldchain/   physics, simulator, generator     the simulated warehouse and its clock
             detect                            the rules, plain Python
             pipeline, monitor, sinks, metrics the Spark job, its stateful operator, its writes, its monitoring
             inject, scenario, verify, sql     tools
evaluation/  calibration, door model, benchmark, replay of the real data, results
tests/       physics, simulator, rules, Spark
recherche/   research notes and audit (in French)
docs/        the project explained from scratch (PDF, in French), with its figures and tools; the first version is kept aside
```
