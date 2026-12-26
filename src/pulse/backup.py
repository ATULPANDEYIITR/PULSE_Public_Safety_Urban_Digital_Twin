"""Create and restore consistent, integrity-checked SQLite backups."""

from __future__ import annotations

import argparse
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def _copy_and_verify(source: Path, destination: Path) -> None:
    """Copy a database with SQLite's online backup API and verify the result."""
    source_uri = source.as_uri() + "?mode=ro"
    with closing(
        sqlite3.connect(source_uri, uri=True, timeout=30)
    ) as source_connection, closing(
        sqlite3.connect(destination, timeout=30)
    ) as destination_connection:
        source_connection.execute("PRAGMA busy_timeout = 30000")
        destination_connection.execute("PRAGMA busy_timeout = 30000")
        source_connection.backup(destination_connection, pages=256, sleep=0.05)
        integrity = destination_connection.execute("PRAGMA integrity_check").fetchone()
        if integrity is None or integrity[0] != "ok":
            detail = integrity[0] if integrity else "no integrity result"
            raise sqlite3.DatabaseError(f"Backup integrity check failed: {detail}")
        destination_connection.execute("PRAGMA journal_mode = DELETE")


def _restrict_permissions(path: Path) -> None:
    """Restrict backup files to the current user on POSIX systems."""
    if os.name == "posix":
        path.chmod(0o600)


def backup_database(database: Path, output_dir: Path) -> Path:
    """Create a uniquely named, verified backup without stopping SQLite writers."""
    source = database.expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"SQLite database does not exist: {source}")

    destination_dir = output_dir.expanduser().resolve()
    destination_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    destination = destination_dir / f"pulse_backup_{timestamp}.sqlite3"
    temporary = destination_dir / f".{destination.name}.{uuid4().hex}.tmp"

    try:
        _copy_and_verify(source, temporary)
        os.replace(temporary, destination)
        _restrict_permissions(destination)
        return destination
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def restore_database(backup: Path, database: Path) -> Path:
    """Restore a verified backup atomically. Stop the application before calling."""
    source = backup.expanduser().resolve()
    destination = database.expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Backup file does not exist: {source}")
    if source == destination:
        raise ValueError("Backup source and database destination must be different files")

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.parent / f".{destination.name}.{uuid4().hex}.restore.tmp"
    try:
        _copy_and_verify(source, temporary)
        # A running service may still own these files. The caller must stop the service first.
        Path(str(destination) + "-wal").unlink(missing_ok=True)
        Path(str(destination) + "-shm").unlink(missing_ok=True)
        os.replace(temporary, destination)
        _restrict_permissions(destination)
        return destination
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path, help="SQLite database path")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--output-dir", type=Path, help="Backup directory (default: ./backups)")
    mode.add_argument("--restore-from", type=Path, help="Verified backup file to restore")
    args = parser.parse_args()

    try:
        if args.restore_from:
            restored = restore_database(args.restore_from, args.database)
            print(f"Restored verified backup to {restored}")
        else:
            output_dir = args.output_dir or args.database.parent / "backups"
            created = backup_database(args.database, output_dir)
            print(created)
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(2, f"error: {error}\n")


if __name__ == "__main__":
    main()
