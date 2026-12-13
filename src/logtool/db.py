"""Write log imports and query event counts in PostgreSQL."""

def write_import(connection, file_digest, events):
    """Save a file digest and its validated events in one transaction.

    The connection must be open with no transaction in progress. The digest
    is 32 raw bytes, and each event is a (timestamp, level, service) tuple
    with a timezone-aware datetime.

    Return True after committing a new import, or False if the digest was
    already imported. A database error aborts the transaction and propagates
    to the caller. The connection remains open.
    """
    with connection.transaction():
        cursor = connection.execute(
            "INSERT INTO imports (file_digest) "
            "VALUES (%s) "
            "ON CONFLICT (file_digest) DO NOTHING "
            "RETURNING import_id",
            (file_digest,)
        )
        import_row = cursor.fetchone()
        if import_row is None:
            return False
        (import_id,) = import_row
        event_values = []
        for timestamp, level, service in events:
            event_values.append((import_id, timestamp, level, service))
        with connection.cursor() as event_cursor:
            event_cursor.executemany(
                "INSERT INTO events (import_id, timestamp, level, service) "
                "VALUES (%s, %s, %s, %s)",
                event_values
            )
    return True


def count_events_by_service(connection, start, end):
    """Return (service, count) tuples ordered by service for a time window.

    Start and end must be timezone-aware datetimes. The window includes
    start and excludes end. Return an empty list if no events match.
    Database errors propagate to the caller. The connection remains open.
    """
    with connection.transaction():
        cursor = connection.execute(
            "SELECT service, COUNT(*) "
            "FROM events "
            "WHERE timestamp >= %s AND timestamp < %s "
            "GROUP BY service "
            "ORDER BY service",
            (start, end)
        )
        return cursor.fetchall()
