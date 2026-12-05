# Übung 3: Agents, tools, MCP and memory

Setup, configuration and architecture are described in the [main README](../README.md).

## Solutions

- [Aufgabe 1](solutions/task1.md): Trajectories, failure modes and a first measurement of the agent
- [Aufgabe 2](solutions/task2.md): A new tool and confirmation for write actions
- [Aufgabe 3](solutions/task3.md): Prompt and tool levers, workflow or agent
- [Aufgabe 4](solutions/task4.md): State, checkpoints, interruption and long-term memory
- [Bonus](solutions/bonus.md): ReAct without function calling
- [Reflection](solutions/reflection.md): Reflection on the exercise

## Additions to the shared setup

| Addition     | Purpose                                                              |
|--------------|----------------------------------------------------------------------|
| `campus-mcp` | MCP server for rooms and cafeteria menu, at <http://localhost:8000/mcp> |
| `qwen2.5:3b` | Second local model with tool calling                                 |
| `MCP_URL`    | Address of the MCP server in `.env`, `http://campus-mcp:8000/mcp`    |
| `HEUTE`      | Fixed date for reproducible runs, `2026-11-03`; empty for the real date |

The models are stored in the volume `cnai-ollama-modelle`, so `llama3.2:3b`
from Übung 2 is not downloaded again; only `qwen2.5:3b` is new.

## Usage

`docker compose up --build app` runs `agent.py`. Run any script in `app/`
against the configured model:

```bash
cd uebung_3
docker compose run --rm app agent.py "Was gibt es heute in der Mensa?"
docker compose run --rm app workflow.py "Was gibt es heute in der Mensa?"
docker compose run --rm app orchestrator.py --sitzung kim "Ist O-108 am Freitag um 14 Uhr frei?"
```

Reproduce the measurements with `HEUTE=2026-11-03` in `.env`. Run them once
with `LLM_MODEL=llama3.2:3b` and once with `LLM_MODEL=qwen2.5:3b`:

```bash
docker compose run --rm app messen.py prompts/agent.v1.yaml prompts/agent.v2.yaml workflow
docker compose run --rm app messen.py prompts/agent.v1.yaml supervisor
docker compose run --rm -e SUPERVISOR_PROMPT=prompts/supervisor.v2.yaml app messen.py supervisor
docker compose run --rm app messen.py prompts/agent.v1.yaml react
docker compose run --rm app messen.py --sitzungen
```

Manage the long-term memory without the model:

```bash
docker compose run --rm app memory.py
docker compose run --rm app memory.py --loeschen 2
docker compose run --rm app memory.py --leeren
```

## Project structure

```
.
├── compose.yaml
├── .env.example
├── solutions/
│   ├── task1.md              # trajectories and first measurement for Aufgabe 1
│   ├── task2.md              # new tool and confirmation for Aufgabe 2
│   ├── task3.md              # levers and workflow vs. agent for Aufgabe 3
│   ├── task4.md              # state, checkpoints and memory for Aufgabe 4
│   ├── messung_sitzungen.md  # session measurement with and without memory
│   ├── bonus.md              # ReAct without function calling
│   └── reflection.md         # reflection on the exercise
├── campus_mcp/
│   ├── server.py             # MCP server with room and menu tools
│   ├── belegung.json         # fictional room bookings
│   └── speiseplan.json       # fictional cafeteria menu
└── app/
    ├── llm.py                # shared client, reads config from env
    ├── prompts.py            # loads versioned prompts
    ├── prompts/              # prompts as versioned YAML files
    ├── agent.py              # agent loop without a framework
    ├── werkzeuge.py          # local tools
    ├── mcp_werkzeuge.py      # tools from the MCP server
    ├── workflow.py           # fixed routing workflow for comparison
    ├── supervisor.py         # supervisor with specialist agents
    ├── react.py              # ReAct agent, tools only described in the prompt
    ├── sitzung.py            # conversation state with checkpoints
    ├── orchestrator.py       # agent as state machine with interruption
    ├── memory.py             # long-term memory
    ├── messen.py             # measures agent, workflow, supervisor and ReAct
    ├── wissen/               # knowledge base (fictional documents)
    ├── aufgaben.json         # test tasks for messen.py
    └── aufgaben_sitzung.json # follow-up questions for messen.py --sitzungen
```
