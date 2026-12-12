"""Test how file imports prepare events and call the database writer."""

import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
from datetime import datetime

from logtool.importer import import_file


class TestImportFile(unittest.TestCase):
    def test_import_file_passes_digest_and_reporting_fields(self):
        valid_jsonl = (
            '{"timestamp":"2026-12-09T10:00:00+02:00","level":"INFO",'
            '"service":"payments","message":"Synthetic checkout completed"}\r\n'
        )
        file_bytes = valid_jsonl.encode("utf-8")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sample.jsonl"
            path.write_bytes(file_bytes)
            connection = object()
            with patch("logtool.importer.write_import", return_value=True) as mock_writer:
                imported, errors = import_file(connection, path, "jsonl")
                self.assertTrue(imported)
                self.assertEqual(errors, [])
                expected_digest = sha256(file_bytes).digest()
                expected_timestamp = datetime.fromisoformat("2026-12-09T10:00:00+02:00")
                expected_events = [(expected_timestamp, "INFO", "payments")]
                mock_writer.assert_called_once_with(connection, expected_digest, expected_events)


    def test_import_file_returns_false_for_repeated_digest(self):
        valid_jsonl = (
            '{"timestamp":"2026-12-09T10:00:00+02:00","level":"INFO",'
            '"service":"payments","message":"Synthetic checkout completed"}\r\n'
        )
        file_bytes = valid_jsonl.encode("utf-8")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sample.jsonl"
            path.write_bytes(file_bytes)
            connection = object()
            with patch("logtool.importer.write_import", return_value=False):
                imported, errors = import_file(connection, path, "jsonl")
                self.assertFalse(imported)
                self.assertEqual(errors, [])

    def test_import_file_skips_invalid_csv_row_with_safe_diagnostic(self):
        recoverable_csv = (
            "timestamp,level,service,message\n"
            "2026-12-09T08:00:00Z,INVALID_MARKER,payments,Rejected sample\n"
            "2026-12-09T08:01:00Z,INFO,payments,Accepted sample\n"
        )
        file_bytes = recoverable_csv.encode("utf-8")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"
            path.write_bytes(file_bytes)
            connection = object()
            with patch("logtool.importer.write_import", return_value=True) as mock_writer:
                imported, errors = import_file(connection, path, "csv")
                expected_errors = [(2, "Field level must be one of ('DEBUG', 'INFO', 'WARN', 'ERROR', 'CRITICAL')")]
                self.assertTrue(imported)
                self.assertEqual(errors, expected_errors)
                expected_digest = sha256(file_bytes).digest()
                expected_events = [
                    (datetime.fromisoformat("2026-12-09T08:01:00+00:00"), "INFO", "payments")
                ]
                mock_writer.assert_called_once_with(connection, expected_digest, expected_events)

    def test_import_file_does_not_write_after_stopping_csv_error(self):
        stopping_csv = (
            "timestamp,level,service,message\n"
            "2026-12-09T08:00:00Z,INFO,payments,Accepted sample\n"
            '2026-12-09T08:01:00Z,INFO,payments,"Unclosed message\n'
        )
        file_bytes = stopping_csv.encode("utf-8")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"
            path.write_bytes(file_bytes)
            connection = object()
            with patch("logtool.importer.write_import") as mock_writer:
                imported, errors = import_file(connection, path, "csv")
                expected_errors = [(3, 'Invalid CSV')]
                self.assertIsNone(imported)
                self.assertEqual(errors, expected_errors)
                mock_writer.assert_not_called()

    def test_import_file_does_not_write_after_invalid_utf8(self):
        invalid_utf8 = b"\xff\n"
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sample.jsonl"
            path.write_bytes(invalid_utf8)
            connection = object()
            with patch("logtool.importer.write_import") as mock_writer:
                with self.assertRaises(UnicodeDecodeError):
                    import_file(connection, path, "jsonl")
                mock_writer.assert_not_called()

    def test_import_file_rejects_unsupported_format_before_reading(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "missing.jsonl"
            connection = object()
            with patch("logtool.importer.write_import") as mock_writer:
                with self.assertRaises(ValueError):
                    import_file(connection, path, "xml")
                mock_writer.assert_not_called()

    def test_import_file_propagates_missing_file_without_writing(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "missing.jsonl"
            connection = object()
            with patch("logtool.importer.write_import") as mock_writer:
                with self.assertRaises(FileNotFoundError):
                    import_file(connection, path, "jsonl")
                mock_writer.assert_not_called()

    def test_import_file_writes_zero_events_for_empty_jsonl(self):
        empty_jsonl = ""
        file_bytes = empty_jsonl.encode("utf-8")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "empty.jsonl"
            path.write_bytes(file_bytes)
            connection = object()
            with patch("logtool.importer.write_import", return_value=True) as mock_writer:
                imported, errors = import_file(connection, path, "jsonl")
                expected_digest = sha256(file_bytes).digest()
                expected_events = []
                self.assertTrue(imported)
                self.assertEqual(errors, [])
                mock_writer.assert_called_once_with(connection, expected_digest, expected_events)

    def test_import_file_writes_zero_events_for_header_only_csv(self):
        header_only_csv = "timestamp,level,service,message\n"
        file_bytes = header_only_csv.encode("utf-8")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "header_only.csv"
            path.write_bytes(file_bytes)
            connection = object()
            with patch("logtool.importer.write_import") as mock_writer:
                imported, errors = import_file(connection, path, "csv")
                expected_digest = sha256(file_bytes).digest()
                expected_events = []
                self.assertTrue(imported)
                self.assertEqual(errors, [])
                mock_writer.assert_called_once_with(connection, expected_digest, expected_events)
