import json
import logging
from app.system.resources import resource_path

THEMES = ('smartfile', 'light', 'dark')


def get_theme(theme_id):
    if theme_id not in THEMES:
        raise ValueError('Tema não suportado.')
    path = resource_path(f'assets/themes/{theme_id}.json')
    with path.open(encoding='utf-8') as stream:
        theme = json.load(stream)
    if (not isinstance(theme, dict) or theme.get('id') != theme_id
            or not isinstance(theme.get('name'), str)
            or not isinstance(theme.get('stylesheet'), str)):
        raise ValueError('Definição de tema inválida.')
    for key in ('stylesheet', 'overlay'):
        if key in theme and (not isinstance(theme[key], str) or not resource_path(theme[key]).is_file()):
            raise ValueError('Estilo do tema não encontrado.')
    return theme


def apply_theme(app, theme_id):
    try:
        theme = get_theme(theme_id)
        style = resource_path(theme['stylesheet']).read_text(encoding='utf-8')
        if theme.get('overlay'):
            style += '\n' + resource_path(theme['overlay']).read_text(encoding='utf-8')
    except (OSError, ValueError, TypeError):
        logging.getLogger(__name__).warning('Tema inválido; usando estilo padrão.', exc_info=True)
        theme_id = 'smartfile'
        try:
            style = resource_path('assets/style.qss').read_text(encoding='utf-8')
        except OSError:
            style = ''
    app.setStyleSheet(style)
    return theme_id
