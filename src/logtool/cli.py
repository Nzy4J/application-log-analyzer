"""Provide the command-line interface for the application log analyzer."""


import argparse
import sys
from logtool.parser import read_lines
from logtool.filters import filter_records
from logtool.summary import summarize_records
from logtool.csv_parser import read_csv


def build_parser():
    """Build and return the command-line argument parser."""
    parser = argparse.ArgumentParser(description="Analyze application logs or import them into PostgreSQL.")
    parser.add_argument("path", help="Path to log file")
    parser.add_argument("--level", choices=["DEBUG", "INFO", "WARN", "ERROR", "CRITICAL"], help="Filter logs by exact level")
    parser.add_argument("--service", help="Filter logs by service. Matching is exact and case-sensitive.")
    parser.add_argument("--format", choices=["jsonl", "csv"], default="jsonl", help="Input format (default: jsonl)")
    parser.add_argument("--import", action="store_true", dest="import_mode", help="Import valid log events into PostgreSQL. Cannot be combined with --level or --service.")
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


def main(argv=None):
    """Parse CLI arguments and run file analysis or a PostgreSQL import."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.import_mode and (args.level is not None or args.service is not None):
        parser.error("--import cannot be combined with --level or --service")

    if args.import_mode:
        return run_import(args.path, args.format)

    try:
        if args.format == "csv":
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
