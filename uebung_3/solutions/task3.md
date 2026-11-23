# Aufgabe 3

Ausgangsstand: Teil 2 (mit `tage_bis` und `raum_buchen`). Jeder Hebel einzeln gemessen, beide Modelle.

- **Prompt:** `prompts/agent.v2.yaml` – kurze Wenn-dann-Regeln gegen die Fehler aus 1.2/1.3, bewusst ohne Beispielabläufe und Beispieldaten (ein erster Entwurf mit Beispielen führte dazu, dass llama „Heute ist Montag, der 2024-03-04“ aus dem Beispiel abschrieb).
- **Werkzeug (Poka-Yoke):** `raum_frei`, `raum_buchen` und `mensa_speiseplan` akzeptieren `heute`, `morgen`, `übermorgen` oder einen Wochentag, eine angehängte Uhrzeit wird ignoriert. Docstrings angepasst, Beispieldatum `2026-11-05` entfernt.
- **Workflow:** `workflow.py` unverändert gegen den Agenten gemessen.

## Messung A: Prompt-Hebel und Workflow (Stand Teil 2)

### llama3.2:3b

```
Variante                  Antwort  Werkz.  ungültig  Fehler  Abbruch  Aufrufe Ø  Modell Ø  Tokens Ø  Dauer Ø
agent.v1.yaml               2/13    9/13          0       4        0        0.8       1.8      1291    43.7s
agent.v2.yaml               4/13   10/13          0       3        0        1.1       2.1      1715    50.7s
workflow                    5/13    7/13          0       3        0        0.7       2.0       447    13.5s

Richtige Antworten nach Typ:
Variante                       datum      direkt      wissen mehrschritt  schreibend        ohne       fehlt
agent.v1.yaml                    1/4         1/1         0/4         0/1         0/1         0/1         0/1
agent.v2.yaml                    2/4         1/1         0/4         0/1         0/1         0/1         1/1
workflow                         2/4         0/1         1/4         0/1         0/1         1/1         1/1
```

v1 schlechter als in 1.3 (3 → 2): mit `raum_buchen` und `tage_bis` mehr Werkzeuge, Modell ruft bei „Klausur krank“ `raum_buchen` auf. Mehr Werkzeuge = mehr Verwechslung und mehr Tokens (1291 statt 960).
v2: +2 bei Samstag und Party, also wo „nur aus Werkzeugen antworten“ greift. Datumsregel und Weitersuchen werden ignoriert, Wissen bleibt 0/4. 33 % mehr Tokens.
Workflow: beste Antworten, ein Drittel der Tokens, dreimal schneller. Gewinnt, wenn eine Frage klar in eine Kategorie passt; verliert, wenn es keinen passenden festen Pfad gibt (Seminarraum → `raum_frei` statt `raeume_auflisten`). Scheitert bei Raumfragen an `datum='2026-11-04T14:00:00'` (angehängte Uhrzeit).

### qwen2.5:3b

```
Variante                  Antwort  Werkz.  ungültig  Fehler  Abbruch  Aufrufe Ø  Modell Ø  Tokens Ø  Dauer Ø
agent.v1.yaml               5/13    8/13          0       0        0        0.7       1.6      1765    14.5s
agent.v2.yaml               5/13   10/13          0       2        1        1.4       2.2      2911    17.8s
workflow                    2/13    7/13          0       1        0        0.8       2.0       432     9.5s

Richtige Antworten nach Typ:
Variante                       datum      direkt      wissen mehrschritt  schreibend        ohne       fehlt
agent.v1.yaml                    2/4         1/1         0/4         0/1         1/1         0/1         1/1
agent.v2.yaml                    2/4         1/1         0/4         0/1         1/1         0/1         1/1
workflow                         1/4         0/1         0/4         0/1         0/1         0/1         1/1
```

Spiegelverkehrt zu llama: qwen ist als Agent am besten (5/13), llama im Workflow (5/13).
qwen plant mehrschrittig (Buchung: `raum_frei` → `raum_buchen` ✓, Prüfungsanmeldung: `heute` → `tage_bis`), erfindet aber Daten (`2023-11-27` statt `heute()`, Frist `2026-11-15` geraten statt gesucht).
Mit v1 sucht qwen nie (Wissen 0/4, meist 0 Aufrufe, sofort „keine Information“).
v2: qwen sucht jetzt weiter, aber mit Wortkombinationen statt einem Wort → 7 Aufrufe bei „Klausur krank“, Abbruch am Schrittlimit. Gleich viele richtige Antworten, 65 % mehr Tokens.
Workflow mit qwen: falsches Routing und falsche Daten, danach fast immer „keine Information“.

## Messung B: Werkzeug-Hebel Poka-Yoke

### llama3.2:3b

```
Variante                  Antwort  Werkz.  ungültig  Fehler  Abbruch  Aufrufe Ø  Modell Ø  Tokens Ø  Dauer Ø
agent.v1.yaml               3/13    9/13          0       4        0        1.0       1.8      1319    36.0s
workflow                    6/13    7/13          0       1        0        0.7       2.0       452    13.0s

Richtige Antworten nach Typ:
Variante                       datum      direkt      wissen mehrschritt  schreibend        ohne       fehlt
agent.v1.yaml                    2/4         1/1         0/4         0/1         0/1         0/1         0/1
workflow                         3/4         0/1         1/4         0/1         0/1         1/1         1/1
```

