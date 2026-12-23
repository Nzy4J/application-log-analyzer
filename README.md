# Application Log Analyzer

A Python command-line tool for validating, filtering, summarizing, and importing
structured application logs, with PostgreSQL reports for stored events.

## Status

The current development version supports UTF-8 JSON Lines and CSV input,
shared record validation, exact level and service filters, and summaries
by level, service, and exact message.

The CLI can import validated JSON Lines and CSV events into PostgreSQL using
`--import` and count stored events by service over a time window using `--report`.

The application can also run in Docker, with Compose providing a PostgreSQL
service and persistent database storage for imports and reports.

The initial release, [v0.1.0](https://github.com/Nzy4J/application-log-analyzer/releases/tag/v0.1.0),
supports JSON Lines input. CSV support and the automated GitHub Actions
workflow were added after that release.

## Goal

Make structured application logs easier to inspect through clear diagnostics,
targeted filtering, and summaries of matching records.

## First milestone: v0.1.0

The initial release includes:

- JSON Lines reading and required-field validation.
- Diagnostics for malformed records, with physical source line numbers.
- Continued processing after invalid records.
- Exact level and service filtering.
- Summaries by level, service, and exact message.
- Synthetic sample logs and automated tests.
- Setup, usage, and limitations documentation.

## Input formats

Both formats require `timestamp`, `level`, `service`, and `message` fields.
Supported levels are `DEBUG`, `INFO`, `WARN`, `ERROR`, and `CRITICAL`.

- JSON Lines: one JSON object per nonblank line.
- CSV: comma-separated records with a required header. Quoted commas,
  escaped quotes, and multiline fields are supported.

Values are preserved without trimming or case normalization.

JSON Lines is the default. Select CSV explicitly with `--format csv`.
The file extension does not select the reader.

See [the input format specification](docs/input-format.md) for full rules
and error-handling behavior.

## Development setup

Local development and testing use Python 3.12.3 on WSL Ubuntu.
The automated workflow uses Python 3.12 on GitHub's Ubuntu runner.

File analysis and the default local test run use only the Python standard library.
PostgreSQL import and report modes require Psycopg and a PostgreSQL database
with the project schema loaded. The PostgreSQL integration tests use
the same dependencies.

Clone the repository and enter its root directory:

```bash
git clone https://github.com/Nzy4J/application-log-analyzer.git
cd application-log-analyzer
```

The commands below use Bash syntax, suitable for WSL Ubuntu. Run them from
the repository root.

`PYTHONPATH=src` tells Python where to find the `logtool` package.

### PostgreSQL setup

The database workflow has been verified with PostgreSQL 16.16 and
Psycopg 3.3.10 on WSL Ubuntu.

Install PostgreSQL, its `psql` client, and Python virtual environment support
if they are not already available. On Ubuntu, virtual environment support
for Python 3.12 is provided by the `python3.12-venv` package.

Create and activate a Python virtual environment, then install Psycopg:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install "psycopg[binary]"
```

Ensure PostgreSQL is running:

```bash
pg_isready
```

For a new local development database, open `psql` as the PostgreSQL
administrative user:

```bash
sudo -u postgres psql
```

Create a dedicated login role and database:

```sql
CREATE ROLE logtool_test LOGIN;
\password logtool_test
CREATE DATABASE logtool_test OWNER logtool_test;
\q
```

The `\password` command prompts for a password without displaying it.
The new role owns the database and can create the project's tables.

Load the [project schema](sql/schema.sql) once into the new database:

```bash
psql -h 127.0.0.1 -p 5432 \
    -U logtool_test -d logtool_test \
    -v ON_ERROR_STOP=1 -1 -f sql/schema.sql
```

Enter the database role's password when prompted. Successful schema loading
prints two `CREATE TABLE` messages. The options stop execution on a SQL error
and load the schema within one transaction.

For an existing PostgreSQL installation, use your own database and login
role. The import role needs access to the project's tables and their ID
sequences.

Keep local and production database passwords out of the repository.

## Docker and Compose

Docker provides an alternative way to run the CLI and PostgreSQL. Install
Docker with Compose support and ensure the Docker Engine is running. The
container setup has been verified with Docker Desktop and WSL Ubuntu using
a Python 3.12 image, Psycopg 3.3.10 and PostgreSQL 16.16.

Run the following commands in Bash from the repository root.

### File analysis with Docker

Build the application image and analyze the sample:

```bash
docker build -t logtool:dev .
docker run --rm -v "$PWD/examples:/logs:ro" logtool:dev /logs/sample.jsonl
```

The bind mount makes the local examples directory available at `/logs` inside
the container. The `:ro` suffix makes it read-only. To analyze your own logs,
mount their directory instead and use the corresponding container path.
The container is removed after each invocation.

For CSV input, use `/logs/sample.csv --format csv` as the CLI arguments.

### Import and report with Compose

The Compose configuration defines an application service (`app`) and a
PostgreSQL service (`db`). They communicate over the Compose network using
the database service name. PostgreSQL's port is available within that network.

Set a password for the first database initialization. The prompt hides the
password, and the exported variable supplies it to both services.

```bash
read -rs -p "PostgreSQL password: " LOGTOOL_DB_PASSWORD
printf '\n'
export LOGTOOL_DB_PASSWORD

docker compose config --quiet
docker compose up -d --wait db
```

On first startup with an empty data volume, PostgreSQL creates the `logtool`
role and database and loads the [project schema](sql/schema.sql). Subsequent
starts reuse the same named volume and its existing data. Use the original
database password when starting an existing database.

Build the application image, import the sample, and generate a report:

```bash
docker compose run --build --rm -v "$PWD/examples:/logs:ro" app /logs/sample.jsonl --import

docker compose run --rm app --report \
    --start 2026-11-20T14:00:00Z \
    --end 2026-11-20T14:01:00Z
```

On a newly initialized database, the expected output is:

```text
Import committed.
Start: 2026-11-20T14:00:00+00:00 End: 2026-11-20T14:01:00+00:00
By service:
  checkout: 3
  payments: 3
```

Each CLI invocation runs in a temporary application container. Compose waits
for the database health check before starting the application. Repeating the
exact sample import prints `File already imported.` and leaves counts unchanged.

For CSV input, use `/logs/sample.csv --import --format csv` as the CLI arguments.
The import and reporting behavior and exit statuses are the same as for the
source-based commands described below.

### Persistence and stopping

Imported events and file digests are stored in the Docker-managed `db_data`
volume, scoped to the Compose project. Data survives database container
recreation. A new Compose project with a new volume starts with an empty
database and initializes its own schema.

Stop the database and clear the password variable when finished:

```bash
docker compose stop db
unset LOGTOOL_DB_PASSWORD
```

Stopping the database preserves the volume. Repeat the startup steps with the
same password to resume work. Keep the volume if you want to retain imported
events. Running `docker compose down --volumes` deletes the project's named
database volume and its stored data.

### Docker troubleshooting

- If Docker commands cannot connect to the engine, check that Docker Desktop
  or the Docker Engine is running and accessible from your terminal.
- If Compose reports that `LOGTOOL_DB_PASSWORD` is missing, set and export it
  using the password prompt above.
- If startup fails or the database is unhealthy, inspect it while the password
  variable is set using `docker compose ps` and `docker compose logs db`.
- If database authentication fails, verify the password used to initialize
  the existing volume. Changing the environment variable alone does not change
  the stored role password.
- If a log file cannot be opened, check the host directory in the mount and
  the file path inside the container.

Keep database passwords out of the repository and shared diagnostic output.
The Compose environment variables provide local deployment configuration.

## Usage

Display help:

```bash
PYTHONPATH=src python3 -m logtool.cli --help
```

Summarize the JSON Lines sample:

```bash
PYTHONPATH=src python3 -m logtool.cli examples/sample.jsonl
```

Select JSON Lines explicitly:

```bash
PYTHONPATH=src python3 -m logtool.cli examples/sample.jsonl --format jsonl
```

Summarize the equivalent CSV sample:

```bash
PYTHONPATH=src python3 -m logtool.cli examples/sample.csv --format csv
```

Both sample files contain the same six records and produce:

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

The same filters work with CSV:

```bash
PYTHONPATH=src python3 -m logtool.cli examples/sample.csv --format csv --level ERROR --service payments
```

Expected output for either combined-filter command:

```text
Matching records: 2
By level:
  ERROR: 2
By service:
  payments: 2
By message:
  Payment provider timeout: 2
```

Replace the sample path with your own compatible file.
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
- No matches produce a zero total and empty category sections.
- Empty JSON Lines files and valid CSV files containing only a header
  also produce a zero total without errors.
- Empty CSV files are invalid because a header is required.

### File-analysis diagnostics

Summaries are written to standard output (stdout). Diagnostics are written
to standard error (stderr).

Record and header diagnostics use this format:

```text
path:line_number: message
```

Examples:

```text
logs.jsonl:1: Missing field: timestamp
logs.csv:1: Missing CSV column: message
logs.csv:2: Field message must contain a non-whitespace character
```

JSON Lines diagnostics identify the physical source line. CSV diagnostics
identify the starting physical line of the record, which may span multiple lines.

Filters do not hide diagnostics. Invalid data records are skipped, and
processing continues when record boundaries remain usable.

CSV header errors stop processing. A CSV parsing error detected by the reader
also stops processing, retaining valid records and diagnostics already collected.
The CLI summarizes any retained valid records, or prints a zero-record summary.

File-opening, reading, or UTF-8 decoding failures produce a file-level
diagnostic and no summary.

To try the deliberately malformed JSON Lines example:

```bash
PYTHONPATH=src python3 -m logtool.cli examples/mixed.jsonl
```

### File-analysis exit statuses

| Status | Meaning |
|---|---|
| `0` | Processing completed without input errors. No matches, empty JSON Lines files, and valid header-only CSV files also return `0`. |
| `1` | Invalid records, CSV header or parsing errors, or file-reading/decoding failures were encountered. |
| `2` | Command-line arguments were invalid. |

Requesting `--help` exits with status `0`.

In Bash, inspect the exit status immediately after running a command:

```bash
PYTHONPATH=src python3 -m logtool.cli examples/sample.csv --format csv
echo $?
```

### Import into PostgreSQL

After completing the PostgreSQL setup, activate the virtual environment
and specify the database destination using the standard PostgreSQL connection
environment variables.

The following example imports the JSON Lines sample and reports its event
counts by service. The password prompt hides the password, and the subshell
keeps the connection settings scoped to the commands inside the parentheses.

```bash
source .venv/bin/activate

(
  export PGHOST=127.0.0.1 PGPORT=5432 PGDATABASE=logtool_test PGUSER=logtool_test
  read -rs -p "PostgreSQL password: " PGPASSWORD
  printf '\n'
  export PGPASSWORD

  PYTHONPATH=src python -m logtool.cli examples/sample.jsonl --import

  PYTHONPATH=src python -m logtool.cli --report \
    --start 2026-11-20T14:00:00Z \
    --end 2026-11-20T14:01:00Z
)
```

On a newly initialized database, the expected output after entering the
password is:

```text
Import committed.
Start: 2026-11-20T14:00:00+00:00 End: 2026-11-20T14:01:00+00:00
By service:
  checkout: 3
  payments: 3
```

JSON Lines is the default. To import the CSV sample, use
`examples/sample.csv --import --format csv` in the import command.
Import mode rejects `--level` and `--service`.

PostgreSQL stores the timestamp, level, and service for each valid event.
Messages, additional input fields, and rejected records are excluded from
database storage.

Importing byte-for-byte identical file contents again leaves the stored event
count unchanged. The JSON Lines and CSV samples have different file contents,
so importing both counts their events separately.

Recoverable row errors allow valid rows to commit together. An unreadable
file, invalid UTF-8, an invalid or missing CSV header, or a stopping CSV
parsing error prevents the import from writing. Import row diagnostics go
to stderr and give the path, starting line number, and reason. Import
outcome messages go to stdout.

| Status | Meaning in import mode |
|---|---|
| `0` | The file was imported or its contents had already been imported, with no row diagnostics. |
| `1` | The import reported errors. `Import committed with skipped rows.` means valid rows were saved. `File already imported.` means the repeat added no events, even if it reported row errors again. |
| `2` | Command-line arguments were invalid. |

### Report event counts by service

The report command counts stored events within a requested time window:

```bash
PYTHONPATH=src python -m logtool.cli --report \
    --start 2026-11-20T14:00:00Z \
    --end 2026-11-20T14:01:00Z
```

Run it with the PostgreSQL connection settings active, as shown in the
import example.

Both bounds must include `Z` or an explicit UTC offset, and the start must be
before the end. The window includes the start and excludes the end. The report
displays the bounds in UTC and counts stored events from all levels, grouped
and ordered by service.

Report mode takes no file path and cannot be combined with `--import`,
`--format`, `--level`, or `--service`. The `--start` and `--end` options
are available only in report mode. Results go to stdout and diagnostics go
to stderr.

| Status | Meaning in report mode |
|---|---|
| `0` | The report completed. An empty window prints `No events in the requested window.` |
| `1` | Psycopg was unavailable or the database operation failed. |
| `2` | Command-line arguments were invalid. |

## Running tests

Run test discovery with the default setup:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

PostgreSQL integration tests are discovered but skipped unless
`LOGTOOL_TEST_PASSWORD` is set. To run them locally, complete the PostgreSQL
setup above. The tests connect to `127.0.0.1:5432` using the database and
role both named `logtool_test`.

Run the complete suite, including PostgreSQL integration tests:

```bash
source .venv/bin/activate

(
  read -rs -p "PostgreSQL test password: " LOGTOOL_TEST_PASSWORD
  printf '\n'
  export LOGTOOL_TEST_PASSWORD

  PYTHONPATH=src python -m unittest discover -s tests -v
)
```

Run only the CLI tests:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_cli.py' -v
```

Run only the CSV reader tests:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_csv_parser.py' -v
```

Tests cover:

- Required-field, level, and timestamp validation.
- Blank lines, physical line numbers, and continued processing after invalid records.
- File-opening and UTF-8 decoding failures.
- CSV header validation, reordered columns, and additional columns.
- CSV field counts, quoted commas, escaped quotes, and multiline messages.
- Whitespace preservation and retained results after CSV parsing failures.
- Individual and combined filters, exact matching, and input preservation.
- Level, service, and exact-message counts, duplicate records, and filtered summaries.
- Case and whitespace distinctions in messages and grouping across services and levels.
- Message output ordered by descending frequency with alphabetical tie-breaking.
- CLI arguments, format selection, help, output formatting, diagnostics, and exit statuses.
- CLI import argument validation, outcome messages, and exit statuses with mocked dependencies.
- CLI report argument validation, UTC conversion, output, and error handling with mocked dependencies.
- File importer behavior with a mocked database writer.
- PostgreSQL writes, repeat imports, rollback, concurrent writes, and time-window
  service counts in the integration tests.

File-processing tests create temporary files rather than depending on
the example files.

### Automated checks

GitHub Actions runs the complete test suite on pushes and pull requests using
Python 3.12 on an Ubuntu runner, including the PostgreSQL integration tests.

The workflow:

1. Starts a PostgreSQL 16 service container and waits for it to become healthy.
2. Checks out the repository and configures Python.
3. Installs Psycopg with its binary extra.
4. Loads the project schema into the temporary test database.
5. Sets `PYTHONPATH=src` and `LOGTOOL_TEST_PASSWORD` and runs test discovery.

```bash
python -m unittest discover -s tests -v
```

The workflow uses a disposable test credential for its temporary PostgreSQL
service. Each job starts with a fresh test database.

View results in the repository's [Actions tab](https://github.com/Nzy4J/application-log-analyzer/actions)
or in a pull request's checks.

The workflow is defined in [tests.yml](.github/workflows/tests.yml).

## Current limitations

- Only UTF-8 JSON Lines and comma-separated CSV input are supported.
- Input format selection is explicit; filename extensions are not inspected.
- CSV requires a header. Alternative delimiters and automatic dialect detection
  are not supported.
- Valid records and diagnostics are collected in memory; this is not a
  bounded-memory streaming implementation.
- Near-identical messages are not combined. Differences in capitalization,
  whitespace, IDs, or other changing values create separate message groups.
- File analysis prints summaries rather than individual matching records.
- File-analysis summaries print message text directly. Embedded newlines can
  span multiple output lines.
- CSV parsing errors stop further reading because subsequent record boundaries
  may be unreliable.
- File-level reading or decoding failures prevent a summary from being produced.
- Run from source or Docker; no installable Python package or standalone
  executable is provided.
- Local development has been verified on Python 3.12.3 with WSL Ubuntu.
  The automated workflow targets Python 3.12 on GitHub's Ubuntu runner.
  Other Python versions and operating systems have not yet been verified.

## Planned extensions

- Expanded edge-case tests and broader Python and operating-system coverage.
- Configurable data minimization and retention controls.

## Sample data

The examples and test fixtures use synthetic logs containing no real
personal or confidential information.

- `examples/sample.jsonl`: six valid records for basic usage.
- `examples/sample.csv`: the same six records in CSV format.
- `examples/mixed.jsonl`: deliberately malformed records alongside valid input
  for diagnostic demonstrations.

PostgreSQL imports minimize stored event data to timestamp, level, and service.
Configurable field redaction and retention controls are planned. File-analysis
summaries and diagnostics can include source log content, so avoid publishing
captured output containing sensitive data.

## License

MIT. See [LICENSE](LICENSE).
