import hashlib
import os
import sqlite3
import tempfile

import pytest

import app as app_module


@pytest.fixture()
def client(tmp_path):
    app_module.app.config.update(
        TESTING=True,
        DATABASE=str(tmp_path / "test.sqlite3"),
        CHALLENGE_ENABLED=True,
        HUMAN_CHECKPOINT_ENABLED=False,
    )
    app_module.app.config["RATE_LIMIT_MAX"] = 100
    app_module.app.config["ORGANIZER_PASSWORD_HASH"] = None
    app_module.app.config["SECRET_KEY"] = "test-secret"
    app_module.puzzle.secret = b"test-secret"
    app_module.puzzle.password = "VANE" + "-" + "SEVEN" + "-" + "2097"
    app_module.init_db()
    app_module.attempt_windows.clear()
    with app_module.app.test_client() as client:
        yield client


def test_every_decoy_rejected(client):
    unlock_stages(client)
    decoys = app_module.verifier.invalid_flags
    for flag in decoys:
        response = client.post("/api/verify", json={"flag": flag})
        assert response.status_code == 200
        assert response.get_json()["reason"] == "decoy"


def test_genuine_flag_accepted_once(client):
    client.get("/")
    with client.session_transaction() as state:
        sid = state["sid"]
    unlock_stages(client)
    flag, _ = app_module.puzzle.genuine_flag(sid)
    response = client.post("/api/verify", json={"flag": flag})
    data = response.get_json()
    assert data["ok"] is True
    success_page = client.get("/success")
    assert success_page.status_code == 200
    assert "₹100 eligible".encode("utf-8") in success_page.data
    assert "₹100 eligible reward".encode("utf-8") in client.get("/").data
    assert "₹100 reward".encode("utf-8") in client.get("/terms").data


def unlock_stages(client):
    password = app_module.puzzle.password
    assert client.post("/api/terms-puzzle", json={"password": password}).get_json()["ok"]
    response = client.post("/api/evidence-puzzle", json={
        "origins": "1",
        "mirror_status": "expired",
        "signature_scope": "TEST HARNESS",
    })
    assert response.get_json()["ok"]


def test_flag_verification_requires_both_unlock_stages(client):
    client.get("/")
    with client.session_transaction() as state:
        sid = state["sid"]
    flag, _ = app_module.puzzle.genuine_flag(sid)
    assert client.post("/api/verify", json={"flag": flag}).status_code == 403

    assert client.post(
        "/api/terms-puzzle",
        json={"password": app_module.puzzle.password},
    ).get_json()["ok"]
    assert client.post(
        "/api/evidence-puzzle",
        json={"origins": "6", "mirror_status": "active", "signature_scope": "production"},
    ).status_code == 401
    assert client.post("/api/verify", json={"flag": flag}).status_code == 403

    unlock_stages(client)
    assert client.post("/api/verify", json={"flag": flag}).get_json()["ok"]


def test_facilitator_checkpoint_is_opt_in(client):
    client.get("/")
    assert app_module.app.config["HUMAN_CHECKPOINT_ENABLED"] is False
    assert b"Meet the archive facilitator" not in client.get("/verify").data
    assert client.post("/api/facilitator-review").status_code == 404


def test_facilitator_review_blocks_final_flag_until_organizer_approval(client):
    client.get("/")
    unlock_stages(client)
    with client.session_transaction() as state:
        flag, _ = app_module.puzzle.genuine_flag(state["sid"])
    app_module.app.config["HUMAN_CHECKPOINT_ENABLED"] = True

    page = client.get("/verify")
    assert b"Meet the archive facilitator" in page.data
    blocked = client.post("/api/verify", json={"flag": flag})
    assert blocked.status_code == 403
    assert blocked.get_json()["reason"] == "human_review_required"

    first = client.post("/api/facilitator-review")
    second = client.post("/api/facilitator-review")
    review_code = first.get_json()["review_code"]
    assert first.get_json()["status"] == "pending"
    assert second.get_json()["review_code"] == review_code
    assert review_code.encode() in client.get("/verify").data

    assert client.post(
        f"/organizer/reviews/{review_code}/approve",
        data={"csrf_token": "invalid"},
    ).status_code == 403
    with client.session_transaction() as state:
        state["organizer"] = True
        state["organizer_csrf"] = "organizer-test-token"
    approved = client.post(
        f"/organizer/reviews/{review_code}/approve",
        data={"csrf_token": "organizer-test-token"},
    )
    assert approved.status_code == 302
    assert client.get("/api/facilitator-review").get_json()["status"] == "approved"
    assert client.post("/api/verify", json={"flag": flag}).get_json()["ok"]


