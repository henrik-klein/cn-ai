"""Gibt die erste Modellanfrage des Orchestrators als JSON aus (Übung 4, Teil 4).

So sieht der Model Server eine echte Frage an euren Agenten: System-Prompt mit
Langzeit-Memory, die Frage und alle Werkzeugbeschreibungen. Das ist viel mehr
Text als die kurze Frage im Labor von VL 10, und genau das wollen wir messen.

Im Pod ausführen und lokal speichern:
    kubectl exec deploy/campus-api -- python erste_anfrage.py "Was gibt es heute in der Mensa?" > anfrage.json
Dann messen (messen/messen.py aus VL 10, um --anfrage erweitert):
    python messen/messen.py --url http://localhost:8080 --api-key <key> --anfrage anfrage.json
"""

import json
import os
import sys

from agent import alle_werkzeuge
from memory import MEMORY_WERKZEUGE
from orchestrator import frage_stellen
from prompts import lade
from sitzung import Sitzung

frage = sys.argv[1] if len(sys.argv) > 1 else "Was gibt es heute in der Mensa?"
prompt = lade(os.environ.get("PROMPT", "prompts/agent.v1.yaml"))
s = frage_stellen(Sitzung(id="_anfrage"), frage, prompt, True)
werkzeuge = alle_werkzeuge(True) + MEMORY_WERKZEUGE
print(json.dumps({"messages": s.nachrichten, "tools": [w.als_tool() for w in werkzeuge]}, ensure_ascii=False, indent=1))
