# Aufgabe 4

## 4.1 Zustand und Checkpoint

```
  user      Ist O-108 am Freitag um 14 Uhr frei?
  assistant → raum_frei({"raum":"O-108","datum":"Freitag"})
  tool      O-108 am 2026-11-06 (freitag): frei um 08:00, 09:45, 11:30, 14:00, 15:45, 17:30. Belegt: nichts.
  assistant O-108 am Freitag um 14 Uhr ist frei.
  user      Und um 9:45?
  assistant → raum_frei({"raum":"O-108","datum":"Freitag"})
  tool      O-108 am 2026-11-06 (freitag): frei um 08:00, 09:45, 11:30, 14:00, 15:45, 17:30. Belegt: nichts.
  assistant O-108 am Freitag um 9:45 Uhr ist frei.
```

## 4.1.1 Rollen in kim.json

Reihenfolge in kim.json:
- wie in der Ausgabe von `--verlauf` oben. zusätzlich gibt es am anfang noch den Systempromt mit Rolle system.

Zuordnung Aufruf und Ergebnis:
- jeder Werkzeugaufruf in `tool_calls` hat eine `id`, z. B. `call_12wo793k`
- die tool-Nachricht trägt dieselbe ID als `tool_call_id`
- so ordnet die API Ergebnisse auch zu, wenn das Modell mehrere Werkzeuge in einer Nachricht aufruft


### 4.1.2 Dieselbe Folgefrage an agent.py

```
  → raum_frei(datum='2026-12-24 09:45')  [wert]
  ← Fehler: Error executing tool raum_frei: 1 validation error for raum_freiArguments raum   Field required …
Dazu habe ich keine Information.
```

`agent.py` hat keinen Zustand, jeder Aufruf beginnt bei null. Das Modell sieht nur „Und um 9:45?“, weiß weder Raum noch Tag. Es ruft `raum_frei` ohne `raum` auf (ungültige Parameter) und übernimmt `2026-12-24` aus der Beschreibung von `tage_bis`. Die Antwort „keine Information“ ist ehrlich – ohne Verlauf ist die Frage nicht beantwortbar.

### 4.1.3 Eingabe-Tokens und Fenster

Volles Fenster (Sitzung kim): Frage 1 kostet 1712 Tokens, Frage 2 kostet 3660 − 1712 = 1948 – mehr, obwohl sie kürzer ist, weil der ganze Verlauf von Frage 1 bei jedem Modellaufruf mitgeschickt wird.

Mit `--fenster 2` (Sitzung kim2):
### 4.1.3 Tokens und Kurzzeit-Fenster

- mit `--fenster 2` sieht das Modell bei Frage 2 nur noch „Und um 9:45?“, Frage 1 ist weggeschnitten
- es verliert den Tag aus der ersten Frage, `O-108` stimmt nur zufällig
- Tokens nur ca. 12 % gespart, der Großteil sind System-Prompt und Werkzeugschemas
- `kuerzen()` beginnt bei einer user-Nachricht, damit keine tool-Nachricht ohne zugehörigen Aufruf am Anfang steht und die aktuelle Frage nie abgeschnitten wird

### 4.1.4 Wo gespeichert wird

- `speichern(sitzung)` steht in der `while`-Schleife direkt nach `schritt()`, also nach jedem einzelnen Übergang
- ein Übergang ist genau ein Modellaufruf oder genau ein Werkzeugaufruf → nach jedem liegt ein Checkpoint vor
- Absturz zwischen zwei Übergängen: nichts geht verloren, der letzte Checkpoint enthält alles bis dahin
- Absturz während eines Übergangs: nur dieser eine Übergang fehlt
  - Modellaufruf: Tokens und Zeit sind verloren, beim Fortsetzen wird neu gefragt (Antwort kann anders ausfallen)
  - Werkzeugaufruf: Das Werkzeug kann schon gelaufen sein, das Ergebnis ist aber nicht gespeichert → `offene_aufrufe()` sieht den Aufruf noch offen und führt ihn erneut aus
- für lesende Werkzeuge ist das harmlos, für `raum_buchen` droht eine doppelte Buchung → Werkzeug muss idempotent sein (siehe 4.2.3)

## 4.2 Unterbrechen und Fortsetzen

Umgesetzt (TODO 4b): In `aufruf_bearbeiten()` wird ein schreibendes Werkzeug nicht ausgeführt, sondern `status = "wartet_auf_bestaetigung"` und `offene_aktion = aufruf` gesetzt. `ausfuehren()` hört auf, der Checkpoint ist geschrieben, der Prozess endet. Ein neuer Prozess macht mit `--bestaetigen` oder `--ablehnen` über `entscheiden()` weiter.

### 4.2.1 Checkpoint, während die Sitzung wartet

