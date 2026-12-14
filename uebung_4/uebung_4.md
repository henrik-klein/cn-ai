# Übung 4 · Der Campus-Assistent im Cluster

**Cloud-native AI · WS 2026/27 · Praktikumsabgabe P4**

- **Start:** Übung am Dienstag, 08.12.2026, 11:30, O/201
- **Abgabe:** Dienstag bis 11:30 in Moodle, Abnahme danach in der Übung. **Termin A: Dienstag, 15.12.2026. Termin B: Dienstag, 22.12.2026.** Welcher Termin für eure Gruppe gilt, steht in der Moodle-Aufgabe.
- **Arbeitsform:** einzeln oder zu zweit, wie in der Moodle-Gruppeneinteilung eingetragen
- **Aufwand:** etwa 5 bis 6 Stunden für den Kern, dazu etwa 2 Stunden für den Zusatz. Rechnet Wartezeit für Downloads und Messungen dazu, in der ihr anderes erledigen könnt.

---

## Worum es geht

In den Laboren zu VL 9 und VL 10 habt ihr Kubernetes und einen eigenen Model Server kennengelernt, mit fertigen Manifesten und einem Modell, das für einen Agenten zu klein ist. Jetzt zieht euer eigenes System um: der Campus-Assistent aus Übung 3 mit Agent, MCP-Server, Orchestrator, Checkpoints und Memory. Er läuft danach komplett in eurem kind-Cluster, mit einem eigenen Model Server statt Ollama, als Web-Service mit zwei Replikas.

Dabei stoßt ihr auf die Fragen, die ihr in Übung 3 in der Reflexion schon beantwortet habt: Was passiert mit den Checkpoints in `sitzungen/`, wenn zwei Pods laufen? Mit den Buchungen, die der MCP-Server in einem Dict im Arbeitsspeicher hält? Und was, wenn `raum_buchen` nach einem Neustart ein zweites Mal läuft? Diesmal beantwortet ihr sie im Cluster, mit einem Test, der zuerst scheitert und am Ende durchläuft. Danach provoziert ihr Ausfälle und messt, wie schnell euer Model Server mit echten Anfragen des Agenten ist. Grundlage sind die Skripte und Labore zu **VL 9** (Kubernetes) und **VL 10** (Model Serving).

| Teil | Inhalt | Aufwand | |
|---|---|---|---|
| **1** | Das System im Cluster | ca. 1,5 h | Kern |
| **2** | Zustand für mehrere Replikas | ca. 1,5 h | Kern |
| **3** | Ausfälle provozieren | ca. 1 h | Kern |
| **4** | Den eigenen Model Server messen | ca. 45 min | Kern |
| **5** | README mit Ergebnissen und Reflexion | ca. 45 min | Kern |
| **Z** | Zusatz: Ein Signal fürs Autoscaling | ca. 2 h | Zusatz |

## Voraussetzungen

- **Übung 3 läuft:** TODO 1 bis 4c sind umgesetzt, `orchestrator.py` hält vor `raum_buchen` an und setzt mit `--bestaetigen` in einem neuen Prozess fort. Den Supervisor (4d) braucht ihr hier nicht.
- **kind und kubectl** aus VL 9. Ihr könnt euren Cluster `cnai` aus den Laboren weiter benutzen. Alles aus dieser Übung landet in einem eigenen Namespace `campus`.
- **Docker Desktop mit mindestens 8 GB Speicher** (Einstellungen, Resources). Der Model Server braucht etwa 3 GB.
- **Etwa 5 GB freie Platte.** Die Modelldatei ist 2,0 GB groß.

## Einrichten

Euer Code aus Übung 3 ist der Ausgangspunkt. Kopiert ihn in einen neuen Ordner und entpackt **„Übung 4 · Starter (ZIP)“** darüber. Der Starter überschreibt keine eurer Dateien, er fügt nur neue hinzu.

```bash
cp -r uebung_3 uebung_4                    # PowerShell: Copy-Item -Recurse uebung_3 uebung_4
cd uebung_4
rm -rf app/sitzungen app/memory.json       # PowerShell: Remove-Item -Recurse -Force app/sitzungen, app/memory.json
# jetzt den Starter in uebung_4/ entpacken
```

Ergänzt in `app/requirements.txt` **und** in `campus_mcp/requirements.txt` je eine Zeile `redis==8.1.0`. Das ist der Python-Client für den Zustandsspeicher aus Teil 2. Tragt außerdem `anfrage.json` in eure `.gitignore` ein (Teil 4).

