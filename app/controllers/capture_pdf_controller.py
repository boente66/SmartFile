from __future__ import annotations

import logging
from pathlib import Path
from uuid import uuid4

from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QDialog, QMessageBox

from app.models.capture_pdf_workspace import CapturePdfWorkspace
from app.models.scan_config_model import ScanConfigModel
from app.services.capture_pdf_service import CapturePdfService
from app.services.document_geometry_service import DocumentGeometryService
from time import perf_counter
from app.services.document_service import DocumentService
from app.services.document_pattern_service import DocumentPatternService
from app.views.document_code_dialog import DocumentCodeDialog
from app.services.scan_service import ScanService
from app.utils.file_naming import safe_output_path
from app.views.capture_pdf_view import CapturePdfView
from app.views.scanner_import_dialog import ScannerImportDialog
from app.workers.capture_pdf_worker import CapturePdfWorker
from app.workers.scan_worker import ScanWorker

logger = logging.getLogger(__name__)


class CapturePdfController:
    """Coordena Scanner, composição de PDF, preview e importação documental."""

    def __init__(
        self,
        workspace,
        document_service: DocumentService,
        imported_callback=None,
        session_context=None,
    ):
        self.workspace = workspace
        self.document_service = document_service
        self.pattern_service = DocumentPatternService(document_service.database, session_context,
                                                      document_service)
        self.imported_callback = imported_callback
        self.session_context = session_context
        self.view = CapturePdfView()
        self.state = CapturePdfWorkspace()
        self._devices_loaded = False
        self._closing = False
        self._scan_worker: ScanWorker | None = None
        self._operation_worker: CapturePdfWorker | None = None
        self._render_worker: CapturePdfWorker | None = None
        self._render_generation = 0
        self._render_pending = False
        self._geometry_workers = set()
        self._geometry_generation = 0
        self._geometry_page_generation = {}
        self._geometry_worker_pages = {}
        self._scan_generation = 0
        self._connect_signals()
        self.workspace.register_view("capture_pdf", self.view)
        self.workspace.register_alias("scanner", "capture_pdf")
        self.workspace.register_alias("pdf", "capture_pdf")

    def _connect_signals(self) -> None:
        self.view.crop_preview.toggled.connect(lambda _checked: self._schedule_render())
        self.view.geometry_changed.connect(self._manual_geometry)
        self.view.confirm_capture_requested.connect(self._confirm_capture)
        self.view.auto_capture.toggled.connect(self._auto_capture_changed)
        self.view.detect_requested.connect(lambda: self._detect_page(self._current_page(), force=True))
        self.view.reset_geometry_requested.connect(self._reset_geometry)
        self.view.output_format_changed.connect(self._output_format)
        self.view.scan_requested.connect(self.on_scan_requested)
        self.view.import_images_requested.connect(self.on_import_images)
        self.view.open_pdf_requested.connect(self.on_open_pdf)
        self.view.add_pdfs_requested.connect(self.on_add_pdfs)
        self.view.remove_requested.connect(self.on_remove_pages)
        self.view.reorder_requested.connect(self.on_reorder_pages)
        self.view.rotate_requested.connect(self.on_rotate_pages)
        self.view.extract_requested.connect(self.on_extract_pages)
        self.view.split_requested.connect(self.on_split_pdf)
        self.view.save_requested.connect(self.on_save_pdf)
        self.view.add_to_ged_requested.connect(self.on_add_to_ged)
        self.view.add_to_ged_by_code_requested.connect(self.on_add_to_ged_by_code)
        self.view.clear_requested.connect(self.on_clear_requested)
        self.view.refresh_devices_requested.connect(self._load_devices)
        self.view.device_changed.connect(self._load_sources)
        self.view.current_page_changed.connect(self._set_current_page)

    # API pública usada pela navegação e pelo módulo Documentos.
    def _allow_tools(self):
        if self.session_context is not None:
            try:self.session_context.require_permission("tools.use")
            except RuntimeError as exc:
                QMessageBox.warning(self.view,"Captura e PDF",str(exc));return False
        return True

    def activate(self) -> None:
        if not self._allow_tools():return False
        self.workspace.show_view("capture_pdf")
        if not self._devices_loaded:
            self._load_devices()

    def open_document(self, path: str) -> None:
        if self.activate() is False:return
        self.on_open_pdf(path)

    def close_document(self) -> None:
        self.clear_workspace(confirm=False)

    def _load_devices(self) -> None:
        devices = ScanService.list_devices()
        self.view.set_devices(devices)
        self._devices_loaded = True

    def _load_sources(self, device_name: str) -> None:
        if not device_name or device_name == "Nenhum scanner encontrado":
            self.view.set_sources([])
            return
        self.view.set_sources(ScanService.list_sources(device_name))

    def on_scan_requested(self) -> None:
        if not self._allow_tools():return
        if self._scan_worker is not None or self._operation_worker is not None:
            QMessageBox.information(self.view, "Captura e PDF", "Aguarde a operação atual.")
            return
        values = self.view.get_scan_config()
        try:
            config = ScanConfigModel(
                device_name=values["device"],
                dpi=values["dpi"],
                color_mode=values["color"],
                source_name=values["source"],
            )
            config.validate()
        except Exception as exc:
            QMessageBox.warning(self.view, "Scanner", ScanService.friendly_error(exc, values.get("source")))
            return
        self._scan_generation += 1
        worker = ScanWorker(config)
        self._scan_worker = worker
        worker.progress.connect(self._show_progress)
        worker.succeeded.connect(lambda image, generation=self._scan_generation: self._scan_received(generation, image))
        worker.failed.connect(self._on_scan_failed)
        worker.finished.connect(lambda worker=worker: self._cleanup_scan_worker(worker))
        worker.finished.connect(worker.deleteLater)
        self._set_busy(True)
        worker.start()

    def _scan_received(self, generation, image):
        if generation != self._scan_generation:
            image.close(); return
        self._on_scan_succeeded(image)

    def _on_scan_succeeded(self, image) -> None:
        try:
            page = CapturePdfService.page_from_scan(image)
            page.output_format = self.view.output_combo.currentData()
            self.state.add_pages([page])
            self.state.source = "SCANNER"
            if self.state.output_name == "Novo documento":
                self.state.output_name = "Documento digitalizado"
            self._schedule_render()
            self._detect_page(page)
        finally:
            if hasattr(image, "close"):
                image.close()

    def _on_scan_failed(self, message: str) -> None:
        logger.warning("capture_pdf.scan.failed message=%s", message)
        QMessageBox.critical(self.view, "Erro ao digitalizar", message)

    def _cleanup_scan_worker(self, worker: ScanWorker) -> None:
        if self._scan_worker is worker:
            self._scan_worker = None
            self._set_busy(False)

    def on_import_images(self, paths: list[str]) -> None:
        if not self._allow_tools():return
        sources = [Path(path) for path in paths]
        if not sources:
            return

        def task(progress, cancelled):
            progress(10, "Validando imagens")
            if cancelled():
                raise InterruptedError
            result = CapturePdfService.pages_from_images(sources)
            progress(100, "Imagens importadas")
            return result

        self._start_operation(task, self._on_images_loaded, "Importar imagens")

    def _on_images_loaded(self, pages) -> None:
        self.state.add_pages(pages)
        for page in pages:
            page.output_format = self.view.output_combo.currentData()
            self._detect_page(page)
        self.state.source = self.state.source or "IMAGES"
        if self.state.output_name == "Novo documento":
            self.state.output_name = sources_name(pages, "Imagens importadas")
        self._schedule_render()

    def on_open_pdf(self, path: str) -> None:
        if not self._allow_tools():return
        source = Path(path)

        def task(progress, cancelled):
            progress(10, "Abrindo PDF")
            if cancelled():
                raise InterruptedError
            pages = CapturePdfService.pages_from_pdf(source)
            progress(100, "PDF aberto")
            return pages

        self._start_operation(
            task,
            lambda pages: self._replace_with_pdf(source, pages),
            "Abrir PDF",
        )

    def _replace_with_pdf(self, source: Path, pages) -> None:
        self._invalidate_geometry()
        CapturePdfService.close_pages(self.state.clear())
        self.state.public_uuid=str(uuid4())
        self.state.add_pages(pages)
        self.state.source = "PDF"
        self.state.output_name = source.stem
        self.state.dirty = False
        self._schedule_render()

    def on_add_pdfs(self, paths: list[str]) -> None:
        if not self._allow_tools():return
        sources = [Path(path) for path in paths]
        if not sources:
            return

        def task(progress, cancelled):
            pages = []
            try:
                for index, source in enumerate(sources):
                    if cancelled():
                        raise InterruptedError
                    progress(10 + int(index * 80 / len(sources)), f"Adicionando {source.name}")
                    pages.extend(CapturePdfService.pages_from_pdf(source))
                progress(100, "PDFs adicionados")
                return pages
            except Exception:
                CapturePdfService.close_pages(pages)
                raise

        self._start_operation(task, self._on_pdfs_added, "Adicionar PDFs")

    def _on_pdfs_added(self, pages) -> None:
        self.state.add_pages(pages)
        self.state.source = self.state.source or "PDF"
        if self.state.output_name == "Novo documento":
            self.state.output_name = sources_name(pages, "Documento mesclado")
        self._schedule_render()

    def on_remove_pages(self, indexes: list[int]) -> None:
        if not indexes:
            return
        if len(indexes) == len(self.state.pages):
            answer = QMessageBox.question(
                self.view, "Remover páginas", "Remover todas as páginas do workspace?"
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        CapturePdfService.close_pages(self.state.remove(indexes))
        self._schedule_render()

    def on_reorder_pages(self, page_ids: list[str]) -> None:
        try:
            self.state.reorder(page_ids)
            self._schedule_render()
        except ValueError as exc:
            QMessageBox.warning(self.view, "Reordenar páginas", str(exc))

    def on_rotate_pages(self, indexes: list[int], degrees: int) -> None:
        try:
            self.state.rotate(indexes, degrees)
            self._schedule_render()
        except ValueError as exc:
            QMessageBox.warning(self.view, "Girar páginas", str(exc))

    def on_extract_pages(self, indexes: list[int], path: str) -> None:
        if not self._allow_tools():return
        if self._geometry_workers or self._render_worker is not None or self._render_pending:
            QMessageBox.information(self.view, "Enquadramento", "Aguarde a detecção de bordas e a atualização da prévia antes de salvar.")
            return
        pages = [self.state.pages[index] for index in indexes if 0 <= index < len(self.state.pages)]
        if not pages:
            return
        self._materialize_to(Path(path), pages, "Extrair páginas", reopen=False)

    def on_save_pdf(self, path: str) -> None:
        if not self._allow_tools():return
        if self._geometry_workers or self._render_worker is not None or self._render_pending:
            QMessageBox.information(self.view, "Enquadramento", "Aguarde a detecção de bordas e a atualização da prévia antes de salvar.")
            return
        if not self.state.pages:
            QMessageBox.warning(self.view, "Salvar como", "Nenhuma página disponível.")
            return
        self._materialize_to(Path(path), self.state.pages, "Salvar como", reopen=True)

    def on_split_pdf(self, directory: str) -> None:
        if not self._allow_tools():return
        if self._geometry_workers or self._render_worker is not None or self._render_pending:
            QMessageBox.information(self.view, "Enquadramento", "Aguarde a detecção de bordas e a atualização da prévia antes de salvar.")
            return
        if not self.state.pages:
            return
        target = Path(directory).expanduser().resolve()
        snapshot = self.state.snapshot()
        output_name=self.state.output_name
        source_type='SCANNER' if self.state.source=='SCANNER' else 'PDF_TOOLS'

        def task(progress, cancelled):
            outputs = []
            try:
                CapturePdfService.validate_pages(snapshot)
                target.mkdir(parents=True, exist_ok=True)
                for index, page in enumerate(snapshot, start=1):
                    if cancelled():
                        raise InterruptedError
                    progress(
                        int(index * 100 / len(snapshot)),
                        f"Gerando página {index} de {len(snapshot)}",
                    )
                    output = safe_output_path(
                        target / f"{output_name}_pagina_{index}.pdf"
                    )
                    result=CapturePdfService.materialize([page], output)
                    self.document_service.record_output(result,(page.source_path,) if page.source_path else (),
                        action='PDF_SPLIT',public_uuid=page.id,source_type=source_type)
                    outputs.append(result)
                return outputs
            finally:
                CapturePdfService.close_pages(snapshot)

        self._start_operation(
            task,
            lambda outputs: QMessageBox.information(
                self.view,
                "Dividir PDF",
                f"{len(outputs)} arquivo(s) criado(s) em:\n{target}",
            ),
            "Dividir PDF",
        )

    def _materialize_to(self, requested: Path, pages, title: str, *, reopen: bool) -> None:
        output = safe_output_path(requested.expanduser())
        snapshot = CapturePdfWorkspace(pages=list(pages)).snapshot()
        document_uuid=self.state.public_uuid
        source_type='SCANNER' if self.state.source=='SCANNER' else 'PDF_TOOLS'
        source_paths=tuple(page.source_path for page in snapshot if page.source_path)

        def task(progress, cancelled):
            try:
                progress(10, "Preparando páginas")
                if cancelled():
                    raise InterruptedError
                if output.suffix.lower() in {".jpg", ".jpeg"}:
                    results = CapturePdfService.export_jpegs(snapshot, output)
                else:
                    results = [CapturePdfService.materialize(snapshot, output)]
                for result in results:
                    self.document_service.record_output(result,source_paths,
                        action='SCAN' if source_type=='SCANNER' else 'CREATE',
                        public_uuid=document_uuid,source_type=source_type)
                progress(100, "Arquivo(s) gerado(s)")
                return results
            finally:
                CapturePdfService.close_pages(snapshot)

        def succeeded(results: list[Path]) -> None:
            QMessageBox.information(self.view, title, "Arquivo(s) salvo(s) com sucesso:\n" + "\n".join(str(result) for result in results))
            if reopen:
                self.state.output_name = output.stem
                self.state.dirty = False
                self._update_view_state()

        self._start_operation(task, succeeded, title)

    def on_add_to_ged(self) -> None:
        if not self._allow_tools():return
        if self._geometry_workers or self._render_worker is not None or self._render_pending:
            QMessageBox.information(self.view, "Enquadramento", "Aguarde a detecção de bordas e a atualização da prévia antes de salvar.")
            return
        if not self.state.pages:
            QMessageBox.warning(self.view, "Adicionar ao SmartFile", "Nenhuma página disponível.")
            return
        allowed = None
        if self.session_context and self.session_context.is_authenticated():
            allowed = [item.organization_id for item in self.session_context.memberships]
        try:
            organizations, folders = self.document_service.import_destinations(allowed)
        except (RuntimeError, PermissionError) as exc:
            QMessageBox.warning(self.view, "Adicionar ao GED", str(exc))
            return
        dialog = ScannerImportDialog(
            organizations, folders, self.document_service.active_organization_id, self.view
        )
        dialog.setWindowTitle("Adicionar documento ao SmartFile")
        dialog.title.setText(self.state.output_name)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        metadata = dialog.values()
        metadata["source_type"] = "SCANNER" if self.state.source == "SCANNER" else "PDF_TOOLS"
        temporary = self.document_service.database.paths.temp / f"capture-pdf-{uuid4()}.pdf"
        snapshot = self.state.snapshot()

        def task(progress, cancelled):
            try:
                progress(10, "Gerando documento final")
                if cancelled():
                    raise InterruptedError
                CapturePdfService.materialize(snapshot, temporary)
                progress(55, "Adicionando ao armazenamento gerenciado")
                if cancelled():
                    raise InterruptedError
                document = self.document_service.import_document(str(temporary), **metadata)
                progress(100, "Documento adicionado ao SmartFile")
                return document
            finally:
                temporary.unlink(missing_ok=True)
                CapturePdfService.close_pages(snapshot)

        self._start_operation(task, self._on_ged_succeeded, "Adicionar ao SmartFile", organization_id=metadata["organization_id"])

    def on_add_to_ged_by_code(self) -> None:
        if not self._allow_tools():
            return
        if self._geometry_workers or self._render_worker is not None or self._render_pending:
            QMessageBox.information(self.view, "Enquadramento", "Aguarde a atualização da prévia antes de salvar.")
            return
        if not self.state.pages:
            QMessageBox.warning(self.view, "Adicionar ao GED", "Nenhuma página disponível.")
            return
        try:
            allowed = None
            if self.session_context and self.session_context.is_authenticated():
                allowed = [member.organization_id for member in self.session_context.memberships]
            organizations, folders = self.document_service.import_destinations(allowed)
            dialog = DocumentCodeDialog(self.pattern_service, organizations,
                                        folders_by_organization=folders, parent=self.view)
            dialog.title_input.setText(self.state.output_name or "Documento digitalizado")
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            values = dialog.values()
            organization_id = values["organization_id"]
            snapshot = self.state.snapshot()
            temporary = self.document_service.database.paths.temp / f"capture-pdf-{uuid4()}.pdf"
            source_type = "SCANNER" if self.state.source == "SCANNER" else "PDF_TOOLS"
            def task(progress, cancelled):
                try:
                    progress(10, "Gerando documento final")
                    if cancelled(): raise InterruptedError
                    CapturePdfService.materialize(snapshot, temporary)
                    progress(55, "Validando documento e adicionando ao SmartFile")
                    if cancelled(): raise InterruptedError
                    if values["mode"] == "manual":
                        return self.document_service.import_document(
                            str(temporary), values["folder_id"], organization_id=organization_id,
                            title=values["title"], description=values["description"],
                            source_type=source_type, sync_cloud=values["sync_cloud"], cancelled=cancelled)
                    return self.pattern_service.add_document(organization_id, values["code"],
                        str(temporary), sync_cloud=values["sync_cloud"], source_type=source_type,
                        cancelled=cancelled)
                finally:
                    temporary.unlink(missing_ok=True)
                    CapturePdfService.close_pages(snapshot)
            self._start_operation(task, self._on_ged_succeeded, "Adicionar ao SmartFile", organization_id=organization_id)
        except Exception as exc:
            QMessageBox.warning(self.view, "Adicionar ao GED", str(exc))

    def _on_ged_succeeded(self, document) -> None:
        self.state.dirty = False
        if self.imported_callback:
            self.imported_callback()
        QMessageBox.information(
            self.view,
            "Adicionar ao SmartFile",
            f"Documento adicionado com sucesso: {document.name}",
        )

    def on_clear_requested(self) -> None:
        self.clear_workspace(confirm=True)

    def clear_workspace(self, *, confirm: bool) -> bool:
        if confirm and self.state.pages:
            answer = QMessageBox.question(
                self.view,
                "Limpar workspace",
                "Descartar todas as páginas desta sessão?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
        self._invalidate_geometry()
        self._scan_generation += 1
        if self._scan_worker: self._scan_worker.requestInterruption()
        CapturePdfService.close_pages(self.state.clear())
        # Invalida qualquer resultado já enfileirado antes de limpar a View.
        self._render_generation += 1
        self._render_pending = False
        if self._render_worker is not None:
            self._render_worker.requestInterruption()
        self.view.set_pages([], -1)
        self._update_view_state()
        return True

    def _start_operation(self, task, succeeded, title: str, organization_id=None) -> None:
        if self._operation_worker is not None:
            QMessageBox.information(self.view, title, "Aguarde a operação atual.")
            return
        worker = CapturePdfWorker(task, audit_actor=self.document_service.audit.capture(organization_id or self.document_service.active_organization_id))
        self._operation_worker = worker
        worker.progress.connect(lambda value, message: self._show_progress(value,message) if not self._closing and self._operation_worker is worker else None)
        worker.succeeded.connect(lambda result: succeeded(result) if not self._closing and self._operation_worker is worker
                                 and (organization_id is None or self.document_service.active_organization_id == organization_id) else None)
        worker.failed.connect(lambda message: self._operation_failed(title, message)
                              if organization_id is None or self.document_service.active_organization_id == organization_id else None)
        worker.finished.connect(lambda worker=worker: self._cleanup_operation(worker))
        worker.finished.connect(worker.deleteLater)
        self._set_busy(True)
        worker.start()

    def _cleanup_operation(self, worker: CapturePdfWorker) -> None:
        if self._operation_worker is worker:
            self._operation_worker = None
            if not self._closing:self._set_busy(False)

    def _operation_failed(self, title: str, message: str) -> None:
        logger.warning("capture_pdf.operation.failed title=%s message=%s", title, message)
        if self._closing:return
        QMessageBox.critical(self.view, title, message)

    def _schedule_render(self) -> None:
        self._render_generation += 1
        if self._render_worker is not None:
            self._render_pending = True
            self._render_worker.requestInterruption()
            return
        generation = self._render_generation
        snapshot = self.state.snapshot()
        show_crop = self.view.crop_preview.isChecked()

        def task(progress, cancelled):
            try:
                progress(10, "Gerando visualização")
                # Editing overlays use source coordinates; final preview uses the saved crop.
                if not show_crop:
                    for page in snapshot: page.geometry = None
                images = CapturePdfService.render_pages(snapshot, scale=0.55, cancelled=cancelled)
                progress(100, "Visualização pronta")
                return generation, [page.id for page in snapshot], images
            finally:
                CapturePdfService.close_pages(snapshot)

        worker = CapturePdfWorker(task)
        self._render_worker = worker
        worker.succeeded.connect(self._render_succeeded)
        worker.failed.connect(lambda message: self._operation_failed("Visualização", message) if generation == self._render_generation else None)
        worker.finished.connect(lambda worker=worker: self._cleanup_render(worker))
        worker.finished.connect(worker.deleteLater)
        self._update_view_state()
        worker.start()

    def _render_succeeded(self, result) -> None:
        generation, page_ids, images = result
        if generation != self._render_generation:
            return
        pixmaps = [(page_id, QPixmap.fromImage(image)) for page_id, image in zip(page_ids, images)]
        self.view.set_pages(pixmaps, self.state.current_page)
        self._show_geometry()
        self._update_view_state()

    def _cleanup_render(self, worker: CapturePdfWorker) -> None:
        if self._render_worker is worker:
            self._render_worker = None
            pending = self._render_pending
            self._render_pending = False
            if not self._closing:
                if pending and self.state.pages:self._schedule_render()
                self._update_view_state()

    def _set_current_page(self, index: int) -> None:
        if 0 <= index < len(self.state.pages):
            self.state.current_page = index
            self._show_geometry()

    def _current_page(self):
        return self.state.pages[self.state.current_page] if 0 <= self.state.current_page < len(self.state.pages) else None

    def _invalidate_geometry(self, page_id=None):
        if page_id is None:
            self._geometry_generation += 1
            for worker in self._geometry_workers: worker.requestInterruption()
        else:
            self._geometry_page_generation[page_id] = self._geometry_page_generation.get(page_id, 0) + 1
            for worker, worker_page in self._geometry_worker_pages.items():
                if worker_page == page_id: worker.requestInterruption()

    def _detect_page(self, page, force=False):
        if page is None or page.image is None or self._operation_worker is not None or (page.geometry is not None and not force): return
        if force: self._invalidate_geometry(page.id)
        generation = (self._geometry_generation, self._geometry_page_generation.get(page.id, 0))
        page_id = page.id
        original = page.image.copy()
        dpi, source, area = page.scan_dpi, page.measurement_source, page.physical_area_mm
        def task(progress, cancelled):
            try:
                result = DocumentGeometryService.detect(original, dpi=dpi, measurement_source=source,
                    physical_area_mm=area, cancelled=cancelled)
                return generation, page_id, result
            finally: original.close()
        worker = CapturePdfWorker(task)
        self._geometry_workers.add(worker)
        self._geometry_worker_pages[worker] = page_id
        worker.succeeded.connect(self._geometry_ready)
        worker.failed.connect(lambda message: logger.warning("geometry.failed %s", message))
        worker.finished.connect(lambda w=worker: self._geometry_finished(w))
        worker.finished.connect(worker.deleteLater)
        worker.start()
        self._update_view_state()

    def _geometry_finished(self, worker):
        self._geometry_workers.discard(worker)
        self._geometry_worker_pages.pop(worker, None)
        if not self._closing:self._update_view_state()

    def _geometry_ready(self, payload):
        generation, page_id, result = payload
        if generation != (self._geometry_generation, self._geometry_page_generation.get(page_id, 0)): return
        page = next((p for p in self.state.pages if p.id == page_id), None)
        if page is None: return
        start = perf_counter()
        page.geometry = result
        page.capture_confirmed = False
        page.acquisition_damage_risk = page.acquisition_damage_risk or "visible_edge_extrapolates_outside_capture" in result.boundary_evidence
        self._auto_confirm_page(page)
        self.state.dirty = True
        self._schedule_render()
        logger.info("geometry.result preview=%s detection_ms=%.2f application_ms=%.2f", result.analysis_resolution,
                    result.detection_ms, (perf_counter()-start)*1000)

    def _auto_confirm_page(self, page):
        if (self.view.auto_capture.isChecked() and page.source_kind == "SCAN"
                and page.geometry and page.geometry.detection_status == "DETECTED"
                and not page.acquisition_damage_risk and CapturePdfService.can_crop(page)):
            page.capture_confirmed = True

    def _auto_capture_changed(self, enabled):
        if enabled:
            for page in self.state.pages:
                self._auto_confirm_page(page)
                if (page is self._current_page() and page.source_kind == "SCAN" and page.geometry
                        and page.geometry.detection_status == "MANUAL"
                        and not page.acquisition_damage_risk
                        and CapturePdfService.can_crop(page)):
                    page.capture_confirmed = True
        self._show_geometry()
        self._update_view_state()

    def _show_geometry(self):
        page = self._current_page()
        geometry = page.geometry if page else None
        overlay = geometry
        if page and geometry and page.rotation:
            from dataclasses import replace
            corners = geometry.normalized_corners
            for _ in range(page.rotation//90): corners = tuple((1-y,x) for x,y in corners)
            overlay = replace(geometry, normalized_corners=corners)
        if page and self.view.crop_preview.isChecked() and CapturePdfService.can_crop(page):
            overlay = None
        self.view.preview.set_geometry(overlay)
        description = geometry.description() if geometry else ""
        if geometry:
            description += "\nRecorte aplicado à saída." if CapturePdfService.can_crop(page) else ("\nRevise as bordas antes de salvar." if page.source_kind == "SCAN" else "\nRecorte não aplicado; a área original será preservada.")
            description += f"\nConfiança: {geometry.confidence * 100:.0f}%"
            if page.scan_dpi:
                description += f"\nResolução: {page.scan_dpi} dpi"
            if page.detected_color:
                description += f"\nCor: {page.detected_color}"
        valid = bool(page and CapturePdfService.can_crop(page))
        if page and page.source_kind == "PDF":
            self.view.geometry_status.setText("Página PDF existente")
            self.view.page_validation_label.setText("Recorte não exigido para PDF existente")
        else:
            self.view.geometry_status.setText("Marcação utilizável" if valid else "Marcação aguardando revisão")
            if page and page.source_kind == "SCAN" and page.acquisition_damage_risk:
                validation = "Possível conteúdo fora da imagem; digitalize novamente"
            elif page and page.source_kind == "SCAN" and valid:
                validation = "Captura confirmada" if page.capture_confirmed else "Confirme a marcação em Capturar"
            else:
                validation = "Marcação utilizável para recorte" if valid else ("Revise as bordas antes de salvar" if page and page.source_kind == "SCAN" else "Revise as bordas para aplicar o recorte")
            self.view.page_validation_label.setText(validation)
        self.view.geometry_label.setText(description)

    def _manual_geometry(self, corners):
        page = self._current_page()
        if page is None or page.image is None or self._operation_worker is not None: return
        for _ in range(page.rotation//90): corners = tuple((y,1-x) for x,y in corners)
        try:
            geometry = DocumentGeometryService.from_corners(page.image.size, corners,
                dpi=page.scan_dpi, measurement_source=page.measurement_source,
                physical_area_mm=page.physical_area_mm,
                confidence=page.geometry.confidence if page.geometry else 0.0)
        except (ValueError, OSError): return
        self._invalidate_geometry(page.id)
        page.geometry = geometry
        page.capture_confirmed = False
        self.state.dirty = True
        self._show_geometry()
        self._schedule_render()

    def _confirm_capture(self):
        page = self._current_page()
        if page is None or page.source_kind != "SCAN":
            return
        if self._geometry_workers or self._render_worker is not None or self._render_pending:
            QMessageBox.information(self.view, "Capturar", "Aguarde o processamento da página.")
            return
        if not CapturePdfService.can_crop(page):
            QMessageBox.warning(self.view, "Capturar", "Revise as bordas antes de confirmar a captura.")
            return
        if page.acquisition_damage_risk:
            QMessageBox.warning(self.view, "Capturar", "Há evidência de possível conteúdo fora da imagem. Digitalize novamente.")
            return
        page.capture_confirmed = True
        self.state.dirty = True
        self._show_geometry()
        self._update_view_state()

    def _reset_geometry(self):
        page = self._current_page()
        if page is None or self._operation_worker is not None: return
        self._invalidate_geometry(page.id)
        page.geometry = None
        page.capture_confirmed = False
        if page.image is not None:
            page.geometry = DocumentGeometryService.from_corners(page.image.size, DocumentGeometryService.FULL, confidence=0, detection_status="NOT_DETECTED")
        self.state.dirty = True
        self._show_geometry()
        self._schedule_render()

    def _output_format(self, value):
        for page in self.state.pages: page.output_format = value
        self.state.dirty = bool(self.state.pages)

    def shutdown(self):
        self._closing = True
        self._render_generation += 1
        self._render_pending = False
        self._scan_generation += 1
        self._invalidate_geometry()
        for worker in (*self._geometry_workers, self._scan_worker, self._render_worker, self._operation_worker):
            if worker and worker.isRunning(): worker.requestInterruption(); worker.wait(5000)

    def _set_busy(self, busy: bool) -> None:
        self.view.set_document_state(self.state.output_name, len(self.state.pages), busy or bool(self._geometry_workers) or self._render_worker is not None or self._render_pending)
        self._update_validation_state()

    def _update_view_state(self) -> None:
        busy = self._operation_worker is not None or self._scan_worker is not None or bool(self._geometry_workers) or self._render_worker is not None or self._render_pending
        self.view.set_document_state(self.state.output_name, len(self.state.pages), busy)
        self._update_validation_state()

    def _update_validation_state(self) -> None:
        pending = sum(page.source_kind == "SCAN" and (not CapturePdfService.can_crop(page) or not page.capture_confirmed or page.acquisition_damage_risk)
                      for page in self.state.pages)
        self.view.set_validation_state(pending)

    def _show_progress(self, value: int, message: str) -> None:
        self.view.set_status(f"{message} {value}%")


def sources_name(pages, fallback: str) -> str:
    for page in pages:
        if page.source_path is not None:
            return page.source_path.stem
    return fallback
