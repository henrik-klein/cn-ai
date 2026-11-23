# Aufgabe 1

## 1.1 Trajektorien (llama3.2:3b, agent.v1)

### „Was gibt es heute in der Mensa?“

```
  → mensa_speiseplan(datum='heute')  [wert]
  ← Fehler: 'heute' ist kein Datum im Format JJJJ-MM-TT.

Entschuldigung! Ich habe keine Informationen über das spezifische Datum "heute". Dazu habe ich keine Information.
```

Das Modell bekommt System-Prompt, Frage und die Werkzeugliste. Im ersten Modellaufruf ruft es direkt `mensa_speiseplan(datum='heute')` auf, statt zuerst mit `heute()` das Datum zu holen (Planung). Dabei lag ihm das geforderte Format vor: Die Beschreibung von `mensa_speiseplan` nennt „Datum im Format JJJJ-MM-TT, zum Beispiel 2026-11-05“. Das JSON-Schema selbst verlangt nur einen `string`, deshalb ist `'heute'` formal ein gültiges Argument. Der MCP-Server lehnt den Wert ab: „'heute' ist kein Datum im Format JJJJ-MM-TT“. Die Schleife gibt diese Fehlermeldung als Beobachtung an das Modell zurück. Im zweiten Modellaufruf korrigiert es sich nicht, ruft also weder `heute()` auf noch versucht es den Aufruf erneut, sondern antwortet „Dazu habe ich keine Information“. Die Antwort ist falsch, weil es für 2026-11-03 einen Speiseplan gibt.

Richtig wäre gewesen: `heute()` → `mensa_speiseplan(datum='2026-11-03')`.

1 Werkzeugaufruf · 2 Modellaufrufe · 940 Eingabe-Tokens

### „Ich bin am Tag meiner Klausur krank. Was muss ich tun?“

```
  → suche_wissen(begriff='Klausur')
  ← pruefungsordnung.md (1 Treffer): § 9 Prüfungsformen. Prüfungen sind Klausuren, mündliche Prüfungen,

Wenn du am Tag deiner Klausur krank bist, solltest du dich von deinem Arzt beraten lassen und eine ärztliche Attestation erhalten. Dann kannst du dich bei deinem Lehrer oder der Prüfungsbehörde um eine Verschiebung oder eine Ausnahme bitten.
```

Modell wählt nur den Begriff `Klausur` aus, kein 2. Aufruf mit `Attest` o. ä., außerdem kein Aufruf von `lies_datei`.
Modell sieht deshalb nur eine Trefferzeile aus `pruefungsordnung.md` („§ 9 Prüfungsformen …“) und nicht `pruefungsunfaehigkeit.md`.
`pruefungsordnung.md` erwähnt aber kein Attest, das Modell hat das aus dem Allgemeinwissen.
Modell verstößt gegen den System-Prompt: „Antworte nur mit dem, was die Werkzeuge geliefert haben“.
Frist (3 Werktage), Prüfungsamt und Formular PA-07 fehlen, „Lehrer“ und „Verschiebung“ sind erfunden.

Richtig wäre gewesen: `suche_wissen(begriff='Attest')` → `lies_datei(datei='pruefungsunfaehigkeit.md')`.

1 Werkzeugaufruf · 2 Modellaufrufe · 969 Eingabe-Tokens

### „Ist O-108 am Donnerstag um 14 Uhr frei?“

```
  → raum_frei(raum='O-108', datum='2026-11-04')
  ← O-108 am 2026-11-04 (mittwoch): frei um 08:00, 09:45, 11:30, 15:45, 17:30. Belegt: 14:00 (Datenbanken).

O-108 ist am Donnerstag um 14 Uhr nicht frei.
```

Modell ruft kein `heute()` auf, sondern rät das Datum: `raum_frei(raum='O-108', datum='2026-11-04')`.
2026-11-04 ist aber Mittwoch, Donnerstag wäre 2026-11-05.
Werkzeug schreibt sogar „(mittwoch)“ dazu, Modell merkt den falschen Tag nicht.
Antwort „nicht frei“ ist trotzdem richtig, weil O-108 auch am Donnerstag um 14:00 belegt ist (Tutorium) – also nur zufällig richtig.

Richtig wäre gewesen: `heute()` → `raum_frei(raum='O-108', datum='2026-11-05')`.

1 Werkzeugaufruf · 2 Modellaufrufe · 998 Eingabe-Tokens

## 1.2 Fehlermodi nach Huyen

1. Falsche Werte: falscher Parameter (`datum='heute'` statt JJJJ-MM-TT), weil `heute()` vergessen, Modell gibt Fehler zu statt weiter zu versuchen → Ziel verfehlt
2. Falsche Werte: Suche mit ungeeignetem Begriff (Klausur), Modell sucht nicht weiter → Falsche Reflexion: Modell gibt erfundene Antwort → Ziel verfehlt
3. Falsche Werte: falscher Tag, weil `heute()` vergessen, Antwort nur zufällig richtig


## 1.3 Erste Messung

```
Variante                  Antwort  Werkz.  ungültig  Fehler  Abbruch  Aufrufe Ø  Modell Ø  Tokens Ø  Dauer Ø
agent.v1.yaml               3/13    9/13          0       3        0        0.9       1.9       960    31.8s

Richtige Antworten nach Typ:
Variante                       datum      direkt      wissen mehrschritt  schreibend        ohne       fehlt
agent.v1.yaml                    1/4         1/1         1/4         0/1         0/1         0/1         0/1
```

Modell macht bei keiner Aufgabe mehr als einen Werkzeugaufruf (Aufrufe Ø 0.9).
Von den 3 richtigen Antworten ist nur 1 wirklich richtig (Seminarraum): Klausur zählt, weil „Attestation“ den Begriff „Attest“ enthält, O-108 ist nur zufällig richtig (siehe 1.1).


## 1.4 Eingabe-Tokens pro Modellaufruf

Wenn ein Tool Call passiert ist, wird das Modell mit dem gleichen Aufruf plus seinem Werkzeugaufruf und der Werkzeugrückgabe erneut aufgerufen. Deshalb gilt: n Werkzeugrunden bedeuten n+1 Modellaufrufe, und jeder davon ist größer als der vorherige.

## 1.5 Schrittlimit

`max_schritte` zählt Modellaufrufe. Mit 1 darf das Modell nur einmal antworten: Es ruft ein Werkzeug auf, das Ergebnis wird noch ausgeführt, aber das Modell bekommt keinen zweiten Aufruf mehr, um es zu lesen. Die Aufgabe bricht ab, obwohl sie eigentlich zwei Werkzeuge (`heute`, `mensa_speiseplan`) bräuchte.

Trotzdem ist ein Schrittlimit unverzichtbar: Ohne Limit endet die Schleife nur, wenn das Modell freiwillig mit Text antwortet. Ein Modell, das immer wieder dasselbe Werkzeug aufruft, läuft sonst endlos, und jeder Aufruf ist größer als der vorherige (1.4). Zu niedrig bricht korrekte Aufgaben ab, zu hoch lässt fehlerhafte Agenten lange und teuer laufen.