**Was ist neu?**

| Datei | Was sie tut |
|---|---|
| `k8s/00-namespace.yaml` | Namespace `campus` |
| `k8s/10-modelle.yaml` | PVC und Download-Job für Qwen2.5-3B-Instruct als GGUF in Q4_K_M |
| `k8s/20-modell.yaml` | llama-server als Deployment und Service, **mit TODO 1a** |
| `k8s/30-zustand.yaml` | Valkey als gemeinsamer Zustandsspeicher, für Teil 2 |
| `k8s/40-campus-config.yaml` | ConfigMap statt `.env`, **mit TODO 1d** |
| `k8s/50-campus-mcp.yaml` | euer MCP-Server, **mit TODO 1b** |
| `k8s/60-campus-api.yaml` | der Orchestrator als Web-Service, **mit TODO 1c** |
| `k8s/70-replika-test.yaml` | Job, der prüft, ob alles mit zwei Replikas stimmt |
| `app/api.py` | HTTP-Schnittstelle um euren Orchestrator, fertig |
| `app/speicher.py` | Verbindung zu Valkey und eine Sperre pro Sitzung, fertig |
| `app/frag.py` | Client für die API, läuft auf eurem Rechner (nur Standardbibliothek) |
| `app/replika_test.py` | der Test hinter `70-replika-test.yaml` |
| `app/beobachten.py` | beobachtet die API während eines Rollouts (Teil 3) |
| `app/erste_anfrage.py` | gibt die erste Modellanfrage eures Agenten als JSON aus (Teil 4) |
| `messen/messen.py` | das Messskript aus VL 10, erweitert um `--api-key`, `--anfrage` und `--ohne-cache` |

Startet jetzt schon den Download. Mit gutem Netz dauert er etwa zwei Minuten.

```bash
kubectl config use-context kind-cnai
kubectl apply -f k8s/00-namespace.yaml
kubectl config set-context --current --namespace=campus    # ab jetzt ohne -n campus
kubectl apply -f k8s/10-modelle.yaml
kubectl logs -f job/modell-download
```

**Warum ein anderes Modell als im Labor?** Das 0,5B-Modell aus VL 10 hat im Testlauf mit sieben Werkzeugen kein einziges aufgerufen. Qwen2.5-3B-Instruct in Q4_K_M ist dasselbe Modell wie `qwen2.5:3b` in Ollama aus Übung 3. Eure Messwerte aus Übung 3 sind also eine gute Vergleichsbasis.

---

## Teil 1 · Das System im Cluster (Kern)

Am Ende von Teil 1 läuft im Namespace `campus` alles, was in Übung 3 in `compose.yaml` stand, nur ohne Ollama: ein Model Server, euer MCP-Server und der Orchestrator als Web-Service. Noch mit je einer Replika.

### 1.1 · Der Model Server

Legt zuerst das Secret mit dem API-Key an. Er schützt euren Model Server, und denselben Wert braucht später die App.

```bash
python -c "import secrets; print(secrets.token_hex(16))"
kubectl create secret generic llm-key --from-literal=LLM_API_KEY=<der-wert-von-eben>
```

Setzt **TODO 1a** in `k8s/20-modell.yaml` um. Vorlage ist `20-llama-q4.yaml` aus dem Labor zu VL 10. Der Node lädt das Image `ghcr.io/ggml-org/llama.cpp:server-b12407` beim ersten Start selbst, `kind load` scheitert daran (Multi-Plattform-Image, siehe VL 10).

```bash
kubectl apply -f k8s/20-modell.yaml
kubectl get pods -l app=modell -w
kubectl logs deployment/modell
kubectl port-forward service/modell 8080:8080           # eigenes Terminal
curl http://localhost:8080/health
curl http://localhost:8080/v1/models                     # ohne Key: 401
curl http://localhost:8080/v1/models -H "Authorization: Bearer <key>"
```

### 1.2 · MCP-Server und Konfiguration

Setzt **TODO 1d** (ConfigMap) und **TODO 1b** (MCP-Server) um. Baut das Image mit einer festen Versionsnummer und ladet es in den Cluster. Euer Server aus Übung 3 bleibt dabei unverändert.

