CREATE SCHEMA IF NOT EXISTS feediq;
REVOKE ALL ON SCHEMA feediq FROM PUBLIC;

CREATE TABLE IF NOT EXISTS feediq.profiles (
    id bigint PRIMARY KEY,
    history jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS feediq.catalogue (
    id text PRIMARY KEY,
    category integer NOT NULL CHECK (category >= 0),
    duration_ms integer NOT NULL CHECK (duration_ms > 0),
    media_url text
);
CREATE TABLE IF NOT EXISTS feediq.sessions (
    id uuid PRIMARY KEY,
    profile_id bigint REFERENCES feediq.profiles(id),
    interests integer[] NOT NULL,
    revision bigint NOT NULL DEFAULT 0,
    current_item text REFERENCES feediq.catalogue(id),
    impression uuid NOT NULL,
    seen text[] NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS feediq.observations (
    session_id uuid NOT NULL REFERENCES feediq.sessions(id),
    impression uuid NOT NULL,
    item_id text NOT NULL REFERENCES feediq.catalogue(id),
    watch_ms bigint NOT NULL CHECK (watch_ms >= 0),
    liked boolean NOT NULL,
    rewatches integer NOT NULL CHECK (rewatches >= 0),
    advanced boolean NOT NULL,
    PRIMARY KEY (session_id, impression)
);
CREATE TABLE IF NOT EXISTS feediq.events (
    session_id uuid NOT NULL REFERENCES feediq.sessions(id),
    event_id uuid NOT NULL,
    sequence bigint NOT NULL,
    payload jsonb NOT NULL,
    PRIMARY KEY (session_id, event_id),
    UNIQUE (session_id, sequence)
);
