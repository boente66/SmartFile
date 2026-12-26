from pathlib import Path

import pytest

from app.database.database import Database
from app.errors.persistence_exceptions import DuplicateDocumentError
from app.services.document_service import DocumentService
from app.services.history_service import HistoryService


def test_import_list_search_and_favorite(tmp_path: Path):
    db_path = tmp_path / "smartfile.db"
    service = DocumentService(db_path=str(db_path))

    source = tmp_path / "relatorio.pdf"
    source.write_bytes(b"pdf-content")

    document = service.import_document(str(source))

    assert document.name == "relatorio.pdf"
    assert document.path == document.storage_path
    assert Path(document.storage_path).is_file()
    assert document.source_path == str(source.resolve())
    assert document.managed is True
    assert document.favorite is False

    documents = service.list_documents()
    assert len(documents) == 1

    search_results = service.search_documents("rel")
    assert len(search_results) == 1

    service.toggle_favorite(document.id)
    favorite_documents = service.filter_by_type("PDF")
    assert favorite_documents[0].favorite is True


def test_delete_and_recent_documents(tmp_path: Path):
    db_path = tmp_path / "smartfile.db"
    service = DocumentService(db_path=str(db_path))

    first = tmp_path / "primeiro.txt"
    first.write_text("primeiro")
    second = tmp_path / "segundo.pdf"
    second.write_text("segundo")

    service.import_document(str(first))
    service.import_document(str(second))

    deleted = service.delete_document(1)
    assert deleted is True

    recent_documents = service.get_recent_documents()
    assert len(recent_documents) == 1
    assert recent_documents[0].name == "segundo.pdf"

    restored = service.restore_document(1)
    assert restored.status == "ACTIVE"
    assert len(service.list_documents()) == 2


def test_history_service_tracks_document_actions(tmp_path: Path):
    db_path = tmp_path / "smartfile.db"
    service = DocumentService(db_path=str(db_path))
    history_service = HistoryService(db_path=str(db_path))

    source = tmp_path / "historico.pdf"
    source.write_bytes(b"historico")

    document = service.import_document(str(source))
    history = history_service.list_history(document.id)

    assert len(history) >= 1
    assert history[0].action == "IMPORT"


def test_database_initializes_schema(tmp_path: Path):
    db_path = tmp_path / "smartfile.db"
    database = Database(db_name=str(db_path))

    with database.connect() as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }

    assert {"documents", "history"} <= tables


def test_docx_is_classified_with_the_official_type(tmp_path: Path):
    db_path = tmp_path / "smartfile.db"
    service = DocumentService(db_path=str(db_path))
    source = tmp_path / "contrato.docx"
    source.write_bytes(b"docx-content")

    document = service.import_document(str(source))

    assert document.file_type == "DOCX"
    assert service.filter_by_type("DOCX")[0].id == document.id


def test_duplicate_content_is_rejected_by_sha256(tmp_path: Path):
    service = DocumentService(db_path=str(tmp_path / "smartfile.db"))
    first = tmp_path / "first.pdf"
    second = tmp_path / "second.pdf"
    first.write_bytes(b"same-content")
    second.write_bytes(b"same-content")
    service.import_document(str(first))

    with pytest.raises(DuplicateDocumentError):
        service.import_document(str(second))


def test_copy_paste_and_permanent_trash_operations(tmp_path: Path):
    service=DocumentService(db_path=str(tmp_path/"smartfile.db")); source=tmp_path/"documento.pdf"; source.write_bytes(b"conteudo")
    original=service.import_document(str(source)); copied=service.copy_document(original.id)
    assert copied.id!=original.id and copied.name=="Cópia de documento.pdf" and Path(copied.storage_path).is_file()
    service.delete_document(copied.id); copied_path=Path(copied.storage_path)
    assert service.permanently_delete_document(copied.id) is True and not copied_path.exists()
    assert service.get_document(copied.id) is None


