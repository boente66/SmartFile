from types import SimpleNamespace

from PyQt6.QtWidgets import QApplication, QPushButton

from app.auth.session_context import SessionContext
from app.models.organization_features import OrganizationFeatureCatalog
from app.views.settings_center import SettingsCenter
from app.views.studio_view import StudioView


def test_studio_entry_visibility():
    app = QApplication.instance() or QApplication([])
    features = OrganizationFeatureCatalog().for_profile("BUSINESS")
    calls = []
    def make(permissions):
        context = SessionContext(current_user=SimpleNamespace(is_superuser=False),
            session_id=1, active_organization=SimpleNamespace(id=1, name="Empresa", usage_type="ORGANIZATION"),
            permissions=set(permissions))
        return SettingsCenter(context, features, {"studio": lambda: calls.append(True)})
    admin = make({"studio.view"})
    button = next(b for b in admin.findChildren(QPushButton) if b.text() == "Abrir SmartFile Studio")
    button.click()
    assert calls == [True]
    viewer = make({"document.view"})
    assert not any(b.text() == "Abrir SmartFile Studio" for b in viewer.findChildren(QPushButton))
    admin.close()
    viewer.close()


def test_studio_preview_real_engine():
    from app.services.document_pattern_engine import DocumentPattern, FolderBinding
    app = QApplication.instance() or QApplication([])
    class Service:
        def require(self, _permission):
            pass
        def folders(self):
            return [SimpleNamespace(id=1, parent_id=None, name="Destino")]
        def list_drafts(self):
            return []
        def inspect(self, source, bindings, fid):
            return {}, {}
        def simulate(self, source, bindings, code):
            return DocumentPattern(source).classify(code, [
                FolderBinding("1", None, {"indice":"teste"}, True)])
    view = StudioView(Service())
    view.code.setText("teste")
    view.run_test()
    assert '"pasta_id": "1"' in view.output.toPlainText()
    view.code.setText("inexistente")
    view.run_test()
    assert "Código rejeitado" in view.output.toPlainText()
    view.close()