```bash
docker build -t cnai-campus-mcp:4.0 campus_mcp
kind load docker-image cnai-campus-mcp:4.0 --name cnai
kubectl apply -f k8s/40-campus-config.yaml -f k8s/50-campus-mcp.yaml
```

### 1.3 · Der Orchestrator als Web-Service

In Übung 3 war jede Frage ein eigener Prozess: `docker compose run --rm app orchestrator.py --sitzung kim "…"`. Im Cluster läuft `app/api.py` dauerhaft und nimmt Fragen, Bestätigungen und Ablehnungen über HTTP an. Es gibt kein Terminal und kein `input()` mehr, eine Bestätigung ist einfach die nächste Anfrage. Lest `api.py`. Es benutzt nur Funktionen, die euer `orchestrator.py`, `sitzung.py` und `memory.py` schon haben. Setzt **TODO 1c** in `k8s/60-campus-api.yaml` um.

```bash
docker build -t cnai-app:4.0 app
kind load docker-image cnai-app:4.0 --name cnai
kubectl apply -f k8s/60-campus-api.yaml
kubectl port-forward service/campus-api 8001:8001       # eigenes Terminal
python app/frag.py --health
python app/frag.py --sitzung kim "Ist O-108 am Freitag um 14 Uhr frei?"
python app/frag.py --sitzung kim "Dann buch ihn mir für 14 Uhr, für die Lerngruppe Kim."
python app/frag.py --sitzung kim --bestaetigen
python app/frag.py --sitzung kim --verlauf
```

Die erste Frage dauert auf einem Laptop leicht 20 Sekunden. Warum, messt ihr in Teil 4.

**Aufgaben:**

1. Stellt in einer Tabelle gegenüber, was aus jedem Service in `compose.yaml` geworden ist (Deployment, Service, Job, PVC, ConfigMap, Secret) und was ganz weggefallen ist.
2. Begründet eure Requests und Limits für den Model Server mit Zahlen: Dateigröße der Gewichte, KV-Cache (rechnet ihn aus Schichten, KV-Köpfen und Kopfdimension des Modells nach, wie im Testlauf zu VL 10) und tatsächlicher Verbrauch nach dem Start und unter Last (`kubectl exec deployment/modell -- grep -E "^(anon|file) " /sys/fs/cgroup/memory.stat`, während in Teil 4 eine Messung läuft).
3. Die Readiness-Probe der API prüft Valkey (ab Teil 2), aber nicht den Model Server. Was würde passieren, wenn sie auch das Modell prüfte und der Model Server neu startet?

---

## Teil 2 · Zustand für mehrere Replikas (Kern)

### 2.1 · Erst kaputt sehen

Skaliert die API auf zwei Replikas und startet den Replika-Test. Er läuft im Cluster, weil `kubectl port-forward service/…` sich immer mit genau einem Pod verbindet. Nur von innen verteilt der Service die Verbindungen auf alle Pods.

```bash
kubectl scale deployment campus-api --replicas=2
kubectl apply -f k8s/70-replika-test.yaml
kubectl logs -f job/replika-test
kubectl delete job replika-test                          # vor jedem neuen Lauf
```

Skaliert danach auch den MCP-Server auf zwei Replikas und ruft die Werkzeugliste ein paarmal hintereinander aus einem Pod heraus ab. Skaliert ihn danach wieder auf eine Replika.

```bash
kubectl scale deployment campus-mcp --replicas=2
kubectl exec deployment/campus-api -- python mcp_werkzeuge.py
kubectl logs -l app=campus-mcp --tail=20
kubectl scale deployment campus-mcp --replicas=1
```

**Aufgaben:**

1. Welche Prüfungen des Replika-Tests scheitern, und warum? Erklärt jede mit dem Ort, an dem der Zustand gerade liegt.
2. Was meldet der MCP-Server mit zwei Replikas, und warum? Tipp: Das Protokoll Streamable HTTP vergibt eine Sitzungskennung (`Mcp-Session-Id`). Wo liegt diese Sitzung?

### 2.2 · Ein gemeinsamer Speicher

Valkey ist ein Key-Value-Speicher im Arbeitsspeicher, der Open-Source-Fork von Redis, und spricht dasselbe Protokoll. Lest den Kopf von `k8s/30-zustand.yaml` und `app/speicher.py`. `speicher.py` ist fertig: `verbindung()` liefert die Verbindung zu Valkey, oder `None`, wenn `REDIS_URL` nicht gesetzt ist. Dann bleibt alles wie in Übung 3, auch mit Compose.

