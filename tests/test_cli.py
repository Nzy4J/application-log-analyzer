"""Test command-line arguments, summaries, diagnostics, and exit statuses."""

import unittest
import sys

from io import StringIO
from contextlib import redirect_stderr
from contextlib import redirect_stdout
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import MagicMock, patch
from types import ModuleType
from datetime import datetime, timezone

from logtool.cli import main, build_parser, run_import, run_report, run_cleanup

class TestBuildParser(unittest.TestCase):
    def test_path_only(self):
        parser = build_parser()
        args = parser.parse_args(["examples/mixed.jsonl"])
        self.assertEqual(args.path, "examples/mixed.jsonl")
        self.assertIsNone(args.level)
        self.assertIsNone(args.service)
        self.assertIsNone(args.format)

    def test_level_filter(self):
        parser = build_parser()
        args = parser.parse_args(["examples/mixed.jsonl", "--level", "ERROR"])
        self.assertEqual(args.path, "examples/mixed.jsonl")
        self.assertEqual(args.level, "ERROR")
        self.assertIsNone(args.service)

    def test_service_filter(self):
        parser = build_parser()
        args = parser.parse_args(["examples/mixed.jsonl", "--service", "payments"])
        self.assertEqual(args.path, "examples/mixed.jsonl")
        self.assertEqual(args.service, "payments")
        self.assertIsNone(args.level)

    def test_both_filters(self):
        parser = build_parser()
        args = parser.parse_args(["examples/mixed.jsonl", "--level", "ERROR", "--service", "payments"])
        self.assertEqual(args.path, "examples/mixed.jsonl")
        self.assertEqual(args.level, "ERROR")
        self.assertEqual(args.service, "payments")

    def test_invalid_level(self):
        parser = build_parser()
        stream = StringIO()
        with redirect_stderr(stream):
            with self.assertRaises(SystemExit) as caught:
                parser.parse_args(["examples/sample.jsonl", "--level", "TRACE"])
        stream_value = stream.getvalue()
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("invalid choice", stream_value)
        self.assertIn("TRACE", stream_value)

    def test_level_requires_value(self):
        parser = build_parser()
        stream = StringIO()
        with redirect_stderr(stream):
            with self.assertRaises(SystemExit) as caught:
                parser.parse_args(["examples/sample.jsonl", "--level"])
        stream_value = stream.getvalue()
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("argument --level: expected one argument", stream_value)

    def test_service_requires_value(self):
        parser = build_parser()
        stream = StringIO()
        with redirect_stderr(stream):
            with self.assertRaises(SystemExit) as caught:
                parser.parse_args(["examples/sample.jsonl", "--service"])
        stream_value = stream.getvalue()
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("argument --service: expected one argument", stream_value)

    def test_unknown_option(self):
        parser = build_parser()
        stream = StringIO()
        with redirect_stderr(stream):
            with self.assertRaises(SystemExit) as caught:
                parser.parse_args(["examples/sample.jsonl", "--unknown"])
        stream_value = stream.getvalue()
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("unrecognized arguments: --unknown", stream_value)

    def test_help(self):
        parser = build_parser()
        stdout_stream = StringIO()
        stderr_stream = StringIO()
        with redirect_stdout(stdout_stream):
            with redirect_stderr(stderr_stream):
                with self.assertRaises(SystemExit) as caught:
                    parser.parse_args(["--help"])
        stdout_value = stdout_stream.getvalue()
        stderr_value = stderr_stream.getvalue()
        self.assertEqual(caught.exception.code, 0)
        self.assertIn("Analyze log files, import events into PostgreSQL, or report event counts.", " ".join(stdout_value.split()))
        self.assertIn("--level", stdout_value)
        self.assertIn("--service", stdout_value)
        self.assertIn("path", stdout_value)
        self.assertEqual(stderr_value, "")
        self.assertIn("--format", stdout_value)
        self.assertIn("--import", stdout_value)
        self.assertIn("--report", stdout_value)
        self.assertIn("--start", stdout_value)
        self.assertIn("--end", stdout_value)

    def test_explicit_jsonl_format(self):
        parser = build_parser()
        args = parser.parse_args(["examples/sample.jsonl", "--format", "jsonl"])
        self.assertEqual(args.path, "examples/sample.jsonl")
        self.assertEqual(args.format, "jsonl")

    def test_csv_format(self):
        parser = build_parser()
        args = parser.parse_args(["examples/sample.csv", "--format", "csv"])
        self.assertEqual(args.path, "examples/sample.csv")
        self.assertEqual(args.format, "csv")

    def test_invalid_format(self):
        parser = build_parser()
        stderr_stream = StringIO()
        with redirect_stderr(stderr_stream):
            with self.assertRaises(SystemExit) as caught:
                parser.parse_args(["examples/sample.jsonl", "--format", "xml"])
        stream_value = stderr_stream.getvalue()
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("invalid choice", stream_value)
        self.assertIn("xml", stream_value)

    def test_format_requires_value(self):
        parser = build_parser()
        stderr_stream = StringIO()
        with redirect_stderr(stderr_stream):
            with self.assertRaises(SystemExit) as caught:
                parser.parse_args(["examples/sample.jsonl", "--format"])
        stream_value = stderr_stream.getvalue()
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("argument --format: expected one argument", stream_value)


