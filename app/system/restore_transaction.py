"""Troca recuperável executada sob a trava, antes de abrir o SQLite."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

NAMES = ('smartfile.db', 'storage', 'avatars', 'validation_artifacts', 'delivery_receipts', 'delivery_inbox', 'user_preferences')
JOURNAL = '.smartfile-restore.json'


def _sync(path):
    if os.name == 'nt':
        return
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _journal(root, data):
    path = root / JOURNAL
    temp = root / (JOURNAL + '.tmp')
    with temp.open('w', encoding='utf-8') as out:
        json.dump(data, out)
        out.flush()
        os.fsync(out.fileno())
    os.replace(temp, path)
    _sync(root)


def schedule_restore(root, stage):
    root, stage = Path(root).resolve(), Path(stage).resolve()
    if stage.parent != root or not stage.name.startswith('.smartfile-restore-'):
        raise ValueError('Área de restauração inválida.')
    if (root / JOURNAL).exists():
        raise RuntimeError('Já existe uma restauração pendente.')
    prepared = stage / 'prepared'
    if not (prepared / 'smartfile.db').is_file():
        raise ValueError('Banco preparado ausente.')
    for name in NAMES[1:]:
        (prepared / name).mkdir(exist_ok=True)
    # Persiste arquivos e diretórios antes de publicar a intenção.
    for directory, _, files in os.walk(prepared, topdown=False):
        for name in files:
            with (Path(directory) / name).open('rb+') as stream:
                os.fsync(stream.fileno())
        _sync(Path(directory))
    _sync(stage)
    _journal(root, {'stage': stage.name, 'phase': 'queued', 'items': list(NAMES)})



def _clean_abandoned(root):
    # Executado somente sob a trava, antes de iniciar qualquer worker.
    for stale in root.glob('.smartfile-restore-*'):
        if stale.is_dir() and not stale.is_symlink():
            shutil.rmtree(stale)
    temp = root / 'temp'
    if temp.is_dir() and not temp.is_symlink():
        for prefix in ('smartfile-inspect-', 'smartfile-backup-'):
            for stale in temp.glob(prefix + '*'):
                if stale.is_dir() and not stale.is_symlink():
                    shutil.rmtree(stale)
    (root / (JOURNAL + '.tmp')).unlink(missing_ok=True)
    _sync(root)


def recover_restore(root):
    """Aplica uma solicitação nova ou reverte uma troca interrompida.

    O chamador deve possuir a trava exclusiva e ainda não ter aberto o banco.
    """
    root = Path(root).resolve()
    path = root / JOURNAL
    if not path.exists():
        _clean_abandoned(root)
        return None
    data = json.loads(path.read_text(encoding='utf-8'))
    name = data.get('stage', '')
    if not isinstance(name, str) or not name.startswith('.smartfile-restore-') or Path(name).name != name:
        raise RuntimeError('Registro de restauração inválido.')
    stage = root / name
    if not stage.exists() and data.get('phase') in ('committed', 'rolled_back'):
        path.unlink()
        _sync(root)
        _clean_abandoned(root)
        return data['phase']
    if stage.is_symlink() or not stage.is_dir():
        raise RuntimeError('Área de restauração pendente ausente ou inválida.')
    prepared, old = stage / 'prepared', stage / 'old'
    phase = data.get('phase')
    # Registros antigos não tinham a pasta de preferências na transação.
    items = data.get('items', list(NAMES[:-1]))
    if not isinstance(items, list) or not items or len(items) != len(set(items)) or any(item not in NAMES for item in items):
        raise RuntimeError('Registro de restauração inválido.')
    if phase == 'queued':
        if not (prepared / 'smartfile.db').is_file():
            raise RuntimeError('Banco preparado ausente.')
        # Solicitações enfileiradas por versões anteriores não incluem esta pasta.
        (prepared / 'user_preferences').mkdir(exist_ok=True)
        if 'items' not in data:
            items = list(NAMES)
            data['items'] = items
        old.mkdir(exist_ok=True)
        _sync(stage)
        data['present'] = [item for item in items if (root / item).exists()]
        data['phase'] = 'applying'
        _journal(root, data)
        try:
            for item in items:
                if item in data['present']:
                    os.replace(root / item, old / item)
                    _sync(root); _sync(old)
                os.replace(prepared / item, root / item)
                _sync(prepared); _sync(root)
            data['phase'] = 'committed'
            _journal(root, data)
            phase = 'committed'
        except Exception:
            recover_restore(root)
            raise
    elif phase == 'applying':
        present = data.get('present')
        if not isinstance(present, list) or any(item not in NAMES for item in present):
            raise RuntimeError('Registro de restauração inválido.')
        for item in reversed(items):
            original, saved, staged = root / item, old / item, prepared / item
            if saved.exists():
                if original.exists():
                    if original.is_dir(): shutil.rmtree(original)
                    else: original.unlink()
                os.replace(saved, original)
                _sync(root); _sync(old)
            elif item not in present and not staged.exists() and original.exists():
                if original.is_dir(): shutil.rmtree(original)
                else: original.unlink()
                _sync(root)
        phase = 'rolled_back'
        data['phase'] = phase
        _journal(root, data)
    elif phase not in ('committed', 'rolled_back'):
        raise RuntimeError('Estado de restauração inválido.')
    # SQLite não pode reutilizar WAL de outro banco.
    if phase == 'committed':
        for suffix in ('-wal', '-shm'):
            (root / ('smartfile.db' + suffix)).unlink(missing_ok=True)
    shutil.rmtree(stage)
    _sync(root)
    path.unlink()
    _sync(root)
    _clean_abandoned(root)
    return phase