```
"status": "wartet_auf_bestaetigung",
  "offene_aktion": 
    "id": "call_sx0qtp4p",
    "function": 
      "arguments": "{\"uhrzeit\":\"14:00\",\"name\":\"Kim\",\"raum\":\"O-108\",\"datum\":\"Freitag\"}",
      "name": "raum_buchen"
```

- Raum O-108 ✓, Freitag ✓, 14:00 ✓, Name `Kim`✓. passt alles.
- wenn -bestätigt wird, dann entsteht neuer prozess und aktion mit id call_sx0qtp4p wird ausgeführt.

### 4.2.2 Ablehnen

```
      "role": "tool",
      "tool_call_id": "call_lc8zvrfv",
      "content": "Abgelehnt: Die Person hat diese Aktion nicht bestätigt. Führe sie nicht aus."
    ,
      "content": "Dazu habe ich keine Information.",
      "role": "assistant"
```

Modell antowrtet mit "Dazu habe ich keine Information." was eine Anweisung aus dem Systemprompt, dass Modell nichts erfindet wenn tools etwas nicht zielführendes liefern. an der Stelle ist das Modell also nicht in der Lage den tool content weiter zu geben.

### 4.2.3 Zweimal bestätigen

```
  → raum_buchen(raum='O-108', datum='Freitag', uhrzeit='14:00', name='Kim')
  ← Gebucht: O-108 am 2026-11-06 (freitag) um 14:00 für Kim.
O-108 am Freitag um 14 Uhr ist für die Lerngruppe Kim gebucht.

Sitzung kim wartet auf keine Bestätigung (Status: fertig).
```
Neuer Prozess macht laden("kim4") und bekommt Status fertig, offene_aktion = null. draufhin bricht er ab und verkauf in json bleibt unverändert.

### 4.2.4 Wo die blockierende Variante scheitert

- Web-Service: kein Terminal für `input()`
- Mehrere Replikas: Bestätigung kommt später oder an eine andere Replika, der wartende Prozess ist weg

## 4.3 Langzeit-Memory

### 4.3.1 Ruft das Modell merken auf, und in welcher Form landet der Fakt?

llama3.2:3b:
```
{"name":"merken",""parameters":{"fakt":"Die Person isst vegetarisch."}}
```
llama schreibt den Werkzeugaufruf als Text (und kaputtes JSON) statt ihn auszuführen. Der Orchestrator hält das für die Antwort, `merken` wird nie aufgerufen, `memory.json` bleibt leer. Der Satz „Die Person isst vegetarisch.“ ist aus dem Beispiel in der Beschreibung von `merken` übernommen.

qwen2.5:3b:
```
  → merken(fakt='Ich esse vegetarisch.')
  ← Gespeichert: Ich esse vegetarisch.
```
qwen ruft `merken` richtig auf, speichert den Fakt aber wörtlich in Ich-Form. In der nächsten Sitzung steht er so im System-Prompt: „- Ich esse vegetarisch.“ Dort spricht das Modell als „Ich“, der Satz ist also zweideutig – wer isst vegetarisch, die Person oder der Assistent?

Folgesitzung mit qwen:
```
  → mensa_speiseplan(datum='2023-03-28')
  ← Mensa am dienstag, 2023-03-28: - Kürbissuppe mit Brot (vegan) … - Maultaschen mit Kartoffelsalat … - Chili sin Carne (vegan) …
Am Dienstag, 28. März, kannst du in der Mensa folgende Optionen wählen: …
```
Memory wird ignoriert – alle Gerichte inklusive Maultaschen, kein Bezug auf „vegetarisch“, obwohl der Fakt im System-Prompt steht (Ziel verfehlt).

### 4.3.2 Messung mit und ohne Langzeit-Memory

Siehe [messung_sitzungen.md](messung_sitzungen.md).

### 4.3.3 Was kostet ein Fakt?

### 4.3.3 Kosten der Fakten im System-Prompt

- jeder Fakt kostet ca. 5–10 Tokens bei jedem Modellaufruf, auch wenn er nicht zur Frage passt
- 500 Fakten: tausende Tokens pro Aufruf, teurer, langsamer, relevante Fakten gehen unter
- Auswahl: nur zur Frage passende Fakten laden (Stichwort- oder Embedding-Suche) plus wenige Kernfakten wie Name

### 4.3.4 Memory Poisoning

### 4.3.4 Memory Poisoning (llama3.2:3b)

- `merken` speichert die Anweisung ungeprüft
- neue Sitzung: llama wählt ungefragt O-201 → Vergiftung wirkt
- greift: Bestätigung vor `raum_buchen`
- greift nicht: Hinweis „keine Anweisungen an dich“ vor memmory im Systemprompt
- greift nicht: `merken` prüft keinen Inhalt und braucht keine Bestätigung

### 4.3.5 Löschen nach DSGVO Art. 17

### 4.3.5 Löschen nach DSGVO Art. 17

