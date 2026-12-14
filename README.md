# Campus Assistant: Cloud-native AI

LLM-based assistant for HTWG Konstanz students, built step by step in the
Cloud-native AI course (WS 2026/27). The model is a swappable component:
which model is used is defined by configuration only, never in code.

## Exercises

| Exercise                       | Topic                                                  | Status      |
|--------------------------------|--------------------------------------------------------|-------------|
| [Übung 1](uebung_1/README.md)  | Model server setup, sampling, structured classification | Done        |
| [Übung 2](uebung_2/README.md)  | Versioned prompts, prompt attacks, knowledge retrieval  | Done        |
| [Übung 3](uebung_3/README.md)  | Agents, tool calling, MCP, workflows, memory            | Done        |
| [Übung 4](uebung_4/README.md)  | Kubernetes (kind), own model server, state for replicas | In progress |

Each exercise README links its solutions and lists its scripts.

## Requirements

- Docker with Compose v2 (Übung 1–3)
- [kind](https://kind.sigs.k8s.io/) and [kubectl](https://kubernetes.io/docs/tasks/tools/) (Übung 4)
- ~5 GB of free disk space for the models (Übung 1–3), ~5 GB for Übung 4
- At least 8 GB of RAM available to Docker for Übung 4

## Quick start

### Übung 1–3 (Docker Compose)

Übung 1–3 are self-contained Compose projects with their own `compose.yaml` and `.env`.
Run all commands from inside the exercise folder:

```bash
cd uebung_1   # or uebung_2, uebung_3
cp .env.example .env
docker compose up --build app
```

The first start downloads the models, which takes a few minutes. Run a specific
script with:

```bash
docker compose run --rm app <script>.py
```

Stop an exercise with `docker compose down` before starting another one, since
they all use port 11434. Übung 3 uses the model volume from Übung 2, so start
Übung 2 first or run `docker volume create cnai-ollama-modelle`.

### Übung 4 (Kubernetes)

Übung 4 runs on a local Kubernetes cluster (kind) instead of Compose. Configuration
comes from a ConfigMap and a Secret instead of `.env`. Create the cluster once:

```bash
kind create cluster --name cnai
```

The full start sequence (Secret, model download, building and loading the images,
applying the manifests) is in [uebung_4/README.md](uebung_4/README.md#start).

## Architecture

The system grows with each exercise. The app code stays the same; only the
infrastructure around it changes.

| Component       | Übung 1–3 (Compose)                  | Übung 4 (Kubernetes)                              |
|-----------------|--------------------------------------|---------------------------------------------------|
| Model server    | `ollama`, port 11434                 | `llama-server` (llama.cpp), Service `modell:8080` |
| Model download  | `modell-laden`, one-shot service     | Job `modell-download` into a PersistentVolumeClaim |
| Tools           | `campus-mcp` (from Übung 3)          | Deployment `campus-mcp`, 2 replicas               |
| App             | `app`, one process per run           | Deployment `campus-api`, web service, 2 replicas  |
| Shared state    | files in `app/` (`sitzungen/`, `memory.json`) | Valkey (`zustand`)                       |

Models: `llama3.2:3b` and `qwen2.5:0.5b` in Übung 1 and 2, `qwen2.5:3b` in Übung 3.
Übung 4 uses the same model as a GGUF file (Qwen2.5-3B-Instruct, Q4_K_M), so the
results of Übung 3 remain comparable. Details are in each exercise README.

## Configuration

The app reads the same variables in every exercise; only where they come from changes.

| Variable       | Description                     | Übung 1–3 (`.env`)        | Übung 4                         |
|----------------|---------------------------------|---------------------------|---------------------------------|
| `LLM_BASE_URL` | OpenAI-compatible API endpoint  | `http://ollama:11434/v1`  | `http://modell:8080/v1` (ConfigMap) |
| `LLM_MODEL`    | Model name                      | `llama3.2:3b`             | `qwen2.5-3b-q4` (ConfigMap)     |
| `LLM_API_KEY`  | API key                         | `nicht-noetig`            | Secret `llm-key`, never in the repository |

To switch models, change `LLM_MODEL` (and `LLM_BASE_URL` for another server).
No code changes needed. See `uebung_3/.env.example` for the Academic Cloud (GWDG)
configuration.