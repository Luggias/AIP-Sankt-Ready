# CV-Upload: welche Felder automatisch gefüllt werden (Übergabe an CS 2)

Stand: 22.11.2026 · Betrifft FR-19 bis FR-22 · Onboarding-Gerüst von CS 1 (Paket B), CV-Upload von CS 2

Das Onboarding ist fertig, nur der erste Schritt «Start with your CV» ist ein Platzhalter
(`frontend/src/pages/onboarding.tsx`, Schritt 0). Kommt der CV-Upload, soll er **alle Felder
unten** als Vorschläge vorbelegen. Die Person bestätigt oder ändert jeden Wert in den folgenden
Schritten (FR-21). Felder, die der CV nicht hergibt, bleiben leer (FR-22).

## Wie das Ergebnis ins Formular kommt

Der Upload liefert ein Objekt im Format `ProfileDraft` (`frontend/src/lib/auth.ts`) bzw.
`_ProfileFields` (`app/schemas.py`). Im Onboarding reicht dann:

```ts
setProfile((current) => ({ ...current, ...suggestions }))
```

Danach geht es zu Schritt 1. Gespeichert wird erst nach der Bestätigung in Schritt 5 (FR-21).

**Auf der Profilseite** (Paket P, PR #18) läuft FR-21 anders: Die Werte aus dem CV erscheinen als Liste der
Änderungen gegenüber dem gespeicherten Profil, leere Werte fallen weg, und jede Änderung lässt sich einzeln
abwählen. Übernommen wird ins Formular, gespeichert erst mit «Save changes».

## Felder und erwartetes Format

| Feld | Format | Woher im CV | Hinweise |
|---|---|---|---|
| `name` | Vor- und Nachname, mindestens zwei Wörter | Kopfzeile | Der Server lehnt ein einzelnes Wort ab. |
| `programme` | Label aus `GET /api/programmes` oder Freitext (#120); der CV-Schritt schlägt nur Labels der HSG vor, z. B. `Master in Banking and Finance (MBF)` | Ausbildung, aktuelles HSG-Studium | Das LLM soll auf die Liste der HSG (`HSG_LABELS`) abbilden (Name, Abkürzung oder Alias); passt nichts sicher, leer lassen. |
| `level` | `bachelor`, `master`, `phd`, `other` | folgt aus `programme` | Seit #120 Pflicht. Der Server leitet die Stufe aus dem Label ab; nur bei Freitext zählt die Angabe der Person. |
| `semester` | Zahl 1–20 | Studienbeginn bis heute | Das Modell liest den Beginn (`YYYY-MM`); der Code zählt in HSG-Semestern (Herbst: August bis Januar, Frühjahr: Februar bis Juli; ein Beginn im Januar zählt als Frühjahr; beim Bachelor inklusive Assessmentjahr). Erkennt der Code keinen Beginn, übernimmt er eine im CV genannte Semesterzahl; gibt es beides, hat der Beginn Vorrang. Urlaub und Austausch kennt er nicht, die Person korrigiert. |
| `languages` | ISO-639-1-Codes, z. B. `["de", "en", "pt"]` | Sprachkenntnisse | Nur Sprachen, in denen ein Interview möglich ist (fliessend oder Muttersprache). |
| `internship_firms` | Liste von Firmennamen | Berufserfahrung, nur Praktika | **Daraus berechnet der Server die Tiers (FR-3b).** Die Tier-Zahlen nicht selbst schicken, der Server lehnt sie ab. Unbekannte Firmen zählen als Tier 3. Namen dürfen roh sein («McKinsey & Company»), der Server normalisiert sie. |
| `target_firms` | Liste von Firmennamen | meist nicht im CV | Nur füllen, wenn der CV es klar sagt (z. B. ein Anschreiben im selben PDF). |
| `tracks` | `consulting`, `law`, `investment_banking`, `private_equity`, `other` | aus Praktika und Studium ableiten | Vorschlag, die Person bestätigt. |
| `gpa` | `5.5+`, `5.0-5.49`, `<5.0` oder `null` | Notenschnitt, falls angegeben | Nur die Schweizer Skala (1 bis 6); andere Skalen nicht umrechnen. |

Seit Session 2 (24.11.2026) gibt es kein Feld `formats` mehr: Das Format gehört zu jedem Slot, nicht zur
Person. Ein Profil mit `formats` lehnt der Server ab (422), der CV-Upload darf es also nicht mehr schicken.

## Listen, gegen die abgeglichen wird

- Programme: `domain/programmes.py` (über `GET /api/programmes`). Die Bachelor-Abkürzungen sind in
  Session 2 bestätigt.
- Firmen, Aliase und Tiers: `domain/firms.py` (über `GET /api/firms`). Die Einteilung in Tiers ist
  eine Annahme ([assumption] in FR-3b) und mit BWL 1 abzustimmen.
- Sprachen: ISO-639-1-Codes, Namen zeigt der Browser (`frontend/src/lib/languages.ts`).
