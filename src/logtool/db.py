"""Write log imports and their reporting fields to PostgreSQL."""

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