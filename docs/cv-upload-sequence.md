# Sequenzdiagramm CV-Upload (Bericht, Abschnitt 3)

Stand: 30.11.2026 · FR-19 bis FR-22, NFR-5 · Code: `frontend/src/components/cv-upload.tsx`,
`frontend/src/pages/onboarding.tsx`, `app/api/cv.py`, `app/services/cv.py`,
`app/services/rate_limit.py`, `app/api/auth.py`

Die App speichert den CV nicht. Sie schickt ihn an Claude auf Amazon Bedrock (EU-Profil, NFR-5),
erst zum Zählen der Tokens, dann zum Lesen (bei einem Fehler höchstens einmal wiederholt), und
verwirft ihn danach. Die Antwort des Modells gilt als nicht vertrauenswürdig: Wer
hochlädt, schreibt den CV (Prompt Injection, `docs/threat-model.md`). Deshalb prüft `clean()`
jeden Wert gegen die Regeln des Formulars, und die Person bestätigt jeden Wert selbst.

```mermaid
sequenceDiagram
    autonumber
    actor S as Student
    participant B as Browser
    participant A as API /api/cv/suggestions
    participant M as Claude auf Bedrock (EU)
    participant V as clean()
    participant R as API /api/auth/register

    S->>B: PDF wählen (Seite 1 «CV»)
    alt kein PDF oder über 5 MB
        B-->>S: Meldung, nichts gesendet
    end
    B->>A: POST, Body = PDF
    Note over A: Anfrage zählen (pro IP),<br/>Modell-Limits nur ansehen
    alt Limit erreicht
        A-->>B: 429
    else über 5 MB
        A-->>B: 413
    else kein «%PDF-» am Anfang
        A-->>B: 415
    else kein Schlüssel konfiguriert
        A-->>B: «unavailable»
    end
    Note over A: Modell-Aufruf zählen:<br/>alle Limits oder keins
    alt Limit erreicht (gleichzeitige Uploads)
        A-->>B: 429
    end
    A->>M: Tokens zählen (ohne Inferenz)
    alt Zählen fehlgeschlagen
        A-->>B: «unavailable»
    else mehr als 25 000 Tokens
        A-->>B: 413 (CV zu lang)
    end
    A->>M: CV als Dokument, Antwort im festen Schema
    alt Fehler, Timeout, Ablehnung oder Antwort ausserhalb des Schemas
        A-->>B: «unavailable» (FR-22, nie 500)
    else Antwort im Schema
        M-->>A: Vorschläge (nicht vertrauenswürdig)
        A->>V: clean(Vorschläge)
        Note over V: nur Werte, die das Formular annimmt,<br/>sonst leer (FR-22)
        V-->>A: geprüfte Vorschläge
        A-->>B: «ok» oder «empty»
    end
    alt «ok»
        B->>B: nur gefüllte Werte übernehmen, weiter zu Seite 2
        B-->>S: Seiten 2 bis 5 vorausgefüllt
        S->>B: jeden Wert bestätigen oder ändern (FR-21)
        S->>B: Konto anlegen (Seite 6 «Account»)
        B->>R: Profil mit E-Mail und Passwort
        Note over R: Konto und Profil erst nach<br/>Bestätigungslink und Passwort angelegt
    else «empty», «unavailable» oder Fehler
        B-->>S: Hinweis, selbst ausfüllen oder neu hochladen
    end
    opt jederzeit, auch während des Lesens (FR-19)
        S->>B: «Fill in myself» oder «Continue»
        B->>B: Anfrage abbrechen
        B-->>S: Seite 2, ohne Vorschläge
    end
```

## Grenzen und Parameter

