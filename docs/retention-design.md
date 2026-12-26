# Event retention design

Status: proposed behavior. Cleanup is not implemented.

## Cleanup on demand

Event cleanup runs when an operator explicitly invokes it. This lets the
operator choose when to remove old events from PostgreSQL. Historical events
can still be imported from distinct files and can appear in reports until a
cleanup covers them.

Cleanup applies to stored event rows. Source log files are unaffected.

## Repeat-import protection

Keep the successful-import record, including its file digest, even after
cleanup removes every event from that import. Reimporting byte-for-byte
identical contents then remains a no-op. This prevents a repeated import
from restoring events removed by cleanup.

The digest is retained metadata. It identifies exact file contents, so a
changed file can still import overlapping events.

## Verification before release

Define the cutoff boundary and document the command once its interface is
implemented. With synthetic data, verify that cleanup removes the intended
events, preserves newer events, and leaves the original import digest in
place. Repeat the exact-file import and confirm that the removed events stay
absent from reports.
