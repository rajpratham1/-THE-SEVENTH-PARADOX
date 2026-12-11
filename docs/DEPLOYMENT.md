# Deployment

1. Create a Python virtual environment.
2. Install `requirements.txt`.
3. Set a stable, high-entropy `SECRET_KEY`.
4. Set `ORGANIZER_PASSWORD_HASH` using Werkzeug scrypt or pbkdf2.
5. Set `DATABASE_PATH` to a persistent local location outside the static directory.
6. Initialize automatically with `init_db()` on first application start.
7. Run under a production WSGI server behind HTTPS.
8. Restrict write access to the SQLite directory and backup the database regularly.

## Vercel deployment

A Vercel adapter and `vercel.json` are included. Set `SECRET_KEY`, `ORGANIZER_PASSWORD_HASH` and `CHALLENGE_ENABLED` as Vercel environment variables.

Vercel serverless functions are stateless. The adapter points SQLite at `/tmp`, but `/tmp` is not durable and is isolated between cold starts and instances. Completions, certificates and reward claims can therefore be lost or appear inconsistent in a Vercel deployment. A Vercel demo can demonstrate the UI and puzzle, but production-ready persistence requires a persistent SQLite volume or external database rather than `/tmp`.
