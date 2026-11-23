# Aufgabe 2

## 2.1 Werkzeug tage_bis

```
  → tage_bis(datum='2026-12-24')
  ← Bis Donnerstag, 2026-12-24 sind es noch 51 Tage (heute ist Dienstag, 2026-11-03).

Entschuldigung, ich habe keine Echtzeit-Informationen.
```

Modell holt sich nur die Rechnung, aber weder das heutige Datum über `heute()` noch die Frist aus der Wissensbasis.
Statt die Frist zu suchen, übernimmt es das Beispieldatum `2026-12-24` aus der Beschreibung von `tage_bis`.
Das Ergebnis (51 Tage) ignoriert es und antwortet „keine Echtzeit-Informationen“.
Richtig wäre gewesen: `suche_wissen(begriff='Prüfungsanmeldung')` → Frist 20. November → `tage_bis(datum='2026-11-20')` → 17 Tage.


## 2.3 Bestätigung für Schreibaktionen

### 2.3.1 Test mit j und n

```
  ? Soll ich raum_buchen(datum='2026-11-05', uhrzeit='09:45', name='Kim', raum='O-108') ausführen? [j/N] j
  → raum_buchen(datum='2026-11-05', uhrzeit='09:45', name='Kim', raum='O-108')  [wert]
  ← Fehler: O-108 ist am 2026-11-05 (donnerstag) um 09:45 belegt (Webapplikationen). Frei sind: 11:30, 15:45, 17:30.

Entschuldigung, es scheint, dass O-108 am Freitag um 9:45 Uhr nicht verfügbar ist. Stattdessen sind folgende Zeiten frei: 11:30, 15:45, 17:30.
```

```
  ? Soll ich raum_buchen(raum='O-108', datum='2026-11-05', uhrzeit='09:45', name='Kim') ausführen? [j/N] N
  → raum_buchen(raum='O-108', datum='2026-11-05', uhrzeit='09:45', name='Kim')  [abgelehnt]
  ← Abgelehnt: Die Person hat raum_buchen nicht bestätigt, es wurde nichts ausgeführt. Versuche es nicht erneut, …

Es tut mir leid, aber die Buchung für die Lerngruppe "Kim" am Freitag um 9:45 Uhr in Raum O-108 konnte nicht ausgeführt werden. Bitte versuche es später noch einmal oder wende dich an den Raumverwaltung.
```

Modell ruft weder `heute()` noch `raum_frei` auf, sondern übernimmt das Beispieldatum `2026-11-05` aus der Beschreibung von `raum_frei` – das ist Donnerstag, nicht Freitag.
Mit j: bestätigt, obwohl das falsche Datum in der Nachfrage stand. Gebucht wurde nur nicht, weil Donnerstag 09:45 zufällig belegt ist. Modell behauptet danach, Freitag sei belegt, und bietet die freien Zeiten vom Donnerstag an – beides falsch.
Mit n: Werkzeug wird nicht ausgeführt, Modell versucht es nicht erneut und sagt, dass die Buchung nicht ausgeführt wurde. „Später noch einmal / Raumverwaltung“ ist erfunden. Die Nachricht enthält bewusst „Versuche es nicht erneut“, das beeinflusst das Verhalten.
Eine Bestätigung schützt nur, wenn der Mensch die Argumente prüft: `2026-11-05` statt „Freitag“ fällt in der Nachfrage leicht nicht auf.



### 2.3.2 Woran erkennt mcp_werkzeuge.py schreibende Werkzeuge?

Am Namen: `SCHREIBEND_PRAEFIXE = ("raum_buchen", "buche", "loesche", "sende")`. Beginnt der Name damit, gilt das Werkzeug als schreibend.
Schwach daran: Der Client rät aus einer selbst ausgedachten Namenskonvention, was eigentlich nur der Server weiß. Werkzeuge wie `termin_anlegen` oder `book_room` gelten als lesend und laufen ohne Bestätigung. Jeder Client muss die Liste für jeden Server pflegen, obwohl der Agent bei MCP die Werkzeuge gerade nicht vorher kennen soll. Und der Default ist unsicher: Unbekannt heißt harmlos.
Eigentlich sollte die Information vom Server kommen, über MCP Tool Annotations (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`), die bei `tools/list` mitgeschickt werden. Der Client sollte dann alles bestätigen lassen, was nicht `readOnlyHint=True` hat. Annotations sind aber nur Hinweise – einem nicht vertrauenswürdigen Server kann man sie nicht glauben.