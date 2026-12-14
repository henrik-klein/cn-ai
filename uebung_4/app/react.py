"""ReAct ohne Function Calling: das Werkzeugformat steht nur im Prompt.

Aufruf:
    docker compose run --rm app react.py "Was gibt es heute in der Mensa?"
    docker compose run --rm app messen.py prompts/agent.v1.yaml react

Unterschied zu agent.py: Wir schicken kein tools=[...] an die API. Das Modell
kennt die Werkzeuge nur als Text im System-Prompt und schreibt reinen Text:

    Thought: Ich brauche das heutige Datum.
    Action: heute({})

Unser Code liest die Action mit einem regulären Ausdruck aus, führt das Werkzeug
aus und hängt "Observation: <Ergebnis>" als neue Nachricht an. Das wiederholt
sich, bis das Modell "Final Answer: ..." schreibt oder MAX_SCHRITTE erreicht ist.

stop=["Observation:"] verhindert, dass das Modell das Ergebnis selbst erfindet:
Die API hört auf, sobald das Modell "Observation:" schreiben will.
"""

import argparse
import os
import re
import time
from types import SimpleNamespace

from agent import MAX_SCHRITTE, Ergebnis, Schritt, alle_werkzeuge, fragen, werkzeug_ausfuehren, zeige_schritt
from llm import MODEL, client
from prompts import Prompt, lade
from werkzeuge import Werkzeug

# Für messen.py umschaltbar: -e REACT_PROMPT=prompts/react.v2.yaml
STANDARD_PROMPT = os.environ.get("REACT_PROMPT", "prompts/react.v1.yaml")

# "Action: name(...)": Name aus Buchstaben, Ziffern, Unterstrich; Argumente bis zur
# letzten schließenden Klammer (DOTALL, damit auch mehrzeiliges JSON passt)
ACTION = re.compile(r"Action:\s*([A-Za-z_]\w*)\s*\((.*)\)", re.DOTALL)
FINAL = re.compile(r"Final Answer:\s*(.*)", re.DOTALL)

FORMAT_FEHLER = (
    "Fehler: Ich finde weder 'Action: werkzeug({...})' noch 'Final Answer: ...'. "
    "Antworte genau in einem dieser beiden Formate."
)


def werkzeug_text(w: Werkzeug) -> str:
    """Ein Werkzeug als Textzeile für den System-Prompt, aus Beschreibung und JSON-Schema."""
    props = w.parameter.get("properties", {})
    pflicht = set(w.parameter.get("required", []))
    parameter = ", ".join(
        f'"{n}": {p.get("type", "string")}{"" if n in pflicht else " (optional)"}'
        for n, p in props.items()
    )
    beschreibung = " ".join(w.beschreibung.split())  # Docstrings mit Zeilenumbrüchen glätten
    return f"- {w.name}({{{parameter}}}): {beschreibung}"


def nachrichten_bauen(prompt: Prompt, aufgabe: str, werkzeuge: list[Werkzeug]) -> list[dict]:
    system, user = prompt.nachrichten(aufgabe)
    liste = "\n".join(werkzeug_text(w) for w in werkzeuge)
    system["content"] = system["content"].replace("{werkzeuge}", liste)
    return [system, user]


def auswerten(text: str) -> tuple[str, str | None, str | None]:
    """Liest die Modellantwort: ("final", Antwort, None), ("action", Name, Argumente) oder ("format", None, None)."""
    action = ACTION.search(text)
    final = FINAL.search(text)
    # Steht beides drin, gilt, was zuerst kommt
    if final and (not action or final.start() < action.start()):
        return "final", final.group(1).strip(), None
    if action:
        argumente = action.group(2).strip() or "{}"
        return "action", action.group(1), argumente
    return "format", None, None


def react(
    aufgabe: str,
    werkzeuge: list[Werkzeug],
    prompt: Prompt | None = None,
    max_schritte: int = MAX_SCHRITTE,
    bestaetigen=fragen,
    zeigen: bool = False,
) -> Ergebnis:
    prompt = prompt or lade(STANDARD_PROMPT)
    verzeichnis = {w.name: w for w in werkzeuge}
    nachrichten = nachrichten_bauen(prompt, aufgabe, werkzeuge)
    ergebnis = Ergebnis(antwort="")
    start = time.perf_counter()

    for k in range(max_schritte):
        # 1. Modell fragen, ohne tools=; stop beendet die Antwort vor einer erfundenen Observation
        antwort = client.chat.completions.create(
            model=MODEL,
            messages=nachrichten,
            temperature=prompt.temperature,
            max_tokens=500,
            stop=["Observation:"],
        )
        ergebnis.modellaufrufe += 1
        ergebnis.eingabe_tokens += antwort.usage.prompt_tokens
        ergebnis.ausgabe_tokens += antwort.usage.completion_tokens
        text = (antwort.choices[0].message.content or "").strip()
        nachrichten.append({"role": "assistant", "content": text})
        if zeigen:
            for zeile in text.splitlines():
                if zeile.startswith("Thought:"):
                    print(f"  · {zeile}")

        # 2. Text auswerten
        art, a, b = auswerten(text)
        if art == "final":
            ergebnis.antwort = a
            ergebnis.sekunden = time.perf_counter() - start
            return ergebnis

        if art == "action":
            # 3. Ausführen wie in agent.py: werkzeug_ausfuehren erwartet .function.name/.arguments
            aufruf = SimpleNamespace(id=f"react_{k}", function=SimpleNamespace(name=a, arguments=b))
            schritt = werkzeug_ausfuehren(aufruf, verzeichnis, bestaetigen)
        else:
            # Weder Action noch Final Answer: als ungültigen Aufruf zählen und zur Korrektur auffordern
            schritt = Schritt("format", text[:200], FORMAT_FEHLER, "argumente")

        ergebnis.schritte.append(schritt)
        if zeigen:
            zeige_schritt(schritt)
        # 4. Ergebnis als Observation zurückgeben, als Nachricht der Person (es gibt keine tool-Rolle ohne tool_calls)
        nachrichten.append({"role": "user", "content": f"Observation: {schritt.ergebnis}"})

    ergebnis.antwort = f"Abgebrochen nach {max_schritte} Modellaufrufen ohne Antwort."
    ergebnis.abgebrochen = True
    ergebnis.sekunden = time.perf_counter() - start
    return ergebnis


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Campus-Agent im ReAct-Textformat")
    parser.add_argument("aufgabe", nargs="?", default="Was gibt es heute in der Mensa?")
    parser.add_argument("--prompt", default=STANDARD_PROMPT)
    parser.add_argument("--ohne-mcp", action="store_true", help="nur die lokalen Werkzeuge")
    parser.add_argument("--max-schritte", type=int, default=MAX_SCHRITTE)
    args = parser.parse_args()

    werkzeuge = alle_werkzeuge(not args.ohne_mcp)
    print(f"Werkzeuge: {', '.join(w.name for w in werkzeuge)}\n")
    e = react(args.aufgabe, werkzeuge, lade(args.prompt), args.max_schritte, zeigen=True)
    print(f"\n{e.antwort}\n")
    print(f"  {len(e.schritte)} Werkzeugaufrufe · {e.modellaufrufe} Modellaufrufe · "
          f"{e.eingabe_tokens} Eingabe-Tokens · {e.sekunden:.1f} s · {MODEL}")