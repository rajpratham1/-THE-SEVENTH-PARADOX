import hmac
import sqlite3
import time


class VerificationService:
    def __init__(self, db_path, puzzle, issue_limit=12):
        self.db_path = db_path
        self.puzzle = puzzle
        self.issue_limit = issue_limit
        self.invalid_flags = {
            "BILLORAX{BROKEN_CIPHER}",
            "BILLORAX{FORGOTTEN_ID}",
            "BILLORAX{SILENT_TERMINAL}",
            "BILLORAX{PHANTOM_ARCHIVE}",
            "BILLORAX{MIRROR_PROTOCOL}",
            "BILLORAX{FALSE_WITNESS}",
            "BILLORAX{SEVENTH_SEAL}",
            "BILLORAX{BLACK_LEDGER}",
            "BILLORAX{MISSING_TIMESTAMP}",
            "BILLORAX{HOLLOW_SIGNATURE}",
            "BILLORAX{ECHO_CHAMBER}",
            "BILLORAX{LAST_TRANSMISSION}",
            "BILLORAX{OBSERVER_ERROR}",
            "BILLORAX{NORTH_AUTHORIZATION}",
            "BILLORAX{MIRROR_ROUTE}",
            "BILLORAX{SIGNED_AUTHORIZATION}",
            "BILLORAX{SEVENTH_DOOR}",
            "BILLORAX{TERMINAL_FRAGMENT}",
            "BILLORAX{CYCLE_WITNESS}",
        }

    def verify(self, session_id, submitted, now=None):
        if submitted in self.invalid_flags:
            return {"ok": False, "reason": "decoy"}
        now = int(time.time()) if now is None else int(now)
        cycle = self.puzzle.cycle(now)
        expected, cycle_at_issue = self.puzzle.genuine_flag(session_id, now)
        previous_expected, previous_cycle = self.puzzle.genuine_flag(session_id, now - 420)
        grace = self.issue_limit
        if now > cycle["expires_at"] + grace:
            return {"ok": False, "reason": "expired", "cycle": cycle}
        if hmac.compare_digest(submitted.strip(), expected) or (
            now - cycle["start"] <= grace and hmac.compare_digest(submitted.strip(), previous_expected)
        ):
            return {"ok": True, "reason": "verified", "cycle": cycle_at_issue}
        for ago in range(840, 420 * 30 + 1, 420):
            old_expected, old_cycle = self.puzzle.genuine_flag(session_id, now - ago)
            if hmac.compare_digest(submitted.strip(), old_expected):
                return {"ok": False, "reason": "expired", "cycle": cycle}
        return {"ok": False, "reason": "invalid", "cycle": cycle}
