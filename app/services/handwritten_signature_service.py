from __future__ import annotations

from app.utils.atomic_output import publish_file
from app.utils.export_destination import require_external_output

import logging
import os
from pathlib import Path
from uuid import uuid4

import pymupdf as fitz
from PyQt6.QtGui import QImage

from app.errors.handwritten_signature_exceptions import (
    ExistingDigitalSignatureWarning,
    SignatureImageError,
    SignedDocumentWriteError,
)
from app.models.handwritten_signature_request import HandwrittenSignatureRequest
from app.models.handwritten_signature_result import HandwrittenSignatureResult

logger = logging.getLogger(__name__)


class HandwrittenSignatureService:
    """Incorpora uma marca manuscrita visual sem criar assinatura criptográfica."""

    def __init__(self, validation_service=None):
        self.validation_service = validation_service

    def has_digital_signatures(self, path: Path) -> bool:
        source = self._validated_pdf(path)
        try:
            with fitz.open(source) as document:
                return any(
                    widget.field_type == fitz.PDF_WIDGET_TYPE_SIGNATURE
                    for page in document
                    for widget in (page.widgets() or ())
                )
        except Exception as exc:
            raise SignatureImageError("Não foi possível verificar as assinaturas do PDF.") from exc

    def page_size(self, path: Path, page_number: int) -> tuple[float, float]:
        source = self._validated_pdf(path)
        with fitz.open(source) as document:
            if not 1 <= page_number <= document.page_count:
                from app.errors.handwritten_signature_exceptions import InvalidSignaturePageError
                raise InvalidSignaturePageError("A página selecionada não existe no documento.")
            rectangle = document[page_number - 1].rect
            return float(rectangle.width), float(rectangle.height)

    def apply(self, request: HandwrittenSignatureRequest) -> HandwrittenSignatureResult:
        before=None
        if self.validation_service is not None:
            self.validation_service._require(self.validation_service.active_organization_id(),'tools.use')
            before=self.validation_service.artifacts.hash_file(request.input_path)[0]
        result = self._apply_registered(request)
        if self.validation_service is not None:
            self.validation_service.record_derivative('SIGN_VISUAL', request.input_path, result.output_path, previous_sha256=before)
        return result

    def _apply_registered(self, request: HandwrittenSignatureRequest) -> HandwrittenSignatureResult:
        if not request.qr_visible:
            return self._apply(request)
        if self.validation_service is None:
            raise SignedDocumentWriteError("O QR requer o serviço de registro canônico da organização.")
        if self.has_digital_signatures(request.input_path):
            raise ExistingDigitalSignatureWarning("Não é permitido inserir QR em PDF já assinado digitalmente.")
        from app.entities.validation_record import ArtifactType, SignatureType
        def produce(payload, code):
            request.verification_url = payload
            request.qr_human_code = code
            return self._apply(request)
        return self.validation_service.finalize(
            produce, logical_name=request.output_path.name,
            artifact_type=ArtifactType.VISUAL_SIGNED_DOCUMENT,
            signature_type=SignatureType.VISUAL_HANDWRITTEN,
            document_id=request.validation_document_id, source_path=request.input_path)

    def _apply(self, request: HandwrittenSignatureRequest) -> HandwrittenSignatureResult:
        if self.validation_service is not None:
            try:require_external_output(request.output_path, self.validation_service.database.paths)
            except ValueError as exc:raise SignedDocumentWriteError(str(exc)) from exc
        source = self._validated_pdf(request.input_path)
        had_signatures = self.has_digital_signatures(source)
        if had_signatures and not request.existing_signatures_confirmed:
            raise ExistingDigitalSignatureWarning(
                "Este PDF possui assinatura digital. Alterar seu conteúdo pode invalidá-la."
            )
        page_size = self.page_size(source, request.page_number)
        request.validate(self._page_count(source), page_size)
        self._validate_image(request.signature_image)

        output = request.output_path.expanduser().absolute()
        temporary = output.with_name(f".{output.stem}.{uuid4().hex}.tmp.pdf")
        logger.info(
            "Aplicando assinatura manuscrita input=%s output=%s pagina=%s",
            source, output, request.page_number,
        )
        try:
            with fitz.open(source) as document:
                page = document[request.page_number - 1]
                rectangle = fitz.Rect(
                    request.x,
                    request.y,
                    request.x + request.width,
                    request.y + request.height,
                )
                page.insert_image(rectangle, stream=request.signature_image, keep_proportion=True, overlay=True)
                if request.qr_visible:
                    from app.services.signature_verification_service import SignatureVerificationService
                    SignatureVerificationService.insert_qr(document, request.verification_url or "", request.qr_page_number, request.qr_rect, request.qr_human_code)
                if request.add_caption:
                    self._insert_caption(page, request)
                document.save(temporary, garbage=0, deflate=True, encryption=fitz.PDF_ENCRYPT_KEEP)
            if not temporary.is_file() or temporary.stat().st_size == 0:
                raise SignedDocumentWriteError("O PDF de saída não foi gerado corretamente.")
            publish_file(temporary, output)
            temporary.unlink(missing_ok=True)
        except ExistingDigitalSignatureWarning:
            raise
        except Exception as exc:
            raise SignedDocumentWriteError("Não foi possível salvar o PDF com a assinatura manuscrita.") from exc
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                logger.warning("Não foi possível remover o temporário %s", temporary)

        logger.info("Assinatura manuscrita concluída output=%s", output)
        return HandwrittenSignatureResult(
            output_path=output,
            page_number=request.page_number,
            had_digital_signatures=had_signatures,
            signer_name=request.signer_name,
        )

    @staticmethod
    def _insert_caption(page: fitz.Page, request: HandwrittenSignatureRequest) -> None:
        name = request.signer_name or "Assinante"
        timestamp = request.signed_at.astimezone().strftime("%d/%m/%Y %H:%M")
        text = f"{name}\nAssinado eletronicamente em {timestamp}"
        top = min(request.y + request.height + 3, page.rect.height - 28)
        caption = fitz.Rect(request.x, top, request.x + request.width, min(top + 28, page.rect.height))
        page.insert_textbox(caption, text, fontsize=7, color=(0.15, 0.15, 0.15), align=0, overlay=True)

    @staticmethod
    def _validate_image(data: bytes) -> None:
        image = QImage.fromData(data, "PNG")
        if image.isNull() or not image.hasAlphaChannel():
            raise SignatureImageError("A assinatura deve ser uma imagem PNG transparente válida.")

    @staticmethod
    def _validated_pdf(path: Path) -> Path:
        try:
            source = Path(path).expanduser().resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise SignatureImageError("O PDF informado não existe.") from exc
        if not source.is_file() or source.suffix.lower() != ".pdf":
            raise SignatureImageError("O arquivo informado não é um PDF válido.")
        return source

    @staticmethod
    def _page_count(path: Path) -> int:
        with fitz.open(path) as document:
            return document.page_count
