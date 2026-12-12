import hashlib
import os
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, abort, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from config import Config
from services.puzzle_service import PuzzleService
from services.verification_service import VerificationService
from services.certificate_service import make_certificate_id
from services.reward_service import completion_reference


app = Flask(__name__)
app.config.from_object(Config)
Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)

puzzle = PuzzleService(app.config["SECRET_KEY"], app.config["FINAL_PUZZLE_PASSWORD"])
verifier = VerificationService(app.config["DATABASE"], puzzle)
attempt_windows = {}

PAGE_VIEW_LABELS = {
    "index": "Home",
    "story": "Story",
    "archive": "Archive",
    "gate": "Challenge gates",
    "terminal": "Terminal",
    "search_page": "Search",
    "verify_page": "Flag verification",
    "success": "Completion",
    "certificate": "Certificate builder",
    "certificate_verify": "Certificate verification",
    "terms": "Terms",
    "privacy": "Privacy",
}


def get_db():
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY,
        created_at TEXT NOT NULL,
        cycle_id TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS submissions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL,
        submitted TEXT NOT NULL,
        valid INTEGER NOT NULL,
        reason TEXT NOT NULL,
        submitted_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS completions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL UNIQUE,
        completion_reference TEXT NOT NULL UNIQUE,
        certificate_id TEXT,
        participant_name TEXT,
        completed_at TEXT NOT NULL,
        coins INTEGER NOT NULL DEFAULT 1000
    );
    CREATE TABLE IF NOT EXISTS reward_claims (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        completion_reference TEXT NOT NULL UNIQUE,
        status TEXT NOT NULL DEFAULT 'pending',
        claimed_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS organizer_actions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        action TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS facilitator_reviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL UNIQUE,
        review_code TEXT NOT NULL UNIQUE,
        status TEXT NOT NULL DEFAULT 'pending',
        requested_at TEXT NOT NULL,
        approved_at TEXT
    );
    CREATE TABLE IF NOT EXISTS page_views (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL,
        page TEXT NOT NULL,
        viewed_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_page_views_session_page
        ON page_views (session_id, page);
    """)
    conn.commit()
    conn.close()


@app.before_request
def ensure_session():
    if "sid" not in session:
        session["sid"] = os.urandom(16).hex()
        conn = get_db()
        cycle = puzzle.cycle()
        conn.execute(
            "INSERT OR IGNORE INTO sessions (id, created_at, cycle_id) VALUES (?, ?, ?)",
            (session["sid"], datetime.now(timezone.utc).isoformat(), cycle["cycle_id"]),
        )
        conn.commit()
        conn.close()


@app.after_request
def record_page_view(response):
    if (
        request.method == "GET"
        and response.status_code < 400
        and request.endpoint in PAGE_VIEW_LABELS
        and not session.get("organizer")
    ):
        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO page_views (session_id, page, viewed_at) VALUES (?, ?, ?)",
                (
                    session["sid"],
                    request.endpoint,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            conn.commit()
        finally:
            conn.close()
    return response


@app.context_processor
def global_template_context():
    return {
        "challenge_enabled": app.config["CHALLENGE_ENABLED"],
        "human_checkpoint_enabled": app.config["HUMAN_CHECKPOINT_ENABLED"],
        "challenge_stages": 4 if app.config["HUMAN_CHECKPOINT_ENABLED"] else 3,
        "now_year": datetime.now(timezone.utc).year,
    }


def rate_limited():
    sid = session["sid"]
    now = int(time.time())
    bucket = attempt_windows.setdefault(sid, [])
    bucket[:] = [stamp for stamp in bucket if now - stamp < app.config["RATE_LIMIT_WINDOW"]]
    if len(bucket) >= app.config["RATE_LIMIT_MAX"]:
        return True
    bucket.append(now)
    return False


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/story")
def story():
    return render_template("story.html")


@app.route("/archive")
def archive():
    return render_template("archive.html")


GATES = [
    ("the-broken-cipher", "The Broken Cipher", "caesar", "SHIFT -7", "Cipher archive"),
    ("the-forgotten-identity", "The Forgotten Identity", "identity", "E. / ARCHIVIST / VII", "Identity bureau"),
    ("the-silent-terminal", "The Silent Terminal", "terminal", "KzAwNw==", "Terminal 7"),
    ("the-phantom-archive", "The Phantom Archive", "archive", "NORTH / LOCKDOWN YEAR", "Ghost index"),
    ("the-mirror-protocol", "The Mirror Protocol", "mirror", "REVERSED IDENTITY FIELDS", "Mirror lattice"),
    ("the-false-witness", "The False Witness", "witness", "CONTRADICTION", "Witness chamber"),
    ("the-seventh-seal", "The Seventh Seal", "seal", "VII", "Seal vault"),
    ("the-black-ledger", "The Black Ledger", "ledger", "3-7-13", "Black ledger"),
    ("the-missing-timestamp", "The Missing Timestamp", "timestamp", "03:07 / 03:14 / 03:21", "Chronology desk"),
    ("the-hollow-signature", "The Hollow Signature", "signature", "SHA-256 / PREFIX 20", "Signature lab"),
    ("the-echo-chamber", "The Echo Chamber", "echo", "THE DOOR REMAINS", "Echo chamber"),
    ("the-last-transmission", "The Last Transmission", "transmission", "IDENTITY / RANK / YEAR", "Transmission array"),
    ("the-observers-error", "The Observer's Error", "observer", "OBSERVE RELATIONSHIPS", "Observation deck"),
]


@app.route("/gate/<slug>")
def gate(slug):
    match = next((item for item in GATES if item[0] == slug), None)
    if not match:
        abort(404)
    cycle = puzzle.cycle()
    gate_index = GATES.index(match) + 1
    return render_template(
        "gate.html",
        gate=match,
        gate_index=gate_index,
        gates=GATES,
        cycle=cycle,
    )


@app.route("/terminal")
def terminal():
    return render_template("terminal.html", cycle=puzzle.cycle())


@app.route("/api/terminal", methods=["POST"])
def terminal_api():
    command = (request.json or {}).get("command", "").strip().lower()
    cycle = puzzle.cycle()
    responses = {
        "help": "Commands: status, archive, mirror, doors, cycle",
        "status": "PARADOX ENGINE // LOCKDOWN // RECORDS: 14 // TRUE RECORD: UNRESOLVED",
        "archive": "Thirteen gates loaded. The archive index contains fourteen records.",
        "mirror": "Recovered identity field: RU5BVg== // B64 wrapper // paired field is reversed by MIRROR PROTOCOL",
        "doors": "The archivist: The greatest mistake was believing a door must be opened simply because it exists.",
        "cycle": f"Cycle {cycle['cycle_id']} // {cycle['remaining']} seconds remaining",
    }
    return jsonify({"output": responses.get(command, "UNKNOWN COMMAND // use 'help'")})


@app.route("/search")
def search_page():
    return render_template("search.html")


@app.route("/api/search")
def search_api():
    query = request.args.get("q", "").strip().lower()
    records = [
        ("A7-001", "The Seventh Archivist", "The identity record has a damaged surname field."),
        ("A7-074", "Door Protocol", "The final authorization does not require opening a door."),
        ("A7-008", "Terminal Checksum Proposal", "BILLORAX{TERMINAL_FRAGMENT} // the terminal calls this fragment evidence, not an authorization key."),
        ("A7-209", "Year of Lockdown", "A locally retained ledger contains the transformed year fragment."),
        ("A7-118", "Director's North Authorization", "NORTH / VII / LOCKDOWN-YEAR // signature VALID // source N-01 // six identical mirror copies."),
        ("A7-221", "Mirror Route Addendum", "MIRROR route approved at 03:21 // header refers to the previous archive cycle."),
        ("A7-316", "Verified Signature Receipt", "Cryptographic signature VALID // authority scope TEST HARNESS // no production grant."),
        ("A7-313", "False Witness Memo", "Some signatures are authentic and still describe a decoy."),
        ("A7-404", "Observer's Record", "Count distinct source IDs, not copies. Authenticity and authority are separate fields."),
        ("A7-407", "North Vote Candidate", "BILLORAX{NORTH_AUTHORIZATION} // six rows, one origin: N-01."),
        ("A7-421", "Mirror Route Candidate", "BILLORAX{MIRROR_ROUTE} // the 03:21 approval belongs to the previous cycle."),
        ("A7-516", "Signature Candidate", "BILLORAX{SIGNED_AUTHORIZATION} // authentic signature, TEST HARNESS scope."),
        ("A7-607", "Seventh Door Proposal", "BILLORAX{SEVENTH_DOOR} // the archivist warns that not every door should be opened."),
        ("A7-620", "Witness-Only Candidate", "BILLORAX{CYCLE_WITNESS} // a witness alone does not establish a complete authorization."),
    ]
    return jsonify([
        {
            "id": record_id,
            "title": title,
            "preview": preview,
            "reliability": "unverified",
        }
        for record_id, title, preview in records
        if not query or query in (title + " " + preview).lower()
    ])


@app.route("/verify")
def verify_page():
    review = None
    stages_unlocked = bool(session.get("terms_unlocked") and session.get("evidence_unlocked"))
    if app.config["HUMAN_CHECKPOINT_ENABLED"]:
        conn = get_db()
        row = conn.execute(
            "SELECT review_code, status FROM facilitator_reviews WHERE session_id = ?",
            (session["sid"],),
        ).fetchone()
        conn.close()
        review = dict(row) if row else None
    return render_template(
        "verify.html",
        cycle=puzzle.cycle(),
        review=review,
        stages_unlocked=stages_unlocked,
    )


@app.route("/api/cycle")
def cycle_api():
    return jsonify(puzzle.cycle())


@app.route("/api/facilitator-review", methods=["GET", "POST"])
def facilitator_review_api():
    if not app.config["HUMAN_CHECKPOINT_ENABLED"]:
        return jsonify({"ok": False, "reason": "disabled"}), 404
    if request.method == "POST" and (
        not session.get("terms_unlocked") or not session.get("evidence_unlocked")
    ):
        return jsonify({"ok": False, "reason": "stages_locked"}), 403

    conn = get_db()
    if request.method == "GET":
        review = conn.execute(
            "SELECT review_code, status FROM facilitator_reviews WHERE session_id = ?",
            (session["sid"],),
        ).fetchone()
        conn.close()
        if not review:
            return jsonify({"ok": True, "status": "not_requested"})
        return jsonify({"ok": True, **dict(review)})

    review = conn.execute(
        "SELECT review_code, status FROM facilitator_reviews WHERE session_id = ?",
        (session["sid"],),
    ).fetchone()
    if not review:
        review_code = secrets.token_hex(6).upper()
        conn.execute(
            "INSERT INTO facilitator_reviews (session_id, review_code, requested_at) VALUES (?, ?, ?)",
            (session["sid"], review_code, datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
        review = {"review_code": review_code, "status": "pending"}
    conn.close()
    return jsonify({"ok": True, **dict(review)})


@app.route("/api/verify", methods=["POST"])
def verify_api():
    if not app.config["CHALLENGE_ENABLED"]:
        return jsonify({"ok": False, "reason": "disabled"}), 403
    if not session.get("terms_unlocked") or not session.get("evidence_unlocked"):
        return jsonify({"ok": False, "reason": "stages_locked"}), 403
    if app.config["HUMAN_CHECKPOINT_ENABLED"]:
        conn = get_db()
        review = conn.execute(
            "SELECT status FROM facilitator_reviews WHERE session_id = ?",
            (session["sid"],),
        ).fetchone()
        conn.close()
        if not review or review["status"] != "approved":
            return jsonify({"ok": False, "reason": "human_review_required"}), 403
    if rate_limited():
        return jsonify({"ok": False, "reason": "limited"}), 429
    submitted = (request.json or {}).get("flag", "")
    result = verifier.verify(session["sid"], submitted)
    conn = get_db()
    conn.execute(
        "INSERT INTO submissions (session_id, submitted, valid, reason, submitted_at) VALUES (?, ?, ?, ?, ?)",
        (session["sid"], submitted[:300], int(result["ok"]), result["reason"], datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()
    if result["ok"]:
        try:
            conn.execute(
                "INSERT INTO completions (session_id, completion_reference, completed_at, coins) VALUES (?, ?, ?, 1000)",
                (session["sid"], completion_reference(), datetime.now(timezone.utc).isoformat()),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            pass
    conn.close()
    return jsonify(result)


@app.route("/success")
def success():
    conn = get_db()
    completion = conn.execute(
        "SELECT * FROM completions WHERE session_id = ?", (session["sid"],)
    ).fetchone()
    conn.close()
    if not completion:
        return redirect(url_for("verify_page"))
    return render_template("success.html", completion=dict(completion))


@app.route("/certificate")
def certificate():
    conn = get_db()
    completion = conn.execute(
        "SELECT * FROM completions WHERE session_id = ?", (session["sid"],)
    ).fetchone()
    conn.close()
    if not completion:
        return redirect(url_for("verify_page"))
    return render_template("certificate.html", completion=dict(completion))


@app.route("/api/certificate", methods=["POST"])
def certificate_api():
    conn = get_db()
    completion = conn.execute(
        "SELECT * FROM completions WHERE session_id = ?", (session["sid"],)
    ).fetchone()
    if not completion:
        conn.close()
        return jsonify({"ok": False, "reason": "not_completed"}), 403
    name = (request.json or {}).get("name", "").strip()
    if not 2 <= len(name) <= 80:
        conn.close()
        return jsonify({"ok": False, "reason": "invalid_name"}), 400
    certificate_id = completion["certificate_id"] or make_certificate_id(completion["completion_reference"])
    conn.execute(
        "UPDATE completions SET certificate_id = ?, participant_name = ? WHERE session_id = ?",
        (certificate_id, name, session["sid"]),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "certificate_id": certificate_id, "name": name})


@app.route("/certificate/verify")
@app.route("/certificate/verify/<certificate_id>")
def certificate_verify(certificate_id=None):
    completion = None
    if certificate_id:
        conn = get_db()
        completion = conn.execute(
            "SELECT * FROM completions WHERE certificate_id = ?", (certificate_id,)
        ).fetchone()
        conn.close()
    return render_template("certificate_verify.html", completion=dict(completion) if completion else None)


@app.route("/api/certificate/verify")
def certificate_verify_api():
    certificate_id = request.args.get("id", "").strip()
    conn = get_db()
    completion = conn.execute(
        "SELECT participant_name, completion_reference, completed_at, certificate_id FROM completions WHERE certificate_id = ?",
        (certificate_id,),
    ).fetchone()
    conn.close()
    return jsonify({"valid": bool(completion), "completion": dict(completion) if completion else None})


@app.route("/api/terms-puzzle", methods=["POST"])
def terms_puzzle():
    password = (request.json or {}).get("password", "")
    if puzzle.password_matches(password):
        session["terms_unlocked"] = True
        return jsonify({
            "ok": True,
            "hint": "Stage 1 cleared. Compare source provenance, cycle age, and signature scope across the archive to request evidence clearance.",
        })
    return jsonify({"ok": False, "hint": "No authorization pair matched."}), 401


@app.route("/api/evidence-puzzle", methods=["POST"])
def evidence_puzzle():
    if not session.get("terms_unlocked"):
        return jsonify({"ok": False, "reason": "authorization_required"}), 403
    answers = request.json or {}
    submitted = (
        str(answers.get("origins", "")).strip().lower(),
        str(answers.get("mirror_status", "")).strip().lower(),
        str(answers.get("signature_scope", "")).strip().lower(),
    )
    if submitted != ("1", "expired", "test harness"):
        return jsonify({
            "ok": False,
            "hint": "Clearance denied. Reconcile the independent-source count, archive-cycle age, and signature authority.",
        }), 401
    session["evidence_unlocked"] = True
    return jsonify({
        "ok": True,
        "hint": "Stage 2 cleared. Assemble the final flag from the active cycle and the distributed seal-method clues.",
    })


@app.route("/api/reward/claim", methods=["POST"])
def reward_claim():
    conn = get_db()
    completion = conn.execute(
        "SELECT * FROM completions WHERE session_id = ?", (session["sid"],)
    ).fetchone()
    if not completion:
        conn.close()
        return jsonify({"ok": False, "reason": "not_completed"}), 403
    if not completion["certificate_id"]:
        conn.close()
        return jsonify({"ok": False, "reason": "certificate_required"}), 400
    try:
        conn.execute(
            "INSERT INTO reward_claims (completion_reference, claimed_at) VALUES (?, ?)",
            (completion["completion_reference"], datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
        claimed = True
    except sqlite3.IntegrityError:
        claimed = False
    conn.close()
    return jsonify({"ok": True, "duplicate": not claimed})


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


@app.route("/organizer", methods=["GET", "POST"])
def organizer():
    if request.method == "POST":
        password = request.form.get("password", "")
        configured = app.config["ORGANIZER_PASSWORD_HASH"]
        if not configured:
            return render_template("organizer.html", login_error="Organizer access is not configured.", authenticated=False)
        if check_password_hash(configured, password):
            session["organizer"] = True
        else:
            return render_template("organizer.html", login_error="Invalid credentials.", authenticated=False)
    if not session.get("organizer"):
        return render_template("organizer.html", authenticated=False)
    csrf_token = session.setdefault("organizer_csrf", secrets.token_urlsafe(32))
    conn = get_db()
    stats = {
        "visitors": conn.execute(
            "SELECT COUNT(DISTINCT session_id) FROM page_views"
        ).fetchone()[0],
        "page_views": conn.execute("SELECT COUNT(*) FROM page_views").fetchone()[0],
        "flag_submitters": conn.execute(
            "SELECT COUNT(DISTINCT session_id) FROM submissions"
        ).fetchone()[0],
        "submissions": conn.execute("SELECT COUNT(*) FROM submissions").fetchone()[0],
        "completions": conn.execute("SELECT COUNT(*) FROM completions").fetchone()[0],
        "invalid": conn.execute("SELECT COUNT(*) FROM submissions WHERE valid = 0").fetchone()[0],
        "certificates": conn.execute("SELECT COUNT(*) FROM completions WHERE certificate_id IS NOT NULL").fetchone()[0],
        "pending_claims": conn.execute("SELECT COUNT(*) FROM reward_claims WHERE status = 'pending'").fetchone()[0],
        "approved_claims": conn.execute("SELECT COUNT(*) FROM reward_claims WHERE status = 'approved'").fetchone()[0],
    }
    page_activity = [
        {
            "page": PAGE_VIEW_LABELS[row["page"]],
            "views": row["views"],
            "visitors": row["visitors"],
        }
        for row in conn.execute(
            "SELECT page, COUNT(*) AS views, COUNT(DISTINCT session_id) AS visitors "
            "FROM page_views GROUP BY page ORDER BY views DESC, page"
        ).fetchall()
    ]
    visitor_activity = [
        {
            "visitor_id": hashlib.sha256(row["id"].encode()).hexdigest()[:16].upper(),
            "first_seen": row["created_at"],
            "last_seen": row["last_seen"],
            "page_views": row["page_views"],
            "flag_attempts": row["flag_attempts"],
            "rejected_attempts": row["rejected_attempts"],
            "completed": bool(row["completed"]),
        }
        for row in conn.execute(
            """
            SELECT s.id, s.created_at,
                MAX(
                    s.created_at,
                    COALESCE((SELECT MAX(viewed_at) FROM page_views WHERE session_id = s.id), s.created_at),
                    COALESCE((SELECT MAX(submitted_at) FROM submissions WHERE session_id = s.id), s.created_at)
                ) AS last_seen,
                (SELECT COUNT(*) FROM page_views WHERE session_id = s.id) AS page_views,
                (SELECT COUNT(*) FROM submissions WHERE session_id = s.id) AS flag_attempts,
                (SELECT COUNT(*) FROM submissions WHERE session_id = s.id AND valid = 0) AS rejected_attempts,
                EXISTS(SELECT 1 FROM completions WHERE session_id = s.id) AS completed
            FROM sessions AS s
            WHERE EXISTS(SELECT 1 FROM page_views WHERE session_id = s.id)
                OR EXISTS(SELECT 1 FROM submissions WHERE session_id = s.id)
            ORDER BY last_seen DESC
            LIMIT 100
            """
        ).fetchall()
    ]
    completions = [dict(row) for row in conn.execute("SELECT completion_reference, participant_name, completed_at, certificate_id FROM completions ORDER BY id DESC").fetchall()]
    facilitator_reviews = [dict(row) for row in conn.execute(
        "SELECT review_code, status, requested_at, approved_at FROM facilitator_reviews ORDER BY id DESC"
    ).fetchall()]
    conn.close()
    return render_template(
        "organizer.html",
        authenticated=True,
        stats=stats,
        page_activity=page_activity,
        visitor_activity=visitor_activity,
        completions=completions,
        facilitator_reviews=facilitator_reviews,
        csrf_token=csrf_token,
    )


@app.route("/organizer/reviews/<review_code>/approve", methods=["POST"])
def approve_facilitator_review(review_code):
    if not session.get("organizer"):
        abort(403)
    submitted_token = request.form.get("csrf_token", "")
    if not secrets.compare_digest(submitted_token, session.get("organizer_csrf", "")):
        abort(403)
    if not app.config["HUMAN_CHECKPOINT_ENABLED"]:
        abort(404)
    conn = get_db()
    result = conn.execute(
        "UPDATE facilitator_reviews SET status = 'approved', approved_at = ? "
        "WHERE review_code = ? AND status = 'pending'",
        (datetime.now(timezone.utc).isoformat(), review_code.upper()),
    )
    if result.rowcount != 1:
        conn.close()
        abort(404)
    conn.execute(
        "INSERT INTO organizer_actions (action, created_at) VALUES (?, ?)",
        (f"facilitator_review_approved:{review_code.upper()}", datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()
    conn.close()
    return redirect(url_for("organizer"))


@app.route("/organizer/logout")
def organizer_logout():
    session.pop("organizer", None)
    return redirect(url_for("organizer"))


init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=os.environ.get("FLASK_DEBUG") == "1")
