# Review PR #7: CV-Upload mit Vorschlägen (FR-19, FR-20, FR-22)

- **PR:** [Luggias/AIP-Sankt-Ready#7](https://github.com/Luggias/AIP-Sankt-Ready/pull/7), Branch `cs2/cv-upload`, Basis `main`
- **Autor:** Lukas (CS 2)
- **Datum:** 23.11.2026 (geöffnet) bis 25.11.2026 (Freigabe)
- **Reviewer:** Thierry (CS 1): automatische Review mit Claude Code (`/code-review`, Stufe medium, von Thierry gelesen),
  bei der zweiten Runde Stufe low. Lukas zusätzlich mit eigenem `/code-review` vor der zweiten Runde.
- **Ablauf:**
  1. Review von CS 1 auf `8e28739`: 2 Punkte vor dem Merge, 3 kleine.
  2. Umsetzung `a07f21b`; NFR-5 in Session 2 entschieden: Bedrock in der EU (`f1b5898`).
  3. Erster echter Test mit Bedrock, eigenes `/code-review`, Bitte um erneute Review.
  4. Zweite automatische Review von CS 1 (1 Fund), Umsetzung `27340dd`, Freigabe.

## Erste Review von CS 1 (23.11.2026)

| # | Schwere | Befund | Lösung |
|---|---|---|---|
| T1 | vor dem Merge | Kosten pro Upload nicht begrenzt: 5 MB können Hunderte Seiten sein; mit dem Tagesdeckel von 500 Aufrufen Hunderte Franken. | Tokens vorher gratis zählen, über 25 000 Tokens 413; Tagesdeckel 200 (im Speicher, nach einem Neustart bei null, siehe #19 T1). `a07f21b` |
| T2 | vor dem Merge | NFR-5: Der CV geht an die Claude API, die keine EU-Region anbietet. | Gruppenentscheid in Session 2: Claude über Amazon Bedrock in der EU (ADR-0005), die App startet nur mit `eu.`-Profil und EU-Region. `f1b5898` |
| T3 | klein | Abgelehnte Uploads (kein PDF, kein Key) zählen gegen kein Limit. | Neues Limit `cv_requests_by_ip` (30/h) vor dem Lesen. `a07f21b` |
| T4 | klein | Während des Lesens kein Ausweg, obwohl FR-19 Überspringen erlaubt. | «Fill in myself» bleibt aktiv und bricht per `AbortController` ab. `a07f21b` |
| T5 | klein | Einmal mit echtem Key prüfen. | Echter Test mit erfundenem CV über Bedrock: 4,7 s, alle Felder richtig, etwa 1,2 Rappen. `24c3a85` |

Dazu eigene Fixes: eine unlesbare Antwort des Modells gibt «unavailable» statt 500 (`9f41071`, eigenes
`/code-review`), Tageslimit pro IP (`f29be64`).

## Zweite Review von CS 1 (25.11.2026)

| # | Befund | Lösung |
|---|---|---|
| T6 | Die drei `try_hit` sind mit `and` verkettet: Lehnt ein späteres Limit ab, haben die früheren schon gezählt. | `_count_model_call` zählt bei allen drei oder keinem, `RateLimiter.undo`, zwei Tests. `27340dd` |

## Ergebnis

Freigegeben von Thierry (CS 1) am 25.11.2026 («lgtm»), gemergt am selben Tag.