def test_facilitator_review_requires_both_puzzle_stages(client):
    app_module.app.config["HUMAN_CHECKPOINT_ENABLED"] = True
    client.get("/")
    response = client.post("/api/facilitator-review")
    assert response.status_code == 403
    assert response.get_json()["reason"] == "stages_locked"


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
    with client.session_transaction() as state:
        sid = state["sid"]
    unlock_stages(client)
    flag, _ = app_module.puzzle.genuine_flag(sid)
    assert client.post("/api/verify", json={"flag": flag}).get_json()["ok"]
    completed = client.get("/certificate")
    assert completed.status_code == 200
    with client.session_transaction() as state:
        sid = state["sid"]
    conn = sqlite3.connect(app_module.app.config["DATABASE"])
    timestamp = conn.execute(
        "SELECT completed_at FROM completions WHERE session_id = ?", (sid,)
    ).fetchone()[0][:19]
    conn.close()
    assert timestamp.encode() in completed.data
    cert = client.post("/api/certificate", json={"name": "Ada Investigator"})
    assert cert.status_code == 200
    certificate_id = cert.get_json()["certificate_id"]
    assert client.get("/api/certificate/verify?id=" + certificate_id).get_json()["valid"] is True
    assert client.get("/api/certificate/verify?id=A7-CERT-UNKNOWN").get_json()["valid"] is False


def test_archive_clues_are_distributed(client):
    homepage = client.get("/")
    terminal = client.post("/api/terminal", json={"command": "mirror"}).get_json()["output"]
    cache_worker = client.get("/static/js/archive-worker.js")
    assert b"Cache Storage" in homepage.data
    assert "RU5BVg==" in terminal
    assert cache_worker.status_code == 200
    assert b"archive-ledger/retained-fragment" in cache_worker.data
    records = client.get("/api/search?q=North").get_json()
    north_record = next(record for record in records if record["id"] == "A7-118")
    assert north_record["reliability"] == "unverified"
    assert "six identical mirror copies" in north_record["preview"]
    search_records = client.get("/api/search").get_json()
    decoy_records = {
        "A7-008": "BILLORAX{TERMINAL_FRAGMENT}",
        "A7-407": "BILLORAX{NORTH_AUTHORIZATION}",
        "A7-421": "BILLORAX{MIRROR_ROUTE}",
        "A7-516": "BILLORAX{SIGNED_AUTHORIZATION}",
        "A7-607": "BILLORAX{SEVENTH_DOOR}",
        "A7-620": "BILLORAX{CYCLE_WITNESS}",
    }
    indexed_records = {record["id"]: record for record in search_records}
    for record_id, decoy_flag in decoy_records.items():
        assert decoy_flag in indexed_records[record_id]["preview"]
        assert decoy_flag in app_module.verifier.invalid_flags


def test_human_only_notice_is_visible(client):
    homepage = client.get("/")
    terms = client.get("/terms")
    assert b"HUMAN-ONLY CHALLENGE" in homepage.data
    assert b"does not technically identify or block AI use" in terms.data


def test_billorax_brand_links_point_to_official_site(client):
    for path in ("/", "/terms", "/privacy", "/certificate/verify"):
        response = client.get(path)
        assert response.status_code == 200
        assert b'href="https://www.billorax.live/"' in response.data

    client.get("/")
    unlock_stages(client)
    with client.session_transaction() as state:
        flag, _ = app_module.puzzle.genuine_flag(state["sid"])
    assert client.post("/api/verify", json={"flag": flag}).get_json()["ok"]
    certificate = client.get("/certificate")
    assert b'href="https://www.billorax.live/"' in certificate.data
    assert b"www.billorax.live" in client.get("/static/js/app.js").data


def test_coins_and_reward_claim_not_duplicated(client):
    client.get("/")
    with client.session_transaction() as state:
        sid = state["sid"]
    unlock_stages(client)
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


def test_organizer_dashboard_shows_aggregate_usage(client):
    client.get("/")
    client.get("/story")
    client.get("/")
    with app_module.app.test_client() as second_visitor:
        second_visitor.get("/")

    unlock_stages(client)
    client.post("/api/verify", json={"flag": "BILLORAX{NOT_THE_FLAG}"})
    with client.session_transaction() as state:
        visitor_id = hashlib.sha256(state["sid"].encode()).hexdigest()[:16].upper()
        state["organizer"] = True

    dashboard = client.get("/organizer")
    assert b"Unique visitors (approx.)" in dashboard.data
    assert b"People who tried a flag" in dashboard.data
    assert b"2 visitor sessions" in dashboard.data
    assert b"Home" in dashboard.data
    assert b"Story" in dashboard.data
    assert b"Visitor activity" in dashboard.data
    assert f"Visitor {visitor_id}".encode() in dashboard.data
    assert b"3 page views" in dashboard.data
    assert b"1 flag attempts (1 rejected)" in dashboard.data

    stats = app_module.get_db()
    try:
        assert stats.execute("SELECT COUNT(*) FROM page_views").fetchone()[0] == 4
        assert stats.execute(
            "SELECT COUNT(DISTINCT session_id) FROM page_views"
        ).fetchone()[0] == 2
        assert stats.execute(
            "SELECT COUNT(DISTINCT session_id) FROM submissions"
        ).fetchone()[0] == 1
    finally:
        stats.close()


def test_private_docs_not_public(client):
    assert client.get("/docs/ORGANIZER_SOLUTION.md").status_code == 404
