# Upgrade from PR #1 / PR #2

The existing SQLite physical schema is unchanged. This release automatically adopts the known unversioned engineering database at startup, in a single BEGIN IMMEDIATE transaction. It checks table layouts and record kind/status, creates kb_metadata (pack identity and storage signature), and adds the separate daily metrics table, advancing PRAGMA user_version to 2. Databases already at version 1 receive only the metrics migration. No records, revisions, links, FTS entries, session IDs, discovery queue or receipt hashes are rewritten. Repeated startup is a no-op. Unknown schema versions, unknown layouts and incompatible packs fail closed.

Keep KB_PACK=engineering (the default), KB_DB_PATH and the same persistent volume or bind mount, Compose project name, and runtime token. Do not run two application versions against the same volume at once. No reindexing or agent re-bootstrap is required solely for this migration.

## Production procedure

1. Schedule a brief maintenance window; stop the old instance and take an approved consistent backup of its volume/database. The migration itself does not create an automatic backup.
2. Update the image/code, keeping the original data mount. Start the new container; check startup logs and authenticate.
3. Call kb_start (pack=engineering, database_schema=2, schema=2). Compare catalog counts with the pre-upgrade deployment and verify a known ticket, PR, historical revision and incomplete checkpoint.
4. If startup fails, retain the volume and investigate; never remove it or start with an empty replacement. The startup transaction rolls back if a migration fails.

Backup/restore helper (run on a trusted admin host with access to the file, or inside the container via python /app/scripts/manage_db.py; paths must be readable/writable by the process):
```bash
python scripts/manage_db.py backup /path/context.sqlite3 /approved-backups/context-before-upgrade.sqlite3
python scripts/manage_db.py restore /approved-backups/context-before-upgrade.sqlite3 /new-path/context.sqlite3
```
The helper uses SQLite's backup API, integrity-checks the snapshot, and refuses to overwrite any destination. Snapshot files contain confidential data, including history; store securely. Restore to a new path, stop the application, preserve the current database and its sidecars, and switch the mount/path only after verification. Do not copy a live database file with ordinary cp when WAL may be present. There is no cross-pack data conversion or merge import.

Rollback: restore the pre-upgrade snapshot and original image/configuration if needed. Since this migration is additive, the old engineering code uses the same tables, but rollback via snapshot is the supported procedure; it loses changes made after the snapshot unless reconciled separately. Never point the old engineering code at a non-engineering database.

CI checks the actual PR #1 implementation by creating data with its historical code, adopting it with the new code, comparing existing table rows, and exercising historical reads, search, pending discoveries, resumed sessions, idempotent finalized receipt replay and post-upgrade writes.
