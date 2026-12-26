from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from scripts.backup_sqlite import backup_database, restore_database


def create_database(path: Path, value: str) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("CREATE TABLE IF NOT EXISTS sample (value TEXT NOT NULL)")
        connection.execute("DELETE FROM sample")
        connection.execute("INSERT INTO sample (value) VALUES (?)", (value,))
        connection.commit()
    finally:
        connection.close()


def read_value(path: Path) -> str:
    connection = sqlite3.connect(path)
    try:
        return str(connection.execute("SELECT value FROM sample").fetchone()[0])
    finally:
        connection.close()


def test_backup_database_creates_verified_snapshot_from_wal_database(tmp_path: Path) -> None:
    database = tmp_path / "pulse.db"
    create_database(database, "before-backup")

    backup = backup_database(database, tmp_path / "backups")

    assert backup.is_file()
    assert backup.parent == (tmp_path / "backups")
    assert read_value(backup) == "before-backup"
    with sqlite3.connect(backup) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_restore_database_replaces_target_with_verified_backup(tmp_path: Path) -> None:
    source = tmp_path / "source.db"
    target = tmp_path / "target.db"
    create_database(source, "restored-value")
    create_database(target, "old-value")
    backup = backup_database(source, tmp_path / "backups")

    restored = restore_database(backup, target)

    assert restored == target.resolve()
    assert read_value(target) == "restored-value"
    with sqlite3.connect(target) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_backup_and_restore_reject_missing_or_identical_paths(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        backup_database(tmp_path / "missing.db", tmp_path / "backups")

    database = tmp_path / "pulse.db"
    create_database(database, "safe")
    with pytest.raises(ValueError, match="different files"):
        restore_database(database, database)
    with pytest.raises(FileNotFoundError):
        restore_database(tmp_path / "missing-backup.db", database)
