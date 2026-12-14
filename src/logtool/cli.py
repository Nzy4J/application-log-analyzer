"""Provide the command-line interface for the application log analyzer."""


import argparse
import sys
from datetime import datetime, timezone
from logtool.parser import read_lines
from logtool.filters import filter_records
from logtool.summary import summarize_records
from logtool.csv_parser import read_csv


def build_parser():
    """Build and return the command-line argument parser."""
    parser = argparse.ArgumentParser(description="Analyze log files, import events into PostgreSQL, or report event counts.")
    parser.add_argument("path", nargs="?", help="Path to log file.")
    parser.add_argument("--level", choices=["DEBUG", "INFO", "WARN", "ERROR", "CRITICAL"], help="Filter logs by exact level.")
    parser.add_argument("--service", help="Filter logs by service. Matching is exact and case-sensitive.")
    parser.add_argument("--format", choices=["jsonl", "csv"], help="Input format (default: jsonl).")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--import", action="store_true", dest="import_mode", help="Import valid log events into PostgreSQL. Cannot be combined with --level or --service.")
    mode_group.add_argument("--report", action="store_true", dest="report_mode", help="Count PostgreSQL events by service in a time window.")
    parser.add_argument("--start", help="Inclusive start of the time window for reporting (ISO 8601 timestamp with Z or an explicit UTC offset).")
    parser.add_argument("--end", help="Exclusive end of the time window for reporting (ISO 8601 timestamp with Z or an explicit UTC offset).")
    return parser


def message_sort_key(item):
    """Return a sorting key for descending count and alphabetical message."""
    message, count = item
    return (-count, message)


def run_import(path, input_format):
    """Import a log file into PostgreSQL and report the outcome.

    Return 0 for a clean import or a clean repeat, and 1 when rows
    are rejected or the import cannot complete.
    """
    try:
        import psycopg
    except ImportError:
        print("Psycopg is not installed. Import mode requires Psycopg", file=sys.stderr)
        return 1

    from logtool.importer import import_file
    try:
        with psycopg.connect() as connection:
            imported, errors = import_file(connection, path, input_format)
    except psycopg.Error:
        print("PostgreSQL import failed.", file=sys.stderr)
        return 1
    except OSError:
        print(f"Error importing {path}: could not read the file", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error importing {path}: file is not valid UTF-8", file=sys.stderr)
        return 1

    for line_number, reason in errors:
        print(f"{path}:{line_number}: {reason}", file=sys.stderr)

    if imported is None:
        return 1

    if imported is False:
        print("File already imported.")
    elif errors:
        print("Import committed with skipped rows.")
    else:
        print("Import committed.")

    if errors:
        return 1
    return 0


def run_report(start, end):
    """Print PostgreSQL event counts by service for a UTC time window.

    Return 0 on success, including an empty report. Return 1 and print a
    diagnostic to stderr if Psycopg is unavailable or the database call fails.
    """
    try:
        import psycopg
    except ImportError:
        print("Psycopg is not installed. Report mode requires Psycopg", file=sys.stderr)
        return 1

    from logtool.db import count_events_by_service

    try:
        with psycopg.connect() as connection:
            rows = count_events_by_service(connection, start, end)
    except psycopg.Error:
        print("PostgreSQL report failed.", file=sys.stderr)
        return 1

    print(f"Start: {start.isoformat()} End: {end.isoformat()}")
    if not rows:
        print("No events in the requested window.")
    else:
        print("By service:")
        for service, count in rows:
            print(f"  {service}: {count}")
    return 0


def main(argv=None):
    """Parse CLI arguments and run file analysis, import, or reporting."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.report_mode:
        if args.path is not None or args.format is not None or args.level is not None or args.service is not None:
            parser.error("--report cannot be combined with a file path, --format, --level, or --service")
        if args.start is None or args.end is None:
            parser.error("--report requires --start and --end")
        try:
            start = datetime.fromisoformat(args.start)
            end = datetime.fromisoformat(args.end)
        except ValueError:
            parser.error("--start and --end must be valid timestamps with Z or a UTC offset")
        if start.tzinfo is None or end.tzinfo is None:
            parser.error("--start and --end must include a timezone")
        try:
            start = start.astimezone(timezone.utc)
            end = end.astimezone(timezone.utc)
        except OverflowError:
            parser.error("--start and --end must both be in range")
        if start >= end:
            parser.error("--start must be before --end")
        return run_report(start, end)
    else:
        if args.start is not None or args.end is not None:
            parser.error("--start and --end can only be used with --report")
        if args.path is None:
            parser.error("a file path is required for analysis or import")
    if args.import_mode and (args.level is not None or args.service is not None):
        parser.error("--import cannot be combined with --level or --service")

    input_format = args.format or "jsonl"
    if args.import_mode:
        return run_import(args.path, input_format)

    try:
        if input_format == "csv":
            records, errors = read_csv(args.path)
        else:
            records, errors = read_lines(args.path)
    except (OSError, UnicodeDecodeError) as error:
        print(f"Error reading {args.path}: {error}", file=sys.stderr)
        return 1

    for line_number, message in errors:
        print(f"{args.path}:{line_number}: {message}", file=sys.stderr)

    filtered_records = filter_records(records, level=args.level, service=args.service)
    summary = summarize_records(filtered_records)
    print("Matching records:", len(filtered_records))
    print("By level:")
    for level, count in sorted(summary["levels"].items()):
        print(f"  {level}: {count}")

    print("By service:")
    for service, count in sorted(summary["services"].items()):
        print(f"  {service}: {count}")

    print("By message:")
    for message, count in sorted(summary["messages"].items(), key=message_sort_key):
        print(f"  {message}: {count}")

    if errors:
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
