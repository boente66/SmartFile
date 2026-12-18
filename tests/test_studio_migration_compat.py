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
    assert migrate(connection, SCHEMA_PATH) == CURRENT_SCHEMA_VERSION == 35
    draft = connection.execute("SELECT organization_id,name,pattern_json,bindings_json,revision FROM studio_drafts").fetchone()
    assert draft == (1,"Rescisão",'{"fields": []}','{}',3)
    assert connection.execute("SELECT COUNT(*) FROM document_patterns").fetchone()[0] == 0
    assert {row[1] for row in connection.execute("PRAGMA table_info(user_preferences)")} >= {"theme", "accent_color"}
    connection.close()


def test_v33_published_patterns_survive_routing_snapshot_migration(tmp_path):
    path = tmp_path / "v33.sqlite"
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE documents(id INTEGER PRIMARY KEY, source_path TEXT, path TEXT);
        CREATE TABLE organizations(id INTEGER PRIMARY KEY);
        CREATE TABLE document_patterns(
          id INTEGER PRIMARY KEY, organization_id INTEGER, pattern_key TEXT, version INTEGER,
          definition_json TEXT, definition_sha256 TEXT, status TEXT, published_by INTEGER,
          published_at TEXT);
        INSERT INTO organizations VALUES (1);
        INSERT INTO document_patterns VALUES
          (5,1,'hr.dismissal',3,'{\"folder_id\":25,\"fields\":[]}', 'sha256','ACTIVE',9,'2026-12-16');
        PRAGMA user_version=33;
    """)

    assert migrate(connection, SCHEMA_PATH) == CURRENT_SCHEMA_VERSION == 35
    assert connection.execute(
        "SELECT organization_id,pattern_key,version,definition_json,status FROM document_patterns"
    ).fetchone() == (1, "hr.dismissal", 3, '{"folder_id":25,"fields":[]}', "ACTIVE")
    assert connection.execute("SELECT COUNT(*) FROM document_pattern_bindings").fetchone()[0] == 0
    connection.close()


def test_v34_theme_choice_migration_preserves_preference_rows(tmp_path):
    path = tmp_path / "v34.sqlite"
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE documents(id INTEGER PRIMARY KEY, source_path TEXT, path TEXT);
        CREATE TABLE users(id INTEGER PRIMARY KEY);
        CREATE TABLE user_preferences(
          user_id INTEGER PRIMARY KEY, language TEXT NOT NULL DEFAULT 'pt_BR',
          theme TEXT NOT NULL DEFAULT 'system' CHECK(theme IN ('system','light','dark')),
          accent_color TEXT NOT NULL DEFAULT 'blue');
        INSERT INTO users VALUES (4);
        INSERT INTO user_preferences VALUES (4,'es','dark','violet');
        PRAGMA user_version=34;
    """)

    assert migrate(connection, SCHEMA_PATH) == CURRENT_SCHEMA_VERSION == 35
    assert connection.execute(
        "SELECT user_id,language,theme,accent_color FROM user_preferences"
    ).fetchone() == (4, "es", "dark", "violet")
    connection.execute("UPDATE user_preferences SET theme='smartfile' WHERE user_id=4")
    assert connection.execute("SELECT theme FROM user_preferences WHERE user_id=4").fetchone()[0] == "smartfile"
    connection.close()
