"""Test CSV headers, record validation, diagnostics, and source line numbers."""

import tempfile
import unittest
from pathlib import Path

from logtool.csv_parser import read_csv, read_csv_with_status


class TestReadCsv(unittest.TestCase):
    def test_valid_record(self):
        csv_content = "timestamp,level,service,message\n2026-11-20T14:00:00Z,ERROR,payments,Payment failed\n"
        expected_records = [
            (
                2,
                {
                    "timestamp": "2026-11-20T14:00:00Z",
                    "level": "ERROR",
                    "service": "payments",
                    "message": "Payment failed",
                },
            )
        ]
        expected_errors = []
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "valid.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_reordered_columns(self):
        csv_content = "message,service,level,timestamp\nPayment failed,payments,ERROR,2026-11-20T14:00:00Z\n"
        expected_records = [
            (
                2,
                {
                    "timestamp": "2026-11-20T14:00:00Z",
                    "level": "ERROR",
                    "service": "payments",
                    "message": "Payment failed",
                },
            )
        ]
        expected_errors = []
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reordered.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_extra_column(self):
        csv_content = "timestamp,level,service,message,request_id\n2026-11-20T14:00:00Z,ERROR,payments,Payment failed,req-001\n"
        expected_records = [
            (
                2,
                {
                    "timestamp": "2026-11-20T14:00:00Z",
                    "level": "ERROR",
                    "service": "payments",
                    "message": "Payment failed",
                    "request_id": "req-001",
                },
            )
        ]
        expected_errors = []
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "extra.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_empty_file(self):
        csv_content = ""
        expected_records = []
        expected_errors = [(1, "Missing CSV header")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_header_only(self):
        csv_content = "timestamp,level,service,message\n"
        expected_records = []
        expected_errors = []
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "header_only.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_blank_lines_preserve_line_numbers(self):
        csv_content = (
            "\n"
            "\n"
            "timestamp,level,service,message\n"
            "\n"
            "2026-11-20T14:00:00Z,ERROR,payments,Payment failed\n"
        )
        expected_records = [
            (
                5,
                {
                    "timestamp": "2026-11-20T14:00:00Z",
                    "level": "ERROR",
                    "service": "payments",
                    "message": "Payment failed",
                },
            )
        ]
        expected_errors = []
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "blank_lines.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_multiline_message_preserves_line_numbers(self):
        csv_content = (
            "timestamp,level,service,message\n"
            '2026-11-20T14:00:00Z,ERROR,payments,"Payment failed\n'
            'Retry scheduled"\n'
            "2026-11-20T14:01:00Z,INFO,payments,Recovered\n"
        )
        expected_records = [
            (
                2,
                {
                    "timestamp": "2026-11-20T14:00:00Z",
                    "level": "ERROR",
                    "service": "payments",
                    "message": "Payment failed\nRetry scheduled",
                },
            ),
            (
                4,
                {
                    "timestamp": "2026-11-20T14:01:00Z",
                    "level": "INFO",
                    "service": "payments",
                    "message": "Recovered",
                },
            ),
        ]
        expected_errors = []
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "multiline_message.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_duplicate_header(self):
        csv_content = "timestamp,level,service,message,message\n"
        expected_records = []
        expected_errors = [(1, "CSV header contains duplicate column names")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "duplicate_header.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_invalid_csv_header(self):
        csv_content = (
            "\n"
            '"timestamp,level,service,message\n'
        )
        expected_records = []
        expected_errors = [(2, "Invalid CSV:")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid_csv_header.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(len(errors), len(expected_errors))
            self.assertEqual(errors[0][0], expected_errors[0][0])
            self.assertTrue(errors[0][1].startswith(expected_errors[0][1]))

    def test_invalid_csv_retains_previous_records(self):
        csv_content = (
            "timestamp,level,service,message\n"
            "2026-11-20T14:00:00Z,ERROR,payments,Payment failed\n"
            "\n"
            '2026-11-20T14:01:00Z,ERROR,payments,"Unclosed message\n'
        )
        expected_records = [
            (
                2,
                {
                    "timestamp": "2026-11-20T14:00:00Z",
                    "level": "ERROR",
                    "service": "payments",
                    "message": "Payment failed",
                },
            )
        ]
        expected_errors = [(4, "Invalid CSV:")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid_csv_retains_previous_records.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(len(errors), len(expected_errors))
            self.assertEqual(errors[0][0], expected_errors[0][0])
            self.assertTrue(errors[0][1].startswith(expected_errors[0][1]))

    def test_empty_header_name(self):
        csv_content = "timestamp,level,service,message,   \n"
        expected_records = []
        expected_errors = [(1, "CSV header contains an empty column name")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty_header_name.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_missing_required_column(self):
        csv_content = "timestamp,level,service\n"
        expected_records = []
        expected_errors = [(1, "Missing CSV column: message")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing_required_column.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_header_names_are_exact(self):
        csv_content = "timestamp,Level,service,message\n"
        expected_records = []
        expected_errors = [(1, "Missing CSV column: level")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "header_names_are_exact.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_field_count_errors_continue(self):
        csv_content = (
            "timestamp,level,service,message\n"
            "2026-11-20T14:00:00Z,ERROR,payments\n"
            "2026-11-20T14:01:00Z,ERROR,payments,Payment failed,extra\n"
            "2026-11-20T14:02:00Z,INFO,payments,Recovered\n"
        )
        expected_records = [(4, {'timestamp': '2026-11-20T14:02:00Z', 'level': 'INFO', 'service': 'payments', 'message': 'Recovered'})]
        expected_errors = [
            (2, "CSV row has 3 fields; expected 4"),
            (3, "CSV row has 5 fields; expected 4")
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "field_count_errors_continue.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_validation_error_continues(self):
        csv_content = (
            "timestamp,level,service,message\n"
            "2026-11-20T14:00:00Z,ERROR,payments,   \n"
            "2026-11-20T14:01:00Z,INFO,payments,Recovered\n"
        )
        expected_records = [(3, {'timestamp': '2026-11-20T14:01:00Z', 'level': 'INFO', 'service': 'payments', 'message': 'Recovered'})]
        expected_errors = [
            (2, "Field message must contain a non-whitespace character")
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "validation_error_continues.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_quoted_comma(self):
        csv_content = (
            "timestamp,level,service,message\n"
            '2026-11-20T14:00:00Z,ERROR,payments,"Payment failed, retry scheduled"\n'
        )
        expected_records = [(2, {'timestamp': '2026-11-20T14:00:00Z', 'level': 'ERROR', 'service': 'payments', 'message': 'Payment failed, retry scheduled'})]
        expected_errors = []
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "quoted_comma.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_escaped_quotes(self):
        csv_content = (
            "timestamp,level,service,message\n"
            '2026-11-20T14:00:00Z,ERROR,payments,"Provider said ""retry"""\n'
        )
        expected_records = [(2, {'timestamp': '2026-11-20T14:00:00Z', 'level': 'ERROR', 'service': 'payments', 'message': 'Provider said "retry"'})]
        expected_errors = []
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "escaped_quotes.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_whitespace_preserved(self):
        csv_content = (
            "timestamp,level,service,message\n"
            "2026-11-20T14:00:00Z,ERROR, payments , Payment failed \n"
        )
        expected_records = [(2, {'timestamp': '2026-11-20T14:00:00Z', 'level': 'ERROR', 'service': ' payments ', 'message': ' Payment failed '})]
        expected_errors = []
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "whitespace_preserved.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors = read_csv(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "non_existent_file.csv"
            with self.assertRaises(FileNotFoundError):
                read_csv(path)

    def test_invalid_utf8(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid_utf8.csv"
            path.write_bytes(b"\xff")
            with self.assertRaises(UnicodeDecodeError):
                read_csv(path)

    def test_csv_read_status_successful_completion(self):
        csv_content = (
            "timestamp,level,service,message\n"
            "2026-12-04T14:00:00Z,INFO,payments,Payment received\n"
        )
        expected_records = [
            (
                2,
                {
                    "timestamp": "2026-12-04T14:00:00Z",
                    "level": "INFO",
                    "service": "payments",
                    "message": "Payment received",
                },
            ),
        ]
        expected_errors = []
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "successful_completion.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors, read_failed = read_csv_with_status(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)
            self.assertFalse(read_failed)

    def test_csv_read_status_recovers_after_wrong_field_count(self):
        csv_content = (
            "timestamp,level,service,message\n"
            "2026-12-04T14:00:00Z,ERROR,payments\n"
            "2026-12-04T14:01:00Z,INFO,payments,Payment received\n"
        )
        expected_records = [
            (
                3,
                {
                    "timestamp": "2026-12-04T14:01:00Z",
                    "level": "INFO",
                    "service": "payments",
                    "message": "Payment received",
                },
            ),
        ]
        expected_errors = [
            (2, "CSV row has 3 fields; expected 4"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "wrong_field_count.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors, read_failed = read_csv_with_status(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)
            self.assertFalse(read_failed)

    def test_csv_read_status_fails_on_invalid_header(self):
        csv_content = (
            "timestamp,level,service\n"
            "2026-12-04T14:00:00Z,INFO,payments\n"
        )
        expected_records = []
        expected_errors = [(1, "Missing CSV column: message")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid_header.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors, read_failed = read_csv_with_status(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)
            self.assertTrue(read_failed)

    def test_csv_read_status_fails_on_parser_error(self):
        csv_content = (
            "timestamp,level,service,message\n"
            "2026-12-04T14:00:00Z,INFO,payments,Payment received\n"
            '2026-12-04T14:01:00Z,ERROR,payments,"Unclosed message\n'
        )
        expected_records = [
            (
                2,
                {
                    "timestamp": "2026-12-04T14:00:00Z",
                    "level": "INFO",
                    "service": "payments",
                    "message": "Payment received",
                },
            ),
        ]
        expected_errors = [(3, "Invalid CSV:")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "parser_error.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors, read_failed = read_csv_with_status(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(len(errors), len(expected_errors))
            self.assertEqual(errors[0][0], expected_errors[0][0])
            self.assertTrue(errors[0][1].startswith(expected_errors[0][1]))
            self.assertTrue(read_failed)

    def test_csv_read_status_fails_on_missing_header(self):
        csv_content = ""
        expected_records = []
        expected_errors = [(1, "Missing CSV header")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing_header.csv"
            path.write_text(csv_content, encoding="utf-8")
            records, errors, read_failed = read_csv_with_status(path)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)
            self.assertTrue(read_failed)

    def test_read_csv_with_status_safe_diagnostics_continue_after_invalid_level(self):
        csv_header = "timestamp,level,service,message\n"
        valid_csv_row = "2026-12-06T12:00:00Z,INFO,payments,Started\n"
        invalid_level_csv = (
            csv_header + valid_csv_row.replace(",INFO,", ",PRIVATE_LEVEL,") + valid_csv_row
        )
        expected_records = [(3, {"timestamp": "2026-12-06T12:00:00Z", "level": "INFO", "service": "payments", "message": "Started"})]
        expected_errors = [(2, "Field level must be one of ('DEBUG', 'INFO', 'WARN', 'ERROR', 'CRITICAL')")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid_level.csv"
            path.write_text(invalid_level_csv, encoding="utf-8")
            records, errors, read_failed = read_csv_with_status(path, safe_diagnostics=True)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)
            self.assertFalse(read_failed)

    def test_read_csv_with_status_safe_diagnostics_omit_parser_details(self):
        csv_header = "timestamp,level,service,message\n"
        valid_csv_row = "2026-12-06T12:00:00Z,INFO,payments,Started\n"
        malformed_header_csv = 'timestamp,level,service,"PRIVATE_HEADER\n'
        malformed_row_csv = (
            csv_header + valid_csv_row + '2026-12-06T12:01:00Z,INFO,payments,"PRIVATE_ROW\n'
        )
        expected_records = [(2, {"timestamp": "2026-12-06T12:00:00Z", "level": "INFO", "service": "payments", "message": "Started"})]
        expected_errors = [(3, "Invalid CSV")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "malformed.csv"
            path.write_text(malformed_row_csv, encoding="utf-8")
            records, errors, read_failed = read_csv_with_status(path, safe_diagnostics=True)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)
            self.assertTrue(read_failed)
        expected_records = []
        expected_errors = [(1, "Invalid CSV")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "malformed_header.csv"
            path.write_text(malformed_header_csv, encoding="utf-8")
            records, errors, read_failed = read_csv_with_status(path, safe_diagnostics=True)
            self.assertEqual(records, expected_records)
            self.assertEqual(errors, expected_errors)
            self.assertTrue(read_failed)