```bash
kubectl apply -f k8s/30-zustand.yaml
kubectl exec deployment/zustand -- valkey-cli ping
```

Bindet den Speicher in euren eigenen Dateien aus Übung 3 ein. Das sind jeweils nur wenige Zeilen am Anfang der Funktionen:

- **TODO 2a** in `app/sitzung.py`: Gibt es eine Verbindung, schreibt `speichern()` die Sitzung als JSON unter dem Schlüssel `sitzung:<id>` (`r.set(…)`), und `laden()` liest sie von dort (`r.get(…)`, `None` wenn es sie nicht gibt).
- **TODO 2b** in `app/memory.py`: `laden()` und `speichern()` legen die Liste der Fakten als JSON unter dem Schlüssel `memory` ab.
- **TODO 2c** in `campus_mcp/server.py`:
  1. Die Buchungen liegen in Valkey unter `buchung:<raum>:<datum>:<uhrzeit>`, der Wert ist der Name. Ohne `REDIS_URL` bleibt das Dict. Eine eigene Verbindung baut ihr wie in `speicher.py` mit `redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)`.
  2. Prüfen und Eintragen sind **ein** Schritt: `r.set(schluessel, name, nx=True)` schreibt nur, wenn der Schlüssel noch fehlt. Zwei Replikas können denselben Slot dann nicht doppelt vergeben.
  3. `raum_buchen` ist **idempotent**: Ist der Slot schon für denselben Namen gebucht, ist das kein Fehler, sondern eine Bestätigung ohne zweite Buchung. Für einen anderen Namen bleibt es ein Fehler. Passt den Docstring an.
  4. Der Server läuft zustandslos (`FastMCP(…, stateless_http=True)`) und bekommt einen Endpunkt `GET /health` für die Probes, der Valkey anpingt. Vorbild ist die Route `/zuruecksetzen`, die jetzt auch alle Schlüssel `buchung:*` löschen muss (`r.scan_iter("buchung:*")`).

### 2.3 · Alles zusammen

Tragt `REDIS_URL` in die ConfigMap ein und baut neue Images mit **neuer** Versionsnummer. Denselben Tag zweimal zu vergeben ist eine schlechte Idee: Ihr wüsstet nie, welcher Stand in welchem Pod läuft.

```bash
docker build -t cnai-app:4.1 app
docker build -t cnai-campus-mcp:4.1 campus_mcp
kind load docker-image cnai-app:4.1 cnai-campus-mcp:4.1 --name cnai
# Tags in 50-campus-mcp.yaml, 60-campus-api.yaml und 70-replika-test.yaml auf 4.1, Replikas auf 2
kubectl apply -f k8s/40-campus-config.yaml -f k8s/50-campus-mcp.yaml -f k8s/60-campus-api.yaml
kubectl delete job replika-test
kubectl apply -f k8s/70-replika-test.yaml
kubectl logs -f job/replika-test
kubectl exec deployment/zustand -- valkey-cli keys '*'
```

Eine geänderte ConfigMap allein startet keinen Pod neu, die Umgebung wird nur beim Start gelesen. Hier rollen die Pods wegen des neuen Image-Tags ohnehin neu aus. Der Test muss **8 von 8** Prüfungen bestehen. Scheitert schon die zweite Prüfung, weil die Sitzung nicht auf eine Bestätigung wartet, hat das Modell `raum_buchen` nicht aufgerufen. Startet den Test dann einfach noch einmal.

**Aufgaben:**

1. Übernehmt die Ausgabe des Replika-Tests vor (2.1) und nach (2.3) ins README und erklärt für jede Prüfung, welche Änderung sie grün gemacht hat.
2. `api.py` nimmt vor jeder Aktion eine Sperre aus `speicher.py` (`SET sperre:<id> … NX EX 180`). Wozu? Beschreibt, was ohne Sperre passiert, wenn dieselbe Bestätigung gleichzeitig bei beiden Replikas ankommt (Doppelklick, Retry). Warum verfällt die Sperre nach 180 Sekunden von selbst?
3. Warum ist „derselbe Name, derselbe Slot“ als Erfolg eine brauchbare Idempotenz, und wo stößt sie an Grenzen? Wie würde ein Idempotenzschlüssel aus der `tool_call_id` das lösen?
4. Statt Valkey hätte man `sitzungen/` auch auf ein gemeinsames PVC legen können. Warum funktioniert das in kind mit `ReadWriteOnce`, aber nicht in einem Cluster mit mehreren Nodes?

