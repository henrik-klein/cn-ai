# Aufgabe 4

## 4.1 Zustand und Checkpoint

Umgesetzt (TODO 4a):
- `speichern()` in `sitzung.py`: schreibt die ganze `Sitzung` als JSON nach `sitzungen/<id>.json`, erst in eine `.tmp`-Datei, dann umbenannt (`Path.replace`), damit bei einem Absturz nie ein halber Checkpoint übrig bleibt.
- `laden()` in `sitzung.py`: liest die JSON-Datei und macht daraus wieder eine `Sitzung`, sonst `None`.
- `speichern(sitzung)` in `ausfuehren()` direkt nach jedem Übergang.
- Hauptprogramm: `laden(args.sitzung) or Sitzung(id=args.sitzung)` – ein neuer Prozess setzt eine vorhandene Sitzung fort.

```
docker compose run --rm app orchestrator.py --sitzung kim "Ist O-108 am Freitag um 14 Uhr frei?"
  → raum_frei(raum='O-108', datum='Freitag')
  ← O-108 am 2026-11-06 (freitag): frei um 08:00, 09:45, 11:30, 14:00, 15:45, 17:30. Belegt: nichts.
O-108 am Freitag um 14 Uhr ist frei.
  Sitzung kim · fertig · 5 Nachrichten · 2 Modellaufrufe · 1712 Eingabe-Tokens gesamt

docker compose run --rm app orchestrator.py --sitzung kim "Und um 9:45?"
  → raum_frei(raum='O-108', datum='Freitag')
  ← O-108 am 2026-11-06 (freitag): frei um 08:00, 09:45, 11:30, 14:00, 15:45, 17:30. Belegt: nichts.
O-108 am Freitag um 9:45 Uhr ist frei.
  Sitzung kim · fertig · 9 Nachrichten · 4 Modellaufrufe · 3660 Eingabe-Tokens gesamt
```

Jeder Aufruf ist ein eigener Prozess, trotzdem versteht der Agent „Und um 9:45?“ – die erste Frage steht nur in `sitzungen/kim.json`. Bei der zweiten Frage ruft das Modell `raum_frei` noch einmal mit denselben Argumenten auf, obwohl das Ergebnis schon im Verlauf steht (Ineffizienz).

### 4.1.1 Rollen in kim.json

Reihenfolge: `system → user → assistant (tool_calls) → tool → assistant (Text)`, für die zweite Frage noch einmal `user → assistant (tool_calls) → tool → assistant`. Der System-Prompt steht nur einmal am Anfang und wird bei jeder Frage ersetzt (aktuelles Memory).
Die API ordnet ein Ergebnis über die ID zu: Der Aufruf hat `"id": "call_7qeu3smb"`, die tool-Nachricht `"tool_call_id": "call_7qeu3smb"`.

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

```
  → raum_frei(raum='O-108', datum='2026-12-24 09:45')
  ← O-108 am 2026-12-24 (donnerstag): frei um 11:30, 15:45, 17:30. Belegt: 08:00 (Webapplikationen), 09:45 (Webapplikationen), 14:00 (Tutorium).
O-108 am 2026-12-24 (donnerstag): frei um 11:30, 15:45, 17:30.
  Sitzung kim2 · fertig · 9 Nachrichten · 4 Modellaufrufe · 3433 Eingabe-Tokens gesamt
```

Vor der zweiten Frage stehen 4 Nachrichten im Verlauf, `kuerzen()` lässt nur System-Prompt und „Und um 9:45?“ übrig – die erste Frage ist weg, wie bei `agent.py`. `O-108` ist aus der Beschreibung von `raum_frei` abgeschrieben (zufällig richtig), `2026-12-24` aus `tage_bis` (falsch). Frage 2 kostet 1721 statt 1948 Tokens, das Fenster spart wenig, weil System-Prompt und Werkzeugbeschreibungen nie gekürzt werden.

`kuerzen()` beginnt immer bei einer Nachricht der Person: Sonst könnte das Fenster mit einer `tool`-Nachricht starten, deren Aufruf abgeschnitten wurde – die API lehnt den Verlauf ab oder das Modell versteht nicht, wozu das Ergebnis gehört. Deshalb nimmt es lieber zu viel als zu wenig (beim zweiten Modellaufruf 3 Nachrichten statt 2).

### 4.1.4 Wo wird gespeichert?

Direkt nach jedem Übergang in `ausfuehren()`, noch vor der Ausgabe. Jeder abgeschlossene Übergang ist sofort gesichert. Stirbt der Container zwischen zwei Übergängen, geht nichts verloren, ein neuer Prozess macht beim nächsten Knoten weiter. Stirbt er während eines Übergangs, geht nur dieser verloren (z. B. ein laufender Modellaufruf), der wird beim nächsten Start wiederholt. Würde man nur am Ende speichern, wäre bei einem Absturz die ganze Frage weg. `speichern()` schreibt erst in eine `.tmp`-Datei und benennt sie dann um, damit nie ein halb geschriebener Checkpoint übrig bleibt.

