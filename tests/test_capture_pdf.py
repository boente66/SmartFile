from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf as fitz
from PIL import Image
from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWidgets import QApplication, QDialog, QPushButton
from pypdf import PdfReader

from app.controllers.capture_pdf_controller import CapturePdfController
from app.database.database import Database
from app.models.capture_pdf_workspace import CapturePdfWorkspace
from app.services.capture_pdf_service import CapturePdfService
from app.services.document_service import DocumentService
from app.views.capture_pdf_view import CapturePdfView
from app.views.workspace_view import WorkspaceView
from app.workers.capture_pdf_worker import CapturePdfWorker

_APPLICATION = None


def app():
    global _APPLICATION
    _APPLICATION = QApplication.instance() or QApplication([])
    return _APPLICATION


def make_pdf(path: Path, labels: list[str]) -> Path:
    document = fitz.open()
    for label in labels:
        page = document.new_page(width=220, height=300)
        page.insert_text((30, 80), label, fontsize=26)
    document.save(path)
    document.close()
    return path


def wait_until(predicate, timeout: int = 5000):
    application = app()
    loop = QEventLoop()
    timer = QTimer()
    timer.setInterval(10)
    timer.timeout.connect(lambda: loop.quit() if predicate() else None)
    deadline = QTimer()
    deadline.setSingleShot(True)
    deadline.timeout.connect(loop.quit)
    timer.start(); deadline.start(timeout); loop.exec(); timer.stop()
    application.processEvents()
    assert predicate()


def test_workspace_reorders_abcd_to_dabc_and_materializes_that_order(tmp_path: Path):
    sources = [make_pdf(tmp_path / f"{label}.pdf", [label]) for label in "ABCD"]
    state = CapturePdfWorkspace()
    for source in sources:
        state.add_pages(CapturePdfService.pages_from_pdf(source))
    state.reorder([state.pages[3].id, state.pages[0].id, state.pages[1].id, state.pages[2].id])
    output = CapturePdfService.materialize(state.pages, tmp_path / "ordered.pdf")
    reader = PdfReader(output)
    assert [page.extract_text().strip() for page in reader.pages] == ["D", "A", "B", "C"]


def test_unmarked_scanned_page_blocks_pdf_creation(tmp_path: Path):
    import pytest
    page = CapturePdfService.page_from_scan(Image.new("RGB", (100, 150), "white"))
    output = tmp_path / "blocked.pdf"
    with pytest.raises(ValueError, match="marcação"):
        CapturePdfService.materialize([page], output)
    assert not output.exists()


def test_color_detection_preserves_original_pixels():
    from app.services.scan_service import ScanService
    neutral = Image.new("RGB", (80, 80), "white")
    colored = Image.new("RGB", (80, 80), "red")
    assert ScanService.describe_color(neutral).startswith("Tons neutros")
    assert ScanService.describe_color(colored) == "Colorido"
    assert colored.getpixel((0, 0)) == (255, 0, 0)


def test_geometry_invalidation_is_limited_to_selected_page():
    class Worker:
        def __init__(self): self.interrupted = False
        def requestInterruption(self): self.interrupted = True
    first, second = Worker(), Worker()
    controller = CapturePdfController.__new__(CapturePdfController)
    controller._geometry_generation = 0
    controller._geometry_page_generation = {}
    controller._geometry_workers = {first, second}
    controller._geometry_worker_pages = {first: "a", second: "b"}
    controller._invalidate_geometry("a")
    assert first.interrupted and not second.interrupted
    assert controller._geometry_generation == 0
    assert controller._geometry_page_generation == {"a": 1}


def test_auto_capture_confirms_only_safe_automatic_detection():
    from types import SimpleNamespace
    from app.services.document_geometry_service import DocumentGeometryService
    controller = CapturePdfController.__new__(CapturePdfController)
    controller.view = SimpleNamespace(auto_capture=SimpleNamespace(isChecked=lambda: True))
    page = CapturePdfService.page_from_scan(Image.new("RGB", (100, 150), "white"))
    page.geometry = DocumentGeometryService.from_corners(
        page.image.size, ((.1, .1), (.9, .1), (.9, .9), (.1, .9)),
        confidence=.9, detection_status="DETECTED")
    controller._auto_confirm_page(page)
    assert page.capture_confirmed
    page.capture_confirmed = False
    page.acquisition_damage_risk = True
    controller._auto_confirm_page(page)
    assert not page.capture_confirmed
    page.acquisition_damage_risk = False
    from dataclasses import replace
    page.geometry = replace(page.geometry, detection_status="PARTIAL", confidence=.55)
    controller._auto_confirm_page(page)
    assert not page.capture_confirmed


