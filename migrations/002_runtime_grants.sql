-- Apply as the schema owner after creating a dedicated login named feediq_runtime.
GRANT USAGE ON SCHEMA feediq TO feediq_runtime;
GRANT SELECT ON feediq.profiles, feediq.catalogue TO feediq_runtime;
GRANT SELECT, INSERT, UPDATE ON feediq.sessions, feediq.observations TO feediq_runtime;
GRANT SELECT, INSERT ON feediq.events TO feediq_runtime;
