"""Reusable controls for the single SmartFile Studio workbench."""
from __future__ import annotations

import json

from PyQt6.QtCore import QRegularExpression, QRect, QSize, Qt
from PyQt6.QtGui import QColor, QFontDatabase, QPainter, QSyntaxHighlighter, QTextCharFormat
from PyQt6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QMessageBox,
    QPlainTextEdit, QVBoxLayout, QWidget,
)

from app.ui.icon_provider import IconProvider
from app.ui.theme_manager import ThemeManager


EMPTY_BINDING = {"indexes": {}, "destination": False, "inherit": True}


def _object_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Propriedade duplicada: {key}")
        result[key] = value
    return result


class JsonHighlighter(QSyntaxHighlighter):
    def __init__(self, editor):
        super().__init__(editor.document())
        self.editor = editor
        manager = IconProvider.manager().theme_manager
        self.theme_manager = manager
        if manager is not None:
            manager.changed.connect(self._theme_changed)
        self._refresh_rules()

    def _theme_changed(self, *_):
        self._refresh_rules()
        self.rehighlight()

    def _refresh_rules(self):
        theme = self.theme_manager.effective_theme() if self.theme_manager else "smartfile"
        accent = self.theme_manager.accent if self.theme_manager else "blue"
        tokens = ThemeManager.tokens_for(theme, accent)
        self.rules = []
        self._add_rule(r'(?<![\w.])-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?', tokens["syntax_number"])
        self._add_rule(r'\b(?:true|false|null)\b', tokens["syntax_literal"], bold=True)
        self._add_rule(r'"(?:\\.|[^"\\])*"', tokens["syntax_string"])
        self._add_rule(r'"(?:\\.|[^"\\])*"(?=\s*:)', tokens["syntax_key"], bold=True)
        comment_style = QTextCharFormat()
        comment_style.setForeground(QColor(tokens["muted"]))
        self.rules.extend([
            (QRegularExpression(r'//[^\n]*'), comment_style),
            (QRegularExpression(r'/\*.*?\*/'), comment_style),
        ])

    def _add_rule(self, pattern, color, *, bold=False):
        style = QTextCharFormat()
        style.setForeground(QColor(color))
        if bold:
            style.setFontWeight(700)
        self.rules.append((QRegularExpression(pattern), style))

    def highlightBlock(self, text):
        matches = []
        for pattern, style in self.rules:
            iterator = pattern.globalMatch(text)
            while iterator.hasNext():
                match = iterator.next()
                matches.append((match.capturedStart(), match.capturedLength(), style))
        for start, length, style in matches:
            self.setFormat(start, length, style)


class _LineNumberArea(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.number_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_numbers(event)


class JsonEditor(QPlainTextEdit):
    """No-wrap JSON editor with themed syntax and a synchronized line gutter."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.gutter = _LineNumberArea(self)
        self.theme_manager = IconProvider.manager().theme_manager
        if self.theme_manager is not None:
            self.theme_manager.changed.connect(self._theme_changed)
        self._theme_changed()
        self.highlighter = JsonHighlighter(self)
        self.blockCountChanged.connect(self._update_width)
        self.updateRequest.connect(self._update_gutter)
        self._update_width()

    def _theme_changed(self, *_):
        theme = self.theme_manager.effective_theme() if self.theme_manager else "smartfile"
        accent = self.theme_manager.accent if self.theme_manager else "blue"
        tokens = ThemeManager.tokens_for(theme, accent)
        self._gutter_background = QColor(tokens["surface_alt"])
        self._gutter_foreground = QColor(tokens["muted"])
        if hasattr(self, "gutter"):
            self.gutter.update()

    def number_width(self):
        digits = len(str(max(1, self.blockCount())))
        return 12 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_width(self, *_):
        self.setViewportMargins(self.number_width(), 0, 0, 0)

    def _update_gutter(self, rect, dy):
        if dy:
            self.gutter.scroll(0, dy)
        else:
            self.gutter.update(0, rect.y(), self.gutter.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_width()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        rect = self.contentsRect()
        self.gutter.setGeometry(QRect(rect.left(), rect.top(), self.number_width(), rect.height()))

    def paint_numbers(self, event):
        painter = QPainter(self.gutter)
        painter.fillRect(event.rect(), self._gutter_background)
        painter.setPen(self._gutter_foreground)
        block = self.firstVisibleBlock()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        while block.isValid() and top <= event.rect().bottom():
            height = self.blockBoundingRect(block).height()
            if block.isVisible() and top + height >= event.rect().top():
                painter.drawText(0, int(top), self.number_width() - 5,
                                 self.fontMetrics().height(), Qt.AlignmentFlag.AlignRight,
                                 str(block.blockNumber() + 1))
            block = block.next()
            top += height


class BindingDialog(QDialog):
    def __init__(self, binding, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Índices e destino da pasta")
        self.resize(440, 300)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Valores JSON dos índices próprios desta pasta:"))
        self.indexes = QPlainTextEdit(json.dumps(binding["indexes"], ensure_ascii=False, indent=2))
        layout.addWidget(self.indexes)
        self.inherit = QCheckBox("Herdar índices da pasta superior")
        self.inherit.setChecked(binding["inherit"])
        self.destination = QCheckBox("Usar como destino da classificação")
        self.destination.setChecked(binding["destination"])
        layout.addWidget(self.inherit)
        layout.addWidget(self.destination)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def accept(self):
        try:
            values = json.loads(self.indexes.toPlainText(), object_pairs_hook=_object_pairs)
            if not isinstance(values, dict) or any(type(value) not in (str, int, bool)
                                                   for value in values.values()):
                raise ValueError("Use valores de índice JSON string, int ou bool.")
            self.binding = {"indexes": values, "inherit": self.inherit.isChecked(),
                            "destination": self.destination.isChecked()}
        except ValueError as exc:
            box = QMessageBox(self)
            box.setWindowTitle("SmartFile Studio")
            box.setIcon(QMessageBox.Icon.Warning)
            box.setTextFormat(Qt.TextFormat.PlainText)
            box.setText(str(exc))
            box.exec()
            return
        super().accept()
