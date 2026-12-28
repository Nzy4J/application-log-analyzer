"""Integration tests for writing log imports to PostgreSQL."""

import unittest
import os
import secrets
import threading

from logtool import db
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

class TestWriteImport(unittest.TestCase):
    def setUp(self):
        """Open a test database connection or skip if the password is unset."""
        self.connection = self.connect_to_test_database()
        self.addCleanup(self.connection.close)
        self.file_digest = secrets.token_bytes(32)
        self.addCleanup(self.delete_test_import)

    def delete_test_import(self):
        """Delete the import for this test's digest and its event rows."""
        with self.connection.transaction():
            self.connection.execute(
                "DELETE FROM events "
                "WHERE import_id = ("
                "    SELECT import_id FROM imports WHERE file_digest = %s"
                ")",
                (self.file_digest,)
            )
            self.connection.execute(
                "DELETE FROM imports WHERE file_digest = %s",
                (self.file_digest,)
            )

    def connect_to_test_database(self):
        """Open a connection to the local PostgreSQL integration test database."""
        password = os.environ.get("LOGTOOL_TEST_PASSWORD")
        if not password:
            self.skipTest("Set LOGTOOL_TEST_PASSWORD to run PostgreSQL integration tests")
        import psycopg
        return psycopg.connect(
            host="127.0.0.1",
            port=5432,
            user="logtool_test",
            dbname="logtool_test",
            password=password,
        )

    def read_stored_events(self):
        """Return the committed reporting rows for this test's digest, ordered by timestamp."""
        with self.connect_to_test_database() as reader:
            cursor = reader.execute(
                "SELECT events.timestamp, events.level, events.service "
                "FROM events "
                "JOIN imports ON imports.import_id = events.import_id "
                "WHERE imports.file_digest = %s "
                "ORDER BY events.timestamp",
                (self.file_digest,)
            )
            return cursor.fetchall()

    def test_write_import_saves_digest_and_events(self):
        events = [
            (datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc), "INFO", "api"),
            (datetime(2026, 1, 1, 12, 1, tzinfo=timezone.utc), "ERROR", "payments"),
        ]
        write_result =db.write_import(self.connection, self.file_digest, events)
        self.assertTrue(write_result)

        fetched_events = self.read_stored_events()
        self.assertEqual(fetched_events, events)

    def test_write_import_skips_existing_digest(self):
        events = [
            (datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc), "INFO", "api"),
            (datetime(2026, 1, 1, 12, 1, tzinfo=timezone.utc), "ERROR", "payments"),
        ]
        write_result = db.write_import(self.connection, self.file_digest, [events[0]])
        self.assertTrue(write_result)

        write_result_again = db.write_import(self.connection, self.file_digest, [events[1]])
        self.assertFalse(write_result_again)

        fetched_events = self.read_stored_events()
        self.assertEqual(fetched_events, [events[0]])

    def test_write_import_preserves_identical_events(self):
        events = [
            (datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc), "INFO", "api"),
            (datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc), "INFO", "api"),
        ]
        write_result = db.write_import(self.connection, self.file_digest, events)
        self.assertTrue(write_result)

        fetched_events = self.read_stored_events()
        self.assertEqual(fetched_events, events)

    def test_write_import_rolls_back_when_event_insert_fails(self):
        events = [
            (datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc), "INFO", "api"),
            (datetime(2026, 1, 1, 12, 1, tzinfo=timezone.utc), "WARNING", "payments"),
        ]
        from psycopg.errors import CheckViolation
        with self.assertRaises(CheckViolation):
            db.write_import(self.connection, self.file_digest, events)

        fetched_events = self.read_stored_events()
        self.assertEqual(fetched_events, [])
        with self.connect_to_test_database() as reader:
            cursor = reader.execute(
                "SELECT import_id FROM imports WHERE file_digest = %s",
                (self.file_digest,)
            )
            import_row = cursor.fetchone()
            self.assertIsNone(import_row)

    def test_write_import_concurrent_calls_store_digest_once(self):
        digest_inserted = threading.Event()
        allow_first_to_finish = threading.Event()
        first_event = (datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc), "INFO", "api")

        def paused_events():
            """Yield an event after the test releases the first transaction."""
            digest_inserted.set()
            if not allow_first_to_finish.wait(timeout=10):
                raise TimeoutError("The test did not release the first writer")
            yield first_event

        second_connection = self.connect_to_test_database()
        self.addCleanup(second_connection.close)
        first_pid = self.connection.info.backend_pid
        second_pid = second_connection.info.backend_pid
        with ThreadPoolExecutor(max_workers=2) as executor:
            first_write = executor.submit(db.write_import, self.connection, self.file_digest, paused_events())
            try:
                self.assertTrue(digest_inserted.wait(timeout=5))
                second_write = executor.submit(db.write_import, second_connection, self.file_digest, [first_event])
                with self.connect_to_test_database() as observer:
                    deadline = monotonic() + 5
                    while monotonic() < deadline:
                        row = observer.execute(
                            "SELECT pg_blocking_pids(%s)", (second_pid,)
                        ).fetchone()
                        if first_pid in row[0]:
                            break
                        sleep(0.05)
                    else:
                        self.fail("The second writer never waited on the first writer")
            finally:
                allow_first_to_finish.set()
            self.assertTrue(first_write.result(timeout=5))
            self.assertFalse(second_write.result(timeout=5))
        self.assertEqual(self.read_stored_events(), [first_event])

    def test_count_events_by_service_respects_window_and_order(self):
        with self.connection.transaction():
            cursor = self.connection.execute(
                "CREATE TEMP TABLE events (timestamp timestamptz, service text) ON COMMIT DROP"
            )
            inserts = [
                (datetime(2026, 12, 13, 11, 59, 59, tzinfo=timezone.utc), 'before-window'),
                (datetime(2026, 12, 13, 12, 0, 0, tzinfo=timezone.utc), 'payments'),
                (datetime(2026, 12, 13, 7, 15, 0, tzinfo=timezone(timedelta(hours=-5))), 'payments'),
                (datetime(2026, 12, 13, 12, 30, 0, tzinfo=timezone.utc), 'api'),
                (datetime(2026, 12, 13, 12, 30, 0, tzinfo=timezone.utc), 'api'),
                (datetime(2026, 12, 13, 13, 0, 0, tzinfo=timezone.utc), 'worker')
            ]
            cursor.executemany(
                "INSERT INTO events (timestamp, service) VALUES (%s, %s)",
                inserts
            )
            result = db.count_events_by_service(self.connection, datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc), datetime(2026, 12, 13, 13, 0, tzinfo=timezone.utc))
            self.assertEqual(result, [('api', 2), ('payments', 2)])
            new_window_result = db.count_events_by_service(self.connection, datetime(2026, 12, 13, 14, 0, tzinfo=timezone.utc), datetime(2026, 12, 13, 15, 0, tzinfo=timezone.utc))
            self.assertEqual(new_window_result, [])

    def test_count_events_before_excludes_cutoff_and_leaves_rows(self):
        cutoff = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
        rows = [
            (cutoff - timedelta(seconds=1),),
            (cutoff,),
            (cutoff + timedelta(seconds=1),),
        ]
        with self.connection.transaction():
            with self.connection.execute(
                "CREATE TEMP TABLE events (timestamp timestamptz NOT NULL) ON COMMIT DROP"
            ) as cursor:
                cursor.executemany(
                    "INSERT INTO events (timestamp) VALUES (%s)",
                    rows
                )
            count = db.count_events_before(self.connection, cutoff)
            self.assertEqual(count, 1)

            with self.connection.execute(
                "SELECT timestamp FROM events ORDER BY timestamp"
            ) as cursor:
                remaining_timestamps = cursor.fetchall()
            self.assertEqual(remaining_timestamps, rows)

    def test_count_events_before_returns_zero_when_no_rows_match(self):
        cutoff = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
        with self.connection.transaction():
            with self.connection.execute(
                "CREATE TEMP TABLE events (timestamp timestamptz NOT NULL) ON COMMIT DROP"
            ) as cursor:
                cursor.execute(
                    "INSERT INTO events (timestamp) VALUES (%s)",
                    (cutoff,)
                )
            count = db.count_events_before(self.connection, cutoff)
            self.assertEqual(count, 0)

    def test_delete_events_before_preserves_cutoff_and_later_rows(self):
        cutoff = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
        rows = [
            (cutoff - timedelta(seconds=1),),
            (cutoff.astimezone(timezone(timedelta(hours=-5))),),
            (cutoff + timedelta(seconds=1),),
        ]
        with self.connection.transaction():
            with self.connection.execute(
                "CREATE TEMP TABLE events (timestamp timestamptz NOT NULL) ON COMMIT DROP"
            ) as cursor:
                cursor.executemany(
                    "INSERT INTO events (timestamp) VALUES (%s)",
                    rows
                )
            deleted_count = db.delete_events_before(self.connection, cutoff)
            self.assertEqual(deleted_count, 1)

            with self.connection.execute(
                "SELECT timestamp FROM events ORDER BY timestamp"
            ) as cursor:
                remaining_timestamps = cursor.fetchall()
            self.assertEqual(remaining_timestamps, rows[1:])

    def test_delete_events_before_returns_zero_on_repeat(self):
        cutoff = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
        rows = [
            (cutoff - timedelta(seconds=1),),
        ]
        with self.connection.transaction():
            with self.connection.execute(
                "CREATE TEMP TABLE events (timestamp timestamptz NOT NULL) ON COMMIT DROP"
            ) as cursor:
                cursor.execute(
                    "INSERT INTO events (timestamp) VALUES (%s)",
                    rows[0]
                )
            deleted_count = db.delete_events_before(self.connection, cutoff)
            self.assertEqual(deleted_count, 1)
            deleted_count = db.delete_events_before(self.connection, cutoff)
            self.assertEqual(deleted_count, 0)

    def test_delete_events_before_preserves_digest_after_last_event(self):
        cutoff = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
        events = [
            (cutoff - timedelta(seconds=3), "INFO", "api"),
            (cutoff - timedelta(seconds=2), "WARN", "api"),
            (cutoff - timedelta(seconds=1), "ERROR", "payments"),
        ]
        with self.connection.transaction():
            self.connection.execute(
                "CREATE TEMP TABLE imports (LIKE public.imports INCLUDING ALL) ON COMMIT DROP"
            )
            self.connection.execute(
                "CREATE TEMP TABLE events (LIKE public.events INCLUDING ALL) ON COMMIT DROP"
            )
            write_value = db.write_import(self.connection, self.file_digest, events)
            self.assertTrue(write_value)
            deleted_count = db.delete_events_before(self.connection, cutoff)
            self.assertEqual(deleted_count, 3)
            write_value = db.write_import(self.connection, self.file_digest, events)
            self.assertFalse(write_value)

            with self.connection.execute(
                "SELECT timestamp FROM events"
            ) as cursor:
                remaining_timestamps = cursor.fetchall()
            self.assertEqual(remaining_timestamps, [])
