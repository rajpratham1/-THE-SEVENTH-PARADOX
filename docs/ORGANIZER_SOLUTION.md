# Organizer Solution

## Intended storyline
Vane's warning teaches that authenticity does not prove truth and that a door is not an obligation. The genuine relationship is Elias Vane, position seven, and lockdown year 2097.

## Gate solutions
1. Broken Cipher: a deliberately partial Caesar substitution hints at transformation.
2. Forgotten Identity: Elias Vane is identified.
3. Silent Terminal: `VANE-<glyph>` is evidence for the current cycle.
4. Phantom Archive: witness counts are not authority.
5. Mirror Protocol: reversed text is not itself a key.
6. False Witness: genuine signatures can support contradictory claims.
7. Seventh Seal: identifies the seventh position.
8. Black Ledger: position and sequence matter.
9. Missing Timestamp: clocks establish a seven-minute cycle.
10. Hollow Signature: authentication proves origin, not claim truth.
11. Echo Chamber: repeats Vane's warning.
12. Last Transmission: reverse units gives 2097 / VANE / SEVEN.
13. Observer's Error: copied facts explain less than relationships.

## Password
The story supplies Elias Vane and 2097. The terminal supplies VANE, and the Last Transmission supplies SEVEN. The relationship is:

`VANE-SEVEN-2097`

Open the Terms and Conditions archive clause and authenticate. The returned hint gives the exact public derivation.

## Genuine flag derivation
Read `/api/cycle` for `cycle_id`, `evidence.glyph`, `evidence.witness`, and `evidence.sequence`. Join in this order with `|`:

`VANE-SEVEN-2097|<cycle_id>|<glyph>|<witness>|<sequence>`

Compute SHA-256, uppercase, take the first 20 hexadecimal characters, and format:

`BILLORAX{<20 uppercase hex characters>}`

The server accepts the same current cycle flag and the immediately previous cycle for 12 seconds around a boundary.

## Example
If a cycle contains `A7-ABC123`, glyph `GHIJKLM`, witness `NORTH`, and sequence `1-2-3-4-5-6-7`, the player hashes the exact pipe-separated text and uses the first 20 hex characters. The organizer should generate examples dynamically with `/api/cycle`, not publish a fixed genuine flag.

## Decoys
The thirteen gate-specific names are intentionally decoys. All have clear gate-shaped placeholders and are rejected by `VerificationService`.

## Mistakes
- Assuming a valid signature proves the claim.
- Counting witnesses instead of interpreting relationships.
- Searching for a hardcoded flag.
- Treating the active year or number alone as complete authorization.
