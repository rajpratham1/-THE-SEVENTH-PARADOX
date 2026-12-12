import hashlib
import os
import secrets
import sqlite3
from pathlib import Path

from flask import Flask, redirect, render_template_string, request, session, url_for
from werkzeug.security import check_password_hash


DATABASE_PATH = Path(
    os.environ.get(
        "DATABASE_PATH",
        Path(__file__).resolve().parent / "instance" / "seventh_paradox.sqlite3",
    )
).resolve()
PASSWORD_HASH = os.environ.get("LOCAL_DASHBOARD_PASSWORD_HASH")

app = Flask(__name__)
app.secret_key = os.environ.get("LOCAL_DASHBOARD_SECRET_KEY") or secrets.token_hex(32)

TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  {% if authenticated %}<meta http-equiv="refresh" content="20">{% endif %}
  <title>Private Visitor Activity</title>
  <style>
    :root{color-scheme:dark;--bg:#050810;--panel:#0b1020;--ink:#edf4ef;--muted:#91a09a;--green:#63e6b5;--line:rgba(125,167,255,.16)}
    *{box-sizing:border-box}body{margin:0;background:radial-gradient(circle at 80% 10%,#10203a 0,transparent 24rem),var(--bg);color:var(--ink);font:15px/1.5 "Segoe UI",Arial,sans-serif}
    main{max-width:1180px;margin:0 auto;padding:40px 24px 70px}header{margin-bottom:28px}h1{font-size:clamp(32px,6vw,58px);margin:8px 0}.eyebrow{font:700 11px monospace;letter-spacing:.18em;color:var(--green)}p,.muted{color:var(--muted)}
    .panel,.stats article{background:rgba(11,16,32,.92);border:1px solid var(--line);padding:22px;border-radius:4px}.login{max-width:480px;margin:12vh auto}.login form{display:grid;gap:14px}
    label{font-weight:600}input{width:100%;padding:13px;border:1px solid var(--line);background:#080d18;color:var(--ink);font:16px monospace}button{padding:13px 18px;border:0;background:var(--green);color:#06110d;font-weight:800;letter-spacing:.08em;text-transform:uppercase;cursor:pointer}
    .error{color:#ff8792}.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:22px 0}.stats span{display:block;color:var(--muted);font-size:13px}.stats strong{font:700 30px monospace;color:var(--green)}
    .table-wrap{overflow:auto}.table{width:100%;border-collapse:collapse;min-width:760px;background:rgba(11,16,32,.8)}th,td{text-align:left;padding:13px 12px;border-bottom:1px solid var(--line);vertical-align:top}th{font:700 11px monospace;color:var(--green);text-transform:uppercase}td{font-size:13px}.badge{font:700 11px monospace;color:var(--green)}
    .note{font-size:13px;margin:12px 0 24px}.logout{display:inline-block;margin-top:24px;color:var(--green);font:700 12px monospace;text-decoration:none}
    @media(max-width:600px){main{padding:28px 14px}.panel{padding:16px}}
  </style>
</head>
<body>
<main>
{% if not authenticated %}
  <section class="panel login">
    <p class="eyebrow">LOCAL ONLY // ORGANIZER</p>
    <h1>Visitor activity</h1>
    <p>This dashboard is bound to this computer and reads the site's local activity database.</p>
    {% if error %}<p class="error">Incorrect code.</p>{% endif %}
    <form method="post">
      <label for="code">Organizer code</label>
      <input id="code" name="code" type="password" inputmode="numeric" autocomplete="current-password" required>
      <button type="submit">Unlock dashboard</button>
    </form>
  </section>
{% else %}
  <header>
    <p class="eyebrow">PRIVATE // LOCAL VISITOR ACTIVITY</p>
    <h1>Challenge activity</h1>
    <p>Data refreshes every 20 seconds. IDs are anonymous browser sessions, not verified people.</p>
  </header>
  <section class="stats">
    <article><span>Visitor sessions</span><strong>{{ stats.visitors }}</strong></article>
    <article><span>Sessions that tried a flag</span><strong>{{ stats.flag_submitters }}</strong></article>
    <article><span>Total flag attempts</span><strong>{{ stats.submissions }}</strong></article>
    <article><span>Rejected attempts</span><strong>{{ stats.invalid }}</strong></article>
    <article><span>Successful completions</span><strong>{{ stats.completions }}</strong></article>
  </section>
  <p class="note">Page-by-page history is not available from the currently running site version. This view shows recorded visitor sessions and flag submissions.</p>
  <section class="table-wrap">
    <table class="table">
      <thead><tr><th>Visitor ID</th><th>First visit (UTC)</th><th>Last recorded activity (UTC)</th><th>Flag attempts</th><th>Rejected</th><th>Result</th></tr></thead>
      <tbody>
      {% for visitor in visitors %}
        <tr>
          <td class="badge">{{ visitor.visitor_id }}</td>
          <td>{{ visitor.first_seen[:19].replace('T', ' ') }}</td>
          <td>{{ visitor.last_seen[:19].replace('T', ' ') }}</td>
          <td>{{ visitor.attempts }}</td>
          <td>{{ visitor.rejected }}</td>
          <td>{{ 'Completed' if visitor.completed else 'In progress' }}</td>
        </tr>
      {% else %}
        <tr><td colspan="6">No visitor sessions recorded yet.</td></tr>
      {% endfor %}
      </tbody>
    </table>
  </section>
  <p class="note">Showing the latest 100 sessions. No names or IP addresses are displayed.</p>
  <a class="logout" href="{{ url_for('logout') }}">LOCK DASHBOARD</a>
{% endif %}
</main>
</body>
</html>
"""


def get_db():
    if not DATABASE_PATH.is_file():
        raise RuntimeError(f"Activity database not found: {DATABASE_PATH}")
    uri = f"file:{DATABASE_PATH.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


@app.route("/", methods=["GET", "POST"])
def dashboard():
    if not PASSWORD_HASH:
        raise RuntimeError("Set LOCAL_DASHBOARD_PASSWORD_HASH before starting the local dashboard")
    error = False
    if request.method == "POST":
        if check_password_hash(PASSWORD_HASH, request.form.get("code", "")):
            session["authenticated"] = True
            return redirect(url_for("dashboard"))
        error = True

    if not session.get("authenticated"):
        return render_template_string(TEMPLATE, authenticated=False, error=error)

    conn = get_db()
    try:
        stats = {
            "visitors": conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],
            "flag_submitters": conn.execute(
                "SELECT COUNT(DISTINCT session_id) FROM submissions"
            ).fetchone()[0],
            "submissions": conn.execute("SELECT COUNT(*) FROM submissions").fetchone()[0],
            "invalid": conn.execute(
                "SELECT COUNT(*) FROM submissions WHERE valid = 0"
            ).fetchone()[0],
            "completions": conn.execute("SELECT COUNT(*) FROM completions").fetchone()[0],
        }
        rows = conn.execute(
            """
            SELECT s.id, s.created_at,
                COALESCE(
                    (SELECT MAX(submitted_at) FROM submissions WHERE session_id = s.id),
                    s.created_at
                ) AS last_seen,
                (SELECT COUNT(*) FROM submissions WHERE session_id = s.id) AS attempts,
                (SELECT COUNT(*) FROM submissions WHERE session_id = s.id AND valid = 0) AS rejected,
                EXISTS(SELECT 1 FROM completions WHERE session_id = s.id) AS completed
            FROM sessions AS s
            ORDER BY last_seen DESC
            LIMIT 100
            """
        ).fetchall()
        visitors = [
            {
                "visitor_id": hashlib.sha256(row["id"].encode()).hexdigest()[:16].upper(),
                "first_seen": row["created_at"],
                "last_seen": row["last_seen"],
                "attempts": row["attempts"],
                "rejected": row["rejected"],
                "completed": bool(row["completed"]),
            }
            for row in rows
        ]
    finally:
        conn.close()
    return render_template_string(TEMPLATE, authenticated=True, stats=stats, visitors=visitors)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("dashboard"))


if __name__ == "__main__":
    if not PASSWORD_HASH:
        raise RuntimeError("Set LOCAL_DASHBOARD_PASSWORD_HASH before starting the local dashboard")
    from waitress import serve

    serve(app, host="127.0.0.1", port=5050)
