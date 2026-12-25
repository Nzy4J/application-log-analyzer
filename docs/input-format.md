# Input formats

Application Log Analyzer supports UTF-8 JSON Lines and comma-separated
CSV files. Both formats use the same application-record validation rules.

JSON Lines is selected by default. Use `--format jsonl` to select it explicitly,
or `--format csv` for CSV input. The filename extension does not select the format.

## Required fields

Each record requires:

- `timestamp`: a string in the form `YYYY-MM-DDTHH:MM:SS[.fraction]Z`
  or `YYYY-MM-DDTHH:MM:SS[.fraction]+HH:MM` / `-HH:MM`.
  The date, time, and timezone offset must be valid.
- `level`: one of `DEBUG`, `INFO`, `WARN`, `ERROR`, or `CRITICAL`.
  Values are case-sensitive.
- `service`: a string containing at least one non-whitespace character.
- `message`: a string containing at least one non-whitespace character.

Required string values are preserved without trimming or case normalization.

Additional fields are accepted and retained in parsed records, but are not
used by the current filters or summaries.

## JSON Lines

Each nonblank physical line must contain one JSON object.

Example:

```json
{"timestamp":"2026-11-20T14:00:00Z","level":"ERROR","service":"payments","message":"Payment failed"}
```

Empty and whitespace-only lines are ignored.

Records with invalid JSON, a non-object JSON value, missing required fields,
or invalid field values are skipped. A diagnostic reports the physical source
line number and the reason. Processing continues with subsequent lines.

An empty file is valid and contains zero records.

## CSV

CSV input uses commas as separators and double quotes for quoted fields.

Example:

```csv
timestamp,level,service,message
2026-11-20T14:00:00Z,ERROR,payments,Payment failed
```

### Header

The first nonempty CSV row is the header.

- The names `timestamp`, `level`, `service`, and `message` are required.
- Columns may appear in any order.
- Additional columns are allowed.
- Every column name must contain at least one non-whitespace character.
- Duplicate column names are rejected.
- Names are exact and case-sensitive, without trimming.
  `Level` and ` level` do not satisfy the required name `level`.

Header validation checks for blank names first, duplicate names second,
and missing required names third.

Missing required names are checked in this order:
`timestamp`, `level`, `service`, `message`.

A missing or invalid header stops processing. A valid header without any
data records is accepted. An empty file, or a file containing only empty
lines, is rejected with `Missing CSV header`, reported at line 1.

### Data rows

Each nonempty data row must have exactly as many fields as the header,
including any additional columns.

Rows with too few or too many fields are skipped with a field-count diagnostic.
Subsequent rows are still processed.

CSV fields are read as strings. Each correctly sized row is mapped to a
dictionary using the header names, then passed through the shared
required-field validation.

Invalid field values cause the row to be skipped with a diagnostic.
Subsequent rows are still processed.

### Empty rows and whitespace

Empty physical lines outside quoted fields are ignored, including before
the header and between data records.

A whitespace-only line is not treated as an empty row. Its spaces form a field,
which is subject to header or data-row validation.

Rows such as `,,,` contain empty fields and are not skipped.

Spaces in header names and field values are preserved. Whitespace-only
`service` and `message` values are invalid.

### Quoting

Fields may be quoted with double quotes. Quoting allows commas and line breaks
inside a field.

A comma inside a quoted message remains part of that message:

```csv
timestamp,level,service,message
2026-11-20T14:00:00Z,ERROR,payments,"Payment failed, retry scheduled"
```

A double quote inside a quoted field is represented by two double quotes:

```csv
timestamp,level,service,message
2026-11-20T14:00:00Z,ERROR,payments,"Provider said ""retry"""
```

The resulting message is `Provider said "retry"`.

Quoted fields may span physical lines:

```csv
timestamp,level,service,message
2026-11-20T14:00:00Z,ERROR,payments,"Payment failed
Retry scheduled"
```

The embedded newline is preserved in the message.

### Parsing errors

The CSV reader uses Python's standard-library CSV parser with `strict=True`.

A parsing error detected by the reader stops further reading. File analysis
reports `Invalid CSV:` followed by the parser detail and can summarize valid
records collected before the error. Import mode reports `Invalid CSV` without
the parser detail and writes no events.

Processing stops because malformed quoting can make subsequent record
boundaries unreliable. This differs from a field-count or record-validation
error, after which processing continues.

## Diagnostics and line numbers

In file-analysis mode, the CLI writes record and header diagnostics to stderr
in this form:

```text
path:line_number: message
```

JSON Lines diagnostics refer to the physical line containing the record.

CSV records and diagnostics use the starting physical line of the parsed
record, including when a record spans multiple lines. Ignored empty lines
still count toward physical line numbers.

Examples:

```text
logs.csv:1: Missing CSV column: message
logs.csv:2: CSV row has 3 fields; expected 4
logs.csv:3: Field message must contain a non-whitespace character
```

In file-analysis mode, the CLI summarizes valid records returned by the
reader, even when diagnostics are present. A missing or invalid CSV header
therefore produces a zero-record summary alongside its diagnostic.

Import mode uses the same line numbers and writes diagnostics to stderr.
Its diagnostic reasons omit raw records and supplied field values. The
diagnostics still include the file path. Recoverable row errors allow valid
records to be imported. A missing or invalid CSV header or a CSV parsing
error that stops reading prevents all writes, even if earlier rows were valid.
See [Import into PostgreSQL](../README.md#import-into-postgresql) for import
outcomes and exit statuses.

## File failures

File-opening, reading, and UTF-8 decoding errors propagate from the readers
to the CLI.

The CLI reports a file-level error on stderr. File analysis produces no
summary, and import mode writes no rows.

## Filtering and grouping

Both formats use the same filters and summaries after validation.

Level and service filters use exact, case-sensitive matching.

Message groups combine identical strings across the selected records,
regardless of service or level. Capitalization, whitespace, and embedded
newlines are preserved; no normalization or similarity matching is performed.

## Scope

These formats implement this project's supported application-log schema,
not a universal application-log standard.

CSV uses a fixed comma-separated format. Automatic dialect detection and
alternative delimiters are not supported.
