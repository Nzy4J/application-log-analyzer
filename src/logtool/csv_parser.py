"""Read CSV logs and validate application records."""


import csv
from logtool.parser import validate_record


def read_next_nonempty_row(reader):
    """Return (starting_line_number, row, error), skipping empty CSV rows."""
    row = []
    while row == []:
        line_number = reader.line_num + 1
        try:
            row = next(reader, None)
        except csv.Error as error:
            return line_number, None, f"Invalid CSV: {error}"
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


def read_csv(path):
    """Read UTF-8 CSV logs and return (records, errors).

    Both lists contain (starting_line_number, value) tuples. Require a
    header with unique, nonblank names and all required fields. Skip empty
    rows and continue after field-count or validation errors. Stop after
    a CSV parsing error, retaining earlier results. File-opening and
    decoding errors propagate to the caller.
    """
    records = []
    errors = []
    with open(path, encoding="utf-8", newline="") as csv_file:
        reader = csv.reader(csv_file, strict=True)
        header_line_number, header, read_error = read_next_nonempty_row(reader)
        if read_error:
            errors.append((header_line_number, read_error))
            return records, errors
        if header is None:
            errors.append((1, "Missing CSV header"))
            return records, errors
        header_error = validate_csv_header(header)
        if header_error:
            errors.append((header_line_number, header_error))
            return records, errors
        while True:
            line_number, row, read_error = read_next_nonempty_row(reader)
            if read_error:
                errors.append((line_number, read_error))
                break
            if row is None:
                break
            if len(row) != len(header):
                errors.append((line_number, f"CSV row has {len(row)} fields; expected {len(header)}"))
                continue
            record = dict(zip(header, row))
            validation_error = validate_record(record)
            if validation_error:
                errors.append((line_number, validation_error))
            else:
                records.append((line_number, record))
        return records, errors
