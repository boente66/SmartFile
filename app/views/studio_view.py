"""Editor administrativo de rascunhos e ensaios; não publica no GED."""
import json
import re

from PyQt6.QtCore import QRect, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QFontDatabase, QPainter, QPalette, QSyntaxHighlighter, QTextCharFormat
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from app.i18n.translator import tr


EMPTY_BINDING = {"indexes": {}, "destination": False, "inherit": True}
TEMPLATE = {
    "name": "Meu padrão", "version": 1, "separator": "_",
    "fields": [{"name": "indice", "type": "string"}],
    "classification": ["indice"],
}


def _json(value):
    return json.dumps(value, ensure_ascii=False, indent=2, default=str)


def _object_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Propriedade duplicada: {key}")
        result[key] = value
    return result


def _warning(parent, message):
    box = QMessageBox(parent)
    box.setWindowTitle("SmartFile Studio")
    box.setIcon(QMessageBox.Icon.Warning)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(str(message))
    box.exec()


class JsonHighlighter(QSyntaxHighlighter):
    def __init__(self, editor):
        super().__init__(editor.document())
        self.editor = editor

    def highlightBlock(self, text):
        dark = self.editor.palette().color(QPalette.ColorRole.Base).lightness() < 128
        rules = [
            (r'(?<![\w"])-?\d+(?:\.\d+)?(?![\w"])|\b(?:true|false|null)\b',
             "#f0bd72" if dark else "#8b4800"),
            (r'"(?:\\.|[^"\\])*"', "#9bd6aa" if dark else "#17632d"),
            (r'"(?:\\.|[^"\\])*"(?=\s*:)', "#a7cdf2" if dark else "#15548e"),
        ]
        for regex, color in rules:
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(color))
            for match in re.finditer(regex, text):
                self.setFormat(match.start(), match.end() - match.start(), fmt)