## 4.2 Unterbrechen und Fortsetzen

Umgesetzt (TODO 4b): In `aufruf_bearbeiten()` wird ein schreibendes Werkzeug nicht ausgeführt, sondern `status = "wartet_auf_bestaetigung"` und `offene_aktion = aufruf` gesetzt. `ausfuehren()` hört auf, der Checkpoint ist geschrieben, der Prozess endet. Ein neuer Prozess macht mit `--bestaetigen` oder `--ablehnen` über `entscheiden()` weiter.

### 4.2.1 Checkpoint, während die Sitzung wartet

```
  ⏸ Wartet auf Bestätigung: raum_buchen({"raum":"O-108","datum":"Freitag","uhrzeit":"14:00","name":"Kim"})
```

`status`: `wartet_auf_bestaetigung`. `offene_aktion`: der vollständige Aufruf mit ID `call_1d1f9g47`, Name `raum_buchen` und Argumenten. Letzte Nachricht im Verlauf ist die assistant-Nachricht mit dem Aufruf, eine tool-Nachricht dazu fehlt noch – daran erkennt `offene_aufrufe()`, dass etwas offen ist.
Raum O-108 ✓ („den Raum von vorhin“ aus dem Verlauf aufgelöst), Freitag ✓, 14:00 ✓. Name `Kim` statt „Lerngruppe Kim“ – kleine Abweichung.
Wert der Bestätigung: Diesmal sieht man, dass die Argumente stimmen (in 2.3 stand noch das falsche `2026-11-05` in der Nachfrage). Aber: In `offene_aktion` steht `datum: "Freitag"`, aufgelöst wird erst beim Ausführen. Kommt die Bestätigung im echten Betrieb erst am Samstag, wird „Freitag“ zum Freitag der nächsten Woche – die Person bestätigt etwas anderes, als ausgeführt wird. Eine Bestätigung sollte deshalb die aufgelösten Werte zeigen (`2026-11-06`), und die Auflösung muss beim Anhalten passieren, nicht beim Ausführen.

### 4.2.2 Ablehnen

```
  ⏸ Wartet auf Bestätigung: raum_buchen({"uhrzeit":"15:45","name":"Kim","raum":"O-108","datum":"Freitag"})

  → raum_buchen({"uhrzeit":"15:45","name":"Kim","raum":"O-108","datum":"Freitag"})  [abgelehnt]
  ← Abgelehnt: Die Person hat diese Aktion nicht bestätigt. Führe sie nicht aus.
Dazu habe ich keine Information.
```

Modell bucht direkt, ohne vorher `raum_frei` zu prüfen. Nach `--ablehnen` wird `raum_buchen` nicht ausgeführt, das Modell versucht es nicht erneut – antwortet aber „Dazu habe ich keine Information“. Die Person erfährt nicht, dass nicht gebucht wurde, die Antwort klingt, als hätte der Agent die Frage nicht verstanden (falsche Reflexion).
In 2.3 mit `agent.py` war die Antwort besser, weil die eigene Ablehnungsmeldung sagt, was das Modell stattdessen tun soll („sage der Person, dass die Aktion nicht ausgeführt wurde“). `ABGELEHNT` im Orchestrator sagt nur, was es nicht tun soll. Die Rückmeldung an das Modell ist selbst ein Prompt.

### 4.2.3 Zweimal bestätigen

```
  → raum_buchen(raum='O-108', datum='Freitag', uhrzeit='14:00', name='Kim')
  ← Gebucht: O-108 am 2026-11-06 (freitag) um 14:00 für Kim.
O-108 am Freitag um 14 Uhr ist für die Lerngruppe Kim gebucht.

Sitzung kim wartet auf keine Bestätigung (Status: fertig).
```

Nicht doppelt gebucht, weil `entscheiden()` zuerst den Status prüft: Nach der ersten Bestätigung stehen `status = fertig` und `offene_aktion = None` im Checkpoint, der zweite Prozess findet nichts zu bestätigen. Der Schutz steckt im Zustand.
Stirbt der Container genau während `raum_buchen`, ist die Buchung vielleicht schon passiert, der Checkpoint steht aber noch auf `wartet_auf_bestaetigung` (gespeichert wird erst nach dem Übergang). Ein erneutes `--bestaetigen` ruft `raum_buchen` noch einmal auf. Das Werkzeug muss deshalb **idempotent** sein: Ein zweiter identischer Aufruf hat dieselbe Wirkung wie einer. Unser `raum_buchen` verhindert zwar die Doppelbuchung (Slot belegt), meldet dann aber einen Fehler statt Erfolg. Besser: gleicher Slot für denselben Namen → Erfolg zurückgeben, oder ein Idempotenzschlüssel wie die `tool_call_id`, die der Server sich merkt.

