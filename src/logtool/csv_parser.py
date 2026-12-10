"""Read CSV logs and validate application records."""


import csv
from logtool.parser import validate_record


def read_next_nonempty_row(reader, *, safe_diagnostics=False):
    """Return (starting_line_number, row, error), skipping empty CSV rows.

    At EOF, row and error are both None. On a CSV parsing failure, row is
    None and error describes the failure. With safe_diagnostics=True, omit
    the parser's exception text from that diagnostic.
    """
    row = []
    while row == []:
        line_number = reader.line_num + 1
        try:
            row = next(reader, None)
        except csv.Error as error:
            if safe_diagnostics:
                message = "Invalid CSV"
            else:
                message = f"Invalid CSV: {error}"
            return line_number, None, message
    return line_number, row, None


def validate_csv_header(header):
    """Return the first CSV header validation error, or None if valid."""
    for name in header:
        if not name.strip():
            return "CSV header contains an empty column name"
    if len(set(header)) != len(header):
        return "CSV header contains duplicate column names"
    required_fields = ["timestamp", "level", "service", "message"]
    for field in required_fields:
        if field not in header:
            return f"Missing CSV column: {field}"
    return None


def read_csv_with_status(path, *, safe_diagnostics=False):
    """Open a UTF-8 CSV file and return (records, errors, read_failed).

    See read_csv_stream for recovery, failure, and diagnostic behavior.
    File-opening, reading, and decoding exceptions propagate.
    """
    with open(path, encoding="utf-8", newline="") as csv_file:
        records, errors, read_failed = read_csv_stream(csv_file, safe_diagnostics=safe_diagnostics)
    return records, errors, read_failed


def read_csv_stream(csv_file, *, safe_diagnostics=False):
    """Parse an open CSV text stream and return (records, errors, read_failed).

    Both lists contain (starting_line_number, value) tuples. Skip empty
    rows and continue after field-count or record validation errors.
    With safe_diagnostics=True, omit input values and CSV parser exception
    text from diagnostics.

    A missing or invalid header or a CSV parsing error sets read_failed
    to True and stops parsing. Any earlier records are retained. Normal
    end-of-file gives False, even if some rows were rejected. Reading and
    decoding exceptions propagate, and the caller owns the stream.
    """
    records = []
    errors = []
    reader = csv.reader(csv_file, strict=True)
    header_line_number, header, read_error = read_next_nonempty_row(reader, safe_diagnostics=safe_diagnostics)
    if read_error:
        errors.append((header_line_number, read_error))
        return records, errors, True
    if header is None:
        errors.append((1, "Missing CSV header"))
        return records, errors, True
    header_error = validate_csv_header(header)
    if header_error:
        errors.append((header_line_number, header_error))
        return records, errors, True
    while True:
        line_number, row, read_error = read_next_nonempty_row(reader, safe_diagnostics=safe_diagnostics)
        if read_error:
            errors.append((line_number, read_error))
            return records, errors, True
        if row is None:
            break
        if len(row) != len(header):
            errors.append((line_number, f"CSV row has {len(row)} fields; expected {len(header)}"))
            continue
        record = dict(zip(header, row))
        validation_error = validate_record(record, safe_diagnostics=safe_diagnostics)
        if validation_error:
            errors.append((line_number, validation_error))
        else:
            records.append((line_number, record))
    return records, errors, False


def read_csv(path):
    """Read CSV logs and return (records, errors)."""
    records, errors, _ = read_csv_with_status(path)
    return records, errors
