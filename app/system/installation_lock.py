"""Trava consultiva do sistema operacional, exclusiva por diretório de dados."""
from __future__ import annotations

import os
from pathlib import Path


class InstallationInUseError(RuntimeError):
    pass


class InstallationLock:
    def __init__(self, data_dir: Path | str):
        self.data_dir = Path(data_dir).expanduser().resolve()
        self._file = None

    def acquire(self):
        if self._file is not None:
            raise RuntimeError('Trava já adquirida.')
        self.data_dir.mkdir(parents=True, exist_ok=True)
        file = (self.data_dir / '.smartfile.lock').open('a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                file.seek(0, os.SEEK_END)
                if file.tell() == 0:
                    file.write(b'0'); file.flush()
                file.seek(0)
                try:
                    msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError as exc:
                    raise InstallationInUseError('Outra instância está usando esta instalação do SmartFile.') from exc
            else:
                import fcntl
                try:
                    fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise InstallationInUseError('Outra instância está usando esta instalação do SmartFile.') from exc
        except Exception:
            file.close()
            raise
        self._file = file
        return self

    def release(self):
        file, self._file = self._file, None
        if file is None:
            return
        try:
            if os.name == 'nt':
                import msvcrt
                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(file.fileno(), fcntl.LOCK_UN)
        finally:
            file.close()

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *_args):
        self.release()
