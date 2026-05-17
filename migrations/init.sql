CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

INSERT INTO settings (key, value) VALUES
    ('work_start', '09:00'),
    ('work_end', '18:00'),
    ('slot_interval', '60')
ON CONFLICT (key) DO NOTHING;

CREATE TABLE IF NOT EXISTS users (
    telegram_id BIGINT PRIMARY KEY,
    username    TEXT,
    full_name   TEXT,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS services (
    id        SERIAL PRIMARY KEY,
    name      TEXT NOT NULL,
    is_active BOOLEAN DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS barbers (
    id            SERIAL PRIMARY KEY,
    name          TEXT NOT NULL,
    photo_file_id TEXT,
    bio           TEXT,
    is_active     BOOLEAN DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS work_days (
    id        SERIAL PRIMARY KEY,
    date      DATE UNIQUE NOT NULL,
    is_closed BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS time_slots (
    id          SERIAL PRIMARY KEY,
    work_day_id INTEGER REFERENCES work_days(id) ON DELETE CASCADE,
    barber_id   INTEGER REFERENCES barbers(id) ON DELETE CASCADE,
    start_time  TIME NOT NULL,
    is_booked   BOOLEAN DEFAULT FALSE,
    UNIQUE (work_day_id, barber_id, start_time)
);

CREATE TABLE IF NOT EXISTS bookings (
    id              SERIAL PRIMARY KEY,
    user_id         BIGINT REFERENCES users(telegram_id),
    slot_id         INTEGER REFERENCES time_slots(id),
    service_id      INTEGER REFERENCES services(id),
    barber_id       INTEGER REFERENCES barbers(id),
    client_name     TEXT NOT NULL,
    phone           TEXT NOT NULL,
    status          TEXT DEFAULT 'active',
    reminder_job_id TEXT,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);
