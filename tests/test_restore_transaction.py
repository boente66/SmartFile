import hashlib
import os
import sqlite3
from types import SimpleNamespace

import pytest

from app.database.database import Database
from app.services.backup_service import BackupService
from app.system import restore_transaction as transaction


class Admin:
    current_user = SimpleNamespace(id=None, is_superuser=True)
    def is_system_admin(self): return True


def test_full_restore_in_temporary_installation(tmp_path):
    source = Database(str(tmp_path / 'source' / 'smartfile.db'))
    doc = source.storage_dir / 'folder' / 'a.pdf'
    doc.parent.mkdir()
    doc.write_bytes(b'recovered document')
    for name in transaction.NAMES[2:]:
        directory = source.data_dir / name; directory.mkdir()
        (directory / 'artifact').write_bytes(name.encode())
    source.execute_query('INSERT INTO documents (name, original_name, path, storage_path, managed, extension, file_type, checksum, created_at, updated_at) VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?)',
        ('a.pdf', 'a.pdf', str(doc), str(doc), '.pdf', 'PDF', hashlib.sha256(doc.read_bytes()).hexdigest(), '2026', '2026'))
    backup = BackupService(source, Admin()).create_full_backup(tmp_path / 'backup.sfb', password='senha segura de teste')
    target = Database(str(tmp_path / 'target' / 'smartfile.db'))
    (target.storage_dir / 'old').write_bytes(b'old')
    stage, _ = BackupService(target, Admin()).prepare_restore(backup.output_path, password='senha segura de teste')
    transaction.schedule_restore(target.data_dir, stage)
    target.close()
    assert transaction.recover_restore(target.data_dir) == 'committed'
    restored = Database(str(target.db_path))
    row = restored.fetch_one('SELECT path FROM documents')
    assert row['path'] == str(restored.storage_dir / 'folder' / 'a.pdf')
    assert open(row['path'], 'rb').read() == b'recovered document'
    assert not (restored.storage_dir / 'old').exists()
    for name in transaction.NAMES[2:]:
        assert (restored.data_dir / name / 'artifact').read_bytes() == name.encode()
    assert not stage.exists()
    restored.close(); source.close()


@pytest.mark.parametrize('fail_at', range(1, 15))
def test_interruption_rolls_back_every_rename(tmp_path, monkeypatch, fail_at):
    root = tmp_path / 'data'; root.mkdir()
    stage = root / '.smartfile-restore-test'; prepared = stage / 'prepared'; prepared.mkdir(parents=True)
    for name in transaction.NAMES:
        if name == 'smartfile.db':
            (root / name).write_bytes(b'old'); (prepared / name).write_bytes(b'new')
        else:
            (root / name).mkdir(); (root / name / 'file').write_bytes(b'old')
            (prepared / name).mkdir(); (prepared / name / 'file').write_bytes(b'new')
    transaction.schedule_restore(root, stage)
    real_replace = os.replace
    count = 0
    def interrupted(src, dst):
        nonlocal count
        if str(src).endswith(transaction.JOURNAL + '.tmp'):
            return real_replace(src, dst)
        count += 1
        if count == fail_at:
            raise KeyboardInterrupt()
        return real_replace(src, dst)
    monkeypatch.setattr(transaction.os, 'replace', interrupted)
    with pytest.raises(KeyboardInterrupt): transaction.recover_restore(root)
    monkeypatch.setattr(transaction.os, 'replace', real_replace)
    assert transaction.recover_restore(root) == 'rolled_back'
    assert (root / 'smartfile.db').read_bytes() == b'old'
    for name in transaction.NAMES[1:]: assert (root / name / 'file').read_bytes() == b'old'
    assert not stage.exists()


