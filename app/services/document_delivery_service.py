from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path, PureWindowsPath
from uuid import uuid4, UUID

from app.entities.document_delivery_entity import DocumentDeliveryEntity, DocumentDeliveryItemEntity, DeliveryHistoryEntity
from app.entities.document_request_entity import DocumentRequestEntity
from app.entities.delivery_receipt_entity import DeliveryAcknowledgementReceiptEntity
from app.errors.delivery_exceptions import DeliveryIntegrityError, DeliveryNotFoundError, DeliveryValidationError
from app.repositories.delivery_history_repository import DeliveryHistoryRepository
from app.repositories.document_delivery_repository import DocumentDeliveryItemRepository, DocumentDeliveryRepository
from app.repositories.document_request_repository import DocumentRequestRepository
from app.repositories.delivery_receipt_repository import DeliveryAcknowledgementReceiptRepository
from app.repositories.organization_member_repository import OrganizationMemberRepository
from app.repositories.user_repository import UserRepository
from app.services.smartfile_instance_service import SmartFileInstanceService
from app.services.audit_service import AuditService
from types import SimpleNamespace
from app.services.delivery_receipt_pdf_service import DeliveryReceiptPdfService
from app.services.signature_image_service import SignatureImageService
from app.services.organization_feature_service import OrganizationFeatureService
from app.services.organization_service import OrganizationService
from app.models.delivery_receipt_request import DeliveryReceiptDocument, DeliveryReceiptRequest
from app.utils.file_naming import safe_output_path
from app.utils.atomic_output import atomic_output
from app.delivery.protocol import DELIVERY_PROTOCOL_VERSION

logger = logging.getLogger(__name__)