---

## Teil 3 · Ausfälle provozieren (Kern)

Kubernetes verspricht, dass euer System Ausfälle übersteht. Prüft es. Startet für jedes Experiment in einem eigenen Terminal den Beobachter. Er fragt zweimal pro Sekunde `/health` über den Service ab und meldet jeden Wechsel und jeden Fehler.

```bash
kubectl run beobachten --rm -i --restart=Never --image=cnai-app:4.1 -- beobachten.py --sekunden 180
```

Dokumentiert jedes Experiment im README: was ihr getan habt, was der Beobachter und `kubectl get pods`, `describe` oder `logs` gezeigt haben, und was eine Person am Campus-Assistenten davon bemerkt hätte.

### 3.1 · Pods löschen

1. Bringt eine Sitzung in den Zustand `wartet_auf_bestaetigung`. Löscht dann **beide** API-Pods (`kubectl delete pod -l app=campus-api`) und bestätigt erst danach. Wiederholt das mit dem Valkey-Pod (`-l app=zustand`). Was ist danach noch da, und warum?
2. Stellt eine neue Frage und löscht hart den Pod, der sie gerade bearbeitet, **während** er arbeitet: `kubectl delete pod <name> --grace-period=0 --force`. Den Pod findet ihr mit `kubectl logs -l app=campus-api -f --prefix`. Was bekommt der Client zurück? Was steht danach im Checkpoint (`python app/frag.py --sitzung … --verlauf`), was passiert, wenn ihr dieselbe Sitzung sofort weiter benutzt, und was, wenn ihr nach drei Minuten `python app/frag.py --sitzung … --fortsetzen` aufruft? Erklärt beides mit der Sperre (`valkey-cli ttl sperre:<id>`) und dem Checkpoint.

### 3.2 · OOMKilled

Beobachtet den Pod in einem eigenen Terminal mit `kubectl get pods -l app=modell -w`.

1. Setzt das Speicherlimit des Model Servers auf `1Gi` (Requests ebenso) und wendet das Manifest an. Was passiert mit dem neuen Pod, und was mit dem alten? Lest den Grund in `kubectl describe pod <neuer-pod>` nach.
2. Setzt Limit und Requests auf `2304Mi`. Jetzt startet der Pod. Schaut nach, wie viel Speicher er belegt: `kubectl exec deployment/modell -- grep -E "^(anon|file) " /sys/fs/cgroup/memory.stat`. Erzeugt dann Last (die Befehle stehen in Teil 4), erst `--anfrage anfrage.json -n 4 --ohne-cache -r 2`, danach ein paarmal `python messen/messen.py -n 8 -r 1 --max-tokens 256`, und lest zwischendurch `anon` ab, bis etwas passiert.
3. Stellt das Limit danach wieder her. Erklärt: Warum reichte 1Gi nicht einmal zum Start, obwohl die Gewichte per mmap eingeblendet werden? Warum kam der Fehler bei 2304Mi erst nach Minuten unter Last? Was hat die Person am Campus-Assistenten in beiden Fällen bemerkt?

### 3.3 · Ein neues Image ausrollen

Setzt in `app/api.py` `VERSION = "1.1"` und baut `cnai-app:4.2`. Startet den Beobachter mit einer echten Frage und rollt im zweiten Terminal aus:

```bash
kubectl run beobachten --rm -i --restart=Never --image=cnai-app:4.1 -- beobachten.py --sekunden 180 --frage "Was gibt es heute in der Mensa?"
kubectl set image deployment/campus-api api=cnai-app:4.2
kubectl rollout status deployment/campus-api
```

**Aufgabe:** Wann antworten welche Versionen, gab es Fehler, und wurde die laufende Frage beantwortet? Welche Einstellungen in eurem `60-campus-api.yaml` (Readiness-Probe, `maxSurge`, `maxUnavailable`, `terminationGracePeriodSeconds`) haben dazu beigetragen?

---

## Teil 4 · Den eigenen Model Server messen (Kern)

