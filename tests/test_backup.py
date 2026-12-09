import hashlib
import json
import sqlite3
import zipfile
from types import SimpleNamespace

import pytest

from app.database.database import Database
from app.errors.backup_exceptions import (
    BackupPermissionError,
    BackupStorageError,
    InvalidBackupDestinationError,
)
from app.services.backup_service import BackupService


class _Context:
    def __init__(self, administrator: bool):
        self.current_user = SimpleNamespace(id=None, is_superuser=administrator)

    def is_system_admin(self):
        return self.current_user.is_superuser


def test_invalid_archive_is_not_published(tmp_path, monkeypatch):
    database = Database(str(tmp_path / "data" / "smartfile.db"))
    service = BackupService(database, _Context(True))
    original = service._write_zip

    def corrupt_manifest(*args, **kwargs):
        entries = original(*args, **kwargs)
        entries[0]["sha256"] = "0" * 64
        return entries

    monkeypatch.setattr(service, "_write_zip", corrupt_manifest)
    output = tmp_path / "backup.zip"
    with pytest.raises(BackupStorageError, match="integridade"):
        service.create_full_backup(output)
    assert not output.exists()
    assert not list(tmp_path.glob(".backup.zip.*.tmp"))
    database.close()


def test_system_administrator_creates_consistent_full_zip(tmp_path):
    database = Database(str(tmp_path / "data" / "smartfile.db"))
    document = database.storage_dir / "aa" / "documento.pdf"
    document.parent.mkdir(parents=True)
    document.write_bytes(b"documento importante")
    avatar = database.data_dir / "avatars" / "perfil.png"
    avatar.parent.mkdir()
    avatar.write_bytes(b"avatar")
    (database.data_dir / ".cloud_tokens.key").write_text("nao-incluir")
    (database.paths.logs / "smartfile.log").write_text("nao-incluir")
    progress = []

    result = BackupService(database, _Context(True)).create_full_backup(
        tmp_path / "backup.zip", lambda value, message: progress.append((value, message))
    )

    assert result.output_path.is_file()
    assert result.sha256 == hashlib.sha256(result.output_path.read_bytes()).hexdigest()
    assert progress[-1] == (100, "Backup concluído")
    with zipfile.ZipFile(result.output_path) as archive:
        names = set(archive.namelist())
        assert names == {
            "database/smartfile.db",
            "storage/aa/documento.pdf",
            "avatars/perfil.png",
            "manifest.json",
        }
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["scope"] == "FULL_SYSTEM"
        assert manifest["format_version"] == 1
        assert "oauth_tokens" in manifest["excludes"]
        for item in manifest["files"]:
            assert hashlib.sha256(archive.read(item["path"])).hexdigest() == item["sha256"]
        extracted = tmp_path / "snapshot.db"
        extracted.write_bytes(archive.read("database/smartfile.db"))
    with sqlite3.connect(extracted) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
    actions = {
        row["action"] for row in database.fetch_all(
            "SELECT action FROM audit_log WHERE action LIKE 'BACKUP_%'"
        )
    }
    assert actions == {"BACKUP_STARTED", "BACKUP_CREATED"}
    database.close()


def test_common_user_cannot_create_backup(tmp_path):
    database = Database(str(tmp_path / "data" / "smartfile.db"))
    with pytest.raises(BackupPermissionError):
        BackupService(database, _Context(False)).create_full_backup(tmp_path / "backup.zip")
    assert not (tmp_path / "backup.zip").exists()
    database.close()


@pytest.mark.parametrize("name", ["backup.tar", "backup"])
def test_backup_requires_zip_extension(tmp_path, name):
    database = Database(str(tmp_path / "data" / "smartfile.db"))
    with pytest.raises(InvalidBackupDestinationError):
        BackupService(database, _Context(True)).create_full_backup(tmp_path / name)
    database.close()


def test_backup_cannot_be_written_inside_managed_storage(tmp_path):
    database = Database(str(tmp_path / "data" / "smartfile.db"))
    with pytest.raises(InvalidBackupDestinationError):
        BackupService(database, _Context(True)).create_full_backup(
            database.storage_dir / "backup.zip"
        )
    database.close()


def test_backup_rejects_managed_document_with_mismatched_hash(tmp_path):
    database = Database(str(tmp_path / 'data' / 'smartfile.db'))
    document = database.storage_dir / 'item.pdf'
    document.write_bytes(b'alterado')
    database.execute_query('INSERT INTO documents (name, original_name, path, storage_path, managed, extension, file_type, checksum, created_at, updated_at) VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?)',
                           ('item.pdf', 'item.pdf', str(document), str(document), '.pdf', 'PDF', hashlib.sha256(b'original').hexdigest(), '2026', '2026'))
    with pytest.raises(BackupStorageError, match='divergente'):
        BackupService(database, _Context(True)).create_full_backup(tmp_path / 'backup.zip')
    assert not (tmp_path / 'backup.zip').exists()
    database.close()


def test_encrypted_backup_authenticates_and_rejects_tampering(tmp_path):
    from cryptography.exceptions import InvalidTag
    from app.services.backup_encryption import decrypt_backup
    database = Database(str(tmp_path / 'data' / 'smartfile.db'))
    result = BackupService(database, _Context(True)).create_full_backup(
        tmp_path / 'backup.sfb', password='senha segura de teste')
    assert not zipfile.is_zipfile(result.output_path)
    restored = tmp_path / 'staging.zip'
    decrypt_backup(result.output_path, restored, 'senha segura de teste')
    assert zipfile.is_zipfile(restored)
    with pytest.raises(InvalidTag):
        decrypt_backup(result.output_path, tmp_path / 'wrong.zip', 'senha incorreta aqui')
    assert not (tmp_path / 'wrong.zip').exists()
    data = bytearray(result.output_path.read_bytes())
    data[-20] ^= 1
    result.output_path.write_bytes(data)
    with pytest.raises(InvalidTag):
        decrypt_backup(result.output_path, tmp_path / 'corrupt.zip', 'senha segura de teste')
    assert not (tmp_path / 'corrupt.zip').exists()
    database.close()


