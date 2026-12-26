from PyQt6.QtCore import QThread, pyqtSignal
from copy import deepcopy


class DeliverySendWorker(QThread):
    progress=pyqtSignal(int,str); prepared=pyqtSignal(object); succeeded=pyqtSignal(object); failed=pyqtSignal(str)
    def __init__(self, coordinator, delivery_id: int | None = None, parent=None, *, preparation=None):
        super().__init__(parent)
        self.coordinator=coordinator
        self.delivery_id=delivery_id
        self.preparation=preparation
    def run(self):
        try:
            if self.preparation is not None:
                self.progress.emit(-1, "Preparando documentos — validando arquivos e permissões")
                organization_id, basket, recipient_instance_id, message = self.preparation
                delivery = self.coordinator.service.create(
                    organization_id, deepcopy(basket), recipient_instance_id, message,
                )
                self.coordinator.service.queue(delivery.id)
                self.delivery_id = delivery.id
                self.prepared.emit(delivery)
            self.progress.emit(0, "Enviando documentos")
            self.succeeded.emit(self.coordinator.send_once(
                self.delivery_id, self.progress.emit, self.isInterruptionRequested,
            ))
        except InterruptedError: return
        except Exception as exc: self.failed.emit(str(exc))