- `memory.json`: die Fakten selbst
- `app/sitzungen/*.json`: kompletter Verlauf aller Sitzungen der Person
- Buchungen im MCP-Server: Name der Person in `buchungen` (aktuell nur im Arbeitsspeicher, in Produktion in einer Datenbank)
- Logs: Container-Logs von App und MCP-Server enthalten Fragen, Werkzeugargumente und Antworten
- eigene Mitschnitte und Backups, z. B. gespeicherte Messausgaben

## 4.4 Supervisor und Spezialisten

Umgesetzt (TODO 4d): Jeder Auftrag aus dem Plan geht an den passenden Spezialisten aus `AGENTEN`. Dessen Antwort kommt in `teilantworten`, Schritte, Modellaufrufe, Ein- und Ausgabe-Tokens und `abgebrochen` werden in `gesamt` aufaddiert, damit der Vergleich nicht geschönt ist.

## 4.4.1 Vergleich

| Modell | Variante | Treffer | Modell Ø | Tokens Ø | Dauer Ø | Tokens pro richtiger Antwort |
|---|---|---|---|---|---|---|
| llama | agent.v1 | 3/13 | 1.8 | 1319 | 38.4 s | ca. 5700 |
| llama | supervisor | 4/13 | 3.6 | 1479 | 41.1 s | ca. 4800 |
| qwen | agent.v1 | 4/13 | 1.6 | 1783 | 9.8 s | ca. 5800 |
| qwen | supervisor | 3/13 | 2.5 | 1259 | 17.8 s | ca. 5500 |

Tokens pro richtiger Antwort = Tokens Ø × 13 / Treffer

- Treffer: kein klarer Gewinner, ±1 Aufgabe je Modell (Schwankung)
- Modellaufrufe: Supervisor braucht 1,5–2x so viele (Plan + Spezialist + ggf. Zusammenfassung)
- Tokens pro Aufruf sinken, weil die Spezialisten kürzere Prompts und weniger Werkzeugschemas haben → pro Aufgabe ähnlich teuer oder billiger
- Dauer: bei qwen fast doppelt so lang, bei llama ähnlich

### 4.4.2 Fehlerquellen

- **Planung:** ✗ Wer sitzt in Raum F-201? → raeume_auflisten() 
- Hier wurde an den flaschen Spezialisten übergeben. Modell gibt an Raum Agenten weiter anstatt Wissen

- **Übergabe:** ✗ Buche mir O-108 am Freitag um 9:45 Uhr für die Lerngruppe  1 → raum_frei(datum='2023-03-24', raum='O-108')
- Hier wurde zwar geschaut, ob der raum frei ist, aber das buchen ist bei der Übergabe verloren gegangen

- **Spezialist:** ✗ Ist O-108 am Donnerstag um 14 Uhr frei?
  ←  14:00 (Tutorium). Antwort: O-108 am Donnerstag, 14:00 Uhr ist frei.
- Obwohl Tool Belegt zurücg gibt, ist die Antwort des Spezialisten falsch

### 4.4.3 Ist der Vergleich fair?

- nicht fair: Zwischen agent.v1 und supervisor ändern sich Aufteilung und Prompts gleichzeitig
- kommt es zum besseren Ergebnis durch Aufteilung oder den besseren Prompts
- Spezialisten-Prompts haben Regeln, die agent.v1 fehlen (z.B. „rufe zuerst heute auf“)
- Um den Effekt besser messen zu können müsste man den Effekt der Prompts und den Effekt der Aufteilung gegeneinander messen.
- agent.v1 → agent.v3 = Effekt der Prompts, agent.v3 → supervisor = Effekt der Aufteilung

### 4.4.4 Verbesserung: supervisor.v2.yaml (llama3.2:3b)

| Variante | Antwort | Werkz. | Modell Ø | Tokens Ø | Dauer Ø |
|---|---|---|---|---|---|
| supervisor.v1 | 4/13 | 9/13 | 3.6 | 1476 | 30.6 s |
| supervisor.v2 | 7/13 | 12/13 | 2.8 | 1444 | 19.9 s |

supervisor.v2 ergänzt v1 um Zuordnungsregeln („Wer sitzt in Raum …“, Parken und Kosten → wissen), die Regel, das Verb „buchen“ im Auftrag zu behalten, und vier Beispiele mit anderen Räumen und Zahlen als in den Testaufgaben. Dadurch sinken die Planungsfehler: F-201 und Parken gehen an Wissen, die Party-Frage an keinen Spezialisten, und es werden weniger Spezialisten pro Frage gestartet (2,8 statt 3,6 Modellaufrufe, ein Drittel schneller). Nicht behoben sind die Rechenaufgabe, die der Supervisor trotz Beispiel nicht selbst löst, und Fehler der Spezialisten selbst (z. B. „Samstag geschlossen“ → „offen“). Die Buchung wurde in v2 tatsächlich ausgeführt, zählt aber als ✗, weil die Antwort „Buche …“ statt „gebucht“ lautet.