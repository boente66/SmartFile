"""Capture current SmartFile module screens using real Qt widgets and demo data."""
from __future__ import annotations

import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/images/modulos"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtGui import QColor, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication

from app.database.database import Database
from app.entities.organization_entity import OrganizationEntity
from app.models.document_model import DocumentModel
from app.ui.theme_manager import ThemeManager
from app.views.capture_pdf_view import CapturePdfView
from app.views.convert_views import ConvertView
from app.views.delivery_workspace_view import DeliveryWorkspaceView
from app.views.document_view import DocumentView
from app.views.main_view import MainView

def capture(app: QApplication, window: MainView, key: str) -> None:
    app.processEvents()
    if not window.grab().save(str(OUT / f"{key}.png"), "PNG"):
        raise RuntimeError(f"Falha ao capturar {key}")


def make_page() -> QPixmap:
    page = QPixmap(760, 980)
    page.fill(QColor("#ffffff"))
    painter = QPainter(page)
    painter.setPen(QColor("#18324f"))
    painter.drawText(55, 85, "RELATÓRIO DEMONSTRATIVO")
    painter.setPen(QColor("#53657a"))
    for row in range(8):
        painter.drawLine(55, 150 + row * 54, 700 - row * 13, 150 + row * 54)
    painter.end()
    return page


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("SmartFile")
    with tempfile.TemporaryDirectory(prefix="smartfile-manual-capture-") as temporary:
        database = Database(str(Path(temporary) / "manual.sqlite"))
        themes = ThemeManager(app, database)
        themes.theme = "light"
        themes.accent = "blue"
        themes.apply()

        window = MainView()
        window.setWindowTitle("SmartFile — demonstração")
        window.resize(1440, 900)

        documents = DocumentView()
        documents.set_organizations([OrganizationEntity(id=1, name="Organização de Demonstração", profile_code="BUSINESS")], 1)
        documents.set_folders("Organização de Demonstração", [
            SimpleNamespace(id=1, parent_id=None, name="Financeiro"),
            SimpleNamespace(id=2, parent_id=1, name="2026"),
            SimpleNamespace(id=3, parent_id=None, name="Contratos"),
        ])
        documents.set_documents([
            DocumentModel(id=1, name="Balancete mensal.pdf", file_type="PDF", category="Financeiro", size=242000, favorite=True, updated_at="2026-12-20T10:30:00"),
            DocumentModel(id=2, name="Contrato de serviços.docx", file_type="DOCX", category="Contratos", size=118000, updated_at="2026-12-19T14:10:00"),
            DocumentModel(id=3, name="Notas fiscais — novembro.zip", file_type="ZIP", category="Fiscal", size=518000, updated_at="2026-12-18T09:00:00"),
        ])
        documents.show_document_details(DocumentModel(
            id=1, name="Balancete mensal.pdf", original_name="Balancete mensal.pdf",
            file_type="PDF", extension="pdf", category="Financeiro", size=242000,
            favorite=True, updated_at="2026-12-20T10:30:00", source_type="IMPORT",
            cloud_status="LOCAL_ONLY", description="Arquivo fictício para documentação.",
        ))
        documents.profile_badge.setText("Perfil: Empresarial")

        converter = ConvertView()
        converter.set_input_path("/exemplo/relatorio-demonstrativo.pdf")
        converter.set_available_formats("pdf", ("docx", "txt", "png"))
        converter.output_edit.setText("/exemplo/relatorio-demonstrativo.docx")

        capture_pdf = CapturePdfView()
        capture_pdf.set_pages([("demo-page", make_page())], 0)
        capture_pdf.set_document_state("Relatório demonstrativo", 1, False)
        capture_pdf.set_status("Prévia de demonstração; nenhum scanner ou documento real foi usado.")

        deliveries = DeliveryWorkspaceView()
        stamp = datetime(2026, 12, 20, 13, 0, tzinfo=timezone.utc).isoformat()
        request = SimpleNamespace(
            id=1, organization_id=1, requested_by_user_id=2, assigned_to_user_id=1,
            title="Relatório mensal", status="OPEN", operational_status="OPEN",
            created_at=stamp, updated_at=stamp, due_at=None,
            description="Solicitação de demonstração para documentação.",
        )
        deliveries.set_requests([request], 1, {1: "Alex Demonstração", 2: "Marina Exemplo"}, {1: "Administrativo"}, {1: "SF-DEMO-0001"})
        deliveries.set_unread({1})
        deliveries.set_members([SimpleNamespace(id=1, display_name="Alex Demonstração"), SimpleNamespace(id=2, display_name="Marina Exemplo")])
        deliveries.set_permissions(SimpleNamespace(has_permission=lambda _permission: True))
        deliveries.set_deliveries([], [], user_names={1: "Alex Demonstração", 2: "Marina Exemplo"}, departments={1: "Administrativo"}, document_names={})
        deliveries.set_history([])
        deliveries._select_stage(0)
        deliveries.requests_list.setCurrentRow(0)

        views = {"documents": documents, "converter": converter, "capture_pdf": capture_pdf, "deliveries": deliveries}
        for name, view in views.items():
            window.workspace.register_view(name, view)
        window.set_account("Alex Demonstração", None)
        window.corporate_header.show()
        window.corporate_header.name.setText("Organização de Demonstração")
        window.corporate_header.unit.setText("Ambiente fictício para o manual")
        window.corporate_header.unit.show()
        window.show()

        for name in views:
            window.workspace.show_view(name)
            window.sidebar.set_active_tool(name)
            window.sidebar._buttons[name].setVisible(True)
            window.sidebar.setVisible(name != "documents")
            capture(app, window, name)
        window.close()
        database.close()
    print(f"Capturas atuais salvas em {OUT}")


if __name__ == "__main__":
    main()
