from types import SimpleNamespace

from app.controllers import document_controller
from app.controllers.document_controller import DocumentController


def test_manage_document_patterns_opens_studio_without_starting_import_worker(monkeypatch):
    organization = SimpleNamespace(id=7, name="Empresa")
    calls = []

    class StudioDialog:
        def __init__(self, pattern_service, document_service, organizations, parent):
            calls.append((pattern_service, document_service, organizations, parent))

        def exec(self):
            calls.append("exec")

    monkeypatch.setattr(document_controller, "DocumentStudioDialog", StudioDialog)
    monkeypatch.setattr(document_controller.QMessageBox, "warning", lambda *args: calls.append("warning"))

    controller = SimpleNamespace(
        session_context=SimpleNamespace(
            is_system_admin=lambda: False,
            memberships=[SimpleNamespace(organization_id=7, status="ACTIVE", role="ADMIN")],
        ),
        service=SimpleNamespace(organization_service=SimpleNamespace(
            list_organizations=lambda: [organization],
        )),
        pattern_service=object(),
        view=object(),
    )

    DocumentController.on_manage_document_patterns(controller)

    assert calls[0][2] == [organization]
    assert calls[1] == "exec"
    assert "warning" not in calls


def test_manage_document_patterns_reports_missing_organization_without_worker(monkeypatch):
    warnings = []
    monkeypatch.setattr(document_controller.QMessageBox, "warning",
                        lambda *args: warnings.append(args[-1]))
    controller = SimpleNamespace(
        session_context=SimpleNamespace(is_system_admin=lambda: False, memberships=[]),
        service=SimpleNamespace(organization_service=SimpleNamespace(list_organizations=lambda: [])),
        view=object(),
    )

    DocumentController.on_manage_document_patterns(controller)

    assert warnings == ["Nenhuma organização disponível para administração de padrões."]