class DocumentDeliveryService:
    MAX_ITEM_SIZE = 4 * 1024 * 1024 * 1024
    CHUNK_SIZE = 1024 * 1024
    MAX_RETRY_ATTEMPTS = 8

    def __init__(self, database, context=None, document_service=None):
        self.database = database; self.context = context; self.document_service = document_service
        self.deliveries = DocumentDeliveryRepository(database=database)
        self.items = DocumentDeliveryItemRepository(database=database)
        self.history = DeliveryHistoryRepository(database=database)
        self.audit = AuditService(database, context)
        self.instances = SmartFileInstanceService(database, context)
        self.requests = DocumentRequestRepository(database=database)
        self.members = OrganizationMemberRepository(database=database)
        self.users = UserRepository(database=database)
        self.receipts = DeliveryAcknowledgementReceiptRepository(database=database)
        self.receipt_pdf = DeliveryReceiptPdfService()
        from app.services.document_validation_service import DocumentValidationService
        self.validation = DocumentValidationService(database, context)
        self.signature_images = SignatureImageService()
        self.organizations = OrganizationService(database)
        self.features = OrganizationFeatureService(database)
        self.notification_callback = None
        self.request_received_callback = None

    def create(self, organization_id: int, basket, recipient_instance_id: str, message: str | None = None) -> DocumentDeliveryEntity:
        self._require(organization_id, "delivery.create")
        if not basket.items: raise DeliveryValidationError("A cesta de documentos está vazia.")
        if basket.recipient_user_id is None: raise DeliveryValidationError("Selecione o destinatário.")
        self._validate_recipient(organization_id, basket.recipient_user_id)
        local = self.instances.local(organization_id)
        peer = self.instances.repository.find_by_instance_id(recipient_instance_id)
        if peer is None or peer.organization_id != organization_id or peer.is_local:
            raise DeliveryValidationError("Instalação destinatária não cadastrada.")
        if peer.owner_user_id != basket.recipient_user_id:
            raise DeliveryValidationError("A instalação selecionada não pertence ao destinatário.")
        if basket.request_id:
            request = self.requests.find_by_id(basket.request_id, organization_id)
            if request is None or request.status != "ATTENDED":
                raise DeliveryValidationError("A solicitação deve estar ATENDIDA antes do envio.")
            if request.requested_by_user_id != basket.recipient_user_id:
                raise DeliveryValidationError("O destinatário difere do solicitante original.")
        item_snapshots = []
        for reference in basket.items:
            document = self.document_service.get_document(reference.document_id)
            if document is None: raise DeliveryValidationError(f"Documento {reference.document_id} não encontrado.")
            path = Path(document.path).resolve(strict=True)
            item_snapshots.append((document, path, path.stat().st_size, self._checksum(path)))
        now = self._now()
        with self.database.transaction():
            delivery = self.deliveries.create(DocumentDeliveryEntity(
                audit_actor_json=self.audit.serialize_actor(self.audit.capture(organization_id)),
                delivery_uuid=str(uuid4()), protocol_number=self._protocol(now), organization_id=organization_id,
                request_id=basket.request_id, sender_user_id=self.context.current_user.id,
                recipient_user_id=basket.recipient_user_id, sender_instance_id=local.instance_id,
                recipient_instance_id=peer.instance_id, recipient_host=peer.current_ip,
                recipient_port=peer.http_port, direction="OUTGOING", message=(message or "").strip() or None,
                status="CREATED", created_at=now,
            ))
            for document, _path, size, checksum in item_snapshots:
                self.items.create(DocumentDeliveryItemEntity(
                    item_uuid=str(uuid4()), delivery_id=delivery.id, document_id=document.id,
                    source_document_uuid=document.public_uuid,
                    logical_name=self._safe_name(document.name), size=size,
                    sha256=checksum,
                ))
        self._record(delivery, "DELIVERY_CREATED", f"Protocolo {delivery.protocol_number} criado.")
        return delivery

    def queue(self, delivery_id: int, error: str | None = None) -> None:
        delivery = self._delivery(delivery_id); attempts = delivery.attempts + (1 if error else 0)
        if error and attempts >= self.MAX_RETRY_ATTEMPTS:
            self.deliveries.update(
                delivery_id, status="FAILED", attempts=attempts,
                next_attempt_at=None, last_error=error[:500],
            )
            self._record(delivery, "DELIVERY_FAILED", "Limite automático de tentativas atingido.")
            return
        delay = min(30 * (2 ** min(attempts, 6)), 3600)
        self.deliveries.update(delivery_id, status="QUEUED", attempts=attempts,
            queued_at=delivery.queued_at or self._now(), next_attempt_at=(datetime.now(timezone.utc)+timedelta(seconds=delay)).isoformat() if error else self._now(),
            last_error=(error or None)[:500] if error else None)
        self._request_transition(delivery, "DELIVERING")
        self._record(delivery, "DELIVERY_QUEUED", error or "Entrega adicionada à fila.")

    def mark_sending(self, delivery_id: int) -> None:
        self.deliveries.update(delivery_id, status="SENDING", sent_at=self._now(), last_error=None)

    def mark_delivered(self, delivery_id: int) -> None:
        delivery = self._delivery(delivery_id); now = self._now()
        with self.database.transaction():
            self.deliveries.update(delivery_id, status="DELIVERED", delivered_at=now, next_attempt_at=None, last_error=None)
            self._request_transition(delivery, "DELIVERED")
            self._record(delivery, "DELIVERY_DELIVERED", "Todos os itens foram recebidos e verificados.")

    def mark_viewed(self, protocol: str, user_id: int) -> None:
        delivery = self._protocol_delivery(protocol); self._assert_recipient(delivery, user_id)
        if delivery.status not in {"DELIVERED", "VIEWED", "ACKNOWLEDGED"}: raise DeliveryValidationError("Entrega ainda não disponível.")
        if delivery.viewed_at is None:
            self.deliveries.update(delivery.id, status="VIEWED", viewed_at=self._now(), viewed_by_user_id=user_id)
            self._record(delivery, "DELIVERY_VIEWED", "Destinatário visualizou a entrega.", user_id)

    def acknowledge(self, protocol: str, user_id: int) -> None:
        delivery = self._protocol_delivery(protocol); self._assert_recipient(delivery, user_id)
        receipt = self.receipts.find_by_delivery(delivery.id)
        if receipt is None or receipt.status not in {"QUEUED", "SENDING", "VERIFIED"}:
            raise DeliveryValidationError(
                "A confirmação exige um comprovante PDF válido."
            )
        self._mark_acknowledged(delivery, user_id)

    def _corporate_identity(self, organization_id):
        from app.services.organization_identity_service import OrganizationIdentityService
        return OrganizationIdentityService(self.database,self.context).get(organization_id)

    def authorized_delivery(self, delivery_id, permission='delivery.view', *, recipient_only=False):
        delivery=self._delivery(delivery_id)
        self._require(delivery.organization_id,permission)
        if self.context is not None:
            user_id=self.context.current_user.id
            if recipient_only:
                self._assert_recipient(delivery,user_id)
            elif user_id not in {delivery.sender_user_id,delivery.recipient_user_id} and not self.context.has_permission('audit.view'):
                raise PermissionError('A entrega pertence a outros usuários.')
        return delivery

    def retry_delivery(self,delivery_id):
        delivery=self.authorized_delivery(delivery_id,'delivery.send')
        if delivery.direction!='OUTGOING' or delivery.status not in {'FAILED','QUEUED'}:
            raise DeliveryValidationError('Esta entrega não está disponível para nova tentativa.')
        with self.database.transaction():
            self.deliveries.update(delivery_id,status='QUEUED',next_attempt_at=self._now())
            self._record(delivery,'DELIVERY_RETRY_REQUESTED','Nova tentativa solicitada.',getattr(self.context.current_user,'id',None) if self.context else None)

    def open_receipt(self, delivery_id):
        delivery=self.authorized_delivery(delivery_id)
        receipt=self.receipts.find_by_delivery(delivery_id)
        if (delivery.direction != "OUTGOING" or delivery.status not in {"ACKNOWLEDGED", "COMPLETED"}
                or receipt is None or receipt.status != "VERIFIED" or not receipt.pdf_path):
            raise DeliveryNotFoundError('Comprovante não disponível.')
        path=Path(receipt.pdf_path).resolve(strict=True)
        root=(self.database.paths.data_dir/'delivery_receipts').resolve()
        if root not in path.parents or path.stat().st_size!=receipt.size or self._checksum(path)!=receipt.sha256:
            raise DeliveryIntegrityError('O comprovante não corresponde à evidência registrada.')
        self.audit.record('RECEIPT_OPENED',organization_id=delivery.organization_id,
            target_type='delivery_receipt',target_id=receipt.id,sha256_after=receipt.sha256,
            details={'protocol':delivery.protocol_number})
        return receipt

    def submission_receipt(self,delivery_id):
        delivery=self.authorized_delivery(delivery_id)
        from app.entities.validation_record import ArtifactType,SignatureType
        from app.services.validation_locator_service import ValidationLocatorService
        identity=self._corporate_identity(delivery.organization_id)
        key=f'send_receipt:{delivery.delivery_uuid}:{delivery.status}:{identity.revision}'
        cached=self.database.fetch_one('SELECT value FROM app_settings WHERE key=?',(key,))
        if cached:
            record=self.validation.get(delivery.organization_id,int(cached[0]))
            path=self.validation.open_original(delivery.organization_id,record.id)
            return SimpleNamespace(id=record.id,pdf_path=str(path),sha256=record.final_sha256,kind='SENT')
        sender=self.users.find_by_id(delivery.sender_user_id)
        recipient=self.users.find_by_id(delivery.recipient_user_id)
        if sender is None or recipient is None:raise DeliveryNotFoundError('Participantes do envio não estão disponíveis.')
        organization=self.organizations.repository.find_by_id(delivery.organization_id)
        uuid=str(uuid4());output=self.database.paths.temp/f'envio-{uuid}.pdf'
        pending=self.validation.create_pending(delivery.organization_id,logical_name=output.name,
            artifact_type=ArtifactType.UNSIGNED_REGISTERED_DOCUMENT,signature_type=SignatureType.NONE,
            delivery_id=delivery.id,protocol=delivery.protocol_number)
        request=DeliveryReceiptRequest(output_path=output,receipt_uuid=uuid,protocol_number=delivery.protocol_number,
            organization_name=organization.name,sender_name=sender.display_name,recipient_name=recipient.display_name,
            received_at=delivery.sent_at or delivery.queued_at or delivery.created_at,
            confirmed_at=delivery.acknowledged_at or '',signature_image=b'',signature_method='NONE',
            documents=[DeliveryReceiptDocument(i.logical_name,i.size,i.sha256) for i in self.items.list_by_delivery(delivery.id)],
            corporate_identity=identity,sender_instance_id=delivery.sender_instance_id,recipient_instance_id=delivery.recipient_instance_id,
            signer_username=sender.username,status=delivery.status,receipt_kind='SENT',
            qr_payload=ValidationLocatorService.build_payload(pending),qr_human_code=pending.human_code)
        try:
            self.receipt_pdf.generate(request)
            with self.database.transaction():
                record=self.validation.activate(pending,output)
                self.database.execute_query('INSERT INTO app_settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,str(record.id)))
                self._record(delivery,'SEND_RECEIPT_CREATED','Comprovante de envio registrado; estado preservado como snapshot.')
            path=self.validation.artifacts.checked_path(record)
            return SimpleNamespace(id=record.id,pdf_path=str(path),sha256=record.final_sha256,kind='SENT')
        except Exception:
            self.validation._fail_pending(pending);raise
        finally:output.unlink(missing_ok=True)

    def create_acknowledgement_receipt(
        self, delivery_id: int, user_id: int, signature_image: bytes,
        signature_method: str,
    ) -> DeliveryAcknowledgementReceiptEntity:
        delivery = self._delivery(delivery_id)
        self._assert_recipient(delivery, user_id)
        self._require(delivery.organization_id, "delivery.acknowledge")
        if delivery.direction != "INCOMING":
            raise DeliveryValidationError("Somente entregas recebidas podem ser confirmadas.")
        if delivery.status not in {"DELIVERED", "VIEWED"}:
            raise DeliveryValidationError("A entrega ainda não pode ser confirmada.")
        if self.receipts.find_by_delivery(delivery.id):
            raise DeliveryValidationError("Esta entrega já possui comprovante definitivo.")
        items = self.items.list_by_delivery(delivery.id)
        if not items or any(item.transfer_status != "VERIFIED" for item in items):
            raise DeliveryIntegrityError("Todos os documentos devem estar verificados.")
        if signature_method not in {"DRAWN", "IMPORTED_IMAGE"}:
            raise DeliveryValidationError("Método de assinatura visual inválido.")
        normalized = self.signature_images.normalize(signature_image)
        signer = self.users.find_by_id(user_id)
        sender = self.users.find_by_id(delivery.sender_user_id)
        organization = self.database.fetch_one(
            "SELECT name FROM organizations WHERE id=?", (delivery.organization_id,)
        )
        if signer is None or sender is None or organization is None:
            raise DeliveryValidationError("Identidade do comprovante incompleta.")
        receipt_uuid = str(uuid4())
        root = (
            self.database.paths.data_dir / "delivery_receipts" /
            self._valid_protocol(delivery.protocol_number)
        ).resolve()
        output = root / f"comprovante-{receipt_uuid}.pdf"
        now = self._now()
        request = DeliveryReceiptRequest(
            output_path=output,
            receipt_uuid=receipt_uuid,
            protocol_number=delivery.protocol_number,
            organization_name=str(organization["name"]),
            corporate_identity=self._corporate_identity(delivery.organization_id),
            sender_instance_id=delivery.sender_instance_id,
            recipient_instance_id=delivery.recipient_instance_id,
            signer_username=signer.username,
            sender_name=sender.display_name,
            recipient_name=signer.display_name,
            received_at=delivery.delivered_at or now,
            confirmed_at=now,
            documents=[
                DeliveryReceiptDocument(item.logical_name, item.size, item.sha256)
                for item in items
            ],
            signature_image=normalized,
            signature_method=signature_method,
        )
        from app.entities.validation_record import ArtifactType, SignatureType
        from app.services.validation_locator_service import ValidationLocatorService
        pending = self.validation.create_pending(
            delivery.organization_id, logical_name=output.name,
            artifact_type=ArtifactType.DELIVERY_RECEIPT,
            signature_type=SignatureType.VISUAL_HANDWRITTEN,
            delivery_id=delivery.id, protocol=delivery.protocol_number)
        request.qr_payload = ValidationLocatorService.build_payload(pending)
        request.qr_human_code = pending.human_code
        try:
            with self.database.transaction():
                self.receipt_pdf.generate(request)
                checksum = self._checksum(output)
                receipt = self.receipts.create(DeliveryAcknowledgementReceiptEntity(
                    receipt_uuid=receipt_uuid,
                    delivery_id=delivery.id,
                    organization_id=delivery.organization_id,
                    signer_user_id=user_id,
                    signer_username=signer.username,
                    signature_method=signature_method,
                    direction="LOCAL",
                    pdf_path=str(output),
                    size=output.stat().st_size,
                    sha256=checksum,
                    status="QUEUED",
                    next_attempt_at=now,
                    created_at=now,
                ))
                self.validation.activate(pending, output, signed_at=now, receipt_id=receipt.id)
                self._record(
                    delivery, "ACK_RECEIPT_CREATED",
                    f"Comprovante {receipt_uuid} criado e verificado.", user_id,
                )
                self._record(
                    delivery, "ACK_RECEIPT_QUEUED",
                    "Comprovante adicionado à fila de retorno.", user_id,
                )
                self._mark_acknowledged(delivery, user_id)
                logger.info(
                    "delivery.receipt.created protocol=%s receipt=%s method=%s size=%s",
                    delivery.protocol_number, receipt.receipt_uuid,
                    receipt.signature_method, receipt.size,
                )
                return receipt
        except Exception:
            self.validation._fail_pending(pending)
            output.unlink(missing_ok=True)
            raise

    def queue_receipt(self, receipt_id: int, error: str) -> None:
        receipt = self.receipts.find_by_id(receipt_id)
        if receipt is None:
            raise DeliveryNotFoundError("Comprovante não encontrado.")
        attempts = receipt.attempts + 1
        delay = min(30 * (2 ** min(attempts, 6)), 3600)
        status = "FAILED" if attempts >= self.MAX_RETRY_ATTEMPTS else "QUEUED"
        next_attempt = None if status == "FAILED" else (
            datetime.now(timezone.utc) + timedelta(seconds=delay)
        ).isoformat()
        self.receipts.update(
            receipt.id, status=status, attempts=attempts,
            next_attempt_at=next_attempt, last_error=error[:500],
        )
        delivery = self._delivery(receipt.delivery_id)
        self._record(
            delivery, "ACK_RECEIPT_FAILED",
            "Falha temporária no envio do comprovante; nova tentativa será automática.",
        )

    def mark_receipt_sending(self, receipt_id: int) -> None:
        self.receipts.update(receipt_id, status="SENDING", last_error=None)
        logger.info("delivery.receipt.sending receipt_id=%s", receipt_id)

    def mark_receipt_sent(self, receipt_id: int) -> None:
        receipt = self.receipts.find_by_id(receipt_id)
        if receipt is None:
            return
        now = self._now()
        self.receipts.update(
            receipt_id, status="VERIFIED", sent_at=now,
            next_attempt_at=None, last_error=None,
        )
        self._record(
            self._delivery(receipt.delivery_id), "ACK_RECEIPT_SENT",
            "Comprovante entregue e verificado pelo remetente.",
        )
        logger.info("delivery.receipt.sent receipt=%s", receipt.receipt_uuid)

    def apply_remote_status(self, delivery_id: int, payload: dict) -> None:
        delivery = self._delivery(delivery_id); status = str(payload.get("status", ""))
        allowed = {"DELIVERED", "VIEWED", "ACKNOWLEDGED"}
        if status not in allowed: return
        if status == "ACKNOWLEDGED":
            receipt = self.receipts.find_by_delivery(delivery_id)
            if receipt is None or receipt.status != "VERIFIED":
                return
        values = {"status": status}
        for key in ("delivered_at", "viewed_at", "acknowledged_at"):
            if payload.get(key): values[key] = payload[key]
        self.deliveries.update(delivery_id, **values)
        if status == "ACKNOWLEDGED": self._request_transition(delivery, "COMPLETED")

    def receipt_metadata(self, receipt_id: int) -> dict:
        receipt = self.receipts.find_by_id(receipt_id)
        if receipt is None:
            raise DeliveryNotFoundError("Comprovante não encontrado.")
        delivery = self._delivery(receipt.delivery_id)
        return {
            "receipt_uuid": receipt.receipt_uuid,
            "protocol_number": delivery.protocol_number,
            "signer_username": receipt.signer_username,
            "signature_method": receipt.signature_method,
            "size": receipt.size,
            "sha256": receipt.sha256,
            "created_at": receipt.created_at,
        }

    def receive_receipt_metadata(
        self, protocol: str, payload: dict,
    ) -> DeliveryAcknowledgementReceiptEntity:
        delivery = self._protocol_delivery(protocol)
        if delivery.direction != "OUTGOING":
            raise DeliveryValidationError("Comprovante destinado a entrega inválida.")
        required = {
            "receipt_uuid", "protocol_number", "signer_username",
            "signature_method", "size", "sha256", "created_at",
        }
        if not required <= payload.keys() or payload["protocol_number"] != protocol:
            raise DeliveryValidationError("Metadados do comprovante incompletos.")
        try:
            from uuid import UUID
            UUID(str(payload["receipt_uuid"]))
        except (ValueError, TypeError, AttributeError) as exc:
            raise DeliveryValidationError("Identidade do comprovante inválida.") from exc
        recipient = self.users.find_by_id(delivery.recipient_user_id)
        if recipient is None or payload["signer_username"] != recipient.username:
            raise DeliveryValidationError("Signatário do comprovante não corresponde ao destinatário.")
        size = int(payload["size"])
        checksum = str(payload["sha256"]).lower()
        if size <= 0 or size > 50 * 1024 * 1024:
            raise DeliveryValidationError("Tamanho do comprovante inválido.")
        if not re.fullmatch(r"[0-9a-f]{64}", checksum):
            raise DeliveryValidationError("Checksum do comprovante inválido.")
        method = str(payload["signature_method"])
        if method not in {"DRAWN", "IMPORTED_IMAGE"}:
            raise DeliveryValidationError("Método de assinatura visual inválido.")
        existing = self.receipts.find_by_delivery(delivery.id)
        if existing:
            if (
                existing.receipt_uuid == payload["receipt_uuid"] and
                existing.sha256 == checksum and existing.size == size
            ):
                return existing
            raise DeliveryValidationError("A entrega já possui outro comprovante.")
        return self.receipts.create(DeliveryAcknowledgementReceiptEntity(
            receipt_uuid=str(payload["receipt_uuid"]), delivery_id=delivery.id,
            organization_id=delivery.organization_id,
            signer_user_id=delivery.recipient_user_id,
            signer_username=recipient.username, signature_method=method,
            direction="REMOTE", size=size, sha256=checksum,
            status="RECEIVING", created_at=str(payload["created_at"]),
        ))

    def receive_receipt_content(
        self, protocol: str, receipt_uuid: str, stream, content_length: int,
    ) -> DeliveryAcknowledgementReceiptEntity:
        delivery = self._protocol_delivery(protocol)
        receipt = self.receipts.find_by_uuid(receipt_uuid)
        if receipt is None or receipt.delivery_id != delivery.id:
            raise DeliveryNotFoundError("Comprovante não encontrado.")
        if receipt.status == "VERIFIED" and receipt.pdf_path:
            return receipt
        if content_length != receipt.size:
            raise DeliveryIntegrityError("Tamanho do comprovante divergente.")
        root = (
            self.database.paths.data_dir / "delivery_receipts" /
            self._valid_protocol(protocol)
        ).resolve()
        root.mkdir(parents=True, exist_ok=True)
        final = root / f"comprovante-{receipt.receipt_uuid}.pdf"
        temporary = root / f".{receipt.receipt_uuid}.{uuid4().hex}.part"
        digest = hashlib.sha256()
        remaining = content_length
        try:
            with temporary.open("wb") as handle:
                while remaining:
                    chunk = stream.read(min(self.CHUNK_SIZE, remaining))
                    if not chunk:
                        raise DeliveryIntegrityError("Transferência do comprovante interrompida.")
                    handle.write(chunk)
                    digest.update(chunk)
                    remaining -= len(chunk)
                handle.flush()
                import os
                os.fsync(handle.fileno())
            if digest.hexdigest() != receipt.sha256:
                raise DeliveryIntegrityError("SHA-256 do comprovante não confere.")
            import pymupdf as fitz
            with fitz.open(temporary) as document:
                if document.page_count < 1:
                    raise DeliveryIntegrityError("Comprovante PDF inválido.")
            temporary.replace(final)
            now = self._now()
            self.receipts.update(
                receipt.id, status="VERIFIED", pdf_path=str(final), received_at=now,
                last_error=None,
            )
            self._record(
                delivery, "ACK_RECEIPT_RECEIVED",
                "Comprovante de recebimento recebido.",
            )
            self._record(
                delivery, "ACK_RECEIPT_VERIFIED",
                "Comprovante de recebimento recebido e verificado.",
            )
            self._mark_acknowledged(delivery, delivery.recipient_user_id)
            logger.info(
                "delivery.receipt.received protocol=%s receipt=%s size=%s",
                protocol, receipt.receipt_uuid, receipt.size,
            )
            return self.receipts.find_by_id(receipt.id)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise

    def receive_metadata(self, payload: dict) -> DocumentDeliveryEntity:
        required = {"delivery_uuid","protocol_number","request_uuid","sender_username","recipient_username","sender_instance_id","recipient_instance_id","message","items"}
        if not required <= payload.keys(): raise DeliveryValidationError("Metadados da entrega incompletos.")
        try:
            from uuid import UUID
            UUID(str(payload["delivery_uuid"]))
        except (ValueError, TypeError, AttributeError) as exc:
            raise DeliveryValidationError("Identidade da entrega inválida.") from exc
        sender = self.instances.repository.find_by_instance_id(str(payload["sender_instance_id"]))
        if sender is None or sender.is_local or not sender.enabled: raise DeliveryValidationError("Instalação remetente não cadastrada ou desativada.")
        organization_id = sender.organization_id; local = self.instances.local(organization_id)
        if payload["recipient_instance_id"] != local.instance_id: raise DeliveryValidationError("Entrega destinada a outra instalação.")
        sender_user = self.users.find_by_username(str(payload["sender_username"] or ""))
        recipient_user = self.users.find_by_username(str(payload["recipient_username"] or ""))
        if sender_user is None or recipient_user is None:
            raise DeliveryValidationError("Usuários da entrega não existem nesta instalação.")
        self._validate_recipient(organization_id, sender_user.id)
        self._validate_recipient(organization_id, recipient_user.id)
        existing = self.deliveries.find_by_protocol(str(payload["protocol_number"]))
        if existing:
            if (existing.organization_id != organization_id
                    or existing.sender_instance_id != sender.instance_id
                    or existing.recipient_instance_id != local.instance_id
                    or existing.delivery_uuid != str(payload["delivery_uuid"])):
                raise DeliveryValidationError("Protocolo não corresponde à entrega ou instalação.")
            return existing
        validated_items = []
        if not isinstance(payload["items"], list) or not payload["items"]:
            raise DeliveryValidationError("A entrega deve possuir ao menos um documento.")
        for value in payload["items"]:
            size = int(value["size"])
            if size < 0 or size > self.MAX_ITEM_SIZE: raise DeliveryValidationError("Tamanho de item inválido.")
            checksum = str(value["sha256"]).lower()
            if not re.fullmatch(r"[0-9a-f]{64}", checksum): raise DeliveryValidationError("Checksum inválido.")
            item_uuid = str(value["item_uuid"])
            if not re.fullmatch(r"[A-Za-z0-9-]{1,80}", item_uuid): raise DeliveryValidationError("Identidade do item inválida.")
            source_uuid = value.get('source_document_uuid')
            if source_uuid is not None:
                try: source_uuid = str(UUID(source_uuid))
                except (ValueError, TypeError) as exc: raise DeliveryValidationError('Identidade documental inválida.') from exc
            validated_items.append((item_uuid, self._safe_name(str(value["logical_name"])), size, checksum, source_uuid))
        request_uuid = str(payload.get("request_uuid") or "").strip()
        request = self.requests.find_by_uuid(request_uuid) if request_uuid else None
        if request_uuid and request is None:
            raise DeliveryValidationError("A solicitação relacionada ainda não foi recebida nesta instalação.")
        now = self._now()
        with self.database.transaction():
            delivery = self.deliveries.create(DocumentDeliveryEntity(
                delivery_uuid=str(payload["delivery_uuid"]), protocol_number=self._valid_protocol(str(payload["protocol_number"])),
                organization_id=organization_id, request_id=request.id if request else None,
                sender_user_id=sender_user.id, recipient_user_id=recipient_user.id,
                sender_instance_id=sender.instance_id, recipient_instance_id=local.instance_id,
                recipient_host=sender.current_ip, recipient_port=sender.http_port, direction="INCOMING",
                message=(str(payload["message"]).strip() or None) if payload["message"] else None,
                status="SENDING", created_at=now, sent_at=now,
            ))
            for item_uuid, logical_name, size, checksum, source_uuid in validated_items:
                self.items.create(DocumentDeliveryItemEntity(item_uuid=item_uuid, delivery_id=delivery.id,
                    source_document_uuid=source_uuid,
                    logical_name=logical_name, size=size, sha256=checksum, transfer_status="PENDING"))
        self._record(delivery, "DELIVERY_RECEIVED_METADATA", "Metadados da entrega recebidos.")
        if self.notification_callback:
            self.notification_callback(
                "Novo documento recebido",
                f"Protocolo {delivery.protocol_number} recebido de {sender_user.display_name}.",
            )
        return delivery

    def receive_item(self, protocol: str, item_uuid: str, stream, content_length: int) -> Path:
        delivery = self._protocol_delivery(protocol); item = self.items.find_by_uuid(item_uuid)
        if item is None or item.delivery_id != delivery.id: raise DeliveryNotFoundError("Item da entrega não encontrado.")
        if content_length != item.size: raise DeliveryIntegrityError("Tamanho recebido difere do informado.")
        root = (self.database.paths.data_dir / "delivery_inbox" / protocol).resolve(); root.mkdir(parents=True, exist_ok=True)
        suffix = Path(item.logical_name).suffix.lower()[:12]; final = root / f"{item.item_uuid}{suffix}"; temporary = root / f".{item.item_uuid}.{uuid4().hex}.part"
        digest = hashlib.sha256(); remaining = content_length
        try:
            with temporary.open("wb") as handle:
                while remaining:
                    chunk = stream.read(min(self.CHUNK_SIZE, remaining))
                    if not chunk: raise DeliveryIntegrityError("Transferência interrompida.")
                    handle.write(chunk); digest.update(chunk); remaining -= len(chunk)
                handle.flush(); import os; os.fsync(handle.fileno())
            if digest.hexdigest() != item.sha256:
                raise DeliveryIntegrityError("Falha de integridade SHA-256.")
            temporary.replace(final); now = self._now(); self.items.update_received(item_uuid, "VERIFIED", str(final), now)
            if hasattr(self, 'audit'):
                verified = self.items.find_by_uuid(item_uuid)
                self._record_item(delivery, verified, 'DELIVERY_RECEIVED', self.audit.capture(delivery.organization_id, user_id=0))
            return final
        except Exception:
            temporary.unlink(missing_ok=True); self.items.mark_failed_unless_verified(item_uuid); raise

    def complete_incoming(self, protocol: str) -> DocumentDeliveryEntity:
        delivery = self._protocol_delivery(protocol); items = self.items.list_by_delivery(delivery.id)
        if not items or any(item.transfer_status != "VERIFIED" for item in items): raise DeliveryIntegrityError("Nem todos os itens foram verificados.")
        self.mark_delivered(delivery.id); return self._delivery(delivery.id)

    def _received_item(self, item_id: int, permission: str, cancelled=None):
        row = self.database.fetch_one("SELECT * FROM document_delivery_items WHERE id=?", (item_id,))
        if row is None:
            raise DeliveryNotFoundError("Arquivo recebido não encontrado.")
        delivery = self._delivery(row["delivery_id"])
        self._require(delivery.organization_id, permission)
        if self.context is not None:
            self._assert_recipient(delivery, self.context.current_user.id)
        if delivery.direction != "INCOMING" or row["transfer_status"] != "VERIFIED" or not row["received_path"]:
            raise DeliveryIntegrityError("O arquivo recebido ainda não está disponível para consulta.")
        source = Path(row["received_path"]).resolve(strict=True)
        root = (self.database.paths.data_dir/"delivery_inbox"/self._valid_protocol(delivery.protocol_number)).resolve()
        if root not in source.parents or not source.is_file():
            raise DeliveryIntegrityError("Arquivo recebido fora da área da entrega.")
        checksum = self._checksum(source) if cancelled is None else self._checksum(source,cancelled=cancelled)
        if source.stat().st_size != row["size"] or checksum != row["sha256"]:
            raise DeliveryIntegrityError("O arquivo recebido não corresponde ao SHA-256 registrado.")
        return row, source

    def download_item(self, item_id: int, output: Path, cancelled=None) -> Path:
        row, source = self._received_item(item_id, "delivery.download", cancelled)
        target = safe_output_path(output.expanduser().absolute())
        digest = hashlib.sha256()
        size = 0
        with atomic_output(target) as temporary:
            with source.open("rb") as incoming, temporary.open("wb") as outgoing:
                while chunk := incoming.read(self.CHUNK_SIZE):
                    if cancelled and cancelled():raise InterruptedError("Download cancelado.")
                    outgoing.write(chunk);digest.update(chunk);size+=len(chunk)
            if size != row["size"] or digest.hexdigest() != row["sha256"]:
                raise DeliveryIntegrityError("A exportação do arquivo recebido falhou na validação SHA-256.")
        delivery = self._delivery(row['delivery_id'])
        self._record_item(delivery, row, 'DELIVERY_DOWNLOAD', self.audit.capture(delivery.organization_id))
        return target

    def add_received_to_ged(self, item_id: int, **metadata):
        if self.document_service is None: raise DeliveryValidationError("Serviço documental indisponível.")
        cancelled = metadata.get("cancelled")
        row, source = self._received_item(item_id, "delivery.download", cancelled)
        metadata['source_type'] = 'DELIVERY'
        if row['source_document_uuid']:
            metadata['public_uuid'] = row['source_document_uuid']
        return self.document_service.import_document(str(source), title=metadata.pop("title", row["logical_name"]), **metadata)

    def metadata(self, delivery_id: int) -> dict:
        delivery = self._delivery(delivery_id)
        self._require(delivery.organization_id, "delivery.view")
        items = self.items.list_by_delivery(delivery_id)
        request = self.requests.find_by_id(delivery.request_id, delivery.organization_id) if delivery.request_id else None
        sender = self.users.find_by_id(delivery.sender_user_id) if delivery.sender_user_id else None
        recipient = self.users.find_by_id(delivery.recipient_user_id) if delivery.recipient_user_id else None
        values = {key: getattr(delivery, key) for key in ("delivery_uuid","protocol_number","organization_id","sender_instance_id","recipient_instance_id","message")}
        values["sender_username"] = sender.username if sender else None
        values["recipient_username"] = recipient.username if recipient else None
        values["request_uuid"] = request.request_uuid if request else None
        values["items"] = [{key: getattr(item,key) for key in ("item_uuid","logical_name","size","sha256","source_document_uuid")} for item in items]
        return values

    def request_payload(self, request_id: int) -> dict:
        request = self.requests.find_by_id(request_id)
        if request is None:
            raise DeliveryNotFoundError("Solicitação não encontrada.")
        self._require(request.organization_id, "document.request.view")
        requester = self.users.find_by_id(request.requested_by_user_id) if request.requested_by_user_id else None
        assignee = self.users.find_by_id(request.assigned_to_user_id) if request.assigned_to_user_id else None
        return {
            "request_uuid": request.request_uuid,
            "organization_id": request.organization_id,
            "title": request.title,
            "description": request.description,
            "requester_username": requester.username if requester else None,
            "assignee_username": assignee.username if assignee else None,
            "status": request.status,
            "due_at": request.due_at,
            "created_at": request.created_at,
            "origin_instance_id": request.origin_instance_id,
            "target_instance_id": request.target_instance_id,
        }

    def receive_request(self, payload: dict) -> DocumentRequestEntity:
        required = {
            "request_uuid", "organization_id", "title", "requester_username",
            "assignee_username", "status", "created_at", "origin_instance_id",
            "target_instance_id",
        }
        if not required <= payload.keys():
            raise DeliveryValidationError("Metadados da solicitação incompletos.")
        request_uuid = str(payload["request_uuid"])
        try:
            from uuid import UUID
            UUID(request_uuid)
        except (ValueError, TypeError, AttributeError) as exc:
            raise DeliveryValidationError("Identidade da solicitação inválida.") from exc
        origin = self.instances.repository.find_by_instance_id(str(payload["origin_instance_id"]))
        if origin is None or origin.is_local or not origin.enabled:
            raise DeliveryValidationError("Instalação solicitante não cadastrada ou desativada.")
        organization_id = origin.organization_id
        local = self.instances.local(organization_id)
        if str(payload["target_instance_id"]) != local.instance_id:
            raise DeliveryValidationError("Solicitação destinada a outra instalação.")
        existing = self.requests.find_by_uuid(request_uuid)
        if existing:
            if (existing.organization_id != organization_id
                    or existing.origin_instance_id != origin.instance_id
                    or existing.target_instance_id != local.instance_id):
                raise DeliveryValidationError("Solicitação não corresponde à instalação ou organização.")
            return existing
        requester = self.users.find_by_username(str(payload["requester_username"] or ""))
        assignee = self.users.find_by_username(str(payload["assignee_username"] or ""))
        if requester is None or assignee is None:
            raise DeliveryValidationError("Usuários da solicitação não existem nesta instalação.")
        self._validate_recipient(organization_id, requester.id)
        self._validate_recipient(organization_id, assignee.id)
        status = str(payload["status"])
        if status not in {"OPEN", "IN_PROGRESS", "ATTENDED"}:
            raise DeliveryValidationError("Estado remoto de solicitação inválido.")
        title = " ".join(str(payload["title"]).split())
        if not title:
            raise DeliveryValidationError("Título da solicitação inválido.")
        now = self._now()
        created = self.requests.create(DocumentRequestEntity(
            request_uuid=request_uuid,
            organization_id=organization_id,
            title=title[:180],
            description=(str(payload.get("description") or "").strip() or None),
            requested_by_user_id=requester.id,
            assigned_to_user_id=assignee.id,
            status=status,
            due_at=str(payload.get("due_at")) if payload.get("due_at") else None,
            created_at=str(payload["created_at"]),
            updated_at=now,
            origin_instance_id=origin.instance_id,
            target_instance_id=local.instance_id,
        ))
        self._record_request(created, "REQUEST_RECEIVED", "Solicitação recebida de outra instalação SmartFile.")
        if self.request_received_callback:self.request_received_callback(created.organization_id)
        return created

    def status_payload(self, protocol: str) -> dict:
        delivery = self._protocol_delivery(protocol)
        return {key: getattr(delivery, key) for key in ("protocol_number","status","delivered_at","viewed_at","acknowledged_at")}

    def identity_payload(self) -> dict:
        organization_id = getattr(
            getattr(self.context, "active_organization", None), "id", None,
        )
        if not organization_id:
            raise DeliveryValidationError("Nenhuma organização ativa para a recepção LAN.")
        local = self.instances.local(int(organization_id))
        return {
            "instance_id": local.instance_id,
            "device_name": local.device_name,
            "protocol_version": DELIVERY_PROTOCOL_VERSION,
        }

    def mark_request_dispatched(self, request_id: int) -> None:
        request = self.requests.find_by_id(request_id)
        if request:
            self._record_request(
                request, "REQUEST_DISPATCHED",
                "Solicitação entregue à instalação responsável.",
            )

    def _request_transition(self, delivery, target: str) -> None:
        if not delivery.request_id: return
        request = self.requests.find_by_id(delivery.request_id, delivery.organization_id)
        if not request: return
        allowed = {("ATTENDED","DELIVERING"), ("DELIVERING","DELIVERED"), ("DELIVERED","COMPLETED")}
        recovered_remote = (
            target == "DELIVERED" and request.status in {"OPEN", "IN_PROGRESS", "ATTENDED"}
        ) or (
            target == "COMPLETED" and request.status not in {"COMPLETED", "CANCELLED"}
        )
        if (request.status, target) in allowed or recovered_remote:
            column = {"DELIVERING":None,"DELIVERED":"delivered_at","COMPLETED":"completed_at"}[target]
            self.requests.update_status(request.id, request.organization_id, target, self._now(), column)

    def _mark_acknowledged(self, delivery, user_id: int | None) -> None:
        current = self._delivery(delivery.id)
        if current.acknowledged_at is not None:
            return
        now = self._now()
        self.deliveries.update(
            current.id, status="ACKNOWLEDGED", acknowledged_at=now,
            completed_at=now,
        )
        self._record(
            current, "DELIVERY_ACKNOWLEDGED",
            "Recebimento confirmado com comprovante PDF verificado.", user_id,
        )
        self._request_transition(current, "COMPLETED")

    def _record_item(self, delivery, item, event, actor):
        from app.repositories.document_repository import DocumentRepository
        def value(key):
            return item[key] if isinstance(item, dict) or hasattr(item, 'keys') else getattr(item, key)
        document_id = value('document_id')
        document = DocumentRepository(database=self.database).find_by_id(document_id, delivery.organization_id) if document_id else None
        if document is None:
            document = SimpleNamespace(public_uuid=value('source_document_uuid'), name=value('logical_name'), source_type='DELIVERY')
        self.audit.record(event, organization_id=delivery.organization_id, actor=actor,
            target_type='document', target_id=document_id, document=document,
            sha256_after=value('sha256'), details={'protocol':delivery.protocol_number,
                'delivery_uuid':delivery.delivery_uuid, 'sender_instance_id':delivery.sender_instance_id,
                'recipient_instance_id':delivery.recipient_instance_id})

    def _record(self, delivery, event: str, description: str, actor: int | None = None) -> None:
        if actor is not None:
            captured = self.audit.capture(delivery.organization_id, user_id=actor,
                instance_id=delivery.recipient_instance_id if 'ACK' in event else None)
        elif delivery.direction == 'OUTGOING':
            captured = self.audit.deserialize_actor(delivery.audit_actor_json) or self.audit.capture(delivery.organization_id, user_id=delivery.sender_user_id)
        else:
            captured = self.audit.capture(delivery.organization_id, user_id=0)
        self.audit.record(event, organization_id=delivery.organization_id, actor=captured,
            target_type='delivery', target_id=delivery.id, description=description,
            details={'protocol':delivery.protocol_number,'direction':delivery.direction})
        for item in self.items.list_by_delivery(delivery.id):
            self._record_item(delivery, item, event, captured)
        self.history.record(DeliveryHistoryEntity(organization_id=delivery.organization_id, request_id=delivery.request_id,
            delivery_id=delivery.id, event_type=event, actor_user_id=actor or getattr(getattr(self.context,"current_user",None),"id",None), description=description, created_at=self._now()))

    def _record_request(self, request, event: str, description: str) -> None:
        self.audit.record(event, organization_id=request.organization_id,
            target_type='document_request', target_id=request.id, description=description)
        self.history.record(DeliveryHistoryEntity(
            organization_id=request.organization_id,
            request_id=request.id,
            event_type=event,
            actor_user_id=getattr(getattr(self.context, "current_user", None), "id", None),
            description=description,
            created_at=self._now(),
        ))

    def _require(self, organization_id: int, permission: str) -> None:
        organization = self.organizations.repository.find_by_id(organization_id)
        if organization is None:
            raise PermissionError("Organização da entrega não encontrada.")
        self.features.require(organization, "document_requests")
        if not self.context:
            return
        actor=AuditService.current_actor()
        if actor is not None and actor.username != getattr(self.context.current_user,'username',None):
            raise PermissionError('A sessão que iniciou a operação não está mais ativa.')
        if actor is None and organization_id != getattr(getattr(self.context,"active_organization",None),"id",None):
            raise PermissionError("Ative a organização da entrega.")
        if hasattr(self.context,'require_organization_permission'):
            self.context.require_organization_permission(organization_id,permission)
        else:
            self.context.require_permission(permission)

    def _validate_recipient(self, organization_id: int, user_id: int) -> None:
        user = self.users.find_by_id(user_id); member = self.members.find(organization_id, user_id)
        if user is None or not user.is_active or member is None or member.status != "ACTIVE": raise DeliveryValidationError("Destinatário deve ser membro ativo da organização.")

    def _assert_recipient(self, delivery, user_id: int) -> None:
        if delivery.recipient_user_id != user_id: raise PermissionError("Somente o destinatário pode executar esta ação.")

    def _delivery(self, delivery_id: int):
        value = self.deliveries.find_by_id(delivery_id)
        if value is None: raise DeliveryNotFoundError("Entrega não encontrada.")
        return value

    def _protocol_delivery(self, protocol: str):
        value = self.deliveries.find_by_protocol(self._valid_protocol(protocol))
        if value is None: raise DeliveryNotFoundError("Protocolo não encontrado.")
        return value

    def _protocol(self, now: str) -> str:
        date = now[:10].replace("-", "")
        row = self.database.fetch_one("SELECT COUNT(*) count FROM document_deliveries WHERE protocol_number LIKE ?", (f"SF-{date}-%",))
        return f"SF-{date}-{int(row['count'])+1:06d}-{uuid4().hex[:4].upper()}"

    @staticmethod
    def _valid_protocol(value: str) -> str:
        if not re.fullmatch(r"SF-\d{8}-\d{6}-[0-9A-F]{4}", value): raise DeliveryValidationError("Protocolo inválido.")
        return value

    @staticmethod
    def _safe_name(value: str) -> str:
        name = value.strip()
        if (not name or name in {".", ".."} or name != Path(name).name
                or any(ord(char) < 32 or char in '/\\<>:"|?*' for char in name)
                or name.endswith(".") or PureWindowsPath(name).is_reserved()):
            raise DeliveryValidationError("Nome de documento inválido para Linux e Windows.")
        return name[:255]

    @staticmethod
    def _checksum(path: Path, cancelled=None) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            while chunk := handle.read(DocumentDeliveryService.CHUNK_SIZE):
                if cancelled and cancelled():raise InterruptedError("Operação cancelada.")
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _now() -> str: return datetime.now(timezone.utc).isoformat()
