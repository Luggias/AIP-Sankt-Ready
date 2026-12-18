# ADR-0005: Claude für den CV-Upload über Amazon Bedrock in der EU

- **Status:** beschlossen (Session 2, 24.11.2026)
- **Datum:** 2026-11-25
- **Verantwortlich:** CS 2 (Lukas)
- **Betrifft:** FR-19, FR-20, FR-22, NFR-5

## Kontext

Der CV-Upload schickt ein PDF mit Personendaten an ein Sprachmodell. NFR-5 verlangt, dass
personenbezogene Daten nur in der Schweiz oder der EU verarbeitet werden. Die Anthropic API kennt als
Datenstandort nur «global» und «us» (`inference_geo`); das CV könnte also in den USA verarbeitet werden.
Die Gruppe hat die Abhängigkeit `anthropic` freigegeben und ein Budget von 100 $ gesetzt.

## Entscheid

Claude Sonnet 4.6 läuft über **Amazon Bedrock** mit dem geografischen Profil
`eu.anthropic.claude-sonnet-4-6`, aufgerufen in `eu-north-1` (Stockholm). Das Profil verteilt nur auf
sechs EU-Regionen. Der Code nutzt weiter das SDK `anthropic` (Client `AnthropicBedrock`, API-Schlüssel
als Bearer-Token, kein `boto3`). Die App startet nicht, wenn `CV_MODEL` kein `eu.`-Profil oder
`BEDROCK_REGION` keine `eu-`-Region ist.

## Betrachtete Alternativen

| Option | Vorteile | Nachteile |
|---|---|---|
| Anthropic API direkt | Code stand schon, alle Funktionen (Fallback-Modell bei Ablehnung) | keine EU-Garantie, verletzt NFR-5 |
| **Bedrock, EU-Profil** | Daten bleiben in der EU, gleiches SDK, Preis +10 % | zweiter Cloud-Anbieter; Einrichtung bei neuem Konto aufwendig (Runbook); kein Token-Zählen im SDK |
| Bedrock, «Global»-Profil | 10 % billiger | routet weltweit, verletzt NFR-5 |
| Microsoft Foundry (Azure) | gleicher Anbieter wie das Hosting | für Claude keine EU-Datenzone (Stand 11.2026); Studenten-Abo unklar |
| Amazon Nova im Free plan | harte Kostengrenze bei 100 $ | anderes SDK (`boto3`), Qualität beim Auslesen ungemessen |
| Mistral API | europäischer Anbieter | neue Abhängigkeit, Code neu, Qualität ungemessen |

## Folgen

- Tokens werden vor dem Aufruf über die CountTokens-API von Bedrock gezählt (gratis), für das
  Grundmodell in derselben Region. Klappt das Zählen nicht, wird das Modell nicht gefragt: Die
  Kostengrenze geht vor, die Studierenden füllen von Hand aus (FR-22).
- Den serverseitigen Fallback der Anthropic API gibt es auf Bedrock nicht. Lehnt das Modell ab, heisst
  das «unavailable».
- Schlüssel und Konto liegen bei CS 2, das Secret in Azure setzt CS 1. Nach der Bewertung den
  Schlüssel löschen: Er gilt bis 9.2.2127, läuft also praktisch nicht ab (Debt Ledger D-2).
- Welches Modell, entscheidet auch AWS: Das neue Konto hat nur «reduced quotas», die neuesten Modelle
  (Sonnet 5.5, Sonnet 5, Haiku 5.5) sind gesperrt. Darum Sonnet 4.6 (3.30 $ / 16.50 $ pro Million Tokens
  im EU-Profil); Haiku 4.5 liefe auch. Die Grösse (Zahl der Parameter) veröffentlicht Anthropic nicht.
  Sonnet 5.5 ist im Support-Fall angefragt; der Wechsel ist nur `CV_MODEL`.
- CountTokens zählt für Sonnet 4.6 in Stockholm (mit IAM-Anmeldung geprüft, 25.11.2026). Erneut prüfen:
  ob es auch den API-Schlüssel annimmt (erster Aufruf mit echtem Schlüssel).
