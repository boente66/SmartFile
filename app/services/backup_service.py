"""Backup administrativo completo e portátil em formato ZIP."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import shutil
import stat
import tempfile
import zipfile
from datetime import datetime, timezone
from contextlib import closing
from pathlib import Path, PurePosixPath
from typing import Callable, Iterable
from uuid import uuid4

from app.errors.backup_exceptions import (
    BackupPermissionError,
    BackupStorageError,
    InvalidBackupDestinationError,
)
from app.models.backup_result import BackupResult
from app.services.audit_service import AuditService
from app.version import __version__
from app.utils.atomic_output import publish_file
from app.services.backup_encryption import encrypt_backup, decrypt_backup
from app.services.backup_encryption import MAGIC
from app.database.migrations import CURRENT_SCHEMA_VERSION

logger = logging.getLogger(__name__)
ProgressCallback = Callable[[int, str], None]


class BackupService:
    """Cria snapshot do banco e copia somente dados necessários ao restauro."""

    FORMAT_VERSION = 1
    CHUNK_SIZE = 1024 * 1024

    def __init__(self, database, session_context):
        self.database = database
        self.context = session_context
        self.audit = AuditService(database, session_context)

    def create_full_backup(self,destination,progress=None, *, password=None):
        actor=self.audit.current_actor() or self.audit.capture()
        if self.context and actor.username not in {'SYSTEM',getattr(self.context.current_user,'username',None)}:
            raise BackupPermissionError('A sessão que iniciou o backup não está mais ativa.')
        with self.audit.bind(actor):
            return self._create_full_backup(destination,progress,password=password)

    def inspect_backup(self, source: Path | str, *, password: str | None = None,
                       progress: ProgressCallback | None = None) -> dict:
        """Autentica e valida um backup, sem alterar a instalação em funcionamento."""
        self._require_system_administrator()
        source = Path(source).expanduser().resolve(strict=True)
        try:
            with tempfile.TemporaryDirectory(prefix="smartfile-inspect-", dir=self.database.temp_dir) as work:
                work = Path(work)
                with source.open("rb") as stream:
                    encrypted = stream.read(len(MAGIC)) == MAGIC
                archive_path = source
                if encrypted:
                    if password is None:
                        raise BackupStorageError("Informe a senha do backup criptografado.")
                    if shutil.disk_usage(work).free < source.stat().st_size * 2:
                        raise BackupStorageError("Espaço insuficiente para validar o backup.")
                    archive_path = work / "authenticated.zip"
                    decrypt_backup(source, archive_path, password)
                self._progress(progress, 25, "Validando manifesto e arquivos")
                info = self._inspect_archive(archive_path, work)
                info["authenticated"] = encrypted
                self._progress(progress, 100, "Backup validado")
                return info
        except BackupStorageError:
            raise
        except Exception as exc:
            raise BackupStorageError("Backup inválido, senha incorreta ou autenticação falhou.") from exc

    def prepare_restore(self, source: Path | str, *, password: str | None = None,
                        progress: ProgressCallback | None = None) -> tuple[Path, dict]:
        """Prepara cópia validada sem modificar o banco ou o acervo ativos."""
        self._require_system_administrator()
        source = Path(source).expanduser().resolve(strict=True)
        stage = Path(tempfile.mkdtemp(prefix=".smartfile-restore-", dir=self.database.data_dir))
        try:
            with source.open('rb') as stream:
                encrypted = stream.read(len(MAGIC)) == MAGIC
            if shutil.disk_usage(stage).free < source.stat().st_size * 3:
                raise BackupStorageError("Espaço insuficiente para preparar a restauração.")
            archive_path = stage / 'archive.zip'
            if encrypted:
                if password is None:
                    raise BackupStorageError("Informe a senha do backup criptografado.")
                decrypt_backup(source, archive_path, password)
            else:
                with source.open('rb') as src, archive_path.open('xb') as dst:
                    shutil.copyfileobj(src, dst, self.CHUNK_SIZE)
            validation_dir = stage / 'validation'
            validation_dir.mkdir()
            info = self._inspect_archive(archive_path, validation_dir)
            info['authenticated'] = encrypted
            with zipfile.ZipFile(archive_path) as archive:
                entries = json.loads(archive.read('manifest.json'))['files']
                if shutil.disk_usage(stage).free < sum(item['size'] for item in entries) * 2:
                    raise BackupStorageError("Espaço insuficiente para preparar os arquivos restaurados.")
                prepared = stage / 'prepared'
                prepared.mkdir()
                for item in entries:
                    name = item['path']
                    destination = prepared / ('smartfile.db' if name == 'database/smartfile.db' else name)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(name) as src, destination.open('xb') as dst:
                        shutil.copyfileobj(src, dst, self.CHUNK_SIZE)
                        dst.flush(); os.fsync(dst.fileno())
            self._adapt_restore_paths(prepared / 'smartfile.db')
            shutil.rmtree(validation_dir)
            archive_path.unlink()
            self._progress(progress, 100, "Backup preparado para restauração")
            return stage, info
        except Exception:
            shutil.rmtree(stage, ignore_errors=True)
            raise

    def _adapt_restore_paths(self, snapshot: Path) -> None:
        """Relocaliza apenas documentos gerenciados; fontes externas são preservadas."""
        with closing(sqlite3.connect(snapshot)) as connection, connection:
            for document_id, path, storage in connection.execute(
                    'SELECT id, path, storage_path FROM documents WHERE managed=1').fetchall():
                value = storage or path
                parts = str(value or '').replace('\\', '/').split('/')
                positions = [i for i, part in enumerate(parts) if part.lower() == 'storage']
                if not positions or any(part in ('', '.', '..') for part in parts[positions[-1] + 1:]):
                    raise BackupStorageError(f"Caminho gerenciado inválido no documento {document_id}.")
                relative = parts[positions[-1] + 1:]
                target = self.database.storage_dir.joinpath(*relative)
                if not (snapshot.parent / 'storage').joinpath(*relative).is_file():
                    raise BackupStorageError(f"Documento {document_id} ausente na preparação.")
                connection.execute('UPDATE documents SET path=?, storage_path=? WHERE id=?',
                                   (str(target), str(target), document_id))
            if connection.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise BackupStorageError("Banco preparado está corrompido.")

    def _inspect_archive(self, source: Path, work: Path) -> dict:
        with zipfile.ZipFile(source) as archive:
            members = archive.infolist()
            names = [member.filename for member in members]
            if len(names) != len({name.casefold() for name in names}) or "manifest.json" not in names:
                raise BackupStorageError("Arquivo contém entradas duplicadas ou manifesto ausente.")
            for member in members:
                name = member.filename
                path = PurePosixPath(name)
                if (not name or '\\' in name or name.startswith('/') or
                        any(part in ('', '.', '..') or ':' in part for part in name.split('/')) or
                        stat.S_ISLNK(member.external_attr >> 16) or member.is_dir() or
                        (name != 'manifest.json' and (len(path.parts) < 2 or path.parts[0] not in
                        {'database', 'storage', 'avatars', 'validation_artifacts', 'delivery_receipts', 'delivery_inbox', 'user_preferences'}))):
                    raise BackupStorageError("Entrada insegura no backup.")
            manifest_info = archive.getinfo("manifest.json")
            if manifest_info.file_size > 16 * 1024 * 1024:
                raise BackupStorageError("Manifesto excede o tamanho permitido.")
            manifest = json.loads(archive.read(manifest_info))
            if (not isinstance(manifest, dict) or manifest.get("format") != "SmartFile Administrative Backup"
                    or manifest.get("format_version") != self.FORMAT_VERSION
                    or manifest.get("scope") != "FULL_SYSTEM" or not isinstance(manifest.get("files"), list)):
                raise BackupStorageError("Formato ou versão do manifesto inválido.")
            items = manifest["files"]
            if any(not isinstance(item, dict) or not isinstance(item.get("path"), str) or
                   not isinstance(item.get("size"), int) or item["size"] < 0 or
                   not isinstance(item.get("sha256"), str) or len(item["sha256"]) != 64 for item in items):
                raise BackupStorageError("Manifesto inválido.")
            expected = [item["path"] for item in items]
            if len(expected) != len(set(expected)) or set(expected) != set(names) - {"manifest.json"} or "database/smartfile.db" not in expected:
                raise BackupStorageError("Manifesto não corresponde aos arquivos do backup.")
            db_info = archive.getinfo("database/smartfile.db")
            if shutil.disk_usage(work).free < db_info.file_size * 2:
                raise BackupStorageError("Espaço insuficiente para validar o banco.")
            snapshot = work / "snapshot.db"
            for item in items:
                member = archive.getinfo(item["path"])
                if member.file_size != item["size"]:
                    raise BackupStorageError("Tamanho divergente no manifesto.")
                digest = hashlib.sha256()
                with archive.open(member) as input_stream:
                    if item["path"] == "database/smartfile.db":
                        with snapshot.open("xb") as output:
                            for chunk in iter(lambda: input_stream.read(self.CHUNK_SIZE), b""):
                                digest.update(chunk); output.write(chunk)
                    else:
                        for chunk in iter(lambda: input_stream.read(self.CHUNK_SIZE), b""):
                            digest.update(chunk)
                if digest.hexdigest() != item["sha256"].lower():
                    raise BackupStorageError("SHA-256 divergente no backup.")
            with closing(sqlite3.connect(snapshot.as_uri() + "?mode=ro", uri=True)) as connection:
                if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise BackupStorageError("Banco do backup está corrompido.")
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                if version > CURRENT_SCHEMA_VERSION:
                    raise BackupStorageError("Banco do backup é mais novo que esta versão do SmartFile.")
                tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if not {'documents', 'organizations', 'users'}.issubset(tables):
                    raise BackupStorageError("Estrutura do banco incompatível.")
                columns = {row[1] for row in connection.execute("PRAGMA table_info(documents)")}
                if not {'managed', 'path', 'storage_path', 'checksum'}.issubset(columns):
                    raise BackupStorageError("Versão antiga do catálogo não pode ser verificada com segurança.")
                indexed = {item['path']: item for item in items}
                for document_id, location, checksum in connection.execute(
                        "SELECT id, COALESCE(NULLIF(storage_path, ''), path), checksum FROM documents WHERE managed=1"):
                    parts = str(location or '').replace('\\', '/').split('/')
                    positions = [i for i, part in enumerate(parts) if part.lower() == 'storage']
                    name = '/'.join(['storage'] + parts[positions[-1] + 1:]) if positions else ''
                    entry = indexed.get(name)
                    if not entry or not checksum or entry['sha256'].lower() != str(checksum).lower():
                        raise BackupStorageError(f"Documento gerenciado {document_id} ausente ou divergente no backup.")
            return {"created_at": manifest.get("created_at"), "smartfile_version": manifest.get("smartfile_version"),
                    "schema_version": version, "file_count": len(items)}

    def _create_full_backup(
        self,
        destination: Path | str,
        progress: ProgressCallback | None = None,
        *, password: str | None = None,
    ) -> BackupResult:
        self._require_system_administrator()
        if password is not None and len(password) < 12:
            raise BackupStorageError("A senha de backup deve conter pelo menos 12 caracteres.")
        output = self._validate_destination(destination, encrypted=password is not None)
        temporary_output = output.with_name(f".{output.name}.{uuid4().hex}.tmp")
        created_at = datetime.now(timezone.utc).isoformat()
        user_id = getattr(getattr(self.context, "current_user", None), "id", None)
        self.audit.record(
            "BACKUP_STARTED",
            user_id=user_id,
            target_type="system_backup",
            details={"scope":"FULL_INSTALLATION"},
            description=f"Backup administrativo iniciado: {output.name}",
        )
        self._progress(progress, 5, "Preparando snapshot do banco")

        try:
            with tempfile.TemporaryDirectory(
                prefix="smartfile-backup-", dir=self.database.temp_dir
            ) as temporary_directory:
                snapshot = Path(temporary_directory) / "smartfile.db"
                self.database.backup_to(snapshot)
                sources = [(snapshot, "database/smartfile.db")]
                sources.extend(self._tree_files(self.database.storage_dir, "storage"))
                sources.extend(self._tree_files(self.database.data_dir / "avatars", "avatars"))
                sources.extend(self._tree_files(self.database.data_dir / "user_preferences", "user_preferences"))
                sources.extend(self._tree_files(self.database.data_dir / "validation_artifacts", "validation_artifacts"))
                sources.extend(self._tree_files(self.database.data_dir / "delivery_receipts", "delivery_receipts"))
                sources.extend(self._tree_files(self.database.data_dir / "delivery_inbox", "delivery_inbox"))
                archive_path = Path(temporary_directory) / "archive.zip" if password is not None else temporary_output
                manifest_files = self._write_zip(archive_path, sources, created_at, progress)
                self._verify_archive(archive_path, manifest_files)
                self._verify_snapshot_documents(snapshot, manifest_files)
                if password is not None:
                    self._progress(progress, 92, "Criptografando e autenticando backup")
                    encrypt_backup(archive_path, temporary_output, password)
                    verified = Path(temporary_directory) / "verified.zip"
                    decrypt_backup(temporary_output, verified, password)
                    self._verify_archive(verified, manifest_files)

            publish_file(temporary_output, output)
            temporary_output.unlink(missing_ok=True)
            checksum = self._sha256(output)
            result = BackupResult(
                output_path=output,
                size=output.stat().st_size,
                sha256=checksum,
                file_count=len(manifest_files),
                created_at=created_at,
            )
            self.audit.record(
                "BACKUP_CREATED",
                user_id=user_id,
                target_type="system_backup",
                description=(
                    f"Backup administrativo concluído: {output.name} "
                    f"({result.file_count} arquivos)"
                ),
            )
            logger.info(
                "Backup administrativo concluído output=%s files=%s size=%s",
                output,
                result.file_count,
                result.size,
            )
            self._progress(progress, 100, "Backup concluído")
            return result
        except Exception as exc:
            temporary_output.unlink(missing_ok=True)
            if isinstance(
                exc,
                (BackupPermissionError, InvalidBackupDestinationError, BackupStorageError),
            ):
                raise
            logger.exception("Falha ao criar backup administrativo em %s", output)
            raise BackupStorageError(
                "Não foi possível concluir o backup. Nenhum arquivo parcial foi mantido."
            ) from exc

    def _write_zip(
        self,
        output: Path,
        sources: list[tuple[Path, str]],
        created_at: str,
        progress: ProgressCallback | None,
    ) -> list[dict[str, object]]:
        manifest_files: list[dict[str, object]] = []
        total = max(len(sources), 1)
        with zipfile.ZipFile(
            output,
            "w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=6,
            allowZip64=True,
        ) as archive:
            for index, (source, archive_name) in enumerate(sources, start=1):
                digest = hashlib.sha256()
                size = 0
                with source.open("rb") as input_stream, archive.open(archive_name, "w", force_zip64=True) as output_stream:
                    before = os.fstat(input_stream.fileno())
                    for chunk in iter(lambda: input_stream.read(self.CHUNK_SIZE), b""):
                        digest.update(chunk)
                        size += len(chunk)
                        output_stream.write(chunk)
                    after = os.fstat(input_stream.fileno())
                if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                    raise BackupStorageError("Arquivo modificado durante o backup; tente novamente.")
                manifest_files.append(
                    {
                        "path": archive_name,
                        "size": size,
                        "sha256": digest.hexdigest(),
                    }
                )
                value = 10 + int((index / total) * 80)
                self._progress(progress, value, f"Adicionando {archive_name}")

            manifest = {
                "format": "SmartFile Administrative Backup",
                "format_version": self.FORMAT_VERSION,
                "smartfile_version": __version__,
                "created_at": created_at,
                "scope": "FULL_SYSTEM",
                "contains": ["database", "storage", "avatars", "validation_artifacts", "delivery_receipts", "user_preferences"],
                "excludes": [
                    "oauth_tokens",
                    "oauth_configuration",
                    "logs",
                    "cache",
                    "temporary_files",
                    "previous_backups",
                ],
                "files": manifest_files,
            }
            archive.writestr(
                "manifest.json",
                json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
            )
        return manifest_files

    def _verify_snapshot_documents(self, snapshot: Path, manifest_files: list[dict[str, object]]) -> None:
        """Recusa publicar um acervo que não corresponda ao catálogo do snapshot."""
        entries = {item["path"]: item for item in manifest_files}
        with closing(sqlite3.connect(snapshot)) as connection:
            rows = connection.execute(
                "SELECT id, storage_path, path, checksum FROM documents WHERE managed = 1"
            ).fetchall()
        root = self.database.storage_dir.resolve()
        for document_id, storage_path, path, checksum in rows:
            if not checksum or not (storage_path or path):
                raise BackupStorageError(f"Documento gerenciado {document_id} sem localização ou SHA-256 no catálogo.")
            try:
                relative = Path(storage_path or path).resolve().relative_to(root)
            except ValueError as exc:
                raise BackupStorageError(f"Documento gerenciado {document_id} fora do armazenamento.") from exc
            entry = entries.get((Path("storage") / relative).as_posix())
            if entry is None or entry["sha256"].lower() != checksum.lower():
                raise BackupStorageError(f"Documento gerenciado {document_id} ausente ou divergente do SHA-256 do catálogo.")

    @classmethod
    def _verify_archive(cls, output: Path, manifest_files: list[dict[str, object]]) -> None:
        """Confere os bytes efetivamente legíveis antes de publicar o backup."""
        with zipfile.ZipFile(output, "r") as archive:
            manifest = json.loads(archive.read("manifest.json"))
            if manifest.get("files") != manifest_files:
                raise BackupStorageError("Falha na verificação de integridade do manifesto.")
            for item in manifest_files:
                digest = hashlib.sha256()
                size = 0
                with archive.open(str(item["path"])) as source:
                    for chunk in iter(lambda: source.read(cls.CHUNK_SIZE), b""):
                        digest.update(chunk)
                        size += len(chunk)
                if size != item["size"] or digest.hexdigest() != item["sha256"]:
                    raise BackupStorageError("Falha na verificação de integridade do backup.")

    @staticmethod
    def _tree_files(root: Path, archive_root: str) -> Iterable[tuple[Path, str]]:
        if not root.exists():
            return []
        resolved_root = root.resolve()
        files: list[tuple[Path, str]] = []
        for path in sorted(root.rglob("*")):
            if path.is_symlink():
                raise BackupStorageError(
                    f"O backup foi cancelado porque há um link simbólico em {archive_root}."
                )
            if not path.is_file():
                continue
            resolved = path.resolve()
            try:
                relative = resolved.relative_to(resolved_root)
            except ValueError as exc:
                raise BackupStorageError("Arquivo fora do diretório gerenciado.") from exc
            files.append((resolved, (Path(archive_root) / relative).as_posix()))
        return files

    def _validate_destination(self, destination: Path | str, *, encrypted: bool = False) -> Path:
        output = Path(destination).expanduser()
        if output.suffix.lower() != (".sfb" if encrypted else ".zip"):
            raise InvalidBackupDestinationError("Extensão incompatível com o formato do backup.")
        try:
            output = output.absolute()
            output.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise InvalidBackupDestinationError(
                "Não foi possível acessar a pasta escolhida para o backup."
            ) from exc
        if os.path.lexists(output):
            raise InvalidBackupDestinationError("O arquivo de backup já existe. Escolha um novo nome.")
        resolved = output.resolve()
        for managed_directory in (
            self.database.storage_dir,
            self.database.data_dir / "avatars",
            self.database.data_dir / "user_preferences",
            self.database.data_dir / "validation_artifacts",
            self.database.data_dir / "delivery_receipts",
            self.database.data_dir / "delivery_inbox",
            self.database.temp_dir,
        ):
            managed = managed_directory.resolve()
            if resolved == managed or managed in resolved.parents:
                raise InvalidBackupDestinationError(
                    "Escolha uma pasta fora do storage, dos avatares e dos temporários."
                )
        return output

    def _require_system_administrator(self) -> None:
        if not self.context or not self.context.is_system_admin():
            raise BackupPermissionError(
                "Somente o administrador do sistema pode criar um backup completo."
            )

    @classmethod
    def _sha256(cls, path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(cls.CHUNK_SIZE), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _progress(callback: ProgressCallback | None, value: int, message: str) -> None:
        if callback:
            callback(value, message)
