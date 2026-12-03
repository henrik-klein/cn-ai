# Aufgabe 3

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

#### 3.1

- Prompt v2: hilft bei *datum* (1 → 2) und *fehlt* (0 → 1).
- Prompt v2: bei *wissen* kein Effekt.
- Workflow: hilft bei *wissen* (0 → 1) und *ohne* (0 → 1), weil die Suche mit `lies_datei` fest im Code steht.
- Workflow: verliert bei *direkt* (1 → 0).
- *wissen* bleibt bei allen Varianten der schwächste Typ.
- *mehrschritt* und *schreibend* scheitern überall.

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

#### 3.1

- Prompt v2: keine zusätzliche richtige Antwort (5 → 5).
- Prompt v2: mehr Werkzeugnutzung (Werkz. 8 → 10), aber +65 % Tokens und 1 Abbruch.
- Workflow: schlechter als der Agent (2/13), verliert bei *datum*, *direkt* und *schreibend*.
- *schreibend*: Agent bucht erfolgreich, Workflow kann gar nicht buchen (keine Kategorie dafür).
- *wissen* bleibt bei allen Varianten 0/4.

## 3.2 Workflow vs. Agent

1. **Workflow gewinnt**
   - *wissen* (llama 1/4 vs. 0/4): Der Code erzwingt `suche_wissen` → `lies_datei`, der Agent bricht die Suche zu früh ab.
   - *fehlt*: Ohne passende Kategorie gibt es keinen Kontext → „keine Information“, nichts wird erfunden.
   - Kosten: immer genau 2 Modellaufrufe, ca. 1/3 der Tokens und deutlich schneller.
2. **Agent gewinnt**
   - *schreibend* (qwen 1/1 vs. 0/1): Der Workflow hat keinen Pfad zum Buchen.
   - *direkt* (1/1 vs. 0/1): Eine falsche Einordnung ist im Workflow endgültig, der Agent wählt das Werkzeug frei.
   - *mehrschritt* wäre nur mit Schleife lösbar (Suche + `tage_bis`), scheitert aber auch beim Agenten.
3. **Unterschied**
   - Fester Pfad: vorhersagbar und billig, aber nur ein Versuch und nur, was vorher als Kategorie eingeplant ist.
   - Schleife: flexibel und kann nachsuchen oder korrigieren, aber nur, wenn das Modell sich dafür entscheidet.
   - Datumsrechnung bleibt in beiden Varianten beim Modell (Router bzw. Agent) → *datum* scheitert überall.

## 3.3 Modellwahl

1. **Agent → qwen2.5:3b**
   - Mehr Treffer: 5/13 vs. 2/13 (agent.v1).
   - 0 Fehlerergebnisse vs. 4 bei llama → sauberere Werte in den Aufrufen.
   - 3x schneller: 14,5 s vs. 43,7 s pro Aufgabe.
   - Bucht als Einziger erfolgreich (*schreibend* 1/1).
2. **Workflow → llama3.2:3b**
   - Mehr Treffer: 5/13 vs. 2/13.
   - Tokens fast gleich (447 vs. 432), Dauer vertretbar (13,5 s vs. 9,5 s).
   - Vermutlich, weil llama den strengen Antwort-Prompt lockerer auslegt (z. B. rechnet 17 × 23 trotzdem), qwen hält sich strikt daran.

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

## Überblick

| Variante | llama Teil 2 | llama Poka-Yoke | qwen Teil 2 | qwen Poka-Yoke |
|---|---|---|---|---|
| agent.v1 | 2/13 | 3/13 | 5/13 | 4/13 |
| agent.v2 | 4/13 | – | 5/13 | – |
| workflow | 5/13 | 6/13 | 2/13 | 2/13 |