def test_empty_trash_removes_only_trashed_documents(tmp_path: Path):
    service=DocumentService(db_path=str(tmp_path/"smartfile.db"))
    first=tmp_path/"a.txt"; second=tmp_path/"b.txt"; first.write_text("a"); second.write_text("b")
    a=service.import_document(str(first)); b=service.import_document(str(second)); service.delete_document(a.id)
    assert service.empty_trash()==1
    assert service.get_document(a.id) is None and service.get_document(b.id) is not None


@pytest.mark.parametrize("job_status", ["PENDING", "ERROR", "COMPLETED"])
def test_permanent_delete_discards_cloud_jobs(tmp_path: Path, job_status: str):
    service = DocumentService(db_path=str(tmp_path / "smartfile.db"))
    source = tmp_path / "pending.pdf"
    source.write_bytes(b"pending-cloud-content")
    document = service.import_document(str(source), sync_cloud=False)
    job = service.cloud_sync_service.queue.enqueue(document.id, "UPLOAD", "ONEDRIVE")
    service.database.execute_query(
        "UPDATE sync_jobs SET status=? WHERE id=?", (job_status, job.id)
    )
    service.delete_document(document.id)

    assert service.permanently_delete_document(document.id) is True
    assert service.get_document(document.id) is None
    assert service.database.fetch_one(
        "SELECT id FROM sync_jobs WHERE document_id=?", (document.id,)
    ) is None


def test_empty_trash_discards_cloud_jobs_for_every_deleted_document(tmp_path: Path):
    service = DocumentService(db_path=str(tmp_path / "smartfile.db"))
    documents = []
    for name in ("first.pdf", "second.pdf"):
        source = tmp_path / name
        source.write_bytes(name.encode())
        document = service.import_document(str(source), sync_cloud=False)
        service.cloud_sync_service.queue.enqueue(document.id, "UPLOAD", "ONEDRIVE")
        service.delete_document(document.id)
        documents.append(document)

    assert service.empty_trash() == 2
    assert service.database.fetch_one("SELECT id FROM sync_jobs LIMIT 1") is None
    assert all(service.get_document(document.id) is None for document in documents)


def test_classified_documents_purge_content_and_preserve_snapshot_during_trash_cleanup(tmp_path: Path):
    import hashlib
    import json
    from app.errors.persistence_exceptions import InvalidDocumentError

    service = DocumentService(db_path=str(tmp_path / "classified-trash.db"))
    organization_id = service.active_organization_id
    source = tmp_path / "classified.txt"
    source.write_text("classified", encoding="utf-8")
    classified = service.import_document(str(source))
    second_source = tmp_path / "ordinary.txt"
    second_source.write_text("ordinary", encoding="utf-8")
    ordinary = service.import_document(str(second_source))
    definition = json.dumps({"historical": True}, sort_keys=True)
    pattern = service.database.execute_query(
        """INSERT INTO document_patterns(
               organization_id,pattern_key,version,definition_json,definition_sha256,
               status,published_at) VALUES (?,?,?,?,?,'INACTIVE','2026-12-19T00:00:00Z')""",
        (organization_id, "historical.pattern", 1, definition,
         hashlib.sha256(definition.encode()).hexdigest()),
    )
    service.database.execute_query(
        """INSERT INTO document_classifications(
               document_id,organization_id,original_code,pattern_id,pattern_version,
               indices_json,metadata_json,index_origins_json,destination_folder_id,created_at)
           VALUES (?,?,?, ?,1,'{}','{}','{}',1,'2026-12-19T00:00:00Z')""",
        (classified.id, organization_id, "TEST_CODE", pattern.lastrowid),
    )
    service.delete_document(classified.id)
    service.delete_document(ordinary.id)

    assert service.permanently_delete_document(classified.id) is True
    assert service.empty_trash() == 1
    assert service.get_document(classified.id).status == "TRASHED"
    assert service.database.fetch_one("SELECT purged_at FROM documents WHERE id=?", (classified.id,))["purged_at"]
    assert service.database.fetch_one("SELECT 1 FROM document_classifications WHERE document_id=?", (classified.id,))
    assert not Path(classified.storage_path).exists()
    assert service.get_document(ordinary.id) is None
    assert not Path(ordinary.storage_path).exists()
    assert service.document_repository.find_trashed(organization_id) == []
    with pytest.raises(InvalidDocumentError, match="snapshot de classificação foi preservado"):
        service.restore_document(classified.id)


