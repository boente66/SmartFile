from app.i18n.translator import LANGUAGES
from app.repositories.user_preferences_repository import UserPreferencesRepository
from app.themes.catalog import get_theme


class UserPreferencesService:
    def __init__(self, database, context):
        self.context = context
        self.repository = UserPreferencesRepository(database)

    def _user_id(self):
        if not self.context.is_authenticated():
            raise PermissionError('Entre no SmartFile para continuar.')
        return self.context.current_user.id

    def language(self):
        return self.repository.language(self._user_id())

    def set_language(self, language):
        user_id = self._user_id()
        if language not in LANGUAGES:
            raise ValueError('Idioma não suportado.')
        self.repository.set_language(user_id, language)

    def theme(self):
        return self.repository.theme(self._user_id())

    def set_theme(self, theme):
        user_id = self._user_id()
        get_theme(theme)
        self.repository.set_theme(user_id, theme)
