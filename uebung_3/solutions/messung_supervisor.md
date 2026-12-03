# Messung 4.4: Supervisor gegen agent.v1

Rohdaten: [llama3.2:3b](supervisor_llama.txt) · [qwen2.5:3b](supervisor_qwen.txt)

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

## 4.4.2 Fehlerquellen im Multi-Agent-Setup

`messen.py` zeigt den Plan nicht an, der Spezialist ist an den benutzten Werkzeugen erkennbar.

**Planung (falscher oder kein Spezialist)**
- „Wer sitzt in Raum F-201?“ (llama) → `raeume_auflisten`, also Raum-Spezialist statt Wissen, obwohl der Supervisor-Prompt das ausdrücklich dem Wissen zuordnet
- „Wo kann ich mein Auto abstellen?“ (llama) → Raum statt Wissen
- „Ich bin am Tag meiner Klausur krank“ (llama) → `raum_frei`, `mensa_speiseplan`, `suche_wissen`: mehrere Spezialisten für eine Frage
- „Wie viel ist 17 mal 23?“ (beide) → „keine Information“, obwohl der Supervisor Rechenaufgaben laut Prompt selbst lösen soll

**Übergabe (Auftrag verliert eine Angabe)**
- im Messlauf nicht direkt sichtbar, weil der Plan fehlt
- Verdacht qwen: „Buche mir O-108 …“ → nur `raum_frei`, keine Buchung; entweder ist „buchen“ bei der Übergabe verloren gegangen oder der Spezialist hat es ignoriert
- im Einzellauf von `supervisor.py` war die Übergabe vollständig („O-108, Donnerstag, 14 Uhr, frei?“)

**Spezialist**
- „Ist O-108 am Donnerstag um 14 Uhr frei?“ (llama) → Ergebnis „14:00 belegt“, Antwort „frei“ (Ziel verfehlt)
- „Hat die Mensa am Samstag offen?“ (beide) → Werkzeug sagt „geschlossen“, Antwort „offen“ (Ziel verfehlt)
- Mensa-Spezialist (llama) setzt Daten wie `2024-03-29-FT` ein (falsche Werte), Poka-Yoke rettet nur den Wochentag

## Auffälligkeiten

- **Falscher Treffer (llama):** Die Buchungsaufgabe zählt als ✓, gebucht wurde aber nichts („Leider habe ich keine Möglichkeit, … zu buchen“). Die Prüfung findet „Buchung“ im Antworttext
- **qwen supervisor:** viele Aufgaben mit 0 Werkzeugaufrufen, aber über 10 s Dauer → Spezialist läuft, schlägt aber nicht nach (falsche Reflexion)
- **qwen-Daten:** durchgehend 2023, nie `heute()` aufgerufen; Treffer nur, weil Speiseplan und Belegung am Wochentag hängen
- **wissen 0/4** in allen Varianten: Die Aufteilung behebt die zu kurze Suche nicht
