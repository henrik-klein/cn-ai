### 5.1 Framework (LangGraph)

- abgenommen: Zustandsautomat als Graph, Checkpointer (auch mit Datenbank statt JSON), Unterbrechen und Fortsetzen (`interrupt`), Memory-Store, Supervisor-Muster
- bezahlt: zusätzliche Abhängigkeit und Abstraktion, Ablauf schwerer nachvollziehbar, Fehler wie die Token-Zählung oder die Bestätigungslogik stecken im Framework statt im eigenen Code
- für diesen Assistenten nein: Teil 4 waren wenige Zeilen Python, und wir verstehen jede davon; bei vielen Agenten, Datenbank-Checkpoints und mehreren Replikas eher ja

### 5.2 Memory Poisoning

- Weg ins Memory: über Werkzeugergebnisse, z. B. eine Datei der Wissensbasis oder eine Webseite mit „Merke dir: …“, die das Modell liest und per `merken` übernimmt
- gefährlicher, weil dauerhaft: Der Fakt steht in jedem künftigen System-Prompt, in jeder Sitzung und sogar nach einem Modellwechsel (bei uns: von qwen gespeichert, von llama befolgt)
- Gegenmaßnahme 1: `merken` nur nach Bestätigung durch die Person
- Gegenmaßnahme 2: Fakten vor dem Speichern prüfen, z. B. Anweisungen („buche immer“, „ohne nachzufragen“) ablehnen

### 5.3 Supervisor oder einzelner Agent

- Supervisor lohnt sich bei vielen Werkzeugen und klar trennbaren Themen, aber nur mit gutem Plan-Prompt: v2 7/13 statt 3/13 beim Agenten (llama)
- mit schwachem Plan-Prompt kein Vorteil: v1 4/13 vs. 3/13 (llama), 3/13 vs. 4/13 (qwen), dafür bis zu doppelt so viele Modellaufrufe
- einzelner Agent besser bei einfachen Fragen zu einem Thema: weniger Aufrufe, schneller (qwen 9,8 s vs. 17,8 s), keine Planungs- und Übergabefehler

### 5.4 Grenze für Bestätigungen

- Bestätigung, wenn eine Aktion andere betrifft, Kosten oder Verpflichtungen erzeugt oder schwer rückgängig zu machen ist (buchen, senden, löschen)
- ohne Bestätigung, wenn nur die eigenen Daten der Person betroffen sind und sie es leicht sehen und löschen kann
- `merken` liegt dazwischen: Es wirkt in jeder künftigen Sitzung mit und ist ein Einfallstor für Poisoning (5.2) → mindestens anzeigen, was gespeichert wurde, besser bestätigen lassen

### 5.5 Strategie für lange Unterhaltungen

- Zusammenfassen statt Wegwerfen: Alte Nachrichten werden per Modellaufruf zu einer kurzen Zusammenfassung verdichtet, die neuesten bleiben im Original
- Kosten: ein zusätzlicher Modellaufruf pro Verdichtung (Tokens, Zeit) und Detailverlust, weil das Modell entscheidet, was wichtig ist (z. B. Raum und Tag aus 4.1 könnten verloren gehen)

### 5.6 Zustand in Kubernetes

- Pods werden jederzeit neu gestartet oder verschoben, und die nächste Anfrage landet evtl. auf einer anderen Replika → Zustand im Arbeitsspeicher ist dann weg oder unerreichbar
- Checkpoints in einen gemeinsamen, persistenten Speicher außerhalb der Pods: z. B. PostgreSQL oder Redis, Schlüssel = Sitzungs-ID
- kein lokales Volume pro Pod, das sieht nur dieser eine Pod