def test_reenabling_auto_confirms_adjusted_current_page_without_new_scan():
    from types import SimpleNamespace
    from app.services.document_geometry_service import DocumentGeometryService
    controller = CapturePdfController.__new__(CapturePdfController)
    controller.view = SimpleNamespace(auto_capture=SimpleNamespace(isChecked=lambda: True))
    page = CapturePdfService.page_from_scan(Image.new("RGB", (100, 150), "white"))
    page.geometry = DocumentGeometryService.from_corners(page.image.size, ((.1, .1), (.9, .1), (.9, .9), (.1, .9)), confidence=.55)
    controller.state = CapturePdfWorkspace(pages=[page], current_page=0)
    controller._show_geometry = lambda: None
    controller._update_view_state = lambda: None
    controller._auto_capture_changed(True)
    assert page.capture_confirmed
    assert page.geometry.confidence == .55


def test_rotation_is_persisted_in_generated_pdf(tmp_path: Path):
    source = make_pdf(tmp_path / "source.pdf", ["ROTATE"])
    state = CapturePdfWorkspace(pages=CapturePdfService.pages_from_pdf(source), current_page=0)
    state.rotate([0], 90)
    output = CapturePdfService.materialize(state.pages, tmp_path / "rotated.pdf")
    assert int(PdfReader(output).pages[0].rotation) == 90


def test_import_image_open_and_add_pdf_then_extract(tmp_path: Path):
    image_path = tmp_path / "page.png"
    Image.new("RGB", (90, 120), "white").save(image_path)
    pages = CapturePdfService.pages_from_images([image_path])
    pages.extend(CapturePdfService.pages_from_pdf(make_pdf(tmp_path / "extra.pdf", ["PDF"])))
    output = CapturePdfService.materialize(pages, tmp_path / "combined.pdf")
    extracted = CapturePdfService.materialize([pages[1]], tmp_path / "extracted.pdf")
    assert len(PdfReader(output).pages) == 2
    assert PdfReader(extracted).pages[0].extract_text().strip() == "PDF"
    CapturePdfService.close_pages(pages)


def test_capture_view_exposes_single_workspace_actions_and_drag_state():
    application = app(); view = CapturePdfView()
    assert view.btn_scan is view.btn_scan_top
    assert view.btn_scan.text() == "Digitalizar"
    assert view.btn_ged.text() == "Adicionar"
    requested = []
    view.add_to_ged_by_code_requested.connect(lambda: requested.append(True))
    view.page_list.addItem("1")
    view.set_document_state("Teste", 1, False)
    view.btn_ged.click()
    assert requested == [True]
    assert not view.crop_preview.isChecked()
    assert view.scan_panel.isHidden()


def test_advanced_toggle_reveals_all_scanner_settings_without_duplicate_scan_action():
    application = app()
    view = CapturePdfView()
    view.profile_combo.setCurrentIndex(2)
    view.dpi_combo.setCurrentIndex(2)
    view.output_combo.setCurrentIndex(1)

    view.btn_advanced.click()

    assert not view.scan_panel.isHidden()
    assert view.profile_combo.currentData() == "bw"
    assert view.dpi_combo.currentData() == 600
    assert view.output_combo.currentData() == "DETECTED"
    assert view.btn_scan is view.btn_scan_top
    assert not [button for button in view.findChildren(QPushButton)
                if button.text() == "Iniciar Digitalização"]

    view.btn_advanced.click()
    assert view.scan_panel.isHidden()
    assert view.dpi_combo.currentData() == 600
    view.btn_advanced.setChecked(True)
    assert not view.scan_panel.isHidden()
    view.btn_advanced.setChecked(False)
    assert view.scan_panel.isHidden()
    assert view.page_list.dragDropMode().name == "InternalMove"
    assert view.page_list.selectionMode().name == "ExtendedSelection"
    view.set_devices(["Scanner Fake"])
    assert view.get_scan_config()["device"] == "Scanner Fake"
    view.resize(900, 600); view.show(); application.processEvents()
    assert view.splitter.count() == 3
    view.close()