| Was | Wert | Wo |
|---|---|---|
| Dateigrösse | 5 MB (Browser, `Content-Length` und beim Lesen) | `cv-upload.tsx`, `api/cv.py` |
| Dateityp | Browser: PDF-Typ oder Endung `.pdf`; Server: `%PDF-` in den ersten 1024 Bytes | `cv-upload.tsx`, `api/cv.py` |
| Anfragen pro IP | 150 pro Stunde, vor dem Lesen des Body | `rate_limit.py` |
| Modell-Aufrufe | 60 pro Stunde und 80 pro Tag je IP, 200 pro Tag gesamt | `rate_limit.py` |
| Eingabe | höchstens 25 000 Tokens, vorher gezählt (in der EU-Region, 15 s) | `services/cv.py` |
| Antwort | höchstens 1 500 Tokens, Timeout 60 s je Versuch, 1 Wiederholung | `services/cv.py` |

## Was das Diagramm zeigt

- **Kosten vor dem Aufruf begrenzt:** Jede Anfrage zählt, bevor der Body gelesen wird. Ein
  Modell-Aufruf zählt gegen alle drei Limits oder gegen keins, und zwar schon vor dem Zählen der
  Tokens: Auch ein zu langer CV verbraucht einen Platz. Die eine Wiederholung des SDK (z. B. nach
  einem Timeout) zählt nicht neu; im schlechtesten Fall kostet ein Platz zwei Aufrufe. Zu lange CVs lehnt die App vor dem
  kostenpflichtigen Aufruf ab. Die Zähler leben im Speicher des Containers und beginnen nach einem
  Neustart bei null. Was die Kosten am Ende begrenzt, ist das Spend Limit des AWS-Kontos. Weil AWS
  die Kosten verzögert anzeigt, kann die Rechnung bis zum Pausieren noch etwas darüber steigen
  (`docs/threat-model.md`, Kosten-Missbrauch).
- **Daten bleiben in der EU:** Auch das Zählen der Tokens läuft in der EU-Region. Der Code nimmt
  nur Modelle mit `eu.`-Profil in einer `eu-*`-Region an (NFR-5). Die App selbst protokolliert
  keinen Inhalt des CVs. Dass Bedrock nichts speichert, setzt voraus, dass «Model invocation
  logging» im AWS-Konto ausgeschaltet bleibt.
- **Fehler blockieren das Onboarding nicht:** Jeder Fehler des Modells oder von Bedrock endet mit
  «unavailable» und leeren Feldern, nie mit einem 500 (FR-22). Bei 413, 415 oder 429 zeigt der Browser die
  Meldung des Servers, und die Person lädt neu hoch oder füllt selbst aus. Überspringen geht immer
  (FR-19). Dann bricht nur der Browser seine Anfrage ab: Ein Modell-Aufruf, der schon läuft, läuft
  auf dem Server zu Ende und ist bezahlt.
- **Die KI schlägt nur vor:** `clean()` lässt nur Werte durch, die das Formular auch von Hand
  annehmen würde. Das Semester rechnet der Code aus dem Studienbeginn, den das Modell aus dem CV
  liest; nur ohne Studienbeginn gilt eine Semesterzahl aus dem CV. Die Tiers sind kein Feld der
  Antwort: Der Server zählt sie aus den Firmen (FR-3b). Ein erlaubter, aber falscher Wert (z. B. «GPA 5.5+» als
  versteckter Text) kommt durch. Er steht dann sichtbar im Formular, bevor jemand speichert
  (Restrisiko A4b im Threat Model).
- **Gespeichert wird spät:** Bis zum Konto liegt der Entwurf nur im Tab (`sessionStorage`). Mit
  «Create account» hält der Server ihn höchstens 24 h als offene Registrierung. Konto und Profil
  legt er erst an, wenn die Person den Link in der Bestätigungsmail öffnet und ihr Passwort
  eingibt.

Auf der Profilseite (Paket P) ist der Ablauf bis zur Antwort gleich. Danach erscheinen nur die
Werte, die vom Formular abweichen, als Liste der Änderungen, alle angekreuzt. Jede lässt sich
abwählen; «Take over» übernimmt sie ins Formular, gespeichert wird erst mit «Save changes». Einen
Knopf zum Überspringen gibt es dort nicht.
