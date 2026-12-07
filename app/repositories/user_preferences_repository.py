"""Preferências individuais em JSON, com leitura compatível do idioma legado."""
import json
import logging
import os
import tempfile
from pathlib import Path
from threading import RLock


class UserPreferencesRepository:
    _lock = RLock()

    def __init__(self, database):
        self.database = database
        self.directory = Path(database.data_dir) / 'user_preferences'

    def _path(self, user_id):
        if not isinstance(user_id, int) or isinstance(user_id, bool) or user_id <= 0:
            raise ValueError('Usuário inválido.')
        return self.directory / f'{user_id}.json'

    def _read(self, user_id):
        path = self._path(user_id)
        if path.exists():
            try:
                with path.open(encoding='utf-8') as stream:
                    data = json.load(stream)
                if not isinstance(data, dict):
                    raise ValueError('Preferências do usuário inválidas.')
                language = data.get('language')
                theme = data.get('theme')
                return {'language': language if language in ('pt_BR', 'en', 'es') else 'pt_BR',
                        'theme': theme if theme in ('smartfile', 'light', 'dark') else 'smartfile'}
            except (OSError, ValueError, TypeError, UnicodeError):
                logging.getLogger(__name__).warning('Preferências inválidas para usuário %s; usando padrões.', user_id)
                return {'language': 'pt_BR', 'theme': 'smartfile'}
        row = self.database.fetch_one('SELECT language FROM user_preferences WHERE user_id = ?', (user_id,))
        return {'language': row['language'] if row and row['language'] in ('pt_BR', 'en', 'es') else 'pt_BR', 'theme': 'smartfile'}

    def _update(self, user_id, key, value):
        with self._lock:
            data = self._read(user_id)
            data[key] = value
            self.directory.mkdir(parents=True, exist_ok=True)
            fd, temporary = tempfile.mkstemp(prefix='.preferences-', suffix='.tmp', dir=self.directory)
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                    json.dump(data, stream, ensure_ascii=False, indent=2)
                    stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
                os.replace(temporary, self._path(user_id))
            finally:
                if os.path.exists(temporary): os.unlink(temporary)

    def language(self, user_id):
        with self._lock: return self._read(user_id).get('language', 'pt_BR')

    def set_language(self, user_id, language):
        self._update(user_id, 'language', language)

    def theme(self, user_id):
        with self._lock: return self._read(user_id).get('theme', 'smartfile')

    def set_theme(self, user_id, theme):
        self._update(user_id, 'theme', theme)
