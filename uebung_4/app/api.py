"""Der Campus-Assistent als Web-Service (Übung 4).

In Übung 3 war jeder Aufruf ein eigener Prozess im Terminal:
    docker compose run --rm app orchestrator.py --sitzung kim "Frage"
Im Cluster läuft der Orchestrator als Deployment mit mehreren Replikas und
nimmt Anfragen über HTTP an. Es gibt kein Terminal, also kein input(). Eine
Bestätigung ist einfach die nächste Anfrage, und sie kann bei einer anderen
Replika ankommen als die Frage davor.

Endpunkte (alle Antworten sind JSON):
    GET  /health                         lebt der Prozess? (Liveness)
    GET  /bereit                         erreicht er seinen Zustandsspeicher? (Readiness)
    GET  /sitzungen/<id>                 Status und Verlauf einer Sitzung
    POST /sitzungen/<id>/fragen          {"frage": "..."}
    POST /sitzungen/<id>/bestaetigen     offene Aktion ausführen
    POST /sitzungen/<id>/ablehnen        offene Aktion ablehnen
    POST /sitzungen/<id>/fortsetzen      eine unterbrochene Sitzung ab dem Checkpoint weiterlaufen lassen

Jede Antwort enthält "pod" (welcher Pod sie bearbeitet hat) und "version".

Start im Container:   python api.py          (Port 8001)
Ausprobieren:         python frag.py --sitzung kim "Ist O-108 am Freitag um 14 Uhr frei?"

Diese Datei benutzt nur Funktionen, die orchestrator.py, sitzung.py und
memory.py aus Übung 3 schon anbieten, dazu speicher.py. Ihr müsst sie nicht
ändern, nur für den Rollout in Teil 3 die VERSION.
"""

import os
import socket
import time

import uvicorn
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from agent import MAX_SCHRITTE, alle_werkzeuge
from llm import MODEL
from memory import MEMORY_WERKZEUGE
from orchestrator import ausfuehren, entscheiden, frage_stellen
from prompts import lade
from sitzung import Sitzung, laden
from speicher import Besetzt, sperre, verbindung

VERSION = "1.0"  # Teil 3: für den Rollout auf 1.1 ändern und ein neues Image bauen
POD = os.environ.get("HOSTNAME") or socket.gethostname()
PROMPT = os.environ.get("PROMPT", "prompts/agent.v1.yaml")
MIT_MEMORY = os.environ.get("MIT_MEMORY", "1") == "1"


def antwort(daten: dict, status: int = 200) -> JSONResponse:
    daten.update(pod=POD, version=VERSION)
    return JSONResponse(daten, status_code=status)


def zusammenfassen(s: Sitzung, schritte_vorher: int = 0, start: float | None = None) -> dict:
    offen = None
    if s.offene_aktion:
        f = s.offene_aktion["function"]
        offen = {"werkzeug": f["name"], "argumente": f.get("arguments")}
    daten = {
        "sitzung": s.id,
        "status": s.status,
        "antwort": s.antwort,
        "offene_aktion": offen,
        "schritte": [{"werkzeug": x["werkzeug"], "argumente": x["argumente"], "ergebnis": x["ergebnis"][:300]}
                     for x in s.schritte[schritte_vorher:]],
        "modellaufrufe": s.modellaufrufe,
        "eingabe_tokens": s.eingabe_tokens,
        "modell": MODEL,
    }
    if start is not None:
        daten["sekunden"] = round(time.perf_counter() - start, 2)
    return daten


def werkzeuge():
    return alle_werkzeuge(True) + (MEMORY_WERKZEUGE if MIT_MEMORY else [])


