from pathlib import Path
import ast

from PyQt6.QtCore import QSize
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QPushButton

from app.database.database import Database
from app.ui.design_system.icon_manager import IconManager
from app.ui.icon_provider import IconProvider
from app.ui.theme_manager import ThemeManager


def _app():
    return QApplication.instance() or QApplication([])


def _opaque_colors(pixmap):
    image = pixmap.toImage()
    return {
        image.pixelColor(x, y).name()
        for y in range(image.height())
        for x in range(image.width())
        if image.pixelColor(x, y).alpha() > 0
    }


def test_icon_engine_renders_current_theme_and_refreshes_controls(tmp_path):
    app = _app()
    database = Database(str(tmp_path / "icon-theme.db"))
    manager = ThemeManager(app, database)
    assert IconProvider.manager() is manager.icon_manager
    manager.theme = "light"
    manager.accent = "blue"
    manager.apply()

    icon = IconProvider.icon("business")
    button = QPushButton()
    IconProvider.apply(button, "business", QSize(24, 24))
    assert button.property("smartfileIconName") == "business"
    light_colors = _opaque_colors(icon.pixmap(24, 24))

    manager.theme = "dark"
    manager.apply()
    dark_colors = _opaque_colors(icon.pixmap(24, 24))

    assert "#172033" in light_colors
    assert "#e7edf5" in dark_colors
    assert light_colors != dark_colors
    assert not button.icon().pixmap(24, 24).isNull()
    manager.theme = "smartfile"
    manager.apply()
    smartfile_colors = _opaque_colors(icon.pixmap(24, 24))
    disabled_colors = _opaque_colors(icon.pixmap(24, 24, mode=QIcon.Mode.Disabled))
    assert smartfile_colors
    assert disabled_colors and disabled_colors != smartfile_colors

    manager.deleteLater()
    database.close()


def test_every_bundled_svg_renders_in_both_themes():
    _app()
    manager = IconManager.shared()
    icon_files = sorted(Path("assets/icons").glob("*.svg"))
    assert icon_files

    for theme in ("light", "dark"):
        manager.theme_manager = None
        app = QApplication.instance()
        app.setProperty("smartfileTheme", theme)
        for path in icon_files:
            pixmap = manager.icon(path.stem).pixmap(32, 32)
            assert not pixmap.isNull(), f"{path.name} não foi renderizado em {theme}"
            assert _opaque_colors(pixmap), f"{path.name} ficou invisível em {theme}"


def test_missing_icon_uses_visible_fallback_and_logs(caplog):
    _app()
    name = "test_missing_visual_fallback"
    IconManager._missing_reported.discard(name)
    pixmap = IconManager.shared().icon(name).pixmap(24, 24)
    assert not pixmap.isNull()
    assert _opaque_colors(pixmap)
    assert "usando fallback" in caplog.text


def test_all_icons_are_included_by_both_installer_definitions():
    root = Path(__file__).resolve().parents[1]
    for spec in (
        root / "packaging/pyinstaller/smartfile.spec",
        root / "packaging/pyinstaller/smartfile_windows.spec",
    ):
        assert '(str(project_root / "assets"), "assets")' in spec.read_text(
            encoding="utf-8"
        )


def test_all_literal_icon_provider_references_have_assets():
    root = Path(__file__).resolve().parents[1]
    missing = []
    for source in (root / "app").rglob("*.py"):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            function = node.func
            if not isinstance(function, ast.Attribute) or function.attr not in {
                "icon", "colored_icon", "apply"
            }:
                continue
            owner = function.value
            if not isinstance(owner, ast.Name) or owner.id != "IconProvider":
                continue
            index = 1 if function.attr == "apply" else 0
            if len(node.args) <= index or not isinstance(node.args[index], ast.Constant):
                continue  # Dynamic document type icon; the SVG render audit covers assets.
            name = node.args[index].value
            if isinstance(name, str) and not (root / "assets/icons" / f"{name}.svg").is_file():
                missing.append(f"{source.relative_to(root)}:{node.lineno}: {name}")
    assert not missing, "Referências de ícone sem SVG: " + ", ".join(missing)
