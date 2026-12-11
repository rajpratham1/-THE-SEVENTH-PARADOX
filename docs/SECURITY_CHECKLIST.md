# Security Checklist

- Keep `SECRET_KEY` and organizer password hash private.
- Never commit `.env` or SQLite database files.
- Use HTTPS in production.
- Configure secure cookies and bind the organizer password hash to a strong password.
- The verifier rechecks the current cycle and applies short boundary grace.
- Submission rate limiting is applied in memory; use an external limiter for multiple application workers.
- Private documentation is not mapped to a Flask route.
- Reward claims are one row per completion reference.
- Certificate IDs are derived from server completion references and verified by a database lookup.
- Collect only a preferred certificate name and completion metadata.
