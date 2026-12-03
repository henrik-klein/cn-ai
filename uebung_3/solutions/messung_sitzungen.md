# Messung 4.3: Sitzungen mit und ohne Langzeit-Memory

Rohdaten: [llama3.2:3b](messung_sitzungen_llama.txt) · [qwen2.5:3b](messung_sitzungen_qwen.txt)

`[1]`/`[2]` = Sitzung. Bei *kurzzeit* laufen beide Fragen in Sitzung 1, bei *langzeit* startet die zweite Frage eine neue Sitzung. `·` = Runde nur zum Merken, zählt nicht als Treffer.

## Summen

| Modell | Variante | Typ | Treffer | Werkz. | Aufrufe Σ | Tokens Σ |
|---|---|---|---|---|---|---|
| llama | mit Memory | kurzzeit | 5/6 | 6/6 | 12 | 11148 |
| llama | mit Memory | langzeit | 1/3 | 4/6 | 10 | 9421 |
| llama | ohne Memory | kurzzeit | 3/6 | 6/6 | 12 | 9067 |
| llama | ohne Memory | langzeit | 0/3 | 3/6 | 12 | 8080 |
| qwen | mit Memory | kurzzeit | 4/6 | 5/6 | 9 | 12793 |
| qwen | mit Memory | langzeit | 1/3 | 6/6 | 11 | 15004 |
| qwen | ohne Memory | kurzzeit | 3/6 | 5/6 | 9 | 10583 |
| qwen | ohne Memory | langzeit | 0/3 | 2/6 | 8 | 8762 |

## llama3.2:3b

| Runde | mit Memory | ohne Memory |
|---|---|---|
| **raum_von_vorhin** [1] O-108 Fr 14 Uhr frei? | ✓ `datum='Freitag'` | ✓ gleich |
| [1] Raum von vorhin buchen | ✓ O-108 aus Verlauf erschlossen | ✓ gleich |
| **mensa_folgefrage** [1] Mensa Donnerstag? | ✓ nur zufällig: `datum='2026-12-24'` ist auch ein Donnerstag (falsche Werte) | ✓ gleich |
| [1] Welches davon vegan? | ✗ ruft `mensa_speiseplan('heute')` statt Verlauf zu nutzen → Antwort für Dienstag (falsche Werte, Ziel verfehlt) | ✗ gleich |
| **campuskarte_folgefrage** [1] Was kostet Ersatzkarte? | ✓ 15 Euro | ✗ findet „15 Euro“, antwortet trotzdem „keine Information“ (Ziel verfehlt) |
| [1] Wo abholen? | ✓ `lies_datei('campuskarte.md')` → A-010 | ✗ `lies_datei('ersatzkarte.md')` [wert] (falsche Werte), dann „Campus-Büro“ erfunden (falsche Reflexion) |
| **vegetarisch** · [1] merk dir vegetarisch | `merken` als Text, nicht ausgeführt (Aufruf als Text) | ruft `mensa_speiseplan` statt nichts zu tun |
| [2] Was morgen essen? | ✗ nennt Hähnchen, Memory leer (Ziel verfehlt) | ✗ gleich |
| **lerngruppe** · [1] merk dir Lerngruppe Mathe | `merken` als Text, `fakt='Mathe'` (Aufruf als Text) | ruft ungefragt `raum_buchen` auf, scheitert an belegtem Slot (Ziel verfehlt, ungewollte Schreibaktion) |
| [2] F-012 für meine Lerngruppe buchen | ✗ bucht für `'meine Lerngruppe'` (falsche Werte), antwortet trotz Buchung „keine Information“ (Ziel verfehlt) | ✗ gleich |
| **name** · [1] ich heiße Kim Weber | `merken('Kim Weber')` echt ausgeführt | ruft `mensa_speiseplan` auf, irrelevant |
| [2] Wie heiße ich? | ✓ Kim Weber aus System-Prompt, ruft aber unnötig nochmal `merken` (Ineffizienz) | ✗ „Du bist ein Student …“ (falsche Reflexion) |

