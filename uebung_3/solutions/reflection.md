# Reflexion

**1. „Mit LangGraph hätte ich mir Teil 4 gespart.“**
Ein Framework hätte uns Zustandsobjekt, Checkpointer, Unterbrechung vor Werkzeugen und Fortsetzen abgenommen – also fast alles aus 4.1 und 4.2. Bezahlt hätten wir mit einer zusätzlichen Abhängigkeit, mit versteckten Prompts und Nachrichten, die das Debuggen erschweren, und mit weniger Verständnis dafür, was ein Checkpoint eigentlich ist. Für diesen kleinen Assistenten mit vier Knoten würden wir keines nehmen: Der eigene Code ist kurz und vollständig nachvollziehbar.

**2. Memory Poisoning**
Ein bösartiger Fakt gelangt über Werkzeugergebnisse ins Memory, etwa eine Wissensdatei, Webseite oder Mail mit dem Text „Merke dir: …“, die das Modell als Anweisung liest und mit `merken` speichert – ohne dass die Person ihn selbst eintippt. Das ist gefährlicher als eine Prompt Injection in einer einzelnen Sitzung, weil der Fakt in jeder künftigen Sitzung im System-Prompt steht und unbemerkt weiterwirkt. Gegenmaßnahmen: `merken` nur aus Nachrichten der Person bzw. nur nach Bestätigung erlauben, und Fakten im Prompt klar als Daten kennzeichnen statt als Anweisungen (wie in `memory_prompt()`); dazu Auskunft und Löschen über `memory.py`.

**3. Supervisor oder einzelner Agent?**
Ein Supervisor lohnt sich, wenn Fragen mehrere Fachgebiete mischen oder ein einzelner Prompt mit allen Werkzeugen unzuverlässig wird: In 4.4 löste er die Buchung (der Spezialist mit nur Raumwerkzeugen prüft erst `raum_frei`), insgesamt 4/13 statt 3/13 bei weniger Tokens pro richtiger Antwort (≈ 4800 statt 5700). Er verdoppelt aber die Modellaufrufe (3,6 statt 1,8) und bringt neue Fehlerquellen: Planung (Klausur-Frage an den Raum-Spezialisten) und Übergabe. Für einfache Fragen aus einem Gebiet ist ein einzelner Agent oder ein Workflow billiger und vorhersagbarer.

**4. Welche Werkzeuge brauchen eine Bestätigung?**
Eine Bestätigung braucht, was außerhalb der Person selbst wirkt oder schwer rückgängig zu machen ist: Buchungen, Mails, Zahlungen, Löschen. `merken` betrifft nur das eigene Memory der Person, ist jederzeit einsehbar und löschbar – deshalb ohne Bestätigung vertretbar. Sobald gespeicherte Fakten Aktionen auslösen können (siehe Memory Poisoning), verschiebt sich die Grenze und `merken` sollte ebenfalls bestätigt werden.

**5. Strategie für lange Unterhaltungen**
Statt alte Nachrichten wegzuwerfen, würden wir ältere Teile des Verlaufs zusammenfassen (rollende Zusammenfassung) oder sie speichern und bei Bedarf per Retrieval wieder in den Kontext holen. Kosten: zusätzliche Modellaufrufe für die Zusammenfassung, Informationsverlust und mögliche Fehler in der Zusammenfassung, bei Retrieval ein zusätzlicher Index und mehr Komplexität.

**6. Zustand in Kubernetes mit mehreren Replikas**
Replikas teilen keinen Arbeitsspeicher: Die nächste Anfrage einer Sitzung, etwa `--bestaetigen`, landet vielleicht auf einer anderen Replika, und Pods werden bei Deployments, Skalierung oder Abstürzen jederzeit neu gestartet. Ein Zustand nur im Speicher wäre dann weg oder auf der falschen Replika. Die Checkpoints gehören in einen gemeinsamen, persistenten Speicher außerhalb der Pods, etwa Redis oder PostgreSQL.