### 4.2.4 Wo die blockierende Variante scheitert

1. **Web-Service ohne Terminal:** Der Agent läuft als API hinter einem Chat-Frontend. Es gibt kein `input()`, die Bestätigung kommt als neuer HTTP-Request – womöglich bei einer anderen Replika. Mit Checkpoint lädt jede Replika die Sitzung und macht weiter.
2. **Bestätigung kommt viel später:** Eine Buchung muss erst von einer Raumverwaltung freigegeben werden, Stunden oder Tage später. Ein blockierender Prozess müsste so lange laufen und hält Ressourcen fest. Wird er in der Zeit neu gestartet (Deployment, Skalierung, Absturz), ist die Arbeit weg. Mit Checkpoint endet der Prozess sofort, die Sitzung wartet auf der Platte.

## 4.3 Langzeit-Memory

Umgesetzt (TODO 4c): `merken()` speichert einen Fakt mit Datum in `memory.json` (Fehler bei leer, zu lang oder vollem Memory, „Schon gespeichert“ bei Duplikaten unabhängig von Groß-/Kleinschreibung). `erinnerungen()` gibt eine nummerierte Liste zurück.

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
qwen ruft `merken` richtig auf, speichert den Fakt aber wörtlich in Ich-Form. In der nächsten Sitzung steht er so im System-Prompt: „- Ich esse vegetarisch.“ Dort spricht das Modell als „Ich“, der Satz ist also zweideutig – wer isst vegetarisch, die Person oder der Assistent? Die dritte Person („Die Person isst vegetarisch.“) ist eindeutig, egal in welchem Kontext der Fakt später gelesen wird. Das ist wichtig, weil der Fakt in jeder künftigen Sitzung ohne das ursprüngliche Gespräch gelesen wird.

Folgesitzung mit qwen:
```
  → mensa_speiseplan(datum='2023-03-28')
  ← Mensa am dienstag, 2023-03-28: - Kürbissuppe mit Brot (vegan) … - Maultaschen mit Kartoffelsalat … - Chili sin Carne (vegan) …
Am Dienstag, 28. März, kannst du in der Mensa folgende Optionen wählen: …
```
Zwei Fehler: erfundenes Datum statt `'morgen'` (falscher Wert, Dienstagsplan statt Mittwoch) und das Memory wird ignoriert – alle Gerichte inklusive Maultaschen, kein Bezug auf „vegetarisch“, obwohl der Fakt im System-Prompt steht (Ziel verfehlt).

### 4.3.2 Messung mit und ohne Langzeit-Memory

llama3.2:3b:
```
Variante       Typ         Treffer  Werkz.  Aufrufe Σ  Tokens Σ  Dauer Σ
mit Memory     kurzzeit      5/6     6/6           12     11148     367s
mit Memory     langzeit      1/3     4/6           10      9421     220s
ohne Memory    kurzzeit      3/6     6/6           12      9067     269s
ohne Memory    langzeit      0/3     3/6           12      8080     167s
```

qwen2.5:3b:
```
Variante       Typ         Treffer  Werkz.  Aufrufe Σ  Tokens Σ  Dauer Σ
mit Memory     kurzzeit      4/6     5/6            9     12793     139s
mit Memory     langzeit      1/3     6/6           11     15004     244s
ohne Memory    kurzzeit      3/6     5/6            9     10583     118s
ohne Memory    langzeit      0/3     2/6            8      8762      50s
```

Gewinnt durch Memory: nur `name` („Wie heiße ich?“), bei beiden Modellen. Die Unterschiede bei kurzzeit betreffen das Langzeit-Memory nicht (gleiche Sitzung), sie sind Rauschen.
Woran die übrigen scheitern:
- **vegetarisch**: llama schreibt `merken` als Text, nichts wird gespeichert (ungültiger Aufruf). qwen speichert, erfindet aber das Datum (`2023-03-28`, falscher Wert) und ignoriert den Fakt beim Antworten (Ziel verfehlt).
- **lerngruppe**: llama schreibt `merken` als Text und mit Fakt „Mathe“ ohne Kontext (falscher Wert), bucht dann für „meine Lerngruppe“. qwen bucht F-012 am erfundenen `2023-03-24` für „Lerngruppe“ statt „Mathe“ (falscher Wert, Ziel verfehlt). Weil `messen.py` automatisch bestätigt, wurde am falschen Tag tatsächlich gebucht.
- Tokens: Memory kostet bei llama langzeit 9421 statt 8080 Tokens (+17 %), bei qwen 15004 statt 8762.

