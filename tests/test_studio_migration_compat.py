import sqlite3

from app.database.migrations import CURRENT_SCHEMA_VERSION, migrate
from app.database.database import SCHEMA_PATH


def test_v31_draft_data_survives_studio_publication_migration(tmp_path):
    path = tmp_path / "v31.sqlite"
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE documents(id INTEGER PRIMARY KEY, source_path TEXT, path TEXT);
        CREATE TABLE organizations(id INTEGER PRIMARY KEY);
        CREATE TABLE users(id INTEGER PRIMARY KEY);
        CREATE TABLE studio_drafts(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL REFERENCES organizations(id),
            name TEXT NOT NULL COLLATE NOCASE,
            pattern_json TEXT NOT NULL,
            bindings_json TEXT NOT NULL,
            revision INTEGER NOT NULL DEFAULT 1 CHECK(revision > 0),
            updated_at TEXT NOT NULL,
            updated_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            UNIQUE(organization_id,name));
        INSERT INTO organizations VALUES (1);
        INSERT INTO studio_drafts(organization_id,name,pattern_json,bindings_json,revision,updated_at)
          VALUES (1,'Rescisão','{"fields": []}','{}',3,'2026-12-13T12:00:00Z');
        PRAGMA user_version=31;
    """)
    assert migrate(connection, SCHEMA_PATH) == CURRENT_SCHEMA_VERSION == 33
    draft = connection.execute("SELECT organization_id,name,pattern_json,bindings_json,revision FROM studio_drafts").fetchone()
    assert draft == (1,"Rescisão",'{"fields": []}','{}',3)
    assert connection.execute("SELECT COUNT(*) FROM document_patterns").fetchone()[0] == 0
    assert {row[1] for row in connection.execute("PRAGMA table_info(user_preferences)")} >= {"theme", "accent_color"}
    connection.close()
