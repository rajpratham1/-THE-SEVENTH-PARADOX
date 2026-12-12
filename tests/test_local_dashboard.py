import sqlite3

import pytest
from werkzeug.security import generate_password_hash

import local_dashboard


@pytest.fixture()
def client(tmp_path, monkeypatch):
    database = tmp_path / "activity.sqlite3"
    conn = sqlite3.connect(database)
    conn.executescript(
        """
        CREATE TABLE sessions (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, cycle_id TEXT NOT NULL);
        CREATE TABLE submissions (
            id INTEGER PRIMARY KEY,
            session_id TEXT NOT NULL,
            submitted TEXT NOT NULL,
            valid INTEGER NOT NULL,
            reason TEXT NOT NULL,
            submitted_at TEXT NOT NULL
        );
        CREATE TABLE completions (session_id TEXT PRIMARY KEY);
        INSERT INTO sessions VALUES ('visitor-one', '2026-12-12T10:00:00+00:00', 'A7-ONE');
        INSERT INTO sessions VALUES ('visitor-two', '2026-12-12T11:00:00+00:00', 'A7-TWO');
        INSERT INTO submissions VALUES (1, 'visitor-one', 'incorrect', 0, 'invalid', '2026-12-12T10:30:00+00:00');
        INSERT INTO submissions VALUES (2, 'visitor-one', 'correct', 1, 'valid', '2026-12-12T10:31:00+00:00');
        INSERT INTO completions VALUES ('visitor-one');
        """
    )
    conn.commit()
    conn.close()
    monkeypatch.setattr(local_dashboard, "DATABASE_PATH", database)
    monkeypatch.setattr(local_dashboard, "PASSWORD_HASH", generate_password_hash("test-code"))
    local_dashboard.app.config.update(TESTING=True, SECRET_KEY="local-test-secret")
    with local_dashboard.app.test_client() as test_client:
        yield test_client


def test_local_dashboard_requires_code_and_shows_existing_attempts(client):
    assert b"Organizer code" in client.get("/").data
    assert b"Incorrect code" in client.post("/", data={"code": "wrong"}).data
    assert client.post("/", data={"code": "test-code"}).status_code == 302

    dashboard = client.get("/")
    assert b"<span>Visitor sessions</span><strong>2</strong>" in dashboard.data
    assert b"<span>Sessions that tried a flag</span><strong>1</strong>" in dashboard.data
    assert b"<span>Total flag attempts</span><strong>2</strong>" in dashboard.data
    assert b"<span>Rejected attempts</span><strong>1</strong>" in dashboard.data
    assert b"2026-12-12 10:31:00" in dashboard.data
    assert b"Completed" in dashboard.data