class TestMain(unittest.TestCase):
    def test_valid_file(self):
        content = (
            '{"timestamp":"2026-11-20T14:00:00Z","level":"INFO","service":"payments","message":"Request received"}\n'
            '{"timestamp":"2026-11-20T14:01:00Z","level":"ERROR","service":"checkout","message":"Order failed"}\n'
            '{"timestamp":"2026-11-20T14:02:00Z","level":"ERROR","service":"payments","message":"Payment failed"}\n'
        )
        expected = "Matching records: 3\nBy level:\n  ERROR: 2\n  INFO: 1\nBy service:\n  checkout: 1\n  payments: 2\nBy message:\n  Order failed: 1\n  Payment failed: 1\n  Request received: 1\n"
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.jsonl"
            file_path.write_text(content, encoding="utf-8")
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path)])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 0)
            self.assertEqual(stderr_value, "")
            self.assertEqual(stdout_value, expected)

    def test_level_filter(self):
        content = (
            '{"timestamp":"2026-11-20T14:00:00Z","level":"INFO","service":"payments","message":"Request received"}\n'
            '{"timestamp":"2026-11-20T14:01:00Z","level":"ERROR","service":"checkout","message":"Order failed"}\n'
            '{"timestamp":"2026-11-20T14:02:00Z","level":"ERROR","service":"payments","message":"Payment failed"}\n'
        )
        expected = "Matching records: 2\nBy level:\n  ERROR: 2\nBy service:\n  checkout: 1\n  payments: 1\nBy message:\n  Order failed: 1\n  Payment failed: 1\n"
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.jsonl"
            file_path.write_text(content, encoding="utf-8")
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path), "--level", "ERROR"])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 0)
            self.assertEqual(stderr_value, "")
            self.assertEqual(stdout_value, expected)

    def test_service_filter(self):
        content = (
            '{"timestamp":"2026-11-20T14:00:00Z","level":"INFO","service":"payments","message":"Request received"}\n'
            '{"timestamp":"2026-11-20T14:01:00Z","level":"ERROR","service":"checkout","message":"Order failed"}\n'
            '{"timestamp":"2026-11-20T14:02:00Z","level":"ERROR","service":"payments","message":"Payment failed"}\n'
        )
        expected = "Matching records: 2\nBy level:\n  ERROR: 1\n  INFO: 1\nBy service:\n  payments: 2\nBy message:\n  Payment failed: 1\n  Request received: 1\n"
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.jsonl"
            file_path.write_text(content, encoding="utf-8")
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path), "--service", "payments"])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 0)
            self.assertEqual(stderr_value, "")
            self.assertEqual(stdout_value, expected)

    def test_both_filters(self):
        content = (
            '{"timestamp":"2026-11-20T14:00:00Z","level":"INFO","service":"payments","message":"Request received"}\n'
            '{"timestamp":"2026-11-20T14:01:00Z","level":"ERROR","service":"checkout","message":"Order failed"}\n'
            '{"timestamp":"2026-11-20T14:02:00Z","level":"ERROR","service":"payments","message":"Payment failed"}\n'
        )
        expected = "Matching records: 1\nBy level:\n  ERROR: 1\nBy service:\n  payments: 1\nBy message:\n  Payment failed: 1\n"
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.jsonl"
            file_path.write_text(content, encoding="utf-8")
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path), "--level", "ERROR", "--service", "payments"])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 0)
            self.assertEqual(stderr_value, "")
            self.assertEqual(stdout_value, expected)

    def test_no_matches(self):
        content = (
            '{"timestamp":"2026-11-20T14:00:00Z","level":"INFO","service":"payments","message":"Request received"}\n'
            '{"timestamp":"2026-11-20T14:01:00Z","level":"ERROR","service":"checkout","message":"Order failed"}\n'
            '{"timestamp":"2026-11-20T14:02:00Z","level":"ERROR","service":"payments","message":"Payment failed"}\n'
        )
        expected = "Matching records: 0\nBy level:\nBy service:\nBy message:\n"
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.jsonl"
            file_path.write_text(content, encoding="utf-8")
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path), "--service", "auth"])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 0)
            self.assertEqual(stderr_value, "")
            self.assertEqual(stdout_value, expected)

    def test_empty_file(self):
        content = ""
        expected = "Matching records: 0\nBy level:\nBy service:\nBy message:\n"
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.jsonl"
            file_path.write_text(content, encoding="utf-8")
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path)])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 0)
            self.assertEqual(stderr_value, "")
            self.assertEqual(stdout_value, expected)

    def test_invalid_record(self):
        content = ('{}\n')
        out_expected = "Matching records: 0\nBy level:\nBy service:\nBy message:\n"
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.jsonl"
            file_path.write_text(content, encoding="utf-8")
            err_expected = f"{file_path}:1: Missing field: timestamp\n"
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path)])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 1)
            self.assertEqual(stderr_value, err_expected)
            self.assertEqual(stdout_value, out_expected)

    def test_continues_after_invalid_record(self):
        content = (
            '{}\n'
            '{"timestamp":"2026-11-20T14:00:00Z","level":"ERROR","service":"payments","message":"Payment failed"}\n'
        )
        out_expected = "Matching records: 1\nBy level:\n  ERROR: 1\nBy service:\n  payments: 1\nBy message:\n  Payment failed: 1\n"
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.jsonl"
            file_path.write_text(content, encoding="utf-8")
            err_expected = f"{file_path}:1: Missing field: timestamp\n"
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path)])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 1)
            self.assertEqual(stderr_value, err_expected)
            self.assertEqual(stdout_value, out_expected)

    def test_filter_keeps_diagnostics(self):
        content = (
            '{}\n'
            '{"timestamp":"2026-11-20T14:00:00Z","level":"ERROR","service":"payments","message":"Payment failed"}\n'
        )
        out_expected = "Matching records: 0\nBy level:\nBy service:\nBy message:\n"
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.jsonl"
            file_path.write_text(content, encoding="utf-8")
            err_expected = f"{file_path}:1: Missing field: timestamp\n"
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path), "--service", "auth"])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 1)
            self.assertEqual(stderr_value, err_expected)
            self.assertEqual(stdout_value, out_expected)

    def test_missing_file(self):
        out_expected = ""
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "missing.jsonl"
            err_expected = f"Error reading {file_path}:"
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path)])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 1)
            self.assertIn(err_expected, stderr_value)
            self.assertEqual(stdout_value, out_expected)

    def test_invalid_utf8(self):
        out_expected = ""
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.jsonl"
            file_path.write_bytes(b"\xff")
            err_expected = f"Error reading {file_path}:"
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path)])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 1)
            self.assertIn(err_expected, stderr_value)
            self.assertIn("utf-8", stderr_value)
            self.assertEqual(out_expected, stdout_value)

    def test_messages_sorted_by_frequency_then_name(self):
        content = (
            '{"timestamp":"2026-11-20T14:00:00Z","level":"ERROR","service":"api","message":"Beta"}\n'
            '{"timestamp":"2026-11-20T14:01:00Z","level":"ERROR","service":"api","message":"Alpha"}\n'
            '{"timestamp":"2026-11-20T14:02:00Z","level":"ERROR","service":"api","message":"Zulu"}\n'
            '{"timestamp":"2026-11-20T14:03:00Z","level":"ERROR","service":"api","message":"Zulu"}\n'
        )
        out_expected = (
            "Matching records: 4\n"
            "By level:\n"
            "  ERROR: 4\n"
            "By service:\n"
            "  api: 4\n"
            "By message:\n"
            "  Zulu: 2\n"
            "  Alpha: 1\n"
            "  Beta: 1\n"
        )
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.jsonl"
            file_path.write_text(content, encoding="utf-8")
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path)])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 0)
            self.assertEqual(stdout_value, out_expected)
            self.assertEqual(stderr_value, "")

    def test_csv_valid_file(self):
        csv_content = (
            "timestamp,level,service,message\n"
            "2026-11-20T14:00:00Z,INFO,payments,Request received\n"
            "2026-11-20T14:01:00Z,ERROR,checkout,Order failed\n"
            "2026-11-20T14:02:00Z,ERROR,payments,Payment failed\n"
        )
        out_expected = (
            "Matching records: 3\n"
            "By level:\n"
            "  ERROR: 2\n"
            "  INFO: 1\n"
            "By service:\n"
            "  checkout: 1\n"
            "  payments: 2\n"
            "By message:\n"
            "  Order failed: 1\n"
            "  Payment failed: 1\n"
            "  Request received: 1\n"
        )
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.csv"
            file_path.write_text(csv_content, encoding="utf-8")
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path), "--format", "csv"])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 0)
            self.assertEqual(stdout_value, out_expected)
            self.assertEqual(stderr_value, "")

    def test_csv_both_filters(self):
        csv_content = (
            "timestamp,level,service,message\n"
            "2026-11-20T14:00:00Z,INFO,payments,Request received\n"
            "2026-11-20T14:01:00Z,ERROR,checkout,Order failed\n"
            "2026-11-20T14:02:00Z,ERROR,payments,Payment failed\n"
        )
        out_expected = (
            "Matching records: 1\n"
            "By level:\n"
            "  ERROR: 1\n"
            "By service:\n"
            "  payments: 1\n"
            "By message:\n"
            "  Payment failed: 1\n"
        )
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.csv"
            file_path.write_text(csv_content, encoding="utf-8")
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path), "--format", "csv", "--level", "ERROR", "--service", "payments"])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 0)
            self.assertEqual(stdout_value, out_expected)
            self.assertEqual(stderr_value, "")

    def test_csv_invalid_header(self):
        csv_content = "timestamp,level,service\n"
        out_expected = (
            "Matching records: 0\n"
            "By level:\n"
            "By service:\n"
            "By message:\n"
        )
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.csv"
            file_path.write_text(csv_content, encoding="utf-8")
            err_expected = f"{file_path}:1: Missing CSV column: message\n"
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path), "--format", "csv"])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 1)
            self.assertEqual(stdout_value, out_expected)
            self.assertEqual(stderr_value, err_expected)

    def test_csv_validation_error_continues(self):
        csv_content = (
            "timestamp,level,service,message\n"
            "2026-11-20T14:00:00Z,ERROR,payments,   \n"
            "2026-11-20T14:01:00Z,INFO,payments,Recovered\n"
        )
        out_expected = (
            "Matching records: 1\n"
            "By level:\n"
            "  INFO: 1\n"
            "By service:\n"
            "  payments: 1\n"
            "By message:\n"
            "  Recovered: 1\n"
        )
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.csv"
            file_path.write_text(csv_content, encoding="utf-8")
            err_expected = f"{file_path}:2: Field message must contain a non-whitespace character\n"
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path), "--format", "csv"])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 1)
            self.assertEqual(stdout_value, out_expected)
            self.assertEqual(stderr_value, err_expected)

    def test_explicit_jsonl_valid_file(self):
        content = (
            '{"timestamp":"2026-11-20T14:00:00Z","level":"INFO","service":"payments","message":"Request received"}\n'
            '{"timestamp":"2026-11-20T14:01:00Z","level":"ERROR","service":"checkout","message":"Order failed"}\n'
            '{"timestamp":"2026-11-20T14:02:00Z","level":"ERROR","service":"payments","message":"Payment failed"}\n'
        )
        out_expected = (
            "Matching records: 3\n"
            "By level:\n"
            "  ERROR: 2\n"
            "  INFO: 1\n"
            "By service:\n"
            "  checkout: 1\n"
            "  payments: 2\n"
            "By message:\n"
            "  Order failed: 1\n"
            "  Payment failed: 1\n"
            "  Request received: 1\n"
        )
        err_expected = ""
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "logs.jsonl"
            file_path.write_text(content, encoding="utf-8")
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream):
                with redirect_stderr(stderr_stream):
                    status = main([str(file_path), "--format", "jsonl"])
            stdout_value = stdout_stream.getvalue()
            stderr_value = stderr_stream.getvalue()
            self.assertEqual(status, 0)
            self.assertEqual(stdout_value, out_expected)
            self.assertEqual(stderr_value, err_expected)

    def test_import_rejects_level_filter(self):
        stderr_stream = StringIO()
        with redirect_stderr(stderr_stream):
            with patch("logtool.cli.run_import") as mock_writer:
                with self.assertRaises(SystemExit) as raised:
                    main(["unused.jsonl", "--import", "--level", "ERROR"])

            stderr_value = stderr_stream.getvalue()
            self.assertEqual(raised.exception.code, 2)  # argparse exits with code 2 on error
            self.assertEqual(
                stderr_value.splitlines()[-1].split(": error: ", 1)[1],
                "--import cannot be combined with --level or --service",
            )
            mock_writer.assert_not_called()

    def test_import_rejects_service_filter(self):
        stderr_stream = StringIO()
        with redirect_stderr(stderr_stream):
            with patch("logtool.cli.run_import") as mock_writer:
                with self.assertRaises(SystemExit) as raised:
                    main(["unused.jsonl", "--import", "--service", "payments"])

            stderr_value = stderr_stream.getvalue()
            self.assertEqual(raised.exception.code, 2)  # argparse exits with code 2 on error
            self.assertEqual(
                stderr_value.splitlines()[-1].split(": error: ", 1)[1],
                "--import cannot be combined with --level or --service",
            )
            mock_writer.assert_not_called()

    def test_import_rejects_empty_service_filter(self):
        stderr_stream = StringIO()
        with redirect_stderr(stderr_stream):
            with patch("logtool.cli.run_import") as mock_writer:
                with self.assertRaises(SystemExit) as raised:
                    main(["unused.jsonl", "--import", "--service", ""])

            stderr_value = stderr_stream.getvalue()
            self.assertEqual(raised.exception.code, 2)  # argparse exits with code 2 on error
            self.assertEqual(
                stderr_value.splitlines()[-1].split(": error: ", 1)[1],
                "--import cannot be combined with --level or --service",
            )
            mock_writer.assert_not_called()

    def test_import_dispatches_with_default_jsonl_format(self):
        stderr_stream = StringIO()
        with redirect_stderr(stderr_stream):
            with patch("logtool.cli.run_import") as mock_writer:
                mock_writer.return_value = 0
                status = main(["unused.jsonl", "--import"])

            stderr_value = stderr_stream.getvalue()
            self.assertEqual(stderr_value, "")
            self.assertEqual(status, 0)
            mock_writer.assert_called_once_with("unused.jsonl", "jsonl")

    def test_import_dispatches_with_csv_format_and_preserves_status(self):
        stderr_stream = StringIO()
        with redirect_stderr(stderr_stream):
            with patch("logtool.cli.run_import") as mock_writer:
                mock_writer.return_value = 1
                status = main(["unused.csv", "--import", "--format", "csv"])

            stderr_value = stderr_stream.getvalue()
            self.assertEqual(stderr_value, "")
            self.assertEqual(status, 1)
            mock_writer.assert_called_once_with("unused.csv", "csv")

    def test_missing_path(self):
        cases = []
        cases.append((
            "analysis without a path",
            [],
            "a file path is required for analysis or import"
        ))
        cases.append((
            "import without a path",
            ["--import"],
            "a file path is required for analysis or import"
        ))

        for label, argv, diagnosis in cases:
            with self.subTest(case=label):
                stream = StringIO()
                with redirect_stderr(stream):
                    with self.assertRaises(SystemExit) as caught:
                        main(argv)
                stream_value = stream.getvalue()
                self.assertEqual(caught.exception.code, 2)
                self.assertIn(diagnosis, stream_value)


