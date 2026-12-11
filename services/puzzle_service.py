import base64
import hashlib
import hmac
import secrets
import time

CYCLE_SECONDS = 420
TERMS_PASSWORD = "VANE-SEVEN-2097"


class PuzzleService:
    def __init__(self, secret):
        self.secret = secret.encode() if isinstance(secret, str) else secret

    def now(self):
        return int(time.time())

    def cycle(self, now=None):
        now = self.now() if now is None else int(now)
        start = (now // CYCLE_SECONDS) * CYCLE_SECONDS
        remaining = CYCLE_SECONDS - (now - start)
        cycle_id = hmac.new(self.secret, str(start).encode(), hashlib.sha256).hexdigest()[:16].upper()
        seed = hmac.new(self.secret, f"{cycle_id}:evidence".encode(), hashlib.sha256).digest()
        rng = secrets.SystemRandom()
        # Use the HMAC-derived seed as deterministic evidence while preserving server authority.
        glyph = "".join(chr(65 + (b % 26)) for b in seed[:7])
        witness = ["NORTH", "WEST", "SILENCE", "MIRROR"][int.from_bytes(seed[8:10], "big") % 4]
        sequence = "-".join(str((b % 9) + 1) for b in seed[10:17])
        return {
            "cycle_id": f"A7-{cycle_id}",
            "start": start,
            "expires_at": start + CYCLE_SECONDS,
            "remaining": remaining,
            "evidence": {
                "glyph": glyph,
                "witness": witness,
                "sequence": sequence,
                "terminal_fragment": base64.b64encode(("VANE-" + glyph[:3]).encode()).decode(),
                "note": "The fragment is evidence, not an authorization key.",
            },
        }

    def genuine_flag(self, session_id, now=None):
        cycle = self.cycle(now)
        evidence = cycle["evidence"]
        payload = "|".join([
            TERMS_PASSWORD,
            cycle["cycle_id"],
            evidence["glyph"],
            evidence["witness"],
            evidence["sequence"],
        ])
        value = hashlib.sha256(payload.encode()).hexdigest()[:20].upper()
        return f"BILLORAX{{{value}}}", cycle

    def password_matches(self, submitted):
        return hmac.compare_digest((submitted or "").strip().upper(), TERMS_PASSWORD)
