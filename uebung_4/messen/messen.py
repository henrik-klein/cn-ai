"""Misst Latenz und Durchsatz eines OpenAI-kompatiblen Model Servers.

Labor VL 10 (Model Serving und Inferenzoptimierung), für Übung 4 erweitert um
  --api-key        der Server verlangt einen Key (Secret llm-key)
  --anfrage DATEI  statt einer kurzen Frage eine echte Anfrage eures Agenten
                   messen: System-Prompt, Frage und Werkzeuge aus einer JSON-Datei
                   (erzeugt mit app/erste_anfrage.py). Werkzeugaufrufe zählen
                   wie Text-Token.
  --ohne-cache     dem Server sagen, dass er den Prompt-Cache nicht benutzen
                   soll (cache_prompt: false, nur llama-server)
Nur Python-Standardbibliothek, läuft ab Python 3.9 ohne pip install.

Was gemessen wird, pro Anfrage (gestreamt über /v1/chat/completions, stream=true):
  TTFT        Time to First Token: Zeit vom Absenden bis zum ersten Text-Token.
              Enthält Warteschlange, Netz und Prefill (Prompt verarbeiten).
  TPOT        Time per Output Token: mittlere Zeit zwischen zwei Output-Token
              nach dem ersten, also (letztes Token - erstes Token) / (n - 1).
  Gesamtzeit  vom Absenden bis zum Ende des Streams.
  Token/s     Output-Token / Gesamtzeit dieser Anfrage (was eine Person erlebt).
Über alle Anfragen:
  Gesamtdurchsatz  alle Output-Token / Messzeit (Summe der Wandzeiten aller
                   Runden). Das ist die Zahl, die den Betreiber interessiert.

Ablauf: Optional eine Warmlauf-Anfrage, die nicht gezählt wird. Dann R Runden.
In jeder Runde starten N Anfragen gleichzeitig (Threads mit gemeinsamem
Startsignal). Die nächste Runde beginnt, wenn alle N fertig sind.

Token zählen: Wenn der Server am Ende des Streams ein usage-Objekt schickt
(angefordert mit stream_options.include_usage, llama-server, vLLM und OpenAI
können das), zählt usage.completion_tokens. Das ist die genaue Zahl aus dem
Tokenizer des Servers. Fehlt usage, zählt das Skript die Chunks mit Text. Bei
llama-server enthält jeder Chunk genau ein Token. Andere Server können mehrere
Token in einem Chunk bündeln, dann wäre die Zählung zu niedrig. In der Ausgabe
steht deshalb immer, welche Zählung verwendet wurde.

Perzentile: lineare Interpolation zwischen den sortierten Werten (wie
numpy.percentile mit der Standardeinstellung). Bei wenigen Anfragen ist p90 nur
eine grobe Schätzung, mehr Runden machen ihn verlässlicher.

Prefix-Caching: llama-server merkt sich frühere Prompts, auch über mehrere
Aufrufe dieses Skripts hinweg (Prompt-Cache im RAM). Damit gleiche Prompts die
TTFT nicht schönen, beginnt jede Anfrage mit einer eigenen Kennung aus
Zufallszahl des Laufs und laufender Nummer ("Anfrage 4711-7."). Nur der
gemeinsame Anfang davor (Systemteil der Chat-Vorlage) darf aus dem Cache
kommen. Mit --gleicher-prompt fällt die Kennung weg, dann seht ihr den Effekt
des Caches.

Beispiele:
  python messen.py                                   1 Anfrage, 3 Runden
  python messen.py --parallel 4                      4 gleichzeitig, 3 Runden
  python messen.py --url http://localhost:8081 --parallel 4
  python messen.py --kontext kontext_campus.txt      langer Prompt (Prefill)
  python messen.py --kontext kontext_campus.txt --gleicher-prompt
  python messen.py --details                         jede Anfrage einzeln zeigen
  python messen.py --api-key KEY --anfrage anfrage.json --max-tokens 64
  python messen.py --api-key KEY --anfrage anfrage.json --max-tokens 64 --ohne-cache
"""

import argparse
import copy
import json
import os
import random
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request

STANDARD_PROMPT = (
    "Erkläre einer Studentin im ersten Semester ausführlich, wie ein Sprachmodell "
    "eine Antwort Token für Token erzeugt."
)


