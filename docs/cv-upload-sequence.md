# Sequenzdiagramm CV-Upload (Bericht, Abschnitt 3)

Stand: 30.11.2026 · FR-19 bis FR-22, NFR-5 · Code: `frontend/src/components/cv-upload.tsx`,
`app/api/cv.py`, `app/services/cv.py`, `app/services/rate_limit.py`

Der CV wird nirgends gespeichert. Er geht einmal an Claude auf Amazon Bedrock (EU-Profil, NFR-5)
und wird danach verworfen. Was zurückkommt, gilt als nicht vertrauenswürdig (Prompt Injection über
den CV, `docs/threat-model.md`). Deshalb prüft `clean()` jeden Wert gegen die Listen der App. Nur
das ist die Abwehr, nicht der Prompt.

```mermaid
sequenceDiagram
    autonumber
    actor S as Student
    participant B as Browser (CvUpload)
    participant A as API POST /api/cv/suggestions
    participant R as Rate Limits
    participant C as Bedrock CountTokens (EU)
    participant M as Claude auf Bedrock (EU-Profil)
    participant V as clean() Validierung
    participant F as Onboarding-Formular

    S->>B: PDF wählen oder ablegen
    B->>B: Typ PDF und ≤ 5 MB prüfen
    alt kein PDF oder zu gross
        B-->>S: Fehlermeldung, nichts gesendet
    end
    B->>A: POST, Body = PDF (application/pdf)
    A->>R: Anfragen pro IP zählen (150/h), Modell-Limits nur ansehen
    alt Limit erreicht
        A-->>B: 429 «Too many uploads»
    end
    A->>A: Body lesen, Abbruch über 5 MB (413)
    A->>A: «%PDF-» in den ersten 1024 Bytes? sonst 415
    alt kein Schlüssel konfiguriert
        A-->>B: status «unavailable»
    end
    A->>R: Modell-Aufruf zählen, alle drei Limits in einem Schritt<br/>(60/h und 80/Tag pro IP, 200/Tag gesamt)
    A->>C: Tokens zählen (gratis, ohne Inferenz, 15 s)
    alt Zählen fehlgeschlagen
        A-->>B: status «unavailable»
    else mehr als 25 000 Tokens
        A-->>B: 413 «CV too long»
    end
    A->>M: messages.parse: PDF als Dokument, Structured Output,<br/>max. 1 500 Tokens Antwort, Timeout 60 s, 1 Retry
    alt Timeout, Fehler, Ablehnung oder Antwort nicht im Schema
        M-->>A: Fehler
        A-->>B: status «unavailable» (FR-22, kein 500)
    else Antwort im Schema
        M-->>A: CvSuggestions (nicht vertrauenswürdig)
        A->>V: clean(raw)
        V->>V: Programm aus der Liste, Name ≥ 2 Wörter,<br/>Semester aus Studienbeginn berechnet,<br/>ISO-Sprachen, Tracks, GPA-Kategorie,<br/>Firmen normalisiert und gekürzt, nichts Unbekanntes
        V-->>A: ProfileSuggestions (leer, wo nichts passt)
        A-->>B: status «ok» oder «empty» und Vorschläge
    end
    alt status «ok»
        B->>F: nur gefüllte Werte übernehmen
        F-->>S: Schritte 1 bis 5 vorausgefüllt
        S->>F: jeden Wert bestätigen oder ändern (FR-21)
        F->>A: Profil speichern (erst in Schritt 5)
    else «empty» oder «unavailable»
        B-->>S: Hinweis: selbst ausfüllen
    end
    opt jederzeit, auch während des Lesens (FR-19)
        S->>B: «Fill in myself»
        B->>B: Anfrage abbrechen (AbortController)
        B->>F: weiter ohne Vorschläge
    end
```

## Was das Diagramm zeigt

- **Kosten vor dem Aufruf begrenzt:** Jede Anfrage zählt, bevor der Body gelesen wird. Ein
  Modell-Aufruf zählt gegen alle drei Limits oder gegen keins (Schritt 10). Zu lange CVs lehnt die
  App vor dem kostenpflichtigen Aufruf ab (Schritte 11 bis 13). So bleibt die Rechnung pro Tag
  gedeckelt (NFR-7).
- **Daten bleiben in der EU:** Auch das Zählen der Tokens läuft in der EU-Region. Der Code nimmt
  nur Modelle mit `eu.`-Profil in einer `eu-*`-Region an (NFR-5).
- **Fehler blockieren das Onboarding nicht:** Jeder Fehler beim Modell endet mit «unavailable»
  und einem leeren Formular, nie mit einem 500 (FR-22). Überspringen geht immer (FR-19).
- **Die KI schlägt nur vor:** `clean()` lässt nur Werte durch, die das Formular auch von Hand
  annehmen würde. Die Tiers rechnet der Server aus den Firmen, nicht das Modell. Gespeichert wird
  erst nach der Bestätigung (FR-21).

Auf der Profilseite (Paket P) ist der Ablauf bis Schritt 21 gleich. Danach erscheinen die Werte
als Liste der Änderungen, die man einzeln abwählt, und es gibt keinen Skip-Knopf.