Im Labor zu VL 10 habt ihr eine kurze Frage gemessen. Euer Agent schickt etwas ganz anderes: System-Prompt, Langzeit-Memory, zehn Werkzeugbeschreibungen und den Verlauf. Messt beides. Das Messskript läuft auf eurem Rechner gegen ein port-forward. Setzt den Key einmal als Umgebungsvariable `LLM_API_KEY`, dann braucht ihr `--api-key` nicht.

```bash
kubectl port-forward service/modell 8080:8080                       # eigenes Terminal
kubectl exec deployment/campus-api -- python erste_anfrage.py "Was gibt es heute in der Mensa?" > anfrage.json
python messen/messen.py                                             # kurze Frage, 1 Anfrage
python messen/messen.py -n 4                                        # kurze Frage, 4 parallel
python messen/messen.py --anfrage anfrage.json --max-tokens 64 --details
python messen/messen.py --anfrage anfrage.json --max-tokens 64 --details --ohne-cache -r 2
python messen/messen.py --anfrage anfrage.json --max-tokens 64 --details -n 4
```

In PowerShell schreibt `>` die Datei als UTF-16. Nehmt dort `… | Out-File -Encoding utf8 anfrage.json`.

**Aufgaben:**

1. Übernehmt alle fünf Messungen in eine Tabelle wie im Labor (TTFT und TPOT mit p50 und p90, Gesamtdurchsatz, Prompt-Token, davon aus dem Cache). Notiert Rechner, Stromversorgung und was sonst lief.
2. 1 gegen 4 parallel: Was passiert mit TTFT, TPOT und Gesamtdurchsatz, bei der kurzen Frage und bei der echten Anfrage? Warum ist bei der echten Anfrage die erste Runde so viel langsamer als die folgenden (`--details`)?
3. Wie lange dauert der Prefill der echten Anfrage mit und ohne Prompt-Cache? Rechnet die Prefill-Geschwindigkeit in Token pro Sekunde aus. Euer Agent ruft das Modell pro Frage zwei- bis viermal mit fast demselben Anfang auf. Was gewinnt er durch den Cache, und was ändert sich, wenn sich der System-Prompt bei jeder Frage ändert, etwa durch ein neues Memory?

---

## Teil 5 · README (Kern)

Euer README ist die Abgabe. Es enthält:

1. **Namen** und Matrikelnummern, aber **nur bei einem privaten Repository**. Ist euer Repository öffentlich, gehören Name und Matrikelnummer nur in den Abgabetext in Moodle.
2. **Start:** alle Befehle vom leeren Namespace bis zum laufenden System, in der richtigen Reihenfolge: Secret, Images bauen und laden, Manifeste anwenden. Wer euer Repository klont, muss damit allein zurechtkommen.
3. **Ergebnisse** aus Teil 1 bis 4: Antworten auf die Aufgaben, die Ausgaben des Replika-Tests, die Protokolle der Experimente und die Messtabelle
4. **Reflexion**, je zwei bis vier Sätze:
    1. Wo liegt jetzt welcher Zustand eures Systems (Checkpoints, Memory, Buchungen, KV-Cache, Modellgewichte), und was geht verloren, wenn welcher Pod stirbt?
    2. Valkey läuft mit einer Replika. Was heißt das für die Verfügbarkeit eures Systems, und was würdet ihr in Produktion stattdessen nehmen?
    3. Warum kann kein verteiltes System garantieren, dass `raum_buchen` genau einmal ausgeführt wird? Welche Garantie gebt ihr stattdessen?
    4. Nach welchem Signal würdet ihr `campus-api` skalieren, nach welchem den Model Server? Warum ist die CPU-Auslastung für den Model Server ein schlechtes Signal (VL 10)?

---

## Zusatz · Ein Signal fürs Autoscaling

Dieser Teil **entfällt**, wenn ihr am Semesterende mindestens 80 % Anwesenheit nachweist. Wer nicht sicher ist, gibt ihn mit ab. Zusatzteile sind nicht nachreichbar.

In VL 10 hieß es: CPU-Auslastung ist für einen LLM-Server ein schlechtes Signal zum Skalieren, besser ist die Warteschlange. Prüft das an eurem Server.

