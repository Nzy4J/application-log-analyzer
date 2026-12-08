CREATE TABLE imports (
    import_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    file_digest BYTEA NOT NULL UNIQUE CHECK (octet_length(file_digest) = 32)
);

CREATE TABLE events (
    event_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    import_id INT NOT NULL REFERENCES imports(import_id),
    timestamp TIMESTAMPTZ NOT NULL,
    level TEXT NOT NULL CHECK (level IN ('DEBUG', 'INFO', 'WARN', 'ERROR', 'CRITICAL')),
    service TEXT NOT NULL
);
