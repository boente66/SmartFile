import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QMenu, QMessageBox

from app.controllers.document_controller import DocumentController
from app.views.document_view import DocumentView


_APP = None


def _app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


class _TrashService:
    def permanently_delete_document(self, document_id):
        assert document_id == 17

    def empty_trash(self):
        return 1


def _controller(view):
    controller = DocumentController.__new__(DocumentController)
    controller.view = view
    controller.service = _TrashService()
    controller._notify_transport_jobs = lambda: None
    controller._refresh_documents = lambda: None
    return controller


def _assert_refresh_runs_after_menu_hides(monkeypatch, callback_name, action_label):
    app = _app()
    view = DocumentView()
    controller = _controller(view)
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.Yes)
    refresh_states = []
    controller._refresh_documents = lambda: refresh_states.append(menu.isVisible())

    menu = QMenu(view)
    action = menu.addAction(action_label)
    callback = getattr(controller, callback_name)
    action.triggered.connect(
        (lambda: callback(17)) if callback_name == "on_permanent_delete_document" else callback
    )
    def trigger_from_open_menu():
        action.trigger()
        menu.close()

    QTimer.singleShot(0, trigger_from_open_menu)
    menu.exec(view.mapToGlobal(view.rect().center()))
    app.processEvents()

    assert refresh_states == [False]
    view.close()


def test_permanent_delete_refresh_waits_until_context_menu_closes(monkeypatch):
    _assert_refresh_runs_after_menu_hides(
        monkeypatch, "on_permanent_delete_document", "Excluir definitivamente"
    )


def test_empty_trash_refresh_waits_until_context_menu_closes(monkeypatch):
    _assert_refresh_runs_after_menu_hides(monkeypatch, "on_empty_trash", "Esvaziar lixeira")
