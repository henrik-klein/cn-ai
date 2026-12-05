## Zusatz: ReAct ohne Function Calling

Prompt: `react.v3.yaml` (Werkzeuge und Format nur im System-Prompt, `stop=["Observation:"]`)

| Modell | Variante | Treffer | ungültig | Abbruch | Modell Ø | Tokens Ø | Tokens pro Treffer | Dauer Ø |
|---|---|---|---|---|---|---|---|---|
| llama | agent.v1 | 3/13 | 0 | 0 | 1.8 | 1319 | ca. 5700 | 31.5 s |
| llama | react | 6/13 | 0 | 1 | 2.6 | 3082 | ca. 6700 | 17.5 s |
| qwen | agent.v1 | 4/13 | 0 | 0 | 1.6 | 1783 | ca. 5800 | 12.8 s |
| qwen | react | 5/13 | 12 | 2 | 2.4 | 2912 | ca. 7600 | 16.0 s |

**Robuster**
- llama: ReAct (6 vs. 3), weil llamas Function Calling schwach ist (Aufrufe oft als Text); ReAct verlangt genau Text
- qwen: Function Calling, ReAct trifft kaum mehr, macht aber 12 Formatfehler statt 0

**Billiger**
- Function Calling bei beiden Modellen: ReAct braucht 2–2,5x so viele Tokens pro Aufgabe (Werkzeugliste, Beispiele, Thoughts)
- pro richtiger Antwort bei llama fast gleich, bei qwen deutlich teurer

**Fehler, die nur in der Textvariante auftreten**
- fehlende Markierung: qwen schreibt „Dazu habe ich keine Information.“ ohne `Final Answer:` → Parser erkennt die Antwort nicht → Schleife bis zum Abbruch
- Format aus dem Prompt wörtlich übernommen