def perzentil(werte, p):
    """p-Perzentil (0 bis 100) mit linearer Interpolation."""
    if not werte:
        return float("nan")
    s = sorted(werte)
    if len(s) == 1:
        return s[0]
    pos = (len(s) - 1) * p / 100
    unten = int(pos)
    oben = min(unten + 1, len(s) - 1)
    return s[unten] + (s[oben] - s[unten]) * (pos - unten)


def modell_finden(url, timeout):
    """Fragt /v1/models und nimmt das erste Modell. Leer, wenn das nicht geht."""
    try:
        with urllib.request.urlopen(url + "/v1/models", timeout=timeout) as r:
            daten = json.load(r)
        return daten["data"][0]["id"]
    except Exception:
        return ""


def anfrage(url, modell, prompt, args):
    """Eine gestreamte Chat-Anfrage. Gibt ein dict mit Messwerten zurück.

    prompt ist entweder ein Text (eine Frage) oder ein dict mit messages und
    tools (eine echte Anfrage des Agenten, siehe --anfrage)."""
    if isinstance(prompt, dict):
        nutzlast = {"messages": prompt["messages"]}
        if prompt.get("tools"):
            nutzlast["tools"] = prompt["tools"]
    else:
        nutzlast = {"messages": [{"role": "user", "content": prompt}]}
    nutzlast.update({
        "max_tokens": args.max_tokens,
        "temperature": args.temperatur,
        "seed": 42,
        "stream": True,
        "stream_options": {"include_usage": True},
    })
    if args.ohne_cache:
        nutzlast["cache_prompt"] = False  # nur llama-server: Prompt-Cache nicht benutzen
    if modell:
        nutzlast["model"] = modell
    if args.feste_laenge:
        nutzlast["ignore_eos"] = True  # nur llama-server: immer genau max_tokens erzeugen
    req = urllib.request.Request(
        url + "/v1/chat/completions",
        data=json.dumps(nutzlast).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {args.api_key}"},
    )
    t0 = time.perf_counter()
    t_erstes = t_letztes = None
    chunks = 0
    usage = None
    zeiten = None
    text = []
    with urllib.request.urlopen(req, timeout=args.timeout) as r:
        for roh in r:
            zeile = roh.decode("utf-8").strip()
            if not zeile.startswith("data:"):
                continue
            inhalt = zeile[5:].strip()
            if inhalt == "[DONE]":
                break
            stueck = json.loads(inhalt)
            if "error" in stueck:
                raise RuntimeError(stueck["error"])
            if stueck.get("usage"):
                usage = stueck["usage"]
            if stueck.get("timings"):  # nur llama-server: Prefill-Zeit auf dem Server
                zeiten = stueck["timings"]
            for wahl in stueck.get("choices") or []:
                delta = wahl.get("delta") or {}
                teil = delta.get("content")
                for aufruf in delta.get("tool_calls") or []:  # Werkzeugaufruf statt Text
                    f = aufruf.get("function") or {}
                    teil = (teil or "") + (f.get("name") or "") + (f.get("arguments") or "")
                if teil:
                    jetzt = time.perf_counter()
                    if t_erstes is None:
                        t_erstes = jetzt
                    t_letztes = jetzt
                    chunks += 1
                    text.append(teil)
    t_ende = time.perf_counter()
    if t_erstes is None:
        raise RuntimeError("Der Server hat keinen Text geliefert.")
    if usage and usage.get("completion_tokens"):
        n = usage["completion_tokens"]
        zaehlung = "usage"
    else:
        n = chunks
        zaehlung = "chunks"
    gesamt = t_ende - t0
    return {
        "start": t0,
        "ende": t_ende,
        "ttft": t_erstes - t0,
        "tpot": (t_letztes - t_erstes) / (n - 1) if n > 1 else float("nan"),
        "gesamt": gesamt,
        "n": n,
        "tok_s": n / gesamt,
        "prompt_tokens": (usage or {}).get("prompt_tokens"),
        "cached": ((usage or {}).get("prompt_tokens_details") or {}).get("cached_tokens"),
        "prompt_ms": (zeiten or {}).get("prompt_ms"),
        "zaehlung": zaehlung,
        "text": "".join(text),
    }


