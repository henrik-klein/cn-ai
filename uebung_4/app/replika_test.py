"""Prüft, ob der Campus-Assistent mit mehreren Replikas korrekt arbeitet (Übung 4, Teil 2).

Läuft im Cluster als Job (k8s/70-replika-test.yaml), nicht über port-forward.
Warum? kubectl port-forward service/... verbindet sich mit genau einem Pod.
Nur im Cluster verteilt der Service die Verbindungen auf alle Replikas.

Ablauf:
  1. Welche Pods antworten hinter dem Service campus-api? (erwartet: mindestens 2)
  2. Eine Frage, die eine Buchung auslöst. Die Sitzung muss danach warten.
  3. Die Sitzung mehrmals lesen. Jeder Pod muss sie finden, nicht nur der, der sie angelegt hat.
  4. Zweimal gleichzeitig bestätigen. Genau eine Bestätigung darf durchgehen.
  5. Im MCP-Server nachsehen: genau eine Buchung, und jede MCP-Replika sieht sie.
  6. raum_buchen direkt zweimal mit denselben Argumenten: beide Male Erfolg (idempotent),
     mit einem anderen Namen dagegen ein Fehler.

Braucht das Modell nur in Schritt 2 (eine Frage, ein bis zwei Modellaufrufe).
Aufruf im Pod:  python replika_test.py   (Adressen aus CAMPUS_API und MCP_URL)
"""

import json
import os
import random
import re
import sys
import threading
from collections import Counter
from datetime import date, timedelta

from frag import senden
from mcp_werkzeuge import mcp_werkzeuge

API = os.environ.get("CAMPUS_API", "http://campus-api:8001").rstrip("/")
HEUTE = date.fromisoformat(os.environ.get("HEUTE") or date.today().isoformat())
FREITAG = (HEUTE + timedelta(days=(4 - HEUTE.weekday()) % 7 or 7)).isoformat()
ergebnisse: list[tuple[bool, str]] = []


def pruefe(ok: bool, text: str) -> bool:
    ergebnisse.append((ok, text))
    print(f"{'✓' if ok else '✗'} {text}", flush=True)
    return ok


def mcp(_werkzeug: str, **argumente) -> str:
    """Ruft ein Werkzeug des MCP-Servers direkt auf, jedes Mal mit neuer Verbindung."""
    werkzeug = {w.name: w for w in mcp_werkzeuge()}[_werkzeug]
    return werkzeug.funktion(**argumente)


def main() -> None:
    lauf = random.randint(1000, 9999)
    sitzung, name = f"replika-{lauf}", f"Testgruppe {lauf}"

    # 1 · Wer antwortet?
    pods = Counter(senden(f"{API}/health", timeout=10)[1].get("pod") for _ in range(30))
    pruefe(len(pods) >= 2, f"Pods hinter campus-api: {dict(pods)}")

    # Einen freien Slot suchen, damit der Test auch nach früheren Läufen klappt
    frei = mcp("raum_frei", raum="O-108", datum=FREITAG)
    treffer = re.search(r"frei um ([0-9:, ]+)\.", frei)
    if not treffer:
        sys.exit(f"Kein freier Slot in O-108 am {FREITAG}: {frei}")
    slot = treffer.group(1).split(",")[0].strip()

    # 2 · Frage mit Buchung
    frage = f"Buche den Raum O-108 am {FREITAG} um {slot} Uhr für die {name}."
    code, d = senden(f"{API}/sitzungen/{sitzung}/fragen", "POST", {"frage": frage})
    angelegt_von = d.get("pod")
    if not pruefe(code == 200 and d.get("status") == "wartet_auf_bestaetigung",
                  f"Frage von Pod {angelegt_von}: Status {d.get('status')} {d.get('offene_aktion') or d.get('fehler') or d.get('antwort', '')[:80]}"):
        print("  Das Modell hat raum_buchen nicht aufgerufen. Einfach noch einmal starten (Modell schwankt).")
        zusammenfassung()
        return

    # 3 · Jede Replika findet die Sitzung
    gelesen = [senden(f"{API}/sitzungen/{sitzung}", timeout=10) for _ in range(10)]
    gefunden = Counter((c == 200, x.get("pod")) for c, x in gelesen)
    pruefe(all(c == 200 for c, _ in gelesen),
           f"Sitzung lesen 10-mal: " + ", ".join(f"{'gefunden' if ok else 'NICHT gefunden'} auf {p}: {n}"
                                                for (ok, p), n in sorted(gefunden.items())))

    # 4 · Doppelte Bestätigung, gleichzeitig
    start, antworten = threading.Barrier(2), [None, None]

    def bestaetigen(i: int) -> None:
        start.wait()
        antworten[i] = senden(f"{API}/sitzungen/{sitzung}/bestaetigen", "POST", {})

    threads = [threading.Thread(target=bestaetigen, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    codes = sorted(c for c, _ in antworten)
    for c, x in antworten:
        print(f"    Bestätigung [{c}] von Pod {x.get('pod')}: {x.get('fehler') or x.get('antwort', '')[:100]}")
    # Eine 409 zählt nur, wenn der Pod die Sitzung kannte. Kennt er sie nicht, legt
    # api.py eine leere neue an (0 Modellaufrufe), und die 409 ist nur Zufall.
    unbekannt = [x.get("pod") for c, x in antworten if c == 409 and x.get("modellaufrufe") == 0]
    pruefe(codes == [200, 409] and not unbekannt,
           f"Zwei gleichzeitige Bestätigungen: Statuscodes {codes} (erwartet [200, 409])"
           + (f", aber Pod {unbekannt[0]} kannte die Sitzung gar nicht" if unbekannt else ""))

    gelesen = [senden(f"{API}/sitzungen/{sitzung}", timeout=10) for _ in range(6)]
    anzahl = [len([m for m in x.get("verlauf", []) if m["rolle"] == "tool"]) if c == 200 else None
              for c, x in gelesen]
    pruefe(all(n == 1 for n in anzahl),
           f"Werkzeugergebnisse im Checkpoint, 6-mal gelesen: {anzahl} (erwartet jedes Mal 1, None = nicht gefunden)")

    # 5 · Buchung im MCP-Server, von jeder MCP-Replika aus gesehen
    sichten = [mcp("raum_frei", raum="O-108", datum=FREITAG) for _ in range(6)]
    pruefe(all(name in s for s in sichten),
           f"Buchung in raum_frei sichtbar: {sum(name in s for s in sichten)} von 6 Abfragen")

    # 6 · Idempotenz direkt am Werkzeug
    erneut = [mcp("raum_buchen", raum="O-108", datum=FREITAG, uhrzeit=slot, name=name) for _ in range(2)]
    pruefe(all(not e.startswith("Fehler") for e in erneut),
           f"raum_buchen zweimal mit denselben Argumenten: {erneut[-1][:90]}")
    fremd = mcp("raum_buchen", raum="O-108", datum=FREITAG, uhrzeit=slot, name="Jemand anderes")
    pruefe(fremd.startswith("Fehler"), f"raum_buchen mit anderem Namen: {fremd[:90]}")
    zusammenfassung()


def zusammenfassung() -> None:
    ok = sum(o for o, _ in ergebnisse)
    print(f"\n{ok} von {len(ergebnisse)} Prüfungen bestanden.")
    sys.exit(0 if ok == len(ergebnisse) else 1)


if __name__ == "__main__":
    main()