class TestRunImport(unittest.TestCase):
    def test_import_commits_clean_file(self):
        fake_psycopg = ModuleType("psycopg")
        fake_psycopg.connect = MagicMock()
        fake_psycopg.Error = RuntimeError

        with patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            with patch("logtool.importer.import_file", return_value=(True, [])):
                stdout_stream = StringIO()
                stderr_stream = StringIO()
                with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                    status = run_import("unused.jsonl", "jsonl")
        self.assertEqual(status, 0)
        self.assertEqual(stdout_stream.getvalue(), "Import committed.\n")
        self.assertEqual(stderr_stream.getvalue(), "")

    def test_import_commits_with_skipped_rows(self):
        fake_psycopg = ModuleType("psycopg")
        fake_psycopg.connect = MagicMock()
        fake_psycopg.Error = RuntimeError

        with patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            with patch("logtool.importer.import_file", return_value=(True, [(2, "Invalid JSON")])):
                stdout_stream = StringIO()
                stderr_stream = StringIO()
                with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                    status = run_import("unused.jsonl", "jsonl")
        self.assertEqual(status, 1)
        self.assertEqual(stdout_stream.getvalue(), "Import committed with skipped rows.\n")
        self.assertEqual(stderr_stream.getvalue(), "unused.jsonl:2: Invalid JSON\n")

    def test_import_reports_duplicate_file(self):
        fake_psycopg = ModuleType("psycopg")
        fake_psycopg.connect = MagicMock()
        fake_psycopg.Error = RuntimeError

        with patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            with patch("logtool.importer.import_file", return_value=(False, [])):
                stdout_stream = StringIO()
                stderr_stream = StringIO()
                with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                    status = run_import("unused.jsonl", "jsonl")
        self.assertEqual(status, 0)
        self.assertEqual(stdout_stream.getvalue(), "File already imported.\n")
        self.assertEqual(stderr_stream.getvalue(), "")

    def test_import_reports_stopping_csv_error(self):
        fake_psycopg = ModuleType("psycopg")
        fake_psycopg.connect = MagicMock()
        fake_psycopg.Error = RuntimeError

        with patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            with patch("logtool.importer.import_file", return_value=(None, [(1, "Missing CSV column: message")])):
                stdout_stream = StringIO()
                stderr_stream = StringIO()
                with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                    status = run_import("unused.csv", "csv")
        self.assertEqual(status, 1)
        self.assertEqual(stdout_stream.getvalue(), "")
        self.assertEqual(stderr_stream.getvalue(), "unused.csv:1: Missing CSV column: message\n")

    def test_import_reports_database_failure_safely(self):
        fake_psycopg = ModuleType("psycopg")
        fake_psycopg.connect = MagicMock(side_effect=RuntimeError("synthetic private connection detail"))
        fake_psycopg.Error = RuntimeError

        stdout_stream = StringIO()
        stderr_stream = StringIO()

        with patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                status = run_import("unused.jsonl", "jsonl")
            self.assertEqual(status, 1)
            self.assertEqual(stdout_stream.getvalue(), "")
            self.assertEqual(stderr_stream.getvalue(), "PostgreSQL import failed.\n")
        fake_psycopg.connect.assert_called_once_with()

    def test_import_requires_psycopg(self):
        with patch.dict(sys.modules, {"psycopg": None}):
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                status = run_import("unused.jsonl", "jsonl")
            self.assertEqual(status, 1)
            self.assertEqual(stdout_stream.getvalue(), "")
            self.assertEqual(stderr_stream.getvalue(), "Psycopg is not installed. Import mode requires Psycopg\n")

    def test_import_reports_file_read_failure_safely(self):
        fake_psycopg = ModuleType("psycopg")
        fake_psycopg.connect = MagicMock()
        fake_psycopg.Error = RuntimeError

        with patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            with patch("logtool.importer.import_file", side_effect=OSError("synthetic private file detail")):
                stdout_stream = StringIO()
                stderr_stream = StringIO()
                with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                    status = run_import("unused.jsonl", "jsonl")
        self.assertEqual(status, 1)
        self.assertEqual(stdout_stream.getvalue(), "")
        self.assertEqual(stderr_stream.getvalue(), "Error importing unused.jsonl: could not read the file\n")

    def test_import_reports_invalid_utf8_safely(self):
        fake_psycopg = ModuleType("psycopg")
        fake_psycopg.connect = MagicMock()
        fake_psycopg.Error = RuntimeError

        with patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            with patch("logtool.importer.import_file", side_effect=UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")):
                stdout_stream = StringIO()
                stderr_stream = StringIO()
                with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                    status = run_import("unused.jsonl", "jsonl")
        self.assertEqual(status, 1)
        self.assertEqual(stdout_stream.getvalue(), "")
        self.assertEqual(stderr_stream.getvalue(), "Error importing unused.jsonl: file is not valid UTF-8\n")

    def test_import_reports_duplicate_file_with_skipped_rows(self):
        fake_psycopg = ModuleType("psycopg")
        fake_psycopg.connect = MagicMock()
        fake_psycopg.Error = RuntimeError

        with patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            with patch("logtool.importer.import_file", return_value=(False, [(2, "Invalid JSON")])):
                stdout_stream = StringIO()
                stderr_stream = StringIO()
                with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                    status = run_import("unused.jsonl", "jsonl")
        self.assertEqual(status, 1)
        self.assertEqual(stdout_stream.getvalue(), "File already imported.\n")
        self.assertEqual(stderr_stream.getvalue(), "unused.jsonl:2: Invalid JSON\n")


class TestRunReport(unittest.TestCase):
    def test_report_prints_service_counts(self):
        fake_psycopg = ModuleType("psycopg")
        fake_psycopg.connect = MagicMock()
        fake_psycopg.Error = RuntimeError
        with patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            with patch("logtool.db.count_events_by_service", return_value=[("api", 2), ("payments", 2)]) as mock_count:
                start = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
                end = datetime(2026, 12, 13, 13, 0, tzinfo=timezone.utc)
                stdout_stream = StringIO()
                stderr_stream = StringIO()
                out_expected = (
                    "Start: 2026-12-13T12:00:00+00:00 End: 2026-12-13T13:00:00+00:00\n"
                    "By service:\n"
                    "  api: 2\n"
                    "  payments: 2\n"
                )
                with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                    status = run_report(start, end)
                self.assertEqual(status, 0)
                mock_count.assert_called_once_with(fake_psycopg.connect.return_value.__enter__.return_value, start, end)
                self.assertEqual(stdout_stream.getvalue(), out_expected)
                self.assertEqual(stderr_stream.getvalue(), "")

    def test_report_prints_empty_window(self):
        fake_psycopg = ModuleType("psycopg")
        fake_psycopg.connect = MagicMock()
        fake_psycopg.Error = RuntimeError
        with patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            with patch("logtool.db.count_events_by_service", return_value=[]):
                start = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
                end = datetime(2026, 12, 13, 13, 0, tzinfo=timezone.utc)
                stdout_stream = StringIO()
                stderr_stream = StringIO()
                out_expected = (
                    "Start: 2026-12-13T12:00:00+00:00 End: 2026-12-13T13:00:00+00:00\n"
                    "No events in the requested window.\n"
                )
                with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                    status = run_report(start, end)
                self.assertEqual(status, 0)
                self.assertEqual(stdout_stream.getvalue(), out_expected)
                self.assertEqual(stderr_stream.getvalue(), "")

    def test_report_reports_database_failure_safely(self):
        fake_psycopg = ModuleType("psycopg")
        fake_psycopg.connect = MagicMock(side_effect=RuntimeError("internal database details"))
        fake_psycopg.Error = RuntimeError
        with patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            start = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
            end = datetime(2026, 12, 13, 13, 0, tzinfo=timezone.utc)
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                status = run_report(start, end)
            self.assertEqual(status, 1)
            self.assertEqual(stdout_stream.getvalue(), "")
            self.assertEqual(stderr_stream.getvalue(), "PostgreSQL report failed.\n")

    def test_report_requires_psycopg(self):
        with patch.dict(sys.modules, {"psycopg": None}):
            start = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
            end = datetime(2026, 12, 13, 13, 0, tzinfo=timezone.utc)
            stdout_stream = StringIO()
            stderr_stream = StringIO()
            with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                status = run_report(start, end)
            self.assertEqual(status, 1)
            self.assertEqual(stdout_stream.getvalue(), "")
            self.assertEqual(stderr_stream.getvalue(), "Psycopg is not installed. Report mode requires Psycopg\n")


class TestReportCLI(unittest.TestCase):
    def test_report_dispatches_with_utc_bounds(self):
        start_text = "2026-12-13T07:00:00-05:00"
        end_text = "2026-12-13T13:00:00Z"
        start = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
        end = datetime(2026, 12, 13, 13, 0, tzinfo=timezone.utc)
        with patch("logtool.cli.run_report", return_value=1) as mock_run_report:
            status = main(["--report", "--start", start_text, "--end", end_text])
            mock_run_report.assert_called_once_with(start, end)
            actual_start, actual_end = mock_run_report.call_args.args
        self.assertEqual(actual_start.tzinfo, timezone.utc)
        self.assertEqual(actual_end.tzinfo, timezone.utc)
        self.assertEqual(status, 1)


    def test_report_requires_both_bounds(self):
        cases = []
        cases.append(("missing end", ["--report", "--start", "2026-12-13T12:00:00Z"]))
        cases.append(("missing start", ["--report", "--end", "2026-12-13T13:00:00Z"]))

        for label, argv in cases:
            with self.subTest(case=label):
                stderr_stream = StringIO()
                with patch("logtool.cli.run_report") as mock_run_report:
                    with redirect_stderr(stderr_stream):
                        with self.assertRaises(SystemExit) as raised:
                            main(argv)
                self.assertEqual(raised.exception.code, 2)
                self.assertIn("--report requires --start and --end", stderr_stream.getvalue())
                mock_run_report.assert_not_called()


    def test_report_rejects_invalid_windows(self):
        cases = []
        cases.append((
            "malformed start",
            [
                "--report",
                "--start",
                "not-a-date",
                "--end",
                "2026-12-13T13:00:00Z"
            ],
            "--start and --end must be valid timestamps with Z or a UTC offset"
        ))
        cases.append((
            "start without offset",
            [
                "--report",
                "--start",
                "2026-12-13T12:00:00",
                "--end",
                "2026-12-13T13:00:00Z"
            ],
            "--start and --end must include a timezone"
        ))
        cases.append((
            "reversed window",
            [
                "--report",
                "--start",
                "2026-12-13T14:00:00Z",
                "--end",
                "2026-12-13T13:00:00Z"
            ],
            "--start must be before --end"
        ))
        cases.append((
            "equal instants",
            [
                "--report",
                "--start",
                "2026-12-13T07:00:00-05:00",
                "--end",
                "2026-12-13T12:00:00Z"
            ],
            "--start must be before --end"
        ))
        cases.append((
            "out of range",
            [
                "--report",
                "--start",
                "0001-01-01T00:00:00+01:00",
                "--end",
                "2026-12-13T12:00:00Z"
            ],
            "--start and --end must both be in range"
        ))

        for label, argv, diagnostic in cases:
            with self.subTest(case=label):
                stderr_stream = StringIO()
                with patch("logtool.cli.run_report") as mock_run_report:
                    with redirect_stderr(stderr_stream):
                        with self.assertRaises(SystemExit) as raised:
                            main(argv)
                self.assertEqual(raised.exception.code, 2)
                self.assertIn(diagnostic, stderr_stream.getvalue())
                mock_run_report.assert_not_called()

    def test_report_rejects_file_arguments_and_import(self):
        base_argv = [
            "--report",
            "--start", "2026-12-13T12:00:00Z",
            "--end", "2026-12-13T13:00:00Z",
        ]
        cases = []
        cases.append((
            "file path",
            base_argv + ["sample.jsonl"]
        ))
        cases.append((
            "explicit format",
            base_argv + ["--format", "jsonl"],
        ))
        cases.append((
            "level filter",
            base_argv + ["--level", "INFO"],
        ))
        cases.append((
            "empty service filter",
            base_argv + ["--service", ""],
        ))
        cases.append((
            "import mode",
            base_argv + ["--import"],
        ))

        for label, argv in cases:
            with self.subTest(case=label):
                stderr_stream = StringIO()
                with patch("logtool.cli.run_report") as mock_run_report:
                    with redirect_stderr(stderr_stream):
                        with self.assertRaises(SystemExit) as raised:
                            main(argv)
                self.assertEqual(raised.exception.code, 2)
                mock_run_report.assert_not_called()
                if label == "import mode":
                    self.assertIn("--import", stderr_stream.getvalue().splitlines()[-1])
                    self.assertIn("--report", stderr_stream.getvalue().splitlines()[-1])
                else:
                    self.assertIn("--report cannot be combined with a file path, --format, --level, or --service", stderr_stream.getvalue())

    def test_report_bounds_are_rejected_in_file_modes(self):
        cases = []
        cases.append((
            "analysis with --start", ["sample.jsonl", "--start", "2026-12-13T12:00:00Z"]
        ))
        cases.append((
            "import with --end", ["sample.jsonl", "--import", "--end", "2026-12-13T13:00:00Z"]
        ))

        for label, argv in cases:
            with self.subTest(case=label):
                stderr_stream = StringIO()
                with patch("logtool.cli.read_lines") as mock_read_lines, patch("logtool.cli.run_import") as mock_run_import:
                    with redirect_stderr(stderr_stream):
                        with self.assertRaises(SystemExit) as raised:
                            main(argv)
                self.assertEqual(raised.exception.code, 2)
                mock_run_import.assert_not_called()
                mock_read_lines.assert_not_called()
                self.assertIn("--start and --end can only be used with --report", stderr_stream.getvalue())


class TestCleanupCLI(unittest.TestCase):
    def test_cleanup_preview_dispatches_with_utc_cutoff(self):
        cases = [
            ["--cleanup", "--preview", "--before", "2026-12-01T07:00:00-05:00"],
            ["--cleanup", "--before", "2026-12-01T07:00:00-05:00", "--preview"],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                with patch("logtool.cli.run_cleanup", return_value=1) as mock_run_cleanup:
                    status = main(argv)
                self.assertEqual(status, 1)
                mock_run_cleanup.assert_called_once_with(
                    datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc),
                    apply=False
                )
                self.assertIs(timezone.utc, mock_run_cleanup.call_args.args[0].tzinfo)

    def test_cleanup_apply_dispatches_with_utc_cutoff(self):
        argv = ["--cleanup", "--apply", "--before", "2026-12-01T12:00:00Z"]
        with patch("logtool.cli.run_cleanup", return_value=1) as mock_run_cleanup:
            status = main(argv)
        self.assertEqual(status, 1)
        mock_run_cleanup.assert_called_once_with(
            datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc),
            apply=True
        )

    def test_cleanup_requires_exactly_one_action(self):
        cases = [
            (["--cleanup", "--before", "2026-12-01T12:00:00Z"],"--cleanup requires either --preview or --apply"),
            (["--cleanup", "--preview", "--apply", "--before", "2026-12-01T12:00:00Z"],"not allowed with argument"),
        ]
        for argv, diagnostic in cases:
            with patch("logtool.cli.run_cleanup", return_value=1) as mock_run_cleanup:
                with self.subTest(argv=argv):
                    stderr_stream = StringIO()
                    with redirect_stderr(stderr_stream):
                        with self.assertRaises(SystemExit) as raised:
                            main(argv)
                    self.assertEqual(raised.exception.code, 2)
                    self.assertIn(diagnostic, stderr_stream.getvalue())
                    mock_run_cleanup.assert_not_called()


    def test_cleanup_rejects_missing_or_invalid_cutoff(self):
        base_argv = ["--cleanup", "--preview",]
        cases = [
            (base_argv, "--cleanup requires --before value."),
            (base_argv + ["--before", "invalid"], "--before must be a valid timestamp with Z or a UTC offset"),
            (base_argv + ["--before", "2026-12-01T12:00:00"], "--before must include a timezone"),
        ]
        for argv, diagnostic in cases:
            with patch("logtool.cli.run_cleanup", return_value=1) as mock_run_cleanup:
                with self.subTest(argv=argv):
                    stderr_stream = StringIO()
                    with redirect_stderr(stderr_stream):
                        with self.assertRaises(SystemExit) as raised:
                            main(argv)
                    self.assertEqual(raised.exception.code, 2)
                    self.assertIn(diagnostic, stderr_stream.getvalue())
                    mock_run_cleanup.assert_not_called()

    def test_cleanup_rejects_incompatible_arguments(self):
        base_argv = ["--cleanup", "--preview", "--before", "2026-12-01T12:00:00Z",]
        cases = [
            (base_argv + ["sample.jsonl"], "--cleanup cannot be combined with a file path, --format, --level, --service, --start, or --end."),
            (base_argv + ["--format", "jsonl"], "--cleanup cannot be combined with a file path, --format, --level, --service, --start, or --end."),
            (base_argv + ["--level", "INFO"], "--cleanup cannot be combined with a file path, --format, --level, --service, --start, or --end."),
            (base_argv + ["--service", "api"], "--cleanup cannot be combined with a file path, --format, --level, --service, --start, or --end."),
            (base_argv + ["--start", "2026-12-01T10:00:00Z"], "--cleanup cannot be combined with a file path, --format, --level, --service, --start, or --end."),
            (base_argv + ["--end", "2026-12-01T11:00:00Z"], "--cleanup cannot be combined with a file path, --format, --level, --service, --start, or --end."),

            (base_argv + ["--import"], "not allowed with argument"),
            (base_argv + ["--report"], "not allowed with argument"),

            (["sample.jsonl", "--preview"], "--preview, --apply, and --before can only be used with --cleanup"),
            (["sample.jsonl", "--apply"], "--preview, --apply, and --before can only be used with --cleanup"),
            (["sample.jsonl", "--before", "2026-12-01T12:00:00Z"], "--preview, --apply, and --before can only be used with --cleanup")

        ]
        for argv, diagnostic in cases:
            with patch("logtool.cli.run_cleanup", return_value=1) as mock_run_cleanup:
                with self.subTest(argv=argv):
                    stderr_stream = StringIO()
                    with redirect_stderr(stderr_stream):
                        with self.assertRaises(SystemExit) as raised:
                            main(argv)
                    self.assertEqual(raised.exception.code, 2)
                    self.assertIn(diagnostic, stderr_stream.getvalue())
                    mock_run_cleanup.assert_not_called()



