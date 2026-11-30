# Aufgabe 1

## 1.1 Trajektorien (llama3.2:3b, agent.v1)

### „Was gibt es heute in der Mensa?“

```
  → mensa_speiseplan(datum='heute')  [wert]
  ← Fehler: 'heute' ist kein Datum im Format JJJJ-MM-TT.

Entschuldigung! Ich habe keine Informationen über das spezifische Datum "heute". Dazu habe ich keine Information.
```

- Das Modell ruft direkt `mensa_speiseplan` auf, ohne das Datum zu kennen.
- Der Parameter ist im MCP-Server nur ein `str`, deshalb gibt das Modell einfach `heute` weiter und ignoriert den Docstring.
- Die Funktion gibt einen Fehler zurück.
- Das Modell ist nicht in der Lage, sich zu korrigieren.

Richtig wäre gewesen: `heute()` → `mensa_speiseplan(datum='2026-11-03')`.

1 Werkzeugaufruf · 2 Modellaufrufe · 940 Eingabe-Tokens

### „Ich bin am Tag meiner Klausur krank. Was muss ich tun?“

```
  → suche_wissen(begriff='Klausur')
  ← pruefungsordnung.md (1 Treffer): § 9 Prüfungsformen. Prüfungen sind Klausuren, mündliche Prüfungen,

Wenn du am Tag deiner Klausur krank bist, solltest du dich von deinem Arzt beraten lassen und eine ärztliche Attestation erhalten. Dann kannst du dich bei deinem Lehrer oder der Prüfungsbehörde um eine Verschiebung oder eine Ausnahme bitten.
```

- `Klausur` kommt nur in `pruefungsordnung.md` vor, `pruefungsunfaehigkeit.md` spricht von Prüfung und Attest. Die grep-Suche findet die Datei mit diesem Begriff nicht.

Richtig wäre gewesen: `suche_wissen(begriff='Attest')` → `lies_datei(datei='pruefungsunfaehigkeit.md')`.

1 Werkzeugaufruf · 2 Modellaufrufe · 969 Eingabe-Tokens

### „Ist O-108 am Donnerstag um 14 Uhr frei?“

```
  → raum_frei(raum='O-108', datum='2026-11-04')
  ← O-108 am 2026-11-04 (mittwoch): frei um 08:00, 09:45, 11:30, 15:45, 17:30. Belegt: 14:00 (Datenbanken).

O-108 ist am Donnerstag um 14 Uhr nicht frei.
```

- Jahr und Monat stammen aus dem Beispiel im Docstring von `raum_frei` („zum Beispiel 2026-11-05“), nicht aus `heute()`.

Richtig wäre gewesen: `heute()` → `raum_frei(raum='O-108', datum='2026-11-05')`.

1 Werkzeugaufruf · 2 Modellaufrufe · 998 Eingabe-Tokens

## 1.2 Fehlermodi nach Huyen

1. **Mensa**
   - Falsche Werte: `datum='heute'` statt `2026-11-03`.
   - Ziel verfehlt: keine Korrektur nach der Fehlermeldung, Frage bleibt unbeantwortet.
2. **Klausur krank**
   - Falsche Reflexion: antwortet ohne nachzuschlagen, Attest aus Allgemeinwissen.
   - Ziel verfehlt: Frist, Prüfungsamt und PA-07 fehlen.
3. **O-108**
   - Falsche Werte: Mittwoch statt Donnerstag im Aufruf.
   - Ziel verfehlt: Antwort für den falschen Tag, nur zufällig richtig.

## 1.3 Erste Messung

```
Variante                  Antwort  Werkz.  ungültig  Fehler  Abbruch  Aufrufe Ø  Modell Ø  Tokens Ø  Dauer Ø
agent.v1.yaml               3/13    9/13          0       3        0        0.9       1.9       960    31.8s

Richtige Antworten nach Typ:
Variante                       datum      direkt      wissen mehrschritt  schreibend        ohne       fehlt
agent.v1.yaml                    1/4         1/1         1/4         0/1         0/1         0/1         0/1
```

- Das Modell macht bei keiner Aufgabe mehr als einen Werkzeugaufruf (Aufrufe Ø 0.9).
- Von den 3 richtigen Antworten ist nur 1 wirklich richtig (Seminarraum): Klausur zählt, weil „Attestation“ den Begriff „Attest“ enthält, O-108 ist nur zufällig richtig (siehe 1.1).

## 1.4 Eingabe-Tokens pro Modellaufruf

Das Modell ist zustandslos, deshalb wird bei jedem Aufruf der komplette Verlauf neu mitgeschickt: System-Prompt, Werkzeugschemas, Frage und alle bisherigen Werkzeugaufrufe mit ihren Ergebnissen. Mit jedem Schritt wird der Verlauf länger und damit auch die Eingabe.

## 1.5 Schrittlimit

Mit einem Schritt ruft der Agent nur das erste Werkzeug auf und bricht dann ohne Antwort ab. Das Limit bleibt trotzdem unverzichtbar, weil es garantiert, dass die Schleife endet, statt sich in Fehlern oder Wiederholungen unbegrenzt Tokens zu verbrennen.