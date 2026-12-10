"""Import validated log files into PostgreSQL for reporting."""


from pathlib import Path
from hashlib import sha256
from io import StringIO
from datetime import datetime

from logtool.parser import read_jsonl_stream
from logtool.csv_parser import read_csv_stream
from logtool.db import write_import


def import_file(connection, path, input_format):
    """Import a UTF-8 log file and return (imported, errors).

    Accept "jsonl" or "csv" as input_format. Return True for a committed
    import, False for an already imported digest, or None if a stopping
    CSV error prevents any write. Errors are (line_number, reason) tuples
    with safe diagnostic text. Recoverable row errors skip those rows.

    Raise ValueError for an unsupported format. File-opening, reading,
    decoding, and database exceptions propagate. The caller owns the
    connection, which must be open with no transaction in progress.
    """
    if input_format not in ("jsonl", "csv"):
        raise ValueError(f"Unsupported input format: {input_format}")

    file_bytes = Path(path).read_bytes()
    file_digest = sha256(file_bytes).digest()

    file_text = file_bytes.decode("utf-8")

    if input_format == "jsonl":
        with StringIO(file_text, newline=None) as log_file:
            records, errors = read_jsonl_stream(log_file, safe_diagnostics=True)
    else:
        with StringIO(file_text, newline="") as log_file:
            records, errors, read_failed = read_csv_stream(log_file, safe_diagnostics=True)
        if read_failed:
            return None, errors

    events = []
    for _, record in records:
        timestamp = datetime.fromisoformat(record["timestamp"])
        events.append((
            timestamp,
            record["level"],
            record["service"],
        ))

    imported = write_import(connection, file_digest, events)
    return imported, errors
