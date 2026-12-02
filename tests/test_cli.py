"""Test command-line arguments, summaries, diagnostics, and exit statuses."""

import unittest

from logtool.cli import build_parser
from logtool.cli import main
from io import StringIO
from contextlib import redirect_stderr
from contextlib import redirect_stdout
from tempfile import TemporaryDirectory
from pathlib import Path


class TestBuildParser(unittest.TestCase):
    def test_path_only(self):
        parser = build_parser()
        args = parser.parse_args(["examples/mixed.jsonl"])
        self.assertEqual(args.path, "examples/mixed.jsonl")
        self.assertIsNone(args.level)
        self.assertIsNone(args.service)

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
        self.assertIn("Analyze application logs.", stdout_value)
        self.assertIn("--level", stdout_value)
        self.assertIn("--service", stdout_value)
        self.assertIn("path", stdout_value)
        self.assertEqual(stderr_value, "")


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