class TestRunCleanup(unittest.TestCase):
    def test_cleanup_preview_counts_without_deleting(self):
        fake_psycopg = ModuleType("psycopg")
        fake_psycopg.connect = MagicMock()
        connection = fake_psycopg.connect.return_value.__enter__.return_value
        fake_psycopg.Error = RuntimeError

        with patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            with patch("logtool.db.count_events_before", return_value=3) as mock_count:
                with patch("logtool.db.delete_events_before", return_value=1) as mock_delete:
                    stdout_stream = StringIO()
                    stderr_stream = StringIO()
                    with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                        cutoff = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
                        status = run_cleanup(cutoff, apply=False)
                    self.assertEqual(status, 0)
                    mock_count.assert_called_once_with(connection, cutoff)
                    mock_delete.assert_not_called()
                    self.assertEqual(stdout_stream.getvalue(), "Events that would be deleted: 3\nCutoff (UTC): 2026-12-01T12:00:00+00:00\n")
                    self.assertEqual(stderr_stream.getvalue(), "")

    def test_cleanup_apply_deletes_without_counting(self):
        fake_psycopg = ModuleType("psycopg")
        fake_psycopg.connect = MagicMock()
        connection = fake_psycopg.connect.return_value.__enter__.return_value
        fake_psycopg.Error = RuntimeError

        with patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            with patch("logtool.db.count_events_before", return_value=3) as mock_count:
                with patch("logtool.db.delete_events_before", return_value=0) as mock_delete:
                    stdout_stream = StringIO()
                    stderr_stream = StringIO()
                    with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                        cutoff = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
                        status = run_cleanup(cutoff, apply=True)
                    self.assertEqual(status, 0)
                    mock_count.assert_not_called()
                    mock_delete.assert_called_once_with(connection, cutoff)
                    self.assertEqual(stdout_stream.getvalue(), "Events deleted: 0\nCutoff (UTC): 2026-12-01T12:00:00+00:00\n")
                    self.assertEqual(stderr_stream.getvalue(), "")

    def test_cleanup_reports_failures_safely(self):
        fake_psycopg = ModuleType("psycopg")
        fake_psycopg.connect = MagicMock(side_effect=RuntimeError("synthetic internal detail"))
        fake_psycopg.Error = RuntimeError

        cases = [
            ("missing driver", None, "Psycopg is not installed. Cleanup mode requires Psycopg\n"),
            ("connection failure", fake_psycopg, "PostgreSQL cleanup failed.\n"),
        ]
        for label, module, expected_error in cases:
            with self.subTest(label=label):
                with patch.dict(sys.modules, {"psycopg": module}):
                    stdout_stream = StringIO()
                    stderr_stream = StringIO()
                    with redirect_stdout(stdout_stream), redirect_stderr(stderr_stream):
                        cutoff = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
                        status = run_cleanup(cutoff, apply=True)
                    self.assertEqual(status, 1)
                    self.assertEqual(stderr_stream.getvalue(), expected_error)
                    self.assertEqual(stdout_stream.getvalue(), "")
