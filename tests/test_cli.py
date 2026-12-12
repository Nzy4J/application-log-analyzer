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

from logtool.cli import main, build_parser, run_import

class TestBuildParser(unittest.TestCase):
    def test_path_only(self):
        parser = build_parser()
        args = parser.parse_args(["examples/mixed.jsonl"])
        self.assertEqual(args.path, "examples/mixed.jsonl")
        self.assertIsNone(args.level)
        self.assertIsNone(args.service)
        self.assertEqual(args.format, "jsonl")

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

    def test_missing_path(self):
        parser = build_parser()
        stream = StringIO()
        with redirect_stderr(stream):
            with self.assertRaises(SystemExit) as caught:
                parser.parse_args([])
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("the following arguments are required: path", stream.getvalue())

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
        self.assertIn("Analyze application logs or import them into PostgreSQL.", stdout_value)
        self.assertIn("--level", stdout_value)
        self.assertIn("--service", stdout_value)
        self.assertIn("path", stdout_value)
        self.assertEqual(stderr_value, "")
        self.assertIn("--format", stdout_value)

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