def test_capture_worker_uses_native_finished_and_reports_failures():
    app(); messages = []; finished = []
    worker = CapturePdfWorker(lambda _progress, _cancelled: (_ for _ in ()).throw(RuntimeError("offline")))
    worker.failed.connect(messages.append); worker.finished.connect(lambda: finished.append(True))
    worker.start(); worker.wait(3000); app().processEvents()
    assert messages == ["offline"]
    assert finished == [True]


def test_fake_scan_adds_page_and_failure_preserves_existing_workspace(tmp_path: Path, monkeypatch):
    application = app(); database = Database(str(tmp_path / "smartfile.db"))
    controller = CapturePdfController(WorkspaceView(), DocumentService(database=database))
    try:
        controller._on_scan_succeeded(Image.new("RGB", (80, 100), "white"))
        # Rendering and geometry run asynchronously; allow slower loaded hosts to finish.
        wait_until(lambda: controller._render_worker is None, timeout=60000)
        assert len(controller.state.pages) == 1
        monkeypatch.setattr("app.controllers.capture_pdf_controller.QMessageBox.critical", lambda *args: None)
        controller._on_scan_failed("Scanner offline")
        assert len(controller.state.pages) == 1
    finally:
        controller.shutdown()
        controller.clear_workspace(confirm=False)
        database.close()


def test_controller_open_merge_reorder_rotate_remove_and_save(tmp_path: Path, monkeypatch):
    app(); database = Database(str(tmp_path / "smartfile.db")); workspace = WorkspaceView()
    controller = CapturePdfController(workspace, DocumentService(database=database))
    monkeypatch.setattr("app.controllers.capture_pdf_controller.QMessageBox.information", lambda *args: None)
    source = make_pdf(tmp_path / "base.pdf", ["A", "B"])
    extra = make_pdf(tmp_path / "extra.pdf", ["C"])
    controller.on_open_pdf(str(source)); wait_until(lambda: controller._operation_worker is None and controller._render_worker is None)
    controller.on_add_pdfs([str(extra)]); wait_until(lambda: controller._operation_worker is None and controller._render_worker is None)
    ids = [page.id for page in controller.state.pages]
    controller.on_reorder_pages([ids[2], ids[0], ids[1]]); wait_until(lambda: controller._render_worker is None)
    controller.on_rotate_pages([1], 90); wait_until(lambda: controller._render_worker is None)
    controller.on_remove_pages([2]); wait_until(lambda: controller._render_worker is None)
    output = tmp_path / "result.pdf"
    controller.on_save_pdf(str(output)); wait_until(lambda: controller._operation_worker is None)
    reader = PdfReader(output)
    assert [page.extract_text().strip() for page in reader.pages] == ["C", "A"]
    assert int(reader.pages[1].rotation) == 90
    controller.clear_workspace(confirm=False)


def test_controller_splits_every_workspace_page(tmp_path: Path, monkeypatch):
    app(); database = Database(str(tmp_path / "smartfile.db")); controller = CapturePdfController(WorkspaceView(), DocumentService(database=database))
    monkeypatch.setattr("app.controllers.capture_pdf_controller.QMessageBox.information", lambda *args: None)
    controller.state.add_pages(CapturePdfService.pages_from_pdf(make_pdf(tmp_path / "source.pdf", ["A", "B", "C"])))
    output = tmp_path / "split"
    controller.on_split_pdf(str(output)); wait_until(lambda: controller._operation_worker is None)
    files = sorted(output.glob("*.pdf"))
    assert len(files) == 3
    assert [PdfReader(path).pages[0].extract_text().strip() for path in files] == ["A", "B", "C"]
    controller.clear_workspace(confirm=False)


def test_ged_flow_uses_document_service_managed_storage(tmp_path: Path, monkeypatch):
    app(); database = Database(str(tmp_path / "smartfile.db")); service = DocumentService(database=database)
    controller = CapturePdfController(WorkspaceView(), service)
    controller.state.add_pages(CapturePdfService.pages_from_pdf(make_pdf(tmp_path / "ged.pdf", ["GED"])))
    class AcceptedDialog:
        title = type("Title", (), {"setText": lambda self, value: None})()
        def __init__(self, *args, **kwargs): pass
        def setWindowTitle(self, value): pass
        def exec(self): return QDialog.DialogCode.Accepted
        def values(self):
            return {"organization_id": service.active_organization_id, "folder_id": None, "title": "GED integrado", "category": "Documento", "description": None, "tags": None, "document_date": None, "notes": None, "source_type": "SCANNER", "sync_cloud": False}
    imported = []
    original = service.import_document
    def recording_import(path, **metadata):
        result = original(path, **metadata); imported.append((Path(path), metadata, result)); return result
    monkeypatch.setattr("app.controllers.capture_pdf_controller.ScannerImportDialog", AcceptedDialog)
    monkeypatch.setattr(service, "import_document", recording_import)
    monkeypatch.setattr("app.controllers.capture_pdf_controller.QMessageBox.information", lambda *args: None)
    controller.on_add_to_ged(); wait_until(lambda: controller._operation_worker is None)
    assert len(imported) == 1
    assert imported[0][1]["source_type"] == "PDF_TOOLS"
    document = service.get_document(imported[0][2].id)
    assert document is not None and document.managed is True
    assert Path(document.path).is_file()
    assert not list(database.paths.temp.glob("capture-pdf-*.pdf"))
    controller.clear_workspace(confirm=False)


