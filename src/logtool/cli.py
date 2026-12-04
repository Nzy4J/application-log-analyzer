"""Provide the command-line interface for the application log analyzer."""


import argparse
import sys
from logtool.parser import read_lines
from logtool.filters import filter_records
from logtool.summary import summarize_records
from logtool.csv_parser import read_csv


def build_parser():
    """Build and return the command-line argument parser."""
    parser = argparse.ArgumentParser(description="Analyze application logs.")
    parser.add_argument("path", help="Path to log file")
    parser.add_argument("--level", choices=["DEBUG", "INFO", "WARN", "ERROR", "CRITICAL"], help="Filter logs by exact level")
    parser.add_argument("--service", help="Filter logs by service. Matching is exact and case-sensitive.")
    parser.add_argument("--format", choices=["jsonl", "csv"], default="jsonl", help="Input format (default: jsonl)")
    return parser


def message_sort_key(item):
    """Return a sorting key for descending count and alphabetical message."""
    message, count = item
    return (-count, message)


def main(argv=None):
    """Run the command-line interface with supplied or process arguments."""
    parser = build_parser()
    args = parser.parse_args(argv)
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
