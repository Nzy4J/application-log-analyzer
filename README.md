# Application Log Analyzer

A Python command-line tool for validating, filtering, and summarizing structured application logs.

## Status

The initial release, [v0.1.0](https://github.com/Nzy4J/application-log-analyzer/releases/tag/v0.1.0),
includes JSON Lines reading, record validation, level and service filtering,
summaries by level, service, and exact message, and a command-line interface.

The current suite contains 68 automated tests. On the main branch, GitHub
Actions runs the suite on pushes and pull requests using Python 3.12 on Ubuntu.
The workflow was added after v0.1.0.

## Goal

Make structured application logs easier to inspect through clear diagnostics,
targeted filtering, and summaries of matching records.

## First milestone: v0.1.0

The initial release implements:

- Read a JSON Lines file containing application log records.
- Validate required fields and report malformed records with line numbers.
- Filter records by severity and service.
- Summarize matching records by severity, service, and exact message.
- Include synthetic sample logs and automated tests.
- Document setup, usage, and known limitations.

## Input format

Input must be UTF-8 JSON Lines: one JSON object per nonblank line.

Each record requires string values for `timestamp`, `level`, `service`, and
`message`. Supported levels are `DEBUG`, `INFO`, `WARN`, `ERROR`, and `CRITICAL`.

Blank lines are ignored. Invalid records are reported using their physical
source line numbers, and processing continues with subsequent records.

See [the input format specification](docs/input-format.md) for full validation rules.

## Development setup

Local development and testing use Python 3.12.3 on WSL Ubuntu.
Automated tests also run on Python 3.12 using GitHub's Ubuntu runner.

The code and tests use only the Python standard library.

Clone the repository and enter its root directory:

```bash
git clone https://github.com/Nzy4J/application-log-analyzer.git
cd application-log-analyzer
```

The commands below use Bash syntax, suitable for WSL Ubuntu. Run them from
the repository root.

`PYTHONPATH=src` tells Python where to find the `logtool` package.
No third-party package installation is currently required.

## Usage

Display help:

```bash
PYTHONPATH=src python3 -m logtool.cli --help
```

Summarize all valid records in the sample file:

```bash
PYTHONPATH=src python3 -m logtool.cli examples/sample.jsonl
```

Expected output:

```text
Matching records: 6
By level:
  ERROR: 3
  INFO: 2
  WARN: 1
By service:
  checkout: 3
  payments: 3
By message:
  Payment provider timeout: 2
  Order processing failed: 1
  Order submitted: 1
  Payment provider connection restored: 1
  Payment retry scheduled: 1
```

Filter by level:

```bash
PYTHONPATH=src python3 -m logtool.cli examples/sample.jsonl --level ERROR
```

Filter by service:

```bash
PYTHONPATH=src python3 -m logtool.cli examples/sample.jsonl --service payments
```

Apply both filters:

```bash
PYTHONPATH=src python3 -m logtool.cli examples/sample.jsonl --level ERROR --service payments
```

Replace `examples/sample.jsonl` with the path to your own compatible file.
Quote paths or service names containing spaces.

### Filtering and summaries

- Filters use exact, case-sensitive matching.
- A level filter selects only that level. `ERROR` does not include `CRITICAL`.
- When both filters are supplied, a record must match both.
- Omitting a filter leaves that field unrestricted.
- Summaries count only matching valid records.
- Level and service groups are printed alphabetically.
- Identical message strings are counted together across the selected records,
  regardless of their service or level.
- Message grouping preserves capitalization and whitespace without normalization.
- Message groups are printed by descending count, then alphabetically for ties.
- Empty files and filters with no matches produce a zero total and empty
  category sections.

### Diagnostics

Summaries are written to standard output (stdout). Diagnostics are written
to standard error (stderr).

Invalid-record diagnostics use this format:

```text
path:line_number: message
```

For example, a record missing its timestamp on line 1 produces:

```text
logs.jsonl:1: Missing field: timestamp
```

Filters do not hide invalid-record diagnostics. Valid records are still
summarized when other records are malformed.

File-opening, reading, or UTF-8 decoding failures produce a file-level
diagnostic and no summary.

To try the deliberately malformed example:

```bash
PYTHONPATH=src python3 -m logtool.cli examples/mixed.jsonl
```

### Exit statuses

| Status | Meaning |
|---|---|
| `0` | Processing completed without invalid records or file errors. Empty files and no matches also return `0`. |
| `1` | Invalid records were encountered, or the file could not be read or decoded. |
| `2` | Command-line arguments were invalid. |

Requesting `--help` exits with status `0`.

In Bash, inspect the exit status immediately after running a command:

```bash
PYTHONPATH=src python3 -m logtool.cli examples/sample.jsonl
echo $?
```

## Running tests

Run the complete test suite:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Run only the CLI tests:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_cli.py' -v
```

Tests cover:

- Required-field, level, and timestamp validation.
- Blank lines, physical line numbers, and continued processing after invalid records.
- File-opening and UTF-8 decoding failures.
- Individual and combined filters, exact matching, and input preservation.
- Level, service, and exact-message counts, duplicate records, and filtered summaries.
- Case and whitespace distinctions in messages, grouping across services and levels,
  and message output ordered by descending frequency with alphabetical tie-breaking.
- CLI arguments, help, summary formatting, stdout/stderr separation, and return statuses.

CLI file-processing tests create temporary files rather than depending on
the example files.

### Automated checks

GitHub Actions runs the complete test suite on pushes and pull requests,
using Python 3.12 on an Ubuntu runner.

The workflow checks out the repository, configures Python, sets
`PYTHONPATH=src`, and runs:

```bash
python -m unittest discover -s tests -v
```

View results in the repository's [Actions tab](https://github.com/Nzy4J/application-log-analyzer/actions)
or in a pull request's checks.

The workflow is defined in [tests.yml](.github/workflows/tests.yml).

## Current limitations

- Only UTF-8 JSON Lines input is supported.
- Valid records and diagnostics are collected in memory; this is not a
  bounded-memory streaming implementation.
- Near-identical messages are not combined. Differences in capitalization,
  whitespace, IDs, or other changing values create separate message groups.
- The CLI prints summaries rather than individual matching records.
- File-level reading or decoding failures prevent a summary from being produced.
- Run from source; no installable package or standalone executable is provided.
- Local development has been verified on Python 3.12.3 with WSL Ubuntu.
  Automated tests also run on Python 3.12 using GitHub's Ubuntu runner.
  Other Python versions and operating systems have not yet been verified.

## Planned extensions

- Additional input formats, beginning with CSV.
- Expanded edge-case tests and broader Python and operating-system coverage.
- PostgreSQL storage and reporting.
- Docker and Compose setup.
- Configurable data minimization and retention controls.

## Sample data

The examples and test fixtures use synthetic logs containing no real
personal or confidential information.

- `examples/sample.jsonl`: valid records for basic usage.
- `examples/mixed.jsonl`: deliberately malformed records alongside valid input
  for diagnostic demonstrations.

Data minimization and redaction are not yet implemented. Messages in summaries
and diagnostics can include source log content, so avoid publishing captured
output containing sensitive data.

## License

MIT. See [LICENSE](LICENSE).
