from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QApplication, QBoxLayout, QScrollArea

from app.views.pdf_signature_dialog import PDFSignatureDialog


def test_signature_dialog_reflows_and_keeps_form_scrollable(tmp_path):
    app = QApplication.instance() or QApplication([])
    preview = QPixmap(595, 842)
    preview.fill(Qt.GlobalColor.white)
    dialog = PDFSignatureDialog(Path(tmp_path) / "document.pdf", 1, preview=preview)
    try:
        dialog.show()
        dialog.resize(800, 560)
        app.processEvents()
        assert dialog.layout().direction() == QBoxLayout.Direction.TopToBottom
        assert dialog.findChild(QScrollArea) is not None

        dialog.resize(1100, 760)
        app.processEvents()
        assert dialog.layout().direction() == QBoxLayout.Direction.LeftToRight
    finally:
        dialog.close()