def test_decrypt_never_removes_existing_target(tmp_path):
    from app.services.backup_encryption import decrypt_backup
    target = tmp_path / 'existing.zip'
    target.write_bytes(b'existing')
    with pytest.raises(Exception):
        decrypt_backup(tmp_path / 'missing.sfb', target, 'senha segura de teste')
    assert target.read_bytes() == b'existing'


def test_inspect_encrypted_and_legacy_backup(tmp_path):
    database = Database(str(tmp_path / 'data' / 'smartfile.db'))
    service = BackupService(database, _Context(True))
    encrypted = service.create_full_backup(tmp_path / 'backup.sfb', password='senha segura de teste')
    legacy = service.create_full_backup(tmp_path / 'legacy.zip')
    assert service.inspect_backup(encrypted.output_path, password='senha segura de teste')['authenticated'] is True
    assert service.inspect_backup(legacy.output_path)['authenticated'] is False
    with pytest.raises(BackupStorageError):
        service.inspect_backup(encrypted.output_path, password='senha incorreta aqui')
    database.close()


@pytest.mark.parametrize('name', ['../escape', '/absolute', 'storage/../escape', 'storage/a\\\\evil', 'storage/C:evil'])
def test_inspect_rejects_dangerous_archive_paths(tmp_path, name):
    database = Database(str(tmp_path / 'data' / 'smartfile.db'))
    source = tmp_path / 'bad.zip'
    with zipfile.ZipFile(source, 'w') as archive:
        archive.writestr('manifest.json', '{}')
        archive.writestr(name, b'danger')
    with pytest.raises(BackupStorageError):
        BackupService(database, _Context(True)).inspect_backup(source)
    assert not (tmp_path / 'escape').exists()
    database.close()


def test_inspect_rejects_duplicate_and_symlink_entries(tmp_path):
    database = Database(str(tmp_path / 'data' / 'smartfile.db'))
    source = tmp_path / 'bad.zip'
    with zipfile.ZipFile(source, 'w') as archive:
        archive.writestr('manifest.json', '{}')
        link = zipfile.ZipInfo('storage/link')
        link.create_system = 3
        link.external_attr = 0o120777 << 16
        archive.writestr(link, 'target')
    with pytest.raises(BackupStorageError):
        BackupService(database, _Context(True)).inspect_backup(source)
    database.close()


def test_inspect_rejects_tampered_archive(tmp_path):
    database = Database(str(tmp_path / 'data' / 'smartfile.db'))
    service = BackupService(database, _Context(True))
    result = service.create_full_backup(tmp_path / 'source.zip')
    with zipfile.ZipFile(result.output_path) as original:
        members = [(entry.filename, original.read(entry)) for entry in original.infolist()]
    with zipfile.ZipFile(tmp_path / 'altered.zip', 'w') as changed:
        for name, contents in members:
            changed.writestr(name, b'corrupt' if name == 'database/smartfile.db' else contents)
    with pytest.raises(BackupStorageError):
        service.inspect_backup(tmp_path / 'altered.zip')
    database.close()


def test_inspect_requires_administrator(tmp_path):
    database = Database(str(tmp_path / 'data' / 'smartfile.db'))
    with pytest.raises(BackupPermissionError):
        BackupService(database, _Context(False)).inspect_backup(tmp_path / 'missing.zip')
    database.close()


def test_prepare_restore_relocates_managed_documents_without_touching_active_data(tmp_path):
    from pathlib import Path
    source = Database(str(tmp_path / 'source' / 'smartfile.db'))
    document = source.storage_dir / 'folder' / 'item.pdf'
    document.parent.mkdir()
    document.write_bytes(b'documento ficticio')
    checksum = hashlib.sha256(document.read_bytes()).hexdigest()
    source.execute_query('INSERT INTO documents (name, original_name, path, storage_path, source_path, managed, extension, file_type, checksum, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?)',
                         ('item.pdf', 'item.pdf', str(document), str(document), '/externo/original.pdf', '.pdf', 'PDF', checksum, '2026', '2026'))
    backup = BackupService(source, _Context(True)).create_full_backup(tmp_path / 'backup.sfb', password='senha segura de teste')
    target = Database(str(tmp_path / 'target' / 'smartfile.db'))
    service = BackupService(target, _Context(True))
    stage, info = service.prepare_restore(backup.output_path, password='senha segura de teste')
    with sqlite3.connect(stage / 'prepared' / 'smartfile.db') as connection:
        path, storage, external = connection.execute('SELECT path, storage_path, source_path FROM documents').fetchone()
    assert path == storage == str(target.storage_dir / 'folder' / 'item.pdf')
    assert external == '/externo/original.pdf'
    assert (stage / 'prepared' / 'storage' / 'folder' / 'item.pdf').read_bytes() == b'documento ficticio'
    assert target.fetch_one('SELECT COUNT(*) AS n FROM documents')['n'] == 0
    assert info['authenticated']
    source.close(); target.close()


def test_prepare_restore_wrong_password_cleans_staging(tmp_path):
    database = Database(str(tmp_path / 'data' / 'smartfile.db'))
    service = BackupService(database, _Context(True))
    backup = service.create_full_backup(tmp_path / 'backup.sfb', password='senha segura de teste')
    with pytest.raises(Exception):
        service.prepare_restore(backup.output_path, password='senha incorreta aqui')
    assert not list(database.data_dir.glob('.smartfile-restore-*'))
    database.close()
