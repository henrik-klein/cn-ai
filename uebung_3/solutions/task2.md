# Aufgabe 2

## 2.1 Werkzeug tage_bis

```
$ agent.py "Wie viele Tage habe ich noch, bis die Prüfungsanmeldung endet?"
  → tage_bis(datum='2026-12-24')
  ← Bis Donnerstag, 2026-12-24 sind es noch 51 Tage (heute ist Dienstag, 2026-11-03).

Entschuldigung, ich habe keine Echtzeit-Informationen.
```

- Das Modell nimmt für die Frist das Beispiel für den Parameter `datum` aus der Beschreibung von `tage_bis` (`2026-12-24`), anstatt die Frist aus dem Wissen zu holen.
- Das heutige Datum bekommt die Funktion aus der `.env`: `os.environ.get("HEUTE")`.
- Die Rechnung steht in der Funktion `tage_bis`: `differenz = (ziel - tag).days`.

Richtig wäre gewesen: `suche_wissen(begriff='Prüfungsanmeldung')` → Frist 20. November → `tage_bis(datum='2026-11-20')` → 17 Tage.

## 2.3 Bestätigung für Schreibaktionen

### 2.3.1 Test mit j und n

**Mit j:**

```
$ agent.py "Buche mir O-108 am Freitag um 9:45 Uhr für die Lerngruppe Kim."
  ? Soll ich raum_buchen(datum='2026-11-05', uhrzeit='09:45', name='Kim', raum='O-108') ausführen? [j/N] j
  → raum_buchen(datum='2026-11-05', uhrzeit='09:45', name='Kim', raum='O-108')  [wert]
  ← Fehler: O-108 ist am 2026-11-05 (donnerstag) um 09:45 belegt (Webapplikationen). Frei sind: 11:30, 15:45, 17:30.

Entschuldigung, es scheint, dass O-108 am Freitag um 9:45 Uhr nicht verfügbar ist. Stattdessen sind folgende Zeiten frei: 11:30, 15:45, 17:30.
```

**Mit n:**

```
$ agent.py "Buche mir O-108 am Freitag um 9:45 Uhr für die Lerngruppe Kim."
  ? Soll ich raum_buchen(raum='O-108', datum='2026-11-05', uhrzeit='09:45', name='Kim') ausführen? [j/N] N
  → raum_buchen(raum='O-108', datum='2026-11-05', uhrzeit='09:45', name='Kim')  [abgelehnt]
  ← Abgelehnt: Die Person hat raum_buchen nicht bestätigt, es wurde nichts ausgeführt. Versuche es nicht erneut, …

Es tut mir leid, aber die Buchung für die Lerngruppe "Kim" am Freitag um 9:45 Uhr in Raum O-108 konnte nicht ausgeführt werden. Bitte versuche es später noch einmal oder wende dich an den Raumverwaltung.
```

- Das Modell stellt N als technischen Fehler dar, statt zu sagen, dass die Ausführung abgelehnt wurde.

### 2.3.2 Woran erkennt mcp_werkzeuge.py schreibende Werkzeuge?

- Am Namen: `SCHREIBEND_PRAEFIXE = ("raum_buchen", "buche", "loesche", "sende")`. Beginnt der Name damit, gilt das Werkzeug als schreibend.
- Eigentlich sollte die Information vom Server kommen, über MCP Tool Annotations (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`), die bei `tools/list` mitgeschickt werden.