def test_geometry_results_ignore_clear_removed_page_and_old_generation(tmp_path):
    from app.services.document_geometry_service import DocumentGeometryService
    app()
    database=Database(str(tmp_path/'geometry.sqlite'))
    controller=CapturePdfController(WorkspaceView(),DocumentService(database=database))
    page=CapturePdfService.page_from_scan(Image.new('RGB',(100,150),'white'))
    controller.state.add_pages([page])
    result=DocumentGeometryService.from_corners(page.image.size,DocumentGeometryService.FULL)
    controller._geometry_ready(((controller._geometry_generation-1, 0),page.id,result))
    assert page.geometry is None
    controller._geometry_ready(((controller._geometry_generation, 0),page.id,result))
    assert page.geometry is result
    controller.clear_workspace(confirm=False)
    controller._geometry_ready(((controller._geometry_generation-1, 0),page.id,result))
    assert not controller.state.pages
    old_scan=Image.new('RGB',(100,150),'white')
    controller._scan_received(controller._scan_generation-1,old_scan)
    assert not controller.state.pages
    controller.shutdown()


def test_crop_preview_and_saved_pdf_remove_capture_background(tmp_path):
    from app.services.document_geometry_service import DocumentGeometryService
    from app.models.capture_pdf_workspace import CapturePdfPage
    image = Image.new('RGB', (400, 500), '#202020')
    from PIL import ImageDraw
    ImageDraw.Draw(image).rectangle((60, 50, 339, 449), fill='white')
    original_bytes = image.tobytes()
    geometry = DocumentGeometryService.from_corners(image.size,
        ((.15,.1),(.85,.1),(.85,.9),(.15,.9)), detection_status='DETECTED')
    page = CapturePdfPage(image=image, geometry=geometry)
    preview = CapturePdfService.render_page(page)
    assert preview.width() == 280 and preview.height() == 400
    assert preview.pixelColor(140, 200).red() > 245
    output = CapturePdfService.materialize([page], tmp_path/'cropped.pdf')
    with fitz.open(output) as document:
        rect = document[0].get_image_rects(document[0].get_images()[0][0])[0]
        # No artificial 8 mm padding after a reliable crop.
        assert abs(rect.y0) < .1 and abs(rect.y1-document[0].rect.height) < .1
        pix = document[0].get_pixmap()
        assert pix.pixel(pix.width//2, pix.height//2)[0] > 245
    assert image.tobytes() == original_bytes


def test_partial_even_high_confidence_does_not_crop():
    from dataclasses import replace
    from app.services.document_geometry_service import DocumentGeometryService
    from app.models.capture_pdf_workspace import CapturePdfPage
    image = Image.new('RGB',(400,500),'gray')
    geometry = DocumentGeometryService.from_corners(image.size,
        ((.15,.1),(.85,.1),(.85,.9),(.15,.9)))
    for status,clipping in (('PARTIAL',False),('DETECTED',True),('NOT_DETECTED',False)):
        page = CapturePdfPage(image=image,geometry=replace(geometry,detection_status=status,possible_clipping=clipping))
        assert not CapturePdfService.can_crop(page)
        assert CapturePdfService.render_page(page).size().width() == 400


def test_controller_preview_toggle_keeps_geometry_only_for_crop(tmp_path,monkeypatch):
    from app.services.document_geometry_service import DocumentGeometryService
    app()
    controller=CapturePdfController(WorkspaceView(),DocumentService(database=Database(str(tmp_path/'preview.sqlite'))))
    page=CapturePdfService.page_from_scan(Image.new('RGB',(100,150),'white'))
    controller.state.add_pages([page])
    geometry=DocumentGeometryService.from_corners(page.image.size,((.1,.1),(.9,.1),(.9,.9),(.1,.9)))
    scheduled=[]
    monkeypatch.setattr(controller,'_schedule_render',lambda:scheduled.append(True))
    controller._geometry_ready(((controller._geometry_generation, 0),page.id,geometry))
    assert controller.state.dirty and scheduled
    controller._show_geometry()
    assert controller.view.preview.image_label.corners==geometry.normalized_corners
    controller.view.crop_preview.setChecked(True)
    controller._show_geometry()
    assert controller.view.preview.image_label.corners is None
    controller._reset_geometry()
    assert not CapturePdfService.can_crop(page)
    controller.shutdown()


def test_save_waits_for_detection_including_shortcut_calls(tmp_path,monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    app()
    controller=CapturePdfController(WorkspaceView(),DocumentService(database=Database(str(tmp_path/'pending.sqlite'))))
    page=CapturePdfService.page_from_scan(Image.new('RGB',(100,150),'white'))
    controller.state.add_pages([page])
    pending=object()
    controller._geometry_workers.add(pending)
    notices=[]
    monkeypatch.setattr(QMessageBox,'information',lambda *args:notices.append(args[2]))
    controller._update_view_state()
    assert not controller.view.btn_save.isEnabled()
    target=tmp_path/'premature.pdf'
    controller.on_save_pdf(str(target))
    controller.on_extract_pages([0],str(target))
    controller.on_split_pdf(str(tmp_path/'split'))
    controller.on_add_to_ged()
    assert len(notices)==4 and not target.exists()
    controller._geometry_finished(pending)
    assert not controller.view.btn_save.isEnabled()
    from app.services.document_geometry_service import DocumentGeometryService
    page.geometry = DocumentGeometryService.from_corners(page.image.size, DocumentGeometryService.FULL)
    controller._update_view_state()
    assert not controller.view.btn_save.isEnabled()
    controller._confirm_capture()
    assert page.capture_confirmed
    assert controller.view.btn_save.isEnabled()
    controller.shutdown()


def test_export_jpeg_uses_confirmed_crop_and_preserves_original(tmp_path):
    from app.services.document_geometry_service import DocumentGeometryService
    image = Image.new('RGB', (400, 300), 'white')
    page = CapturePdfService.page_from_scan(image)
    page.geometry = DocumentGeometryService.from_corners(
        image.size, ((.1, .1), (.9, .1), (.9, .9), (.1, .9)),
        confidence=.55, detection_status='MANUAL')
    page.capture_confirmed = True
    result = CapturePdfService.export_jpegs([page], tmp_path / 'capture.jpg')
    with Image.open(result[0]) as exported:
        assert exported.format == 'JPEG'
        assert 300 <= exported.width <= 330
        assert 230 <= exported.height <= 250
    assert page.image.size == (400, 300)


def test_jpeg_multiple_pages_pdf_render_and_invalid_scan(tmp_path):
    import pytest
    pages = CapturePdfService.pages_from_pdf(make_pdf(tmp_path / 'source.pdf', ['A', 'B']))
    outputs = CapturePdfService.export_jpegs(pages, tmp_path / 'pages.jpg')
    assert [path.name for path in outputs] == ['pages_001.jpg', 'pages_002.jpg']
    with Image.open(outputs[0]) as image:
        assert image.width > 900 and image.height > 1200
    with pytest.raises(FileExistsError):
        CapturePdfService.export_jpegs(pages, tmp_path / 'pages.jpg')
    scan = CapturePdfService.page_from_scan(Image.new('RGB', (100, 100)))
    with pytest.raises(ValueError, match='marcação'):
        CapturePdfService.export_jpegs([pages[0], scan], tmp_path / 'invalid.jpg')
    assert not (tmp_path / 'invalid_001.jpg').exists()


def test_save_dialog_jpeg_warns_before_emitting(monkeypatch, tmp_path):
    from PyQt6.QtWidgets import QFileDialog, QMessageBox
    app(); view = CapturePdfView()
    view.page_list.addItems(['1', '2'])
    emitted = []
    view.save_requested.connect(emitted.append)
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: (str(tmp_path / 'doc.pdf'), 'Imagem JPEG (*.jpg)'))
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.StandardButton.No)
    view._choose_save()
    assert not emitted
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.StandardButton.Yes)
    view._choose_save()
    assert emitted == [str(tmp_path / 'doc.jpg')]
    view.close()
