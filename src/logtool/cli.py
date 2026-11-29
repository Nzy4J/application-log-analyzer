"""Provide the command-line interface for the application log analyzer."""

import argparse
import sys
from logtool.parser import read_lines
from logtool.filters import filter_records
from logtool.summary import summarize_records


def build_parser():
    """Build and return the command-line argument parser."""
    parser = argparse.ArgumentParser(description="Analyze application logs.")
    parser.add_argument("path", help="Path to JSON Lines log file")
    parser.add_argument("--level", choices=["DEBUG", "INFO", "WARN", "ERROR", "CRITICAL"], help="Filter logs by exact level")
    parser.add_argument("--service", help="Filter logs by service. Matching is exact and case-sensitive.")
    return parser


def main(argv=None):
    """Run the command-line interface with supplied or process arguments."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        records, errors = read_lines(args.path)
    except (OSError, UnicodeDecodeError) as error:
        print(f"Error reading {args.path}: {error}", file=sys.stderr)
        return 1

    for line_number, message in errors:
        print(f"{args.path}:{line_number}: {message}", file=sys.stderr)

    filtered_records = filter_records(records, level=args.level, service=args.service)
    level_counts, service_counts = summarize_records(filtered_records)
    print("Matching records:", len(filtered_records))
    print("By level:")
    for level, count in sorted(level_counts.items()):
        print(f"  {level}: {count}")

    print("By service:")
    for service, count in sorted(service_counts.items()):
        print(f"  {service}: {count}")

    if errors:
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
