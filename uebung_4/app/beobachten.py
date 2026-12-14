"""Beobachtet die Campus-API während eines Rollouts oder Ausfalls (Übung 4, Teil 3).

Fragt zweimal pro Sekunde GET /health über den Service ab, jedes Mal mit
neuer Verbindung, und schreibt eine Zeile, sobald etwas Neues passiert: ein
Pod antwortet zum ersten Mal, die Mischung der Versionen ändert sich, oder
eine Abfrage scheitert. Optional läuft gleichzeitig eine echte
Frage an den Agenten, damit ihr seht, was mit einer langen Anfrage passiert,
während ihr Pods austauscht.

Im Cluster starten (eigenes Terminal), dann in einem zweiten Terminal den
Rollout oder das Löschen auslösen:
    kubectl run beobachten --rm -i --restart=Never --image=cnai-app:4.0 -- beobachten.py --sekunden 180
    kubectl run beobachten --rm -i --restart=Never --image=cnai-app:4.0 -- beobachten.py --sekunden 180 --frage "Was gibt es heute in der Mensa?"
"""

import argparse
import os
import threading
import time
from collections import Counter

from frag import senden

p = argparse.ArgumentParser()
p.add_argument("--url", default=os.environ.get("CAMPUS_API", "http://campus-api:8001"))
p.add_argument("--sekunden", type=float, default=120)
p.add_argument("--frage", help="gleichzeitig eine echte Frage stellen (neue Sitzung)")
a = p.parse_args()
basis, start = a.url.rstrip("/"), time.perf_counter()


def t() -> str:
    return f"{time.perf_counter() - start:6.1f} s"


def frage_stellen() -> None:
    sitzung = f"beobachten-{int(time.time())}"
    print(f"{t()}  Frage gestartet (Sitzung {sitzung})", flush=True)
    code, d = senden(f"{basis}/sitzungen/{sitzung}/fragen", "POST", {"frage": a.frage}, timeout=600)
    print(f"{t()}  Frage fertig: [{code}] Pod {d.get('pod')} Version {d.get('version')} · "
          f"{d.get('status') or ''} {(d.get('fehler') or d.get('antwort') or '')[:100]}", flush=True)


if a.frage:
    threading.Thread(target=frage_stellen, daemon=True).start()

zaehler, gesehen, letzter = Counter(), set(), None
while time.perf_counter() - start < a.sekunden:
    try:
        code, d = senden(f"{basis}/health", timeout=3)
        pod, version = d.get("pod"), d.get("version")
        zaehler["ok" if code == 200 else f"HTTP {code}"] += 1
        if pod not in gesehen:
            gesehen.add(pod)
            print(f"{t()}  neuer Pod antwortet: {pod} (Version {version})", flush=True)
        jetzt = f"[{code}] Version {version}" if code == 200 else f"[{code}] {pod}: {d}"
    except Exception as e:  # noqa: BLE001  Verbindung abgelehnt, Timeout ...
        jetzt = f"FEHLER {type(e).__name__}: {str(e)[:80]}"
        zaehler["Fehler"] += 1
    if jetzt != letzter:
        print(f"{t()}  {jetzt}", flush=True)
        letzter = jetzt
    time.sleep(0.5)
print()
print(f"Abfragen: {dict(zaehler)} · Pods gesehen: {len(gesehen)}")