v1: 2 → 3, Workflow: 5 → 6. Datumsfragen besser bei beiden.
Modell übergibt jetzt `datum='Freitag'`, `'Samstag'`, `'heute'` statt Daten zu raten oder `2026-11-05` aus der Beschreibung abzuschreiben. Buchung landet auf dem richtigen Tag (2026-11-06).
Fehler verschieben sich von falschen Werten zu falscher Reflexion: richtiger Speiseplan, aber „vegane Currywurst“; „geschlossen“ wird zu „keine Information“; erfolgreiche Buchung wird mit „keine Information“ beantwortet.
Workflow: Raumfrage jetzt richtig (`T14:00:00` wird toleriert).
Nebenwirkung: `raum_buchen(datum='heute')` bei „Klausur krank“ und „Party“ ist jetzt gültig, gebucht wurde nur nicht, weil der Slot belegt war. Fehlertolerante Werkzeuge machen die Bestätigung für Schreibaktionen noch wichtiger.

### qwen2.5:3b

```
Variante                  Antwort  Werkz.  ungültig  Fehler  Abbruch  Aufrufe Ø  Modell Ø  Tokens Ø  Dauer Ø
agent.v1.yaml               4/13    8/13          0       0        0        0.6       1.6      1783    12.5s
workflow                    2/13    7/13          0       1        0        0.8       2.0       432     9.6s

Richtige Antworten nach Typ:
Variante                       datum      direkt      wissen mehrschritt  schreibend        ohne       fehlt
agent.v1.yaml                    1/4         1/1         0/4         0/1         1/1         0/1         1/1
workflow                         1/4         0/1         0/4         0/1         0/1         0/1         1/1
```

Poka-Yoke hilft qwen nicht: qwen übergibt nie „heute“ oder „Freitag“, sondern erfundene, gültige Daten (`2023-03-27`, `2023-04-13`). Das Werkzeug behebt nur Formatfehler, keine falschen Werte. v1 5 → 4 ist eher Rauschen: geänderter Docstring → qwen rät andere Daten.

## Überblick

| Variante | llama Teil 2 | llama Poka-Yoke | qwen Teil 2 | qwen Poka-Yoke |
|---|---|---|---|---|
| agent.v1 | 2/13 | 3/13 | 5/13 | 4/13 |
| agent.v2 | 4/13 | – | 5/13 | – |
| workflow | 5/13 | 6/13 | 2/13 | 2/13 |

## 3.1 Welcher Hebel hat bei welchem Aufgabentyp am meisten gebracht?

- **Poka-Yoke bei Datum (llama):** Agent 1/4 → 2/4, Workflow 2/4 → 3/4. llama übergibt jetzt `Freitag`/`heute` statt zu raten, Buchung landet auf dem richtigen Tag. Bei qwen wirkungslos, weil qwen gültige Daten erfindet.
- **Prompt v2 (nur llama):** 2/13 → 4/13, bei Datum (Mensa am Samstag) und „fehlt“ (Party → „keine Information“) – „nur aus Werkzeugen antworten“ greift. Datumsregeln und Weitersuchen werden ignoriert. Bei qwen gleich viele richtige Antworten (5/13): qwen sucht zwar weiter, aber mit Wortkombinationen → Abbruch am Limit. Kosten: +33 % (llama) bzw. +65 % (qwen) Tokens.
- **Wissen** bleibt bei allen Agent-Varianten 0/4 – kein Hebel bringt die Modelle dazu, mit einem Wort zu suchen und dann `lies_datei` aufzurufen. Nur der Workflow schafft 1/4.

## 3.2 Workflow oder Agent?

Der Workflow gewinnt, wenn eine Frage klar in eine Kategorie passt (Mensa heute, Ersatz-Campuskarte, 17 × 23): Der Code legt den Pfad fest, das Modell muss nur einen Schritt ausfüllen. Er verliert, wenn es keinen passenden Pfad gibt (Seminarraum mit den meisten Plätzen → `raum_frei` statt `raeume_auflisten`, Buchung → kein Buchungspfad).
Der Agent gewinnt, wenn mehrere Schritte in wechselnder Reihenfolge nötig sind (qwen: Buchung `raum_frei` → `raum_buchen`) – aber nur, wenn das Modell gut genug plant.

## 3.3 Welches Modell für Agent, welches für Workflow?

- **Workflow: llama3.2:3b** – 6/13 mit Poka-Yoke, bei qwen nur 2/13. llama füllt einzelne Schritte besser aus, plant aber selbst nie mehr als einen Schritt.
- **Agent: qwen2.5:3b** – 5/13 (llama 2/13), plant mehrschrittig, bucht korrekt, dazu dreimal schneller (14,5 s vs. 43,7 s).
- Insgesamt würde ich bei diesen kleinen Modellen den **Workflow mit llama** nehmen: beste Trefferquote, ein Drittel der Tokens, planbare Kosten.

## 3.4 Academic Cloud

Übersprungen (kein Zugang).