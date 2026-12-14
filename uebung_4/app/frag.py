"""Kleiner Client für die Campus-API, nur Python-Standardbibliothek.

Läuft auf eurem Rechner (ab Python 3.9) gegen ein kubectl port-forward:
    kubectl port-forward service/campus-api 8001:8001
    python app/frag.py --sitzung kim "Ist O-108 am Freitag um 14 Uhr frei?"
    python app/frag.py --sitzung kim "Dann buch ihn mir um 14 Uhr für die Lerngruppe Kim."
    python app/frag.py --sitzung kim --bestaetigen
    python app/frag.py --sitzung kim --verlauf
    python app/frag.py --health

Oder im Cluster, in einem Pod mit dem App-Image:
    python frag.py --url http://campus-api:8001 --health

Warum nicht curl? Geht auch, aber JSON in PowerShell zu quoten ist mühsam.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request


def senden(url: str, methode: str = "GET", daten: dict | None = None, timeout: float = 600) -> tuple[int, dict]:
    req = urllib.request.Request(url, method=methode,
                                 data=json.dumps(daten).encode() if daten is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.load(e)
        except ValueError:
            return e.code, {"fehler": e.reason}


def zeigen(code: int, d: dict) -> None:
    kopf = f"[{code}] Pod {d.get('pod', '?')} · Version {d.get('version', '?')}"
    if "sekunden" in d:
        kopf += f" · {d['sekunden']} s · {d.get('modellaufrufe')} Modellaufrufe gesamt"
    print(kopf)
    for s in d.get("schritte") or []:
        print(f"  → {s['werkzeug']}({s['argumente']})")
        print(f"  ← {s['ergebnis'][:160]}")
    if d.get("fehler"):
        print(f"  Fehler: {d['fehler']}")
    if d.get("offene_aktion"):
        a = d["offene_aktion"]
        print(f"  ⏸ wartet auf Bestätigung: {a['werkzeug']}({a['argumente']})")
        print(f"    weiter mit --bestaetigen oder --ablehnen")
    elif d.get("antwort"):
        print(f"\n{d['antwort']}\n")
    if d.get("status") and "sitzung" in d:
        print(f"  Sitzung {d['sitzung']} · {d['status']}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Client für die Campus-API")
    p.add_argument("frage", nargs="?")
    p.add_argument("--url", default=os.environ.get("CAMPUS_API", "http://localhost:8001"))
    p.add_argument("--sitzung", default="test")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--bestaetigen", action="store_true")
    g.add_argument("--ablehnen", action="store_true")
    g.add_argument("--fortsetzen", action="store_true")
    g.add_argument("--verlauf", action="store_true")
    g.add_argument("--health", action="store_true", help="GET /health und /bereit")
    p.add_argument("--json", action="store_true", help="rohe Antwort ausgeben")
    a = p.parse_args()
    basis = a.url.rstrip("/")
    try:
        if a.health:
            for pfad in ("/health", "/bereit"):
                code, d = senden(basis + pfad, timeout=10)
                print(f"{pfad:<8} [{code}] {json.dumps(d, ensure_ascii=False)}")
            sys.exit(0)
        if a.verlauf:
            code, d = senden(f"{basis}/sitzungen/{a.sitzung}")
            if a.json or code != 200:
                print(json.dumps(d, ensure_ascii=False, indent=1))
            else:
                for m in d["verlauf"]:
                    text = ", ".join(f"{x['name']}({x.get('arguments')})" for x in m["aufrufe"]) \
                        if m["aufrufe"] else str(m["inhalt"] or "").replace("\n", " ")[:150]
                    print(f"  {m['rolle']:<9} {'→ ' if m['aufrufe'] else ''}{text}")
                print(f"  Status {d['status']} · gelesen von Pod {d['pod']}")
            sys.exit(0)
        if a.bestaetigen or a.ablehnen or a.fortsetzen:
            aktion = "bestaetigen" if a.bestaetigen else "ablehnen" if a.ablehnen else "fortsetzen"
            code, d = senden(f"{basis}/sitzungen/{a.sitzung}/{aktion}", "POST", {})
        elif a.frage:
            code, d = senden(f"{basis}/sitzungen/{a.sitzung}/fragen", "POST", {"frage": a.frage})
        else:
            p.error("Frage, --bestaetigen, --ablehnen, --fortsetzen, --verlauf oder --health angeben")
    except urllib.error.URLError as e:
        sys.exit(f"Campus-API nicht erreichbar unter {basis}: {e.reason}. Läuft kubectl port-forward?")
    except ConnectionError as e:  # z. B. der Pod wurde während der Anfrage beendet
        sys.exit(f"Verbindung abgebrochen ({type(e).__name__}: {e}). Ist der Pod neu gestartet?")
    print(json.dumps(d, ensure_ascii=False, indent=1)) if a.json else zeigen(code, d)
