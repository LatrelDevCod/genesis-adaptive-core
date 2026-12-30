![GENESIS · Adaptive Core](docs/genesis.svg)

**English** · [Português do Brasil](README.pt-BR.md) · [Guide](docs/GUIDE.md) · [Contribute](CONTRIBUTING.md) · [Security](SECURITY.md)

# GENESIS

[![CI](https://github.com/LatrelDevCod/genesis-adaptive-core/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/LatrelDevCod/genesis-adaptive-core/actions/workflows/ci.yml)

GENESIS is a local Python automation framework for people who want to see what a task will do, approve changes and check the result. Describe a mission in JSON or state a goal in Portuguese or English, inspect the plan, then run it with a local SQLite history. A goal supervisor can replan after a failure and resume paused work, while a sourced environment model keeps verified observations. The core works offline using the Python standard library.

**0.5.0 · Alpha**  |  **Python 3.11+**  |  **MIT**  |  **Windows integrations are experimental**

## Try it in a minute

Download the repository or extract the source archive. Open a terminal in the folder containing `pyproject.toml` and run the following commands. No installation, account, AI model or game is needed for this walkthrough.

```sh
python -m genesis demo
python -m genesis plan "@software"
python -m genesis run "@retomar"
```

1. **Learn.** The demo infers three rules from examples and trains a small agent in three simulated mazes. Look for `"held_out": 9` and `"maze_steps": [8, 8, 18]`. Each layout is trained separately.
2. **Inspect.** The plan lists both paths through the sample project. Find `project.build` and its approval flag. Planning does not run mission tools.
3. **Verify.** The last command runs a different, arithmetic-only mission. It adds 10 and 7, adds 25, then checks for 42. Look for a final event with `"kind": "complete"`.

Want to change the task? Edit a copy of the [learning example](genesis/data/exemplo_aprender.json), supply your own input/output pairs and try `python -m genesis learn my-examples.json`.

### Ask for a goal

```sh
python -m genesis goal "somar 10 e 7; somar 25 e 17"
python -m genesis goal "corrigir oficina"
```

4. **State a goal.** The first command splits two arithmetic clauses, verifies each sum and prints a summary with `"status": "complete"`. The second asks approval for two writes, creates a small workshop with a deliberate fault in `media()`, observes the failing test, fixes the file and retests it. Run it again: the fresh environment fact shows the workshop already fixed, so the supervisor inspects the real state and retests the existing project with no new writes or approvals; if the source is missing or stale it is refreshed with read-only probes before deciding, and edited files are never overwritten. See the [guide](docs/GUIDE.md) for all supported goals, `--pause-after`, `goal --resume ID` and `world`.

## What you can run

| Command after `python -m genesis` | What happens |
| --- | --- |
| `list` and `tools` | List packaged missions and trusted capabilities. |
| `check path.json` | Validate a mission before dispatch. |
| `run "@software"` | With your approval, create a small timer in the local workspace and test its known source. |
| `run "@analisar"` | Analyze a **synthetic** race dataset without starting a game. |
| `goal "objetivo" [--pause-after N]` | Interpret a Portuguese or English goal, plan, authorize writes, execute, verify and replan within a small attempt limit. `goal --resume ID` continues a paused goal. |
| `goal "corrigir oficina"` | Run the workshop scenario: deliberate failing test, fix, retest and adaptive recovery when the state already exists. |
| `goals` | List recent goals, statuses and identifiers. |
| `world` and `world --refresh` | Show the sourced environment snapshot or refresh it with read-only probes. |
| `derive --run-id ID --name NAME` | Propose a reusable skill from a completed linear run; add `--allow-writes` only for reviewed write compositions. |
| `history` and `report --run-id ID` | Find an execution and export its event summary. |
| `gui` | Open the optional Portuguese desktop console with Tkinter. |

For an installed command, use `python -m pip install .` in a virtual environment, then run `genesis demo`. Building from source may download build tools. Runtime dependencies are part of Python. See the [guide](docs/GUIDE.md) for installation, mission syntax, approvals, recovery and examples.

## How it works

```mermaid
flowchart LR
    M[JSON mission] --> P[Validate and expand]
    P --> A{Write operation?}
    A -->|Yes| G[Request approval]
    A -->|No| T[Trusted adapter]
    G -->|Approved| T
    T --> V[Verify observed result]
    V --> S[(SQLite checkpoint)]
    V -->|Read failed| R[Bounded alternative]
    R --> T
```

The engine ranks declared read alternatives using past outcomes. A separate lab explores transformations and learns policies in a simulator. The lab has no access to your keyboard, desktop or Studio. A discovered rule does not grant new permissions.

Above the engine, the goal supervisor asks a planner for a Mission V2 plan, compiles and validates it before any side effect, and records each attempt. Failures are classified (permission, communication, environment, tool, planning, implementation). Planning failures are bounded by `--max-attempts`; the same failed plan is not repeated, except for one transient communication retry; permission denial stops immediately; paused or uncertain runs are never retried automatically. Paused goals resume from the saved engine checkpoint after re-observing the latest verified write of each declared resource scope: chained writes such as the workshop seed → fix resume safely, while independent scopes and tools without a declared scope are checked strictly and external divergence is refused. The built-in rules planner works offline. An optional chat-completions compatible provider is used only when you pass `--provider llm` and set `GENESIS_LLM_URL`, `GENESIS_LLM_MODEL` and, if needed, `GENESIS_LLM_KEY`; its output receives no special trust.

The environment model stores sourced facts, confidence, observation time and TTL status in SQLite. Goal runs update it only from independently verified observations, and `world --refresh` calls read-only probes. The model never turns an unverified observation into a reliable fact. Planning is environment-aware: planners declare the sources they consult, the supervisor refreshes missing or stale sources with read-only probes before deciding, stale facts never reach a decision, failed attempts invalidate the sources they touched, and operators such as workshop and timer project use fresh facts to skip redundant writes. See [ARCHITECTURE.md](ARCHITECTURE.md) for the module and trust map.

## Scope and privacy

Local state lives in `~/.genesis` unless you set `GENESIS_HOME`. The database stores missions, goals, attempts, events, world facts and skills, and can contain arguments and normalized observations. Review missions and summaries before sharing them. The workspace is a storage location, not an operating system security boundary. Desktop observation records normalized facts without screenshots, typed text, window titles or process names from protected nodes. Provider calls are opt-in: only then are the goal, tool catalog, approved skill names, attempt context and world summary sent to the configured endpoint. GENESIS does not automate the ChatGPT interface.

DeskDive and Roblox Studio are optional Windows integrations. The standalone Studio test requires a specific local test place that is **not distributed**. Its transport has automated coverage with a simulated MCP server; the Edit → Play → Edit lifecycle and DeskDive observation were exercised locally on Windows during 0.4.0 validation (see [GENESIS_HANDOFF.md](GENESIS_HANDOFF.md)). Results can vary by Studio/DeskDive version and other platforms remain unverified. No production game, account configuration, local database or private recording is included.

## Development

Run `python -m unittest discover -v` from the source root. The offline tests use synthetic fixtures and disposable workspaces; details are in [TESTES.md](TESTES.md) and [ROADMAP.md](ROADMAP.md). [Contributing](CONTRIBUTING.md) covers linting, testing and safe pull requests. See the [changelog](CHANGELOG.md), [agent guidance](AGENTS.md), [architecture](ARCHITECTURE.md) and [code of conduct](CODE_OF_CONDUCT.md).

Created by Luis Augusto Gomes. Distributed under the [MIT License](LICENSE).