def test_editor_can_import_but_cannot_mutate_catalog_or_folders(tmp_path: Path):
    from app.auth.session_context import SessionContext
    from app.database.database import Database
    from app.errors.auth_exceptions import AuthenticationError
    from app.repositories.organization_member_repository import OrganizationMemberRepository
    from app.repositories.user_repository import UserRepository
    from app.services.auth_service import AuthService
    from app.services.member_service import MemberService
    from app.models.user_model import UserModel
    from app.models.registration_request import RegistrationRequest
    from datetime import datetime, timedelta, timezone

    database = Database(str(tmp_path / "editor.db"))
    owner_auth = AuthService(database)
    owner_auth.register_first_user(RegistrationRequest(
        display_name="Owner", username="owner", email="owner@example.test",
        phone=None, password="senha-segura", password_confirmation="senha-segura",
        template_code="BUSINESS", usage_type="ORGANIZATION", profile_code="BUSINESS",
    ))
    organization_id = owner_auth.session_context.active_organization.id
    editor, _ = MemberService(database, owner_auth.session_context).create_user(
        organization_id, "Editor", "editor", "senha-temporaria", role="EDITOR"
    )
    context = SessionContext()
    context.database = database
    now = datetime.now(timezone.utc)
    session_id = database.execute_query(
        "INSERT INTO sessions(user_id,created_at,expires_at) VALUES (?,?,?)",
        (editor.id, now.isoformat(), (now + timedelta(hours=1)).isoformat()),
    ).lastrowid
    context.login(
        UserModel.from_entity(UserRepository(database=database).find_by_id(editor.id)),
        session_id,
        owner_auth.session_context.active_organization,
        OrganizationMemberRepository(database=database).find_by_user(editor.id),
    )
    service = DocumentService(database=database, session_context=context)
    source = tmp_path / "documento.pdf"
    source.write_bytes(b"dados de teste")
    document = service.import_document(str(source))

    assert document.organization_id == organization_id
    assert service.toggle_favorite(document.id).favorite is True
    for operation in (
        lambda: service.rename_document(document.id, "alterado.pdf"),
        lambda: service.update_metadata(document.id, description="alterado"),
        lambda: service.move_document(document.id, None),
        lambda: service.delete_document(document.id),
        lambda: service.restore_document(document.id),
        lambda: service.permanently_delete_document(document.id),
        lambda: service.folder_service.create(organization_id, "Administrativa"),
        lambda: service.folder_service.rename(organization_id, 1, "Alterada"),
        lambda: service.folder_service.delete(organization_id, 1),
    ):
        with pytest.raises(AuthenticationError):
            operation()

    assert service.get_document(document.id).status == "ACTIVE"
    assert database.fetch_one(
        "SELECT id FROM folders WHERE organization_id=? AND name='Administrativa'",
        (organization_id,),
    ) is None
    database.execute_query(
        "UPDATE organization_members SET role='VIEWER' WHERE organization_id=? AND user_id=?",
        (organization_id, editor.id),
    )
    with pytest.raises(AuthenticationError, match="Permissão insuficiente"):
        service.import_document(str(source))
    database.execute_query(
        "UPDATE organization_members SET status='INACTIVE' WHERE organization_id=? AND user_id=?",
        (organization_id, editor.id),
    )
    with pytest.raises(AuthenticationError, match="removido ou desativado"):
        service.import_document(str(source))
    owner_auth.logout()
    database.close()
