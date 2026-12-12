# The Seventh Paradox — Organizer Solution

> **Spoilers:** This file contains the intended answers. Keep it private and do not give it to players.

## Overview

The challenge has three online stages:

1. Reconstruct the authorization phrase from independent clues.
2. Resolve three disputed records by checking provenance, cycle age, and authority.
3. Derive the active cycle's flag and submit it for server verification.

The gates are evidence sources, not thirteen independent flags. Many candidate flags are intentional decoys.

## Stage 1: Authorization phrase

The homepage gives the order: **identity → archivist's number in words → lockdown year**.

1. **Identity:** The terminal's `mirror` command returns the Base64 text `RU5BVg==`. Decode it to `ENAV`, then reverse the field to get `VANE`. Gate 5 independently presents the reversed identity fields as `ENAV SAILE`.
2. **Number:** Gate 7 gives the Roman numeral `VII`, which is **SEVEN**. The requested representation is a word, not `VII` or `7`.
3. **Year:** The service worker writes a Base64 fragment into Cache Storage. Decode `NzkwMg==` to `7902`, then reverse the digits to get **2097**.

Putting those values in the homepage's order gives:

```text
VANE-SEVEN-2097
```

Entering this phrase at the archive clause clears Stage 1. The configured `FINAL_PUZZLE_PASSWORD` must match this phrase for the intended puzzle to work.

## Stage 2: Evidence clearance

The archive's disputed records ask for one answer from each evidence category:

| Question | Answer | Reason |
|---|---|---|
| Independent origins behind the North authorization | `1` | All six North copies cite the same source, `N-01`; duplicate rows are not independent evidence. |
| Mirror addendum cycle status | `expired` | Its 03:21 timestamp belongs to the previous cycle. |
| Verified signature scope | `TEST HARNESS` | A valid signature authenticates the document, but this signature does not grant production authority. |

Submit those three values to clear Stage 2.

## Stage 3: Cycle-bound flag

The final flag is generated from server-controlled evidence; there is no fixed final flag to copy from the repository. Read the current `cycle_id`, `glyph`, `witness`, and `sequence` from the active cycle endpoint or verification page.

Build this exact pipe-delimited string:

```text
VANE-SEVEN-2097|<cycle_id>|<glyph>|<witness>|<sequence>
```

Then:

1. Compute the SHA-256 digest of the UTF-8 bytes of that string.
2. Keep the first 20 hexadecimal characters and uppercase them.
3. Wrap the result as `BILLORAX{<20_HEX_CHARACTERS>}`.

The server verifies the submitted value. Evidence rotates every 420 seconds, so calculate from the current cycle. The verifier briefly accepts the previous cycle's answer immediately after a cycle rollover; stale answers are rejected.

## Gate-by-gate evidence

1. **The Broken Cipher:** A one-way hash cannot be reversed; only a prefix is retained.
2. **The Forgotten Identity:** Establishes the archivist's role and that the surname field is damaged.
3. **The Silent Terminal:** Shows a cycle-dependent fragment; Base64 is an encoding, not encryption.
4. **The Phantom Archive:** Shows why copied North records do not constitute independent origins.
5. **The Mirror Protocol:** Reverses the identity fields to recover `VANE`.
6. **The False Witness:** Separates signature authenticity from production authority.
7. **The Seventh Seal:** Converts `VII` to the word `SEVEN`.
8. **The Black Ledger:** Supplies field order and the pipe delimiter.
9. **The Missing Timestamp:** Exposes the previous-cycle 03:21 record.
10. **The Hollow Signature:** Specifies SHA-256, the first 20 hexadecimal characters, and uppercase output.
11. **The Echo Chamber:** Repeats the warning that opening every door is not the goal.
12. **The Last Transmission:** Confirms the three independent evidence classes: identity, rank, and year.
13. **The Observer's Error:** Supplies the `BILLORAX{...}` wrapper.

## Common false trails

- North authorization counts six copies of one source, not six origins.
- The Mirror addendum is from an expired cycle.
- A valid signature scoped to `TEST HARNESS` is not production authorization.
- Gate-specific candidate strings and other plausible candidates are decoys.
- The final flag changes with the active cycle; do not publish or reuse an old one.

## Organizer notes

- The puzzle password and secret key are configuration values; do not commit real deployment secrets.
- The optional in-person facilitator checkpoint is separate from the online puzzle and is disabled by default.
- The challenge is designed for a fictional archive. It does not technically prove a participant is human or prevent use of AI.
