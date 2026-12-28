-- Schema of the serving database (TimescaleDB = PostgreSQL + time-partitioned, compressed tables).
-- Idempotent: coldchain.setup applies it at every start.
-- Every table written by the stream has a primary key made of event times: a micro-batch replayed after a crash
-- rewrites the same rows (INSERT ... ON CONFLICT DO UPDATE) instead of adding new ones.
SET client_min_messages = warning;
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- ---- reference data: the static side of the stream-static join ----------------------------------
CREATE TABLE IF NOT EXISTS rooms (
    room_id       text PRIMARY KEY,
    name          text NOT NULL,
    product_type  text NOT NULL,
    temp_min      double precision NOT NULL,
    temp_max      double precision NOT NULL,
    hum_min       double precision NOT NULL,
    hum_max       double precision NOT NULL,
    hold_min      integer NOT NULL,          -- minutes out of range before an incident is raised
    tolerate_min  integer NOT NULL,          -- minutes out of range the goods tolerate: CRITICAL after that
    updated_at    timestamptz NOT NULL DEFAULT now(),
    CHECK (temp_min < temp_max AND hum_min < hum_max AND hold_min > 0 AND tolerate_min >= hold_min)
);

-- ---- shown at once, corrected by late readings (update mode) ------------------------------------
CREATE TABLE IF NOT EXISTS sensor_minutes (
    sensor_id       text NOT NULL,
    room_id         text NOT NULL,
    minute          timestamptz NOT NULL,
    n_readings      integer NOT NULL,
    temp            double precision,
    min_temp        double precision,
    max_temp        double precision,
    hum             double precision,
    last_event_ts   timestamptz,
    written_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (sensor_id, minute)
);
CREATE TABLE IF NOT EXISTS room_windows (
    room_id         text NOT NULL,
    window_start    timestamptz NOT NULL,
    window_end      timestamptz NOT NULL,
    n_readings      integer NOT NULL,
    n_sensors       integer NOT NULL,
    avg_temp        double precision,
    min_temp        double precision,
    max_temp        double precision,
    avg_hum         double precision,
    last_event_ts   timestamptz,
    temp_min        double precision,          -- the safe range used for this row
    temp_max        double precision,
    in_range        boolean,
    written_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (room_id, window_start)
);

-- ---- decided once, on finished minutes (the stateful operator) ----------------------------------
CREATE TABLE IF NOT EXISTS room_minutes (
    room_id         text NOT NULL,
    minute          timestamptz NOT NULL,
    temp            double precision,          -- median of the healthy sensors, their own offsets removed
    hum             double precision,
    normal_temp     double precision,          -- what this room usually does at this moment of its defrost cycle
    slope_per_h     double precision,
    door_prob       double precision,
    n_sensors       integer NOT NULL,
    set_aside       text[] NOT NULL,           -- faulty sensors not used
    status          text NOT NULL,             -- OK, WARNING, ALERT, CRITICAL, NO DATA
    action          text NOT NULL,
    temp_min        double precision,
    temp_max        double precision,
    arrived_at      timestamptz,               -- last reading of this minute received by Kafka
    written_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (room_id, minute)
);
CREATE TABLE IF NOT EXISTS incidents (
    room_id         text NOT NULL,
    kind            text NOT NULL,             -- see coldchain/detect.py
    sensor_id       text NOT NULL DEFAULT '',
    opened_at       timestamptz NOT NULL,      -- when the problem began
    detected_at     timestamptz NOT NULL,      -- when it was decided (event time)
    closed_at       timestamptz,               -- null: still open
    severity        text NOT NULL,             -- MAINTENANCE, WARNING, CRITICAL
    critical_at     timestamptz,
    worst           double precision,
    limit_value     double precision,
    minutes         integer NOT NULL,
    action          text NOT NULL,
    written_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (room_id, kind, sensor_id, opened_at)
);
CREATE INDEX IF NOT EXISTS incidents_detected ON incidents (detected_at DESC);

-- ---- progress of every micro-batch of every query (StreamingQueryListener) -------------------------
CREATE TABLE IF NOT EXISTS pipeline_metrics (
    query_name             text NOT NULL,
    run_id                 text NOT NULL,
    batch_id               bigint NOT NULL,
    ts                     timestamptz NOT NULL,
    num_input_rows         bigint,
    input_rows_per_sec     double precision,
    processed_rows_per_sec double precision,
    batch_ms               bigint,
    watermark              timestamptz,
    state_rows             bigint,
    state_bytes            bigint,
    dropped_by_watermark   bigint,
    dropped_duplicates     bigint,
    offsets_behind_max     bigint,
    output_rows            bigint,
    duration_ms            jsonb,
    PRIMARY KEY (query_name, run_id, batch_id, ts)
);

-- ---- ground truth written by the simulator: when each problem was really injected ------------------
CREATE TABLE IF NOT EXISTS injected_problems (
    problem_id    bigserial PRIMARY KEY,
    kind          text NOT NULL,
    room_id       text,
    sensor_id     text,
    started_at    timestamptz NOT NULL,        -- simulator's time, like event_ts
    ends_at       timestamptz,
    params        jsonb NOT NULL DEFAULT '{}',
    noted_at      timestamptz NOT NULL DEFAULT now()
);

