"""Read JSON Lines logs and validate application records."""

import json
import re
from datetime import datetime


def read_lines(path, *, safe_diagnostics=False):
    """Open a UTF-8 JSON Lines file and return (records, errors).

    See read_jsonl_stream for the result and diagnostic behavior.
    File-opening, reading, and decoding exceptions propagate.
    """
    with open(path, encoding="utf-8") as log_file:
        records, errors = read_jsonl_stream(log_file, safe_diagnostics=safe_diagnostics)
    return records, errors


def read_jsonl_stream(log_file, *, safe_diagnostics=False):
    """Parse an open JSON Lines text stream and return (records, errors).

    Both lists contain (line_number, value) tuples. Skip blank lines and
    continue after invalid records. With safe_diagnostics=True, omit source
    lines and input values from diagnostics. Reading and decoding exceptions
    propagate, and the caller owns the stream.
    """
    records = []
    errors = []
    for line_number, line in enumerate(log_file, start=1):
        if not line.strip():
            continue
        try:
            log_entry = json.loads(line)
        except json.JSONDecodeError as error:
            if safe_diagnostics:
                message = "Invalid JSON"
            else:
                source_line = line.rstrip("\n")
                message = f"Invalid JSON: {source_line} Error: {error.msg}"
            errors.append((line_number, message))
            continue

        if not isinstance(log_entry, dict):
            if safe_diagnostics:
                message = "Record must be a JSON object"
            else:
                message = f"Record must be a JSON object: {line.rstrip()}"
            errors.append((line_number, message))
            continue

        validation_error = validate_record(log_entry, safe_diagnostics=safe_diagnostics)
        if validation_error:
            errors.append((line_number, validation_error))
            continue

        records.append((line_number, log_entry))
    return records, errors


def validate_record(log_entry, *, safe_diagnostics=False):
    """Return the first validation error, or None if the record is valid.

    Expect log_entry to be a dictionary. With safe_diagnostics=True, omit
    the supplied level value from the invalid-level message.
    """
    fields = ("timestamp", "level", "service", "message")
    for field in fields:
        if field not in log_entry:
            return f"Missing field: {field}"

        if not isinstance(log_entry[field], str):
            return f"Field {field} must be a string"

        if field in ("service", "message"):
            if log_entry[field].strip() == "":
                return f"Field {field} must contain a non-whitespace character"

    allowed_levels = ("DEBUG", "INFO", "WARN", "ERROR", "CRITICAL")
    if log_entry["level"] not in allowed_levels:
        if safe_diagnostics:
            return f"Field level must be one of {allowed_levels}"
        return f"Field level {log_entry['level']!r} must be one of {allowed_levels}"

    return validate_timestamp(log_entry["timestamp"])


def validate_timestamp(value):
    """Return a timestamp validation error, or None if all checks pass."""
    # Restrict offset minutes because fromisoformat can normalize values above 59.
    pattern = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?(Z|[+-][0-9]{2}:[0-5][0-9])"
    if not re.fullmatch(pattern, value):
        return "Field timestamp must be in the form YYYY-MM-DDTHH:MM:SS[.fraction]Z or YYYY-MM-DDTHH:MM:SS[.fraction]+HH:MM / -HH:MM."

    try:
        datetime.fromisoformat(value)
    except ValueError:
        return "Field timestamp contains an invalid date or time."
    return None

if __name__ == "__main__":
    records, errors = read_lines("examples/mixed.jsonl")

    for line_number, record in records:
        print(f"{line_number} {record}")
    for line_number, error in errors:
        print(f"{line_number} {error}")
