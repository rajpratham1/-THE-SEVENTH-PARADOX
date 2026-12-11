import os
import sqlite3
import tempfile

import pytest

import app as app_module


@pytest.fixture()
def client(tmp_path):
    app_module.app.config.update(TESTING=True, DATABASE=str(tmp_path / "test.sqlite3"), CHALLENGE_ENABLED=True)
    app_module.app.config["RATE_LIMIT_MAX"] = 100
    app_module.app.config["ORGANIZER_PASSWORD_HASH"] = None
    app_module.app.config["SECRET_KEY"] = "test-secret"
    app_module.puzzle.secret = b"test-secret"
    app_module.init_db()
    app_module.attempt_windows.clear()
    with app_module.app.test_client() as client:
        yield client


def test_every_decoy_rejected(client):
    decoys = app_module.verifier.invalid_flags
    for flag in decoys:
        response = client.post("/api/verify", json={"flag": flag})
        assert response.status_code == 200
        assert response.get_json()["reason"] == "decoy"


def test_genuine_flag_accepted_once(client):
    client.get("/")
    with client.session_transaction() as state:
        sid = state["sid"]
    flag, _ = app_module.puzzle.genuine_flag(sid)
    response = client.post("/api/verify", json={"flag": flag})
    data = response.get_json()
    assert data["ok"] is True
    assert client.get("/success").status_code == 200


def test_expired_puzzle_state(client):
    sid = app_module.session_sid_for_test if hasattr(app_module, "session_sid_for_test") else "test-session"
    now = app_module.puzzle.now()
    old_flag, _ = app_module.puzzle.genuine_flag(sid, now - 3600)
    result = app_module.verifier.verify(sid, old_flag, now=now)
    assert result["reason"] == "expired"


def test_cycle_rotation_is_420_seconds():
    first = app_module.PuzzleService("test").cycle(420)
    second = app_module.PuzzleService("test").cycle(840)
    assert first["expires_at"] - first["start"] == 420
    assert second["start"] - first["start"] == 420


def test_refresh_does_not_reset_cycle():
    puzzle = app_module.PuzzleService("test")
    now = 123456
    assert puzzle.cycle(now)["cycle_id"] == puzzle.cycle(now)["cycle_id"]


def test_certificate_requires_completion(client):
    response = client.post("/api/certificate", json={"name": "Ada"})
    assert response.status_code == 403


def test_certificate_generation_and_unknown_verification(client):
    client.get("/")
    with client.session_transaction():
        pass
    sid = client.get("/").json if False else None
    with client.session_transaction() as state:
        sid = state["sid"]
    flag, _ = app_module.puzzle.genuine_flag(sid)
    assert client.post("/api/verify", json={"flag": flag}).get_json()["ok"]
    cert = client.post("/api/certificate", json={"name": "Ada Investigator"})
    assert cert.status_code == 200
    certificate_id = cert.get_json()["certificate_id"]
    assert client.get("/api/certificate/verify?id=" + certificate_id).get_json()["valid"] is True
    assert client.get("/api/certificate/verify?id=A7-CERT-UNKNOWN").get_json()["valid"] is False


def test_coins_and_reward_claim_not_duplicated(client):
    client.get("/")
    with client.session_transaction() as state:
        sid = state["sid"]
    flag, _ = app_module.puzzle.genuine_flag(sid)
    client.post("/api/verify", json={"flag": flag})
    client.post("/api/certificate", json={"name": "Ada"})
    first = client.post("/api/reward/claim")
    second = client.post("/api/reward/claim")
    assert first.get_json()["ok"] is True
    assert second.get_json()["duplicate"] is True


def test_organizer_requires_auth(client):
    response = client.get("/organizer")
    assert b"Authenticate" in response.data


def test_private_docs_not_public(client):
    assert client.get("/docs/ORGANIZER_SOLUTION.md").status_code == 404