-- ---- time partitions, compression, retention -----------------------------------------------------
SELECT create_hypertable('sensor_minutes', by_range('minute', INTERVAL '1 day'), if_not_exists => TRUE);
SELECT create_hypertable('room_windows', by_range('window_start', INTERVAL '7 days'), if_not_exists => TRUE);
SELECT create_hypertable('room_minutes', by_range('minute', INTERVAL '7 days'), if_not_exists => TRUE);
SELECT create_hypertable('pipeline_metrics', by_range('ts', INTERVAL '1 day'), if_not_exists => TRUE);
ALTER TABLE sensor_minutes SET (timescaledb.compress, timescaledb.compress_segmentby = 'sensor_id', timescaledb.compress_orderby = 'minute');
ALTER TABLE room_windows SET (timescaledb.compress, timescaledb.compress_segmentby = 'room_id', timescaledb.compress_orderby = 'window_start');
ALTER TABLE room_minutes SET (timescaledb.compress, timescaledb.compress_segmentby = 'room_id', timescaledb.compress_orderby = 'minute');
SELECT add_compression_policy('sensor_minutes', INTERVAL '7 days', if_not_exists => TRUE);
SELECT add_compression_policy('room_windows', INTERVAL '14 days', if_not_exists => TRUE);
SELECT add_compression_policy('room_minutes', INTERVAL '14 days', if_not_exists => TRUE);
-- the detail is dropped, the traceability of the goods (room_minutes, incidents) is kept 3 years; every reading
-- also stays in the Parquet lake
SELECT add_retention_policy('sensor_minutes', INTERVAL '90 days', if_not_exists => TRUE);
SELECT add_retention_policy('room_windows', INTERVAL '90 days', if_not_exists => TRUE);
SELECT add_retention_policy('pipeline_metrics', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_retention_policy('room_minutes', INTERVAL '3 years', if_not_exists => TRUE);

-- ---- views read by Grafana ------------------------------------------------------------------------
-- "Now" is the last finished minute of the stream, not the clock of the wall: the simulator may run in the past, and
-- a rebuild too. The index (room_id, minute) makes both lookups immediate, whatever the length of the history.
CREATE OR REPLACE VIEW v_stream_clock AS
SELECT max(l.minute) + interval '1 minute' AS stream_time, max(l.written_at) AS last_write
FROM rooms r CROSS JOIN LATERAL (SELECT minute, written_at FROM room_minutes m WHERE m.room_id = r.room_id ORDER BY minute DESC LIMIT 1) l;

-- exposure of the goods over the last 24 h of stream time: minutes out of range and mean kinetic temperature
-- (MKT, the single temperature that would do the same damage; activation energy 83.144 kJ/mol, so Ea/R = 10000 K)
CREATE OR REPLACE VIEW v_exposure AS
SELECT r.room_id, e.*
FROM rooms r CROSS JOIN v_stream_clock c CROSS JOIN LATERAL (
    SELECT count(*) FILTER (WHERE temp > m.temp_max) AS min_above, count(*) FILTER (WHERE temp < m.temp_min) AS min_below,
           count(*) FILTER (WHERE temp IS NULL) AS min_unknown, count(*) AS min_total, max(temp) AS max_temp,
           10000.0 / -ln(avg(exp(-10000.0 / (temp + 273.15)))) - 273.15 AS mkt
    FROM room_minutes m WHERE m.room_id = r.room_id AND m.minute >= c.stream_time - interval '24 hours') e;

CREATE OR REPLACE VIEW v_room_now AS
SELECT r.room_id, r.name, r.product_type, r.temp_min, r.temp_max, r.tolerate_min,
       CASE WHEN m.minute IS NULL OR m.minute < c.stream_time - interval '10 minutes' THEN 'NO DATA' ELSE m.status END AS status,
       m.action, m.minute + interval '1 minute' AS decided_at, m.temp, m.normal_temp, m.hum, m.slope_per_h, m.n_sensors, m.set_aside,
       e.min_above, e.min_below, e.min_unknown, e.mkt, e.max_temp
FROM rooms r CROSS JOIN v_stream_clock c LEFT JOIN v_exposure e USING (room_id)
LEFT JOIN LATERAL (SELECT * FROM room_minutes m WHERE m.room_id = r.room_id ORDER BY minute DESC LIMIT 1) m ON true;

-- delay of the detection for every injected problem, in simulated time
CREATE OR REPLACE VIEW v_detection AS
SELECT p.problem_id, p.kind, p.room_id, coalesce(p.sensor_id, '') AS sensor_id, p.started_at, p.ends_at, d.found AS incident, d.detected_at,
       round((extract(epoch FROM d.detected_at - p.started_at) / 60)::numeric, 1) AS delay_min
FROM injected_problems p LEFT JOIN LATERAL (
    SELECT i.kind AS found, i.detected_at FROM incidents i
    WHERE i.room_id = p.room_id AND i.detected_at > p.started_at AND i.detected_at <= coalesce(p.ends_at, p.started_at) + interval '15 minutes'
      AND (p.sensor_id IS NULL OR i.sensor_id = p.sensor_id)
      AND CASE p.kind WHEN 'door_open' THEN i.kind = 'DOOR_OPEN'
                      WHEN 'cooling_failure' THEN i.kind IN ('COOLING_FAILURE', 'TEMP_HIGH')
                      WHEN 'sensor_silent' THEN i.kind IN ('SENSOR_SILENT', 'ROOM_SILENT')
                      WHEN 'clock_ahead' THEN i.kind IN ('SENSOR_SILENT', 'ROOM_SILENT')
                      WHEN 'sensor_stuck' THEN i.kind IN ('SENSOR_STUCK', 'SENSOR_OFF')
                      ELSE i.kind = 'SENSOR_OFF' END
    ORDER BY i.detected_at LIMIT 1) d ON true
WHERE p.kind IN ('door_open', 'cooling_failure', 'sensor_silent', 'clock_ahead', 'sensor_stuck', 'sensor_broken', 'sensor_drift');