def bearbeiten(sitzungs_id: str, aktion: str, frage: str = "") -> JSONResponse:
    """Lädt die Sitzung, führt eine Aktion aus und lässt den Orchestrator laufen.

    Die Sperre aus speicher.py sorgt dafür, dass immer nur ein Pod an einer
    Sitzung arbeitet. Kommt dieselbe Bestätigung doppelt bei zwei Replikas an
    (Doppelklick, Retry des Clients), bekommt die zweite 409.
    """
    start = time.perf_counter()
    try:
        with sperre(sitzungs_id):
            s = laden(sitzungs_id) or Sitzung(id=sitzungs_id)
            vorher = len(s.schritte)
            prompt = lade(PROMPT)
            if aktion == "fragen":
                if s.status == "wartet_auf_bestaetigung":
                    return antwort({"fehler": "Die Sitzung wartet auf bestaetigen oder ablehnen.",
                                    **zusammenfassen(s)}, 409)
                frage_stellen(s, frage, prompt, MIT_MEMORY)
            elif aktion in ("bestaetigen", "ablehnen"):
                if s.status != "wartet_auf_bestaetigung":
                    return antwort({"fehler": f"Die Sitzung wartet auf keine Bestätigung (Status {s.status}).",
                                    **zusammenfassen(s)}, 409)
                entscheiden(s, aktion == "bestaetigen", werkzeuge())
            elif aktion == "fortsetzen" and s.status != "laeuft":
                return antwort({"fehler": f"Nichts fortzusetzen (Status {s.status}).", **zusammenfassen(s)}, 409)
            ausfuehren(s, werkzeuge(), MAX_SCHRITTE, temperature=prompt.temperature)
            return antwort(zusammenfassen(s, vorher, start))
    except Besetzt:
        return antwort({"sitzung": sitzungs_id,
                        "fehler": "Die Sitzung wird gerade bearbeitet (Sperre). Später noch einmal versuchen."}, 409)
    except Exception as e:  # noqa: BLE001  Modell, MCP-Server oder Speicher nicht erreichbar
        return antwort({"sitzung": sitzungs_id, "fehler": f"{type(e).__name__}: {e}"}, 502)


def health(request: Request) -> JSONResponse:
    return antwort({"status": "ok"})


def bereit(request: Request) -> JSONResponse:
    r = verbindung()
    try:
        if r is not None:
            r.ping()
        return antwort({"status": "bereit", "speicher": "valkey" if r is not None else "dateien"})
    except Exception as e:  # noqa: BLE001
        return antwort({"status": "nicht bereit", "fehler": str(e)}, 503)


def sitzung_zeigen(request: Request) -> JSONResponse:
    s = laden(request.path_params["id"])
    if s is None:
        return antwort({"fehler": "Diese Sitzung gibt es nicht."}, 404)
    daten = zusammenfassen(s)
    daten["verlauf"] = [{"rolle": m["role"], "inhalt": m.get("content"),
                         "aufrufe": [a["function"] for a in m.get("tool_calls") or []]}
                        for m in s.nachrichten if m["role"] != "system"]
    return antwort(daten)


async def fragen(request: Request) -> JSONResponse:
    try:
        frage = str((await request.json()).get("frage", "")).strip()
    except ValueError:
        frage = ""
    if not frage:
        return antwort({"fehler": 'Erwartet JSON wie {"frage": "..."}.'}, 400)
    # Der Orchestrator ist synchron und braucht oft viele Sekunden. Im Threadpool
    # bleibt die Event-Loop frei, /health und /bereit antworten weiter.
    return await run_in_threadpool(bearbeiten, request.path_params["id"], "fragen", frage)


def aktion(name: str):
    async def endpunkt(request: Request) -> JSONResponse:
        return await run_in_threadpool(bearbeiten, request.path_params["id"], name)
    return endpunkt


app = Starlette(routes=[
    Route("/health", health),
    Route("/bereit", bereit),
    Route("/sitzungen/{id}", sitzung_zeigen),
    Route("/sitzungen/{id}/fragen", fragen, methods=["POST"]),
    Route("/sitzungen/{id}/bestaetigen", aktion("bestaetigen"), methods=["POST"]),
    Route("/sitzungen/{id}/ablehnen", aktion("ablehnen"), methods=["POST"]),
    Route("/sitzungen/{id}/fortsetzen", aktion("fortsetzen"), methods=["POST"]),
])

if __name__ == "__main__":
    print(f"Campus-API {VERSION} auf {POD} · Modell {MODEL} · Prompt {PROMPT} · "
          f"Speicher {'valkey' if verbindung() is not None else 'dateien'}", flush=True)
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8001")))