def test_startup_cleans_abandoned_plaintext_and_preserves_unrelated_files(tmp_path):
    root = tmp_path / 'data'; root.mkdir()
    temp = root / 'temp'; temp.mkdir()
    for name in ('smartfile-backup-old', 'smartfile-inspect-old'):
        directory = temp / name; directory.mkdir(); (directory / 'plain.zip').write_bytes(b'secret')
    stage = root / '.smartfile-restore-abandoned'; stage.mkdir(); (stage / 'plain').write_bytes(b'secret')
    (temp / 'unrelated').write_bytes(b'keep')
    assert transaction.recover_restore(root) is None
    assert sorted(p.name for p in temp.iterdir()) == ['unrelated']
    assert not stage.exists()


def test_rollback_removes_replacement_when_original_did_not_exist(tmp_path, monkeypatch):
    root = tmp_path / 'data'; root.mkdir()
    stage = root / '.smartfile-restore-test'; prepared = stage / 'prepared'; prepared.mkdir(parents=True)
    (root / 'smartfile.db').write_bytes(b'old')
    (prepared / 'smartfile.db').write_bytes(b'new')
    transaction.schedule_restore(root, stage)
    replace = os.replace
    def interrupted(src, dst):
        if os.path.basename(src) == 'avatars' and os.path.basename(os.path.dirname(src)) == 'prepared':
            raise KeyboardInterrupt()
        replace(src, dst)
    monkeypatch.setattr(transaction.os, 'replace', interrupted)
    with pytest.raises(KeyboardInterrupt): transaction.recover_restore(root)
    monkeypatch.setattr(transaction.os, 'replace', replace)
    assert transaction.recover_restore(root) == 'rolled_back'
    assert (root / 'smartfile.db').read_bytes() == b'old'
    assert not (root / 'storage').exists()


def test_interruption_after_last_rename_before_commit_rolls_back(tmp_path, monkeypatch):
    root = tmp_path / 'data'; root.mkdir()
    stage = root / '.smartfile-restore-test'; prepared = stage / 'prepared'; prepared.mkdir(parents=True)
    (root / 'smartfile.db').write_bytes(b'old')
    (prepared / 'smartfile.db').write_bytes(b'new')
    transaction.schedule_restore(root, stage)
    original = transaction._journal
    def interrupted(directory, data):
        if data['phase'] == 'committed': raise KeyboardInterrupt()
        original(directory, data)
    monkeypatch.setattr(transaction, '_journal', interrupted)
    with pytest.raises(KeyboardInterrupt): transaction.recover_restore(root)
    monkeypatch.setattr(transaction, '_journal', original)
    assert transaction.recover_restore(root) == 'rolled_back'
    assert (root / 'smartfile.db').read_bytes() == b'old'
    assert not (root / 'storage').exists()


def test_restore_user_preferences_and_clear_legacy_preferences(tmp_path):
    source = Database(str(tmp_path / 'source' / 'smartfile.db'))
    prefs = source.data_dir / 'user_preferences'; prefs.mkdir()
    (prefs / '1.json').write_text('{"language":"en","theme":"dark"}')
    backup = BackupService(source, Admin()).create_full_backup(tmp_path / 'new.zip')
    target = Database(str(tmp_path / 'target' / 'smartfile.db'))
    old = target.data_dir / 'user_preferences'; old.mkdir()
    (old / '1.json').write_text('{"language":"es"}')
    stage, _ = BackupService(target, Admin()).prepare_restore(backup.output_path)
    transaction.schedule_restore(target.data_dir, stage); target.close()
    assert transaction.recover_restore(target.data_dir) == 'committed'
    assert (old / '1.json').read_text() == '{"language":"en","theme":"dark"}'
    source.close()

    legacy = Database(str(tmp_path / 'legacy' / 'smartfile.db'))
    legacy_backup = BackupService(legacy, Admin()).create_full_backup(tmp_path / 'legacy.zip')
    target = Database(str(tmp_path / 'target' / 'smartfile.db'))
    stage, _ = BackupService(target, Admin()).prepare_restore(legacy_backup.output_path)
    transaction.schedule_restore(target.data_dir, stage); target.close()
    assert transaction.recover_restore(target.data_dir) == 'committed'
    assert not (old / '1.json').exists()
    legacy.close()
