"""Campus-Werkzeuge als MCP-Server.

Dieser Server läuft als eigener Container und bietet seine Werkzeuge über
das Model Context Protocol (MCP) an. Jeder MCP-Client kann sie nutzen:
unser Agent, aber genauso Claude Desktop, Cursor oder der MCP Inspector.

Transport: Streamable HTTP unter http://<host>:8000/mcp

Die Daten sind ausgedacht und liegen in belegung.json und speiseplan.json.
Buchungen landen nur im Arbeitsspeicher und sind nach einem Neustart weg.
"""

import json
import os
import re
from datetime import date, timedelta
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import PlainTextResponse

HIER = Path(__file__).parent
BELEGUNG = json.loads((HIER / "belegung.json").read_text(encoding="utf-8"))
SPEISEPLAN = json.loads((HIER / "speiseplan.json").read_text(encoding="utf-8"))

# Zeitfenster, in denen Seminarräume belegt oder gebucht werden können
SLOTS = ["08:00", "09:45", "11:30", "14:00", "15:45", "17:30"]
WOCHENTAGE = ["montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag"]

# Buchungen von Studierenden: {(raum, datum, slot): name}
buchungen: dict[tuple[str, str, str], str] = {}

mcp = FastMCP("campus", host="0.0.0.0", port=8000)


def _wochentag(datum: str) -> str:
    return WOCHENTAGE[date.fromisoformat(datum).weekday()]


def _heute() -> date:
    """Dieselbe feste Uhr wie in der App: HEUTE aus .env, sonst das echte Datum."""
    return date.fromisoformat(os.environ["HEUTE"]) if os.environ.get("HEUTE") else date.today()


def _datum(text: str) -> str:
    """Poka-Yoke: macht aus heute, morgen, übermorgen, einem Wochentag oder einem
    Datum mit angehängter Uhrzeit ein Datum im Format JJJJ-MM-TT.
    Wirft ValueError, wenn nichts davon passt."""
    t = text.strip().lower()
    treffer = re.search(r"\d{4}-\d{2}-\d{2}", t)  # "2026-11-06 09:45" -> "2026-11-06"
    if treffer:
        return date.fromisoformat(treffer.group()).isoformat()
    heute = _heute()
    relativ = {"heute": 0, "morgen": 1, "übermorgen": 2, "uebermorgen": 2}
    if t in relativ:
        return (heute + timedelta(days=relativ[t])).isoformat()
    for i, tag in enumerate(WOCHENTAGE):  # nächster passender Wochentag, heute eingeschlossen
        if t.startswith(tag) or t == tag[:2]:
            return (heute + timedelta(days=(i - heute.weekday()) % 7)).isoformat()
    raise ValueError(text)


DATUM_FEHLER = ("Fehler: '{}' ist kein Datum. Erlaubt sind JJJJ-MM-TT, heute, morgen, "
                "übermorgen oder ein Wochentag wie Freitag.")


def _belegt(raum: str, datum: str) -> dict[str, str]:
    """Alle belegten Slots eines Raums an einem Datum, mit Grund."""
    plan = BELEGUNG["raeume"].get(raum, {})
    belegt = dict(plan.get(_wochentag(datum), {}))
    for (r, d, slot), name in buchungen.items():
        if r == raum and d == datum:
            belegt[slot] = f"gebucht von {name}"
    return belegt


@mcp.tool()
def raeume_auflisten() -> str:
    """Listet alle Seminarräume, die Studierende zum Lernen buchen können,
    mit Gebäude und Zahl der Plätze."""
    zeilen = [f"{r}: {info['plaetze']} Plätze, {info['ausstattung']}"
              for r, info in BELEGUNG["raeume"].items()]
    return "\n".join(zeilen)


@mcp.tool()
def raum_frei(raum: str, datum: str) -> str:
    """Zeigt, in welchen Zeitfenstern ein Seminarraum an einem Tag frei ist.

    raum: Raumnummer wie O-108 (Gebäude, Bindestrich, Nummer)
    datum: JJJJ-MM-TT, heute, morgen, übermorgen oder ein Wochentag wie Freitag
    """
    raum = raum.strip().upper()
    if raum not in BELEGUNG["raeume"]:
        return f"Fehler: Raum {raum} gibt es nicht oder er ist nicht buchbar. Nutze raeume_auflisten."
    try:
        datum = _datum(datum)
    except ValueError:
        return DATUM_FEHLER.format(datum)
    tag = _wochentag(datum)
    if tag in ("samstag", "sonntag"):
        return f"{raum} ist am {tag} geschlossen."
    belegt = _belegt(raum, datum)
    frei = [s for s in SLOTS if s not in belegt]
    return (f"{raum} am {datum} ({tag}): frei um {', '.join(frei) or 'keinem Slot'}. "
            f"Belegt: {', '.join(f'{s} ({g})' for s, g in sorted(belegt.items())) or 'nichts'}.")

@mcp.tool()
def raum_buchen(raum: str, datum: str, uhrzeit: str, name: str) -> str:
    """Bucht einen freien Seminarraum für ein Zeitfenster. Verändert die Belegung.
    Vorher mit raum_frei prüfen, welche Zeitfenster frei sind.

    raum: Raumnummer wie O-108 (Gebäude, Bindestrich, Nummer)
    datum: JJJJ-MM-TT, heute, morgen, übermorgen oder ein Wochentag wie Freitag
    uhrzeit: Beginn des Zeitfensters, eines von 08:00, 09:45, 11:30, 14:00, 15:45, 17:30
    name: für wen gebucht wird, z. B. Name der Person oder Lerngruppe
    """
    raum = raum.strip().upper()
    if raum not in BELEGUNG["raeume"]:
        return f"Fehler: Raum {raum} gibt es nicht oder er ist nicht buchbar. Nutze raeume_auflisten."
    try:
        datum = _datum(datum)
    except ValueError:
        return DATUM_FEHLER.format(datum)
    tag = _wochentag(datum)
    if tag in ("samstag", "sonntag"):
        return f"Fehler: {raum} ist am {tag} geschlossen und kann nicht gebucht werden."
    slot = uhrzeit.strip().zfill(5)  # "9:45" -> "09:45"
    if slot not in SLOTS:
        return f"Fehler: '{uhrzeit}' ist kein Zeitfenster. Gültig sind: {', '.join(SLOTS)}."
    if not name.strip():
        return "Fehler: Für wen soll gebucht werden? name darf nicht leer sein."
    belegt = _belegt(raum, datum)
    if slot in belegt:
        frei = [s for s in SLOTS if s not in belegt]
        return (f"Fehler: {raum} ist am {datum} ({tag}) um {slot} belegt ({belegt[slot]}). "
                f"Frei sind: {', '.join(frei) or 'keine Zeitfenster'}.")
    buchungen[(raum, datum, slot)] = name.strip()
    return f"Gebucht: {raum} am {datum} ({tag}) um {slot} für {name.strip()}."

@mcp.tool()
def mensa_speiseplan(datum: str) -> str:
    """Speiseplan der Mensa (Gebäude M) für einen Tag, mit Preisen für Studierende.

    datum: JJJJ-MM-TT, heute, morgen, übermorgen oder ein Wochentag wie Freitag
    """
    try:
        datum = _datum(datum)
    except ValueError:
        return DATUM_FEHLER.format(datum)
    tag = _wochentag(datum)
    gerichte = SPEISEPLAN.get(tag)
    if not gerichte:
        return f"Am {tag} ({datum}) hat die Mensa geschlossen."
    return f"Mensa am {tag}, {datum}:\n" + "\n".join(f"- {g}" for g in gerichte)


@mcp.custom_route("/zuruecksetzen", methods=["POST"])
async def zuruecksetzen(request: Request) -> PlainTextResponse:
    """Kein Werkzeug, nur für messen.py: alle Buchungen löschen,
    damit jede Messung mit derselben Raumbelegung startet."""
    buchungen.clear()
    return PlainTextResponse("ok")


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