class LineNumbers(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.number_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_numbers(event)


class JsonEditor(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.gutter = LineNumbers(self)
        self.highlighter = JsonHighlighter(self)
        self.blockCountChanged.connect(self._update_width)
        self.updateRequest.connect(self._update_gutter)
        self._update_width()

    def number_width(self):
        return 12 + self.fontMetrics().horizontalAdvance("9") * len(str(max(1, self.blockCount())))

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
        painter.fillRect(event.rect(), self.palette().color(QPalette.ColorRole.AlternateBase))
        painter.setPen(self.palette().color(QPalette.ColorRole.Text))
        block = self.firstVisibleBlock()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        while block.isValid() and top <= event.rect().bottom():
            height = self.blockBoundingRect(block).height()
            if block.isVisible() and top + height >= event.rect().top():
                painter.drawText(0, int(top), self.number_width() - 5, self.fontMetrics().height(),
                                 Qt.AlignmentFlag.AlignRight, str(block.blockNumber() + 1))
            block = block.next()
            top += height


class BindingDialog(QDialog):
    def __init__(self, binding, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Índices próprios da pasta"))
        self.resize(440, 300)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(tr("Valores JSON dos índices desta pasta:")))
        self.indexes = QPlainTextEdit(_json(binding["indexes"]))
        layout.addWidget(self.indexes)
        self.inherit = QCheckBox(tr("Herdar índices da pasta superior"))
        self.inherit.setChecked(binding["inherit"])
        self.destination = QCheckBox(tr("Pasta de destino da classificação"))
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
            if not isinstance(values, dict) or any(type(v) not in (str, int, bool) for v in values.values()):
                raise ValueError("Use um objeto de índices com valores string, int ou bool; datas e decimais são textos.")
            self.binding = {"indexes": values, "inherit": self.inherit.isChecked(),
                            "destination": self.destination.isChecked()}
        except ValueError as exc:
            _warning(self, exc)
            return
        super().accept()


class StudioView(QDialog):
    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service = service
        self.draft_id = None
        self.revision = None
        self.bindings = {}
        self._dirty = False
        self._loading = True
        self.setWindowTitle("SmartFile Studio — " + tr("Rascunhos e ensaios"))
        self.resize(1180, 760)
        self.setMinimumSize(760, 520)
        layout = QVBoxLayout(self)
        hint = QLabel(tr("Ambiente de ensaio: nenhuma configuração desta entrega é publicada no GED."))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.drafts = QComboBox()
        bar.addWidget(self.drafts, 1)
        for label, action in ((tr("Novo"), self.new_draft), (tr("Abrir"), self.open_draft),
                              (tr("Salvar rascunho"), self.save_draft),
                              (tr("Validar"), self.validate_pattern), (tr("Ajuda"), self.help)):
            button = QPushButton(label)
            button.clicked.connect(action)
            bar.addWidget(button)
        body = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(body, 3)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(QLabel(tr("Pastas lógicas da organização")))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Pasta"), tr("Vínculo")])
        self.tree.currentItemChanged.connect(self._inspect)
        left_layout.addWidget(self.tree)
        button = QPushButton(tr("Editar índices da pasta"))
        button.clicked.connect(self.edit_binding)
        left_layout.addWidget(button)
        body.addWidget(left)
        middle = QWidget()
        middle_layout = QVBoxLayout(middle)
        middle_layout.setContentsMargins(0, 0, 0, 0)
        middle_layout.addWidget(QLabel(tr("Nome do rascunho")))
        self.name = QLineEdit()
        self.name.setMaxLength(100)
        self.name.textChanged.connect(self._mark_dirty)
        middle_layout.addWidget(self.name)
        middle_layout.addWidget(QLabel(tr("Padrão documental JSON")))
        self.editor = JsonEditor()
        self.editor.setObjectName("studioJsonEditor")
        self.editor.textChanged.connect(self._mark_dirty)
        middle_layout.addWidget(self.editor)
        body.addWidget(middle)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(QLabel(tr("Índices próprios e herdados")))
        self.properties = QPlainTextEdit()
        self.properties.setReadOnly(True)
        right_layout.addWidget(self.properties)
        refresh = QPushButton(tr("Atualizar propriedades"))
        refresh.clicked.connect(self._inspect)
        right_layout.addWidget(refresh)
        body.addWidget(right)
        body.setSizes([260, 610, 290])
        code_bar = QHBoxLayout()
        layout.addLayout(code_bar)
        code_bar.addWidget(QLabel(tr("Código documental")))
        self.code = QLineEdit()
        self.code.setObjectName("studioCode")
        self.code.setMaxLength(4096)
        self.code.returnPressed.connect(self.run_test)
        code_bar.addWidget(self.code, 1)
        run = QPushButton(tr("Ensaiar"))
        run.clicked.connect(self.run_test)
        code_bar.addWidget(run)
        self.output = QPlainTextEdit()
        self.output.setObjectName("studioOutput")
        self.output.setReadOnly(True)
        layout.addWidget(self.output, 1)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        self._refresh_tree()
        self._refresh_drafts()
        self._loading = False
        self._new()
        self.guard = QTimer(self)
        self.guard.timeout.connect(self._check_session)
        self.guard.start(3000)

    def _check_session(self):
        try:
            self.service.require("studio.view")
        except Exception:
            self._loading = True
            self.editor.clear()
            self.properties.clear()
            self.output.clear()
            self.tree.clear()
            self.drafts.clear()
            self._dirty = False
            super().reject()

    def _mark_dirty(self, *_):
        if not self._loading:
            self._dirty = True
            self.status.setText(tr("Alterações não salvas — rascunho"))

    def _discard(self):
        return not self._dirty or QMessageBox.question(
            self, "SmartFile Studio", tr("Descartar alterações não salvas?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def reject(self):
        if self._discard():
            super().reject()

    def _refresh_drafts(self):
        self.drafts.clear()
        for row in self.service.list_drafts():
            self.drafts.addItem(row["name"], row["id"])
        if self.draft_id is not None:
            self.drafts.setCurrentIndex(self.drafts.findData(self.draft_id))

    def _refresh_tree(self):
        self.tree.clear()
        self.folders = {str(folder.id): folder for folder in self.service.folders()}
        self.items = {fid: QTreeWidgetItem([entity.name, ""]) for fid, entity in self.folders.items()}
        for fid, entity in self.folders.items():
            item = self.items[fid]
            item.setData(0, Qt.ItemDataRole.UserRole, fid)
            cursor = str(entity.parent_id) if entity.parent_id is not None else None
            seen = {fid}
            while cursor is not None and cursor in self.folders and cursor not in seen:
                seen.add(cursor)
                parent = self.folders[cursor].parent_id
                cursor = str(parent) if parent is not None else None
            parent_id = str(entity.parent_id) if entity.parent_id is not None else None
            if cursor is None and parent_id in self.items:
                self.items[parent_id].addChild(item)
            else:
                self.tree.addTopLevelItem(item)
        self.tree.expandAll()
        self._refresh_marks()

    def _refresh_marks(self):
        for fid, item in self.items.items():
            binding = self.bindings.get(fid)
            item.setText(1, tr("Destino") if binding and binding["destination"] else
                         tr("Índices") if binding else "")

    def _new(self):
        self._loading = True
        self.draft_id = self.revision = None
        self.bindings = {}
        self.name.clear()
        self.editor.setPlainText(_json(TEMPLATE))
        self._loading = self._dirty = False
        self._refresh_marks()
        self._inspect()
        self.output.clear()
        self.status.setText(tr("Novo rascunho — não publicado"))

    def new_draft(self):
        if self._discard():
            self._new()

    def open_draft(self):
        if self.drafts.currentData() is None or not self._discard():
            return
        try:
            row = self.service.load(self.drafts.currentData())
            self._loading = True
            self.draft_id, self.revision = row["id"], row["revision"]
            self.bindings = row["bindings"]
            self.name.setText(row["name"])
            self.editor.setPlainText(row["pattern_json"])
            self._loading = self._dirty = False
            self._refresh_marks()
            self._inspect()
            self.output.clear()
            self.status.setText(f"{tr('Rascunho')} #{self.draft_id} · {tr('Revisão')} {self.revision}")
        except Exception as exc:
            self._loading = False
            _warning(self, exc)

    def save_draft(self):
        try:
            row = self.service.save(self.name.text(), self.editor.toPlainText(), self.bindings,
                                    draft_id=self.draft_id, revision=self.revision)
            self.draft_id, self.revision = row["id"], row["revision"]
            self._dirty = False
            self._refresh_drafts()
            self.status.setText(f"{tr('Rascunho salvo')} #{self.draft_id} · {tr('Revisão')} {self.revision}")
        except Exception as exc:
            _warning(self, exc)

    def _selected_id(self):
        item = self.tree.currentItem()
        return item.data(0, Qt.ItemDataRole.UserRole) if item else None

    def edit_binding(self):
        fid = self._selected_id()
        if fid is None:
            return
        try:
            self.service.require("studio.edit")
            dialog = BindingDialog(self.bindings.get(fid, EMPTY_BINDING), self)
            if dialog.exec():
                self.bindings[fid] = dialog.binding
                self._mark_dirty()
                self._refresh_marks()
                self._inspect()
        except Exception as exc:
            _warning(self, exc)

    def _inspect(self, *_):
        if self._loading:
            return
        fid = self._selected_id()
        if fid is None:
            self.properties.clear()
            return
        binding = self.bindings.get(fid, EMPTY_BINDING)
        result = {"pasta": self.folders[fid].name, "id": fid, "proprios": binding["indexes"],
                  "herdar": binding["inherit"], "destino": binding["destination"]}
        try:
            values, origins = self.service.inspect(self.editor.toPlainText(), self.bindings, fid)
            result["efetivos"] = values
            result["origens"] = {key: f"{self.folders[origin].name} (#{origin})" for key, origin in origins.items()}
        except Exception as exc:
            result["validacao"] = str(exc)
        self.properties.setPlainText(_json(result))

    def validate_pattern(self):
        try:
            destinations = self.service.validate(self.editor.toPlainText(), self.bindings)
            self.output.setPlainText(f"{tr('Padrão válido para ensaio')}. {tr('Destinos configurados')}: {len(destinations)}")
        except Exception as exc:
            self.output.setPlainText(f"{tr('Erro de validação')}: {exc}")

    def run_test(self):
        try:
            result = self.service.simulate(self.editor.toPlainText(), self.bindings, self.code.text())
            self.output.setPlainText(_json({
                "status": "válido no ensaio", "padrao": result.pattern,
                "versao": result.version, "pasta_id": result.folder_id,
                "pasta": self.folders[result.folder_id].name, "indices": result.indexes,
                "metadados": result.metadata, "origens": result.origins,
            }))
        except Exception as exc:
            self.output.setPlainText(f"{tr('Código rejeitado')}: {exc}")

    def help(self):
        QMessageBox.information(
            self, "SmartFile Studio",
            tr("1. Defina os campos e tipos no JSON.\n"
               "2. Selecione pastas e edite seus índices próprios.\n"
               "3. Marque os destinos e valide.\n"
               "4. Digite o código completo e ensaie.\n"
               "5. Salve o rascunho. Esta entrega não publica regras no GED."))
