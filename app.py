import os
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

puzzle = PuzzleService(app.config["SECRET_KEY"])
verifier = VerificationService(app.config["DATABASE"], puzzle)
attempt_windows = {}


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


@app.context_processor
def global_template_context():
    return {
        "challenge_enabled": app.config["CHALLENGE_ENABLED"],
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
    ("the-forgotten-identity", "The Forgotten Identity", "identity", "ELIAS VANE", "Identity bureau"),
    ("the-silent-terminal", "The Silent Terminal", "terminal", "KzAwNw==", "Terminal 7"),
    ("the-phantom-archive", "The Phantom Archive", "archive", "NORTH / 2097", "Ghost index"),
    ("the-mirror-protocol", "The Mirror Protocol", "mirror", "EVANE SILEA", "Mirror lattice"),
    ("the-false-witness", "The False Witness", "witness", "CONTRADICTION", "Witness chamber"),
    ("the-seventh-seal", "The Seventh Seal", "seal", "SEVEN", "Seal vault"),
    ("the-black-ledger", "The Black Ledger", "ledger", "3-7-13", "Black ledger"),
    ("the-missing-timestamp", "The Missing Timestamp", "timestamp", "2097-07-13", "Chronology desk"),
    ("the-hollow-signature", "The Hollow Signature", "signature", "VANE", "Signature lab"),
    ("the-echo-chamber", "The Echo Chamber", "echo", "THE DOOR REMAINS", "Echo chamber"),
    ("the-last-transmission", "The Last Transmission", "transmission", "2097", "Transmission array"),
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
        "help": "Commands: status, archive, vane, doors, cycle",
        "status": "PARADOX ENGINE // LOCKDOWN // RECORDS: 13 // TRUE RECORD: UNRESOLVED",
        "archive": "Thirteen gates loaded. Twelve records claim authorization.",
        "vane": "Identity fragment: ELIAS VANE // Role: SEVENTH ARCHIVIST // Year: 2097",
        "doors": "Vane: The greatest mistake was believing a door must be opened simply because it exists.",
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
        ("A7-001", "The Seventh Archivist", "Elias Vane supervised seven of thirteen archive seals."),
        ("A7-074", "Door Protocol", "The final authorization does not require opening a door."),
        ("A7-209", "Year of Lockdown", "AETHER-7 entered permanent lockdown in 2097."),
        ("A7-313", "False Witness Memo", "Some signatures are authentic and still describe a decoy."),
        ("A7-404", "Observer's Record", "A complete answer may require one witness to be ignored."),
    ]
    return jsonify([
        {"id": record_id, "title": title, "preview": preview}
        for record_id, title, preview in records
        if not query or query in (title + " " + preview).lower()
    ])


@app.route("/verify")
def verify_page():
    return render_template("verify.html", cycle=puzzle.cycle())


@app.route("/api/cycle")
def cycle_api():
    return jsonify(puzzle.cycle())


@app.route("/api/verify", methods=["POST"])
def verify_api():
    if not app.config["CHALLENGE_ENABLED"]:
        return jsonify({"ok": False, "reason": "disabled"}), 403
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
    if completion["certificate_id"]:
        certificate_id = completion["certificate_id"]
    else:
        certificate_id = make_certificate_id(completion["completion_reference"])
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
        return jsonify({
            "ok": True,
            "hint": "Authorization accepted. Join VANE-SEVEN-2097, the cycle ID, glyph, witness and sequence with |; SHA-256 the joined text, uppercase the first 20 hex characters, and wrap it as BILLORAX{...}. Read /api/cycle for current evidence."
        })
    return jsonify({"ok": False, "hint": "No authorization pair matched."}), 401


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
    conn = get_db()
    stats = {
        "sessions": conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],
        "submissions": conn.execute("SELECT COUNT(*) FROM submissions").fetchone()[0],
        "completions": conn.execute("SELECT COUNT(*) FROM completions").fetchone()[0],
        "invalid": conn.execute("SELECT COUNT(*) FROM submissions WHERE valid = 0").fetchone()[0],
        "certificates": conn.execute("SELECT COUNT(*) FROM completions WHERE certificate_id IS NOT NULL").fetchone()[0],
        "pending_claims": conn.execute("SELECT COUNT(*) FROM reward_claims WHERE status = 'pending'").fetchone()[0],
        "approved_claims": conn.execute("SELECT COUNT(*) FROM reward_claims WHERE status = 'approved'").fetchone()[0],
    }
    completions = [dict(row) for row in conn.execute("SELECT completion_reference, participant_name, completed_at, certificate_id FROM completions ORDER BY id DESC").fetchall()]
    conn.close()
    return render_template("organizer.html", authenticated=True, stats=stats, completions=completions)


@app.route("/organizer/logout")
def organizer_logout():
    session.pop("organizer", None)
    return redirect(url_for("organizer"))


init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=os.environ.get("FLASK_DEBUG") == "1")