def runde(url, modell, prompts, args):
    """Startet alle Prompts gleichzeitig und wartet, bis alle fertig sind."""
    start = threading.Barrier(len(prompts))
    ergebnisse = [None] * len(prompts)

    def arbeiter(i, prompt):
        start.wait()
        try:
            ergebnisse[i] = anfrage(url, modell, prompt, args)
        except Exception as e:  # Fehler pro Anfrage merken, nicht alles abbrechen
            ergebnisse[i] = {"fehler": f"{type(e).__name__}: {e}"}

    threads = [threading.Thread(target=arbeiter, args=(i, p)) for i, p in enumerate(prompts)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return ergebnisse


def main():
    ap = argparse.ArgumentParser(description="TTFT, TPOT und Durchsatz eines Model Servers messen.")
    ap.add_argument("--url", default=os.environ.get("MESSEN_URL", "http://localhost:8080"),
                    help="Basis-URL des Servers ohne /v1 (Standard: http://localhost:8080)")
    ap.add_argument("--modell", default=None, help="Modellname (Standard: erstes Modell aus /v1/models)")
    ap.add_argument("-n", "--parallel", type=int, default=1, help="gleichzeitige Anfragen pro Runde (Standard: 1)")
    ap.add_argument("-r", "--runden", type=int, default=3, help="Anzahl Runden (Standard: 3)")
    ap.add_argument("--max-tokens", type=int, default=128, help="höchstens so viele Output-Token (Standard: 128)")
    ap.add_argument("--temperatur", type=float, default=0.0, help="Sampling-Temperatur (Standard: 0)")
    ap.add_argument("--prompt", default=STANDARD_PROMPT, help="die Frage an das Modell")
    ap.add_argument("--kontext", metavar="DATEI", help="Text aus DATEI vor die Frage setzen (langer Prompt)")
    ap.add_argument("--gleicher-prompt", action="store_true",
                    help="alle Anfragen exakt gleich (Prefix-Cache darf greifen)")
    ap.add_argument("--feste-laenge", action="store_true",
                    help="immer genau max_tokens erzeugen (ignore_eos, nur llama-server)")
    ap.add_argument("--kein-warmlauf", action="store_true", help="erste Anfrage mitzählen statt verwerfen")
    ap.add_argument("--details", action="store_true", help="jede Anfrage einzeln ausgeben")
    ap.add_argument("--antwort", action="store_true", help="Text der ersten Antwort ausgeben")
    ap.add_argument("--timeout", type=float, default=300, help="Timeout pro Anfrage in s (Standard: 300)")
    ap.add_argument("--api-key", default=os.environ.get("LLM_API_KEY", "nicht-noetig"),
                    help="API-Key des Servers (Standard: Umgebungsvariable LLM_API_KEY)")
    ap.add_argument("--anfrage", metavar="DATEI",
                    help="JSON mit messages und tools, z. B. von app/erste_anfrage.py")
    ap.add_argument("--ohne-cache", action="store_true",
                    help="cache_prompt: false senden (nur llama-server), Prefill jedes Mal voll")
    args = ap.parse_args()

    url = args.url.rstrip("/").removesuffix("/v1")
    modell = args.modell if args.modell is not None else modell_finden(url, 10)
    kontext = ""
    if args.kontext:
        with open(args.kontext, encoding="utf-8") as f:
            kontext = "Beantworte die Frage mithilfe dieses Textes.\n\n" + f.read().strip() + "\n\nFrage: "

    lauf = random.randint(1000, 9999)
    zaehler = [0]
    vorlage = None
    if args.anfrage:
        with open(args.anfrage, encoding="utf-8-sig") as f:  # -sig: PowerShell schreibt oft ein BOM
            vorlage = json.load(f)

    def prompt_bauen():
        zaehler[0] += 1
        nummer = "" if args.gleicher_prompt else f"Anfrage {lauf}-{zaehler[0]}. "
        if vorlage is not None:
            # Die Kennung kommt vor die letzte Nachricht der Person. System-Prompt und
            # Werkzeuge davor bleiben gleich, wie bei echten Anfragen an den Agenten.
            a = copy.deepcopy(vorlage)
            letzte = [m for m in a["messages"] if m["role"] == "user"][-1]
            letzte["content"] = nummer + letzte["content"]
            return a
        return nummer + kontext + args.prompt

    print(f"Server: {url}   Modell: {modell or '(nicht angegeben)'}")
    print(f"{args.parallel} parallel x {args.runden} Runden, max_tokens {args.max_tokens}, "
          f"Temperatur {args.temperatur}"
          + (", Kontext aus " + args.kontext if args.kontext else "")
          + (", Anfrage aus " + args.anfrage if args.anfrage else "")
          + (", ohne Prompt-Cache" if args.ohne_cache else "")
          + (", gleicher Prompt" if args.gleicher_prompt else "")
          + (", feste Länge" if args.feste_laenge else ""))

    try:
        if not args.kein_warmlauf:
            w = anfrage(url, modell, prompt_bauen(), args)
            print(f"Warmlauf (nicht gezählt): TTFT {w['ttft']:.3f} s, {w['n']} Token in {w['gesamt']:.2f} s")
    except urllib.error.HTTPError as e:
        sys.exit(f"Server antwortet mit {e.code} {e.reason}. Bei 401: --api-key angeben.")
    except urllib.error.URLError as e:
        sys.exit(f"Server nicht erreichbar unter {url}: {e}. Läuft kubectl port-forward?")

    alle, messzeit = [], 0.0
    for r_nr in range(1, args.runden + 1):
        erg = runde(url, modell, [prompt_bauen() for _ in range(args.parallel)], args)
        ok = [e for e in erg if "fehler" not in e]
        for e in erg:
            if "fehler" in e:
                print(f"  Runde {r_nr}: Fehler {e['fehler']}")
        if ok:
            wand = max(e["ende"] for e in ok) - min(e["start"] for e in ok)
            messzeit += wand
            for e in ok:
                e["runde"] = r_nr
            alle.extend(ok)
            print(f"  Runde {r_nr}: {len(ok)} Anfrage(n), {sum(e['n'] for e in ok)} Token in {wand:.2f} s")

    if not alle:
        sys.exit("Keine erfolgreiche Anfrage.")

    if args.details:
        print()
        print(f"{'Runde':>5} {'TTFT s':>8} {'TPOT ms':>8} {'Gesamt s':>9} {'Token':>6} {'Token/s':>8} {'Prompt':>7} {'Cache':>6}")
        for e in alle:
            print(f"{e['runde']:>5} {e['ttft']:>8.3f} {e['tpot'] * 1000:>8.1f} {e['gesamt']:>9.2f} {e['n']:>6} "
                  f"{e['tok_s']:>8.1f} {str(e['prompt_tokens']):>7} {str(e['cached']):>6}")

    zeilen = [
        ("TTFT [s]", [e["ttft"] for e in alle], "{:.3f}"),
        ("TPOT [ms/Token]", [e["tpot"] * 1000 for e in alle if e["n"] > 1], "{:.1f}"),
        ("Gesamtzeit [s]", [e["gesamt"] for e in alle], "{:.2f}"),
        ("Output-Token", [e["n"] for e in alle], "{:.0f}"),
        ("Token/s je Anfrage", [e["tok_s"] for e in alle], "{:.1f}"),
    ]
    print()
    print(f"{'Kennzahl':<20} {'p50':>9} {'p90':>9} {'Mittel':>9} {'Max':>9}")
    for name, werte, fmt in zeilen:
        if not werte:
            continue
        spalten = [perzentil(werte, 50), perzentil(werte, 90), statistics.mean(werte), max(werte)]
        print(f"{name:<20} " + " ".join(f"{fmt.format(v):>9}" for v in spalten))
    summe = sum(e["n"] for e in alle)
    zaehlungen = sorted({e["zaehlung"] for e in alle})
    print()
    print(f"Anfragen: {len(alle)}   Output-Token: {summe}   Messzeit: {messzeit:.2f} s")
    print(f"Gesamtdurchsatz: {summe / messzeit:.1f} Token/s")
    print("Token gezählt über: " + ", ".join(
        "usage vom Server" if z == "usage" else "Text-Chunks (usage fehlte)" for z in zaehlungen))
    p_tok = [e["prompt_tokens"] for e in alle if e["prompt_tokens"] is not None]
    if p_tok:
        cache = [e["cached"] or 0 for e in alle]
        print(f"Prompt-Token je Anfrage: {min(p_tok)} bis {max(p_tok)}, davon aus dem Cache: {min(cache)} bis {max(cache)}")
    p_ms = [e["prompt_ms"] for e in alle if e.get("prompt_ms") is not None]
    if p_ms:
        print(f"Prefill auf dem Server (timings.prompt_ms) p50: {perzentil(p_ms, 50) / 1000:.3f} s")
    if args.antwort:
        print()
        print("Erste Antwort:")
        print(alle[0]["text"])


if __name__ == "__main__":
    main()
