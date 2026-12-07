"""Catálogos e tradutor Qt para textos de interface identificados por contexto."""
from PyQt6.QtCore import QCoreApplication, QTranslator

LANGUAGES = ('pt_BR', 'en', 'es')

import json
import logging
from app.system.resources import resource_path


def load_catalog(language):
    if language not in LANGUAGES:
        raise ValueError('Idioma não suportado.')
    path = resource_path(f'assets/i18n/{language}.json')
    with path.open(encoding='utf-8') as stream:
        catalog = json.load(stream)
    if not isinstance(catalog, dict) or any(
        not isinstance(context, str) or not isinstance(entries, dict)
        or any(not isinstance(key, str) or not isinstance(value, str) for key, value in entries.items())
        for context, entries in catalog.items()
    ):
        raise ValueError('Catálogo de idioma inválido.')
    return catalog


class InterfaceTranslator(QTranslator):
    def __init__(self, language, parent=None):
        super().__init__(parent)
        if language not in LANGUAGES:
            raise ValueError('Idioma não suportado.')
        self.language = language
        try:
            self.catalog = load_catalog(language)
        except (OSError, ValueError, UnicodeError):
            logging.getLogger(__name__).warning('Catálogo de idioma indisponível; usando textos padrão.')
            self.catalog = {}

    def isEmpty(self):
        return self.language == 'pt_BR'

    def translate(self, context, sourceText, disambiguation=None, n=-1):
        return self.catalog.get(context, {}).get(sourceText, sourceText)


class LanguageManager:
    """Instala um único tradutor e envia LanguageChange aos widgets Qt."""
    def __init__(self, app=None):
        self.app = app or QCoreApplication.instance()
        if self.app is None:
            raise RuntimeError('Aplicação Qt indisponível.')
        self.translator = None
        self.language = 'pt_BR'

    def set_language(self, language):
        translator = InterfaceTranslator(language, self.app)
        if self.translator is not None:
            self.app.removeTranslator(self.translator)
        self.translator = translator
        self.language = language
        if language != 'pt_BR':
            self.app.installTranslator(translator)

def tr(source):
    return QCoreApplication.translate('UI', source)


_manager = None

def language_manager():
    global _manager
    app = QCoreApplication.instance()
    if _manager is None or _manager.app is not app:
        _manager = LanguageManager(app)
    return _manager