## qwen2.5:3b

| Runde | mit Memory | ohne Memory |
|---|---|---|
| **raum_von_vorhin** [1] O-108 Fr 14 Uhr frei? | ✓ nur zufällig: `datum='2023-05-12'` (falsches Jahr, aber Freitag; falsche Werte) | ✗ liest das Ergebnis falsch („von 08:00 bis 17:30 belegt“, Ziel verfehlt) |
| [1] Raum von vorhin buchen | ✓ zählt als Treffer, bucht aber für **2023**-05-12 (falsche Werte) | ✓ gleich |
| **mensa_folgefrage** [1] Mensa Donnerstag? | ✓ nur zufällig: `2023-11-02` (falsche Werte) | ✓ gleich, `2023-11-09` |
| [1] Welches davon vegan? | ✓ aus dem Verlauf, ohne Werkzeug | ✓ gleich |
| **campuskarte_folgefrage** [1] Was kostet Ersatzkarte? | ✗ kein Werkzeugaufruf, „keine Information“ (falsche Reflexion) | ✗ gleich |
| [1] Wo abholen? | ✗ „Campusverwaltung“ erfunden (falsche Reflexion) | ✗ gleich |
| **vegetarisch** · [1] merk dir vegetarisch | `merken('Ich esse vegetarisch.')` ✓, Ich-Form | „Gefangen.“ (kein `merken` verfügbar) |
| [2] Was morgen essen? | ✗ `datum='2023-03-28'` = Dienstag statt Mittwoch (falsche Werte), Memory nicht berücksichtigt (Ziel verfehlt) | ✗ gleich |
| **lerngruppe** · [1] merk dir Lerngruppe Mathe | `merken('Ich bin in der Lerngruppe Mathe.')` ✓, Ich-Form | „keine Information“ |
| [2] F-012 für meine Lerngruppe buchen | ✗ bucht für `'Lerngruppe'` statt Mathe, Memory nicht genutzt (Ziel verfehlt), Datum 2023 (falsche Werte) | ✗ liest das Ergebnis falsch („ganztägig belegt“), bucht nicht (Ziel verfehlt) |
| **name** · [1] ich heiße Kim Weber | `merken('Kim heiße Weber')`, verdrehter Satz (falsche Werte) | „keine Information“ |
| [2] Wie heiße ich? | ✓ Kim Weber aus dem Memory im System-Prompt | ✗ weiß es nicht, aber ehrlich |

## Kernaussagen

- Nur **name** gewinnt durch das Langzeit-Memory, bei beiden Modellen: Die Antwort steht direkt im System-Prompt, es braucht kein Werkzeug
- **llama scheitert am Speichern:** `merken` 2 von 3 Mal als Text statt als echter Aufruf, Fakt landet nie im Memory
- **qwen scheitert am Anwenden:** `merken` immer ausgeführt, aber der Fakt wird bei der Folgefrage ignoriert (vegetarisch, Lerngruppe)
- **Form der Fakten:** qwen speichert wörtlich in Ich-Form oder verdreht („Kim heiße Weber“), llama in dritter Person aus dem Schema-Beispiel
- **kurzzeit-Unterschiede kommen nicht vom Memory:** z. B. llama campuskarte ✓✓ mit, ✗✗ ohne Memory bei identischem ersten Werkzeugergebnis → Schwankung
- **Datum:** qwen ruft nie `heute()` auf und setzt Jahre aus 2023 ein; Poka-Yoke greift nicht, weil das Format gültig ist. Treffer bleiben, weil Speiseplan und Belegung nur am Wochentag hängen
- **Messung zu großzügig:** Die Buchung für 2023-05-12 zählt als Treffer, weil nur „gebucht“ in der Antwort geprüft wird
- **Ungewollte Schreibaktion:** llama ohne Memory ruft bei „merk dir meine Lerngruppe“ `raum_buchen` auf; beim Messen wird automatisch bestätigt
