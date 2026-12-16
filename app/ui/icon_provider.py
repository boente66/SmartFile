from PyQt6.QtCore import QSize
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QAbstractButton

from app.ui.design_system.icon_manager import IconManager


class IconProvider:
    """Stable UI facade explicitly wired to the shared IconManager."""

    DEFAULT_SIZE = QSize(18, 18)
    _icon_manager: IconManager | None = None

    @classmethod
    def configure(cls, manager: IconManager) -> None:
        """Bind the facade to the application-wide manager instance."""
        if not isinstance(manager, IconManager):
            raise TypeError("IconProvider exige uma instância de IconManager.")
        cls._icon_manager = manager

    @classmethod
    def manager(cls) -> IconManager:
        """Return the configured manager, lazily creating it for isolated UI tests."""
        if cls._icon_manager is None:
            cls._icon_manager = IconManager.shared()
        return cls._icon_manager

    @classmethod
    def icon(cls, name: str) -> QIcon:
        return cls.manager().icon(name)

    @classmethod
    def colored_icon(cls, name: str, color: str, size: QSize | None = None) -> QIcon:
        # Icon engines render at the requested size and use this explicit color.
        return cls.manager().icon(name, color)

    @classmethod
    def apply(cls, button: QAbstractButton, name: str,
              size: QSize | None = None, color: str | None = None) -> None:
        cls.manager().apply(button, name, size or cls.DEFAULT_SIZE, color)