1. Schreibt `messen/signal.py`: Es liest jede Sekunde `/metrics` von llama-server (`llamacpp:requests_processing`, `llamacpp:requests_deferred`) und die CPU-Zeit des Containers (`kubectl exec deployment/modell -- cat /sys/fs/cgroup/cpu.stat`, Feld `usage_usec`) und schreibt eine Zeile pro Sekunde.
2. Lasst es laufen, während ihr nacheinander 1, 4 und 8 parallele Anfragen messt. Zeigt den Verlauf als Tabelle oder Diagramm.
3. Ab wann ist die CPU voll, ab wann wächst die Warteschlange, und wie entwickelt sich dabei die TTFT? Welchen Schwellwert würdet ihr für ein Autoscaling nehmen?
4. Skizziert einen HorizontalPodAutoscaler für den Model Server mit diesem Signal. Was fehlt in eurem kind-Cluster, damit er wirklich funktioniert? Ausführen müsst ihr ihn nicht.

---

## Was ihr abgebt

**In Moodle**, Aufgabe „Übung 4 (P4)“: den **Link zu eurem Repository** und den Commit-Hash eures Abgabestands. Das Repository muss für mich lesbar sein: öffentlich, oder ihr ladet meinen GitHub-Account `PascalLaube` als Collaborator ein.

**Harte Kriterien**, ohne die die Abgabe nicht bestanden ist:

- [ ] Das System startet im Cluster mit den im README beschriebenen Befehlen.
- [ ] Keine Secrets im Repository: kein API-Key in Manifesten, Code, README oder Logs. Das Secret legt ihr mit `kubectl create secret` an.
- [ ] Abhängigkeiten sind gepinnt: `requirements.txt` mit `==`, alle Images mit festem Tag, kein `latest`, das Modell mit fester Revision und Prüfsumme.
- [ ] Jedes Deployment hat Requests, Limits und mindestens eine Readiness-Probe.
- [ ] TODO 1a bis 1d und 2a bis 2c sind umgesetzt. `campus-api` und `campus-mcp` laufen mit zwei Replikas, der Replika-Test besteht 8 von 8 Prüfungen, beide Ausgaben (vorher und nachher) stehen im README.
- [ ] Die Experimente aus Teil 3 und die Messungen aus Teil 4 sind mit echten Ausgaben dokumentiert.
- [ ] `app/sitzungen/`, `app/memory.json` und `anfrage.json` sind nicht committet.
- [ ] Das README enthält alle Punkte aus Teil 5.
- [ ] Wer unter 80 % Anwesenheit landen könnte: Zusatzteil im README dokumentiert.

---

## Tipps

- **Ein Image ändert sich nicht.** Nach jeder Codeänderung: neues Image mit neuem Tag bauen, `kind load`, Tag im Manifest ändern, `kubectl apply`. Wer denselben Tag noch einmal lädt, muss die Pods mit `kubectl rollout restart deployment/<name>` neu starten, sonst läuft der alte Code weiter.
- **port-forward bricht ab**, sobald der Pod dahinter neu startet (`lost connection to pod`). Einfach neu starten.
- **Pod startet nicht?** `kubectl get pods`, dann `kubectl describe pod <name>` (unten: Events) und `kubectl logs <name>`, bei Neustarts `kubectl logs <name> --previous`. `ErrImageNeverPull` oder `ImagePullBackOff` bei euren eigenen Images heißt fast immer: `kind load` vergessen oder Tag vertippt.
- **Valkey ansehen:** `kubectl exec deployment/zustand -- valkey-cli keys '*'`, `… valkey-cli get sitzung:kim`, `… valkey-cli ttl sperre:kim`.
- **Alles von vorn:** `kubectl delete namespace campus` löscht alles aus dieser Übung, auch das Modell im PVC. Wer nur die Daten löschen will: `kubectl exec deployment/zustand -- valkey-cli flushall`.
- **Speicher knapp?** Die Labore aus VL 9 und VL 10 im Namespace `default` braucht ihr nicht mehr: `kubectl delete deployment --all -n default`.
- **Q8 zum Vergleich (freiwillig):** Wer Platz hat, kann wie im Labor ein zweites Deployment mit `qwen2.5-3b-instruct-q8_0.gguf` (3,6 GB) anlegen. Gefordert ist das nicht.
- **Das Modell bucht falsch.** Qwen2.5-3B rechnet Wochentage oft falsch in Daten um, wie in Übung 3. Darum geht es hier nicht. Wichtig ist, dass die Bestätigung die Argumente zeigt und dass niemand doppelt bucht.
- **KI-Werkzeuge** dürft ihr nutzen. Ihr müsst jede Zeile eurer Manifeste und eures Codes erklären können.