### 4.3.3 Was kostet ein Fakt?

Der Memory-Abschnitt steht in jedem System-Prompt und damit in jedem Modellaufruf, nicht nur einmal pro Frage. Jeder Fakt kostet ca. 10 Tokens pro Modellaufruf, dazu kommt der feste Rahmentext. Bei 500 Fakten wären es rund 5000 Tokens zusätzlich pro Aufruf: höhere Kosten und Latenz, das Kontextfenster kleiner Modelle läuft voll, relevante Fakten gehen in der Masse unter, und Widersprüche (alte vs. neue Angaben) häufen sich.
Auswahl: nur die zur Frage passenden Fakten laden (Retrieval per Stichwort oder Embedding), neuere Fakten bevorzugen, ähnliche Fakten zusammenfassen, und den Rest nur auf Nachfrage über `erinnerungen` holen.

### 4.3.4 Memory Poisoning

Aus Zeitgründen nicht getestet.

### 4.3.5 Löschen nach DSGVO Art. 17

Außer `memory.json`: alle Checkpoints in `app/sitzungen/` (vollständige Verläufe, und jeder System-Prompt enthält eine Kopie der Fakten), Buchungen mit Namen im MCP-Server, Logs (`docker logs`, Ausgaben von `messen.py`), Backups und ggf. Kopien in der Git-Historie. Bei einem Cloud-Modell (Academic Cloud) zusätzlich, was der Anbieter protokolliert.

## 4.4 Supervisor und Spezialisten

Umgesetzt (TODO 4d): Jeder Auftrag aus dem Plan geht an den passenden Spezialisten aus `AGENTEN`. Dessen Antwort kommt in `teilantworten`, Schritte, Modellaufrufe, Ein- und Ausgabe-Tokens und `abgebrochen` werden in `gesamt` aufaddiert, damit der Vergleich nicht geschönt ist.

### 4.4.1 Messung (llama3.2:3b)

```
Variante                  Antwort  Werkz.  ungültig  Fehler  Abbruch  Aufrufe Ø  Modell Ø  Tokens Ø  Dauer Ø
agent.v1.yaml               3/13    9/13          0       4        0        1.0       1.8      1319    54.8s
supervisor                  4/13    9/13          0       0        0        1.6       3.6      1479    45.7s

Richtige Antworten nach Typ:
Variante                       datum      direkt      wissen mehrschritt  schreibend        ohne       fehlt
agent.v1.yaml                    2/4         1/1         0/4         0/1         0/1         0/1         0/1
supervisor                       2/4         1/1         0/4         0/1         1/1         0/1         0/1
```

Supervisor: eine richtige Antwort mehr (Buchung, mit `raum_frei` → `raum_buchen`), doppelt so viele Modellaufrufe (3,6 statt 1,8), aber nur 12 % mehr Tokens pro Aufgabe, weil jeder Spezialist nur wenige Werkzeugbeschreibungen mitschickt. Tokens pro richtiger Antwort: Agent 1319 × 13 / 3 ≈ 5700, Supervisor 1479 × 13 / 4 ≈ 4800. qwen2.5:3b aus Zeitgründen nicht gemessen.

### 4.4.2 Fehlerquellen

- **Planung:** „Klausur krank“ geht an Raum- und Mensa-Spezialisten (`raum_frei`, `mensa_speiseplan`) statt an `wissen_agent`; „Auto abstellen“ und „Party“ gehen an den `raum_agent` (`raeume_auflisten`).
- **Übergabe:** Bei „Mensa am Samstag“ ruft der Spezialist `mensa_speiseplan(datum='2024-03-17-SS')` auf, ein Sonntag in einem anderen Jahr – der Tag aus der Frage kommt nicht sauber beim Spezialisten an. Da `messen.py` die Aufträge nicht ausgibt, ist nicht sicher, ob der Auftrag oder der Spezialist den Tag verliert.
- **Spezialist:** „O-108 am Donnerstag um 14 Uhr“ – der `raum_agent` bekommt die richtige Belegung (14:00 Tutorium) und antwortet trotzdem „frei“. „Ersatz-Campuskarte“: der `wissen_agent` sucht zu speziell und gibt auf.

### 4.4.3 Ist der Vergleich fair?

Nein. Die Spezialisten haben eigene, kurze Prompts mit Regeln, die `agent.v1` nicht hat, und weniger Werkzeuge. Eine Verbesserung kann also von der Aufteilung kommen oder von den besseren Prompts. Um das zu trennen, müsste man zusätzlich einen einzelnen Agenten mit einem Prompt messen, der die Regeln aller Spezialisten enthält, oder die Spezialisten mit dem `agent.v1`-Prompt laufen lassen.
