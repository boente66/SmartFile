from PyQt6.QtCore import QThread, pyqtSignal


class BackupWorker(QThread):
    progress = pyqtSignal(int, str)
    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, service, destination, parent=None, *, password=None):
        super().__init__(parent)
        self.service = service
        self.destination = destination
        self.password = password

    def run(self):
        try:
            result = self.service.create_full_backup(
                self.destination, lambda value, message: self.progress.emit(value, message), password=self.password
            )
            self.succeeded.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self.password = None


class BackupInspectionWorker(QThread):
    progress = pyqtSignal(int, str)
    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, service, source, parent=None, *, password=None):
        super().__init__(parent)
        self.service, self.source, self.password = service, source, password

    def run(self):
        try:
            self.succeeded.emit(self.service.inspect_backup(
                self.source, password=self.password,
                progress=lambda value, message: self.progress.emit(value, message)))
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self.password = None


class RestorePreparationWorker(BackupInspectionWorker):
    def run(self):
        try:
            self.succeeded.emit(self.service.prepare_restore(
                self.source, password=self.password,
                progress=lambda value, message: self.progress.emit(value, message)))
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self.password = None
