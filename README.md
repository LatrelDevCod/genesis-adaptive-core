![GENESIS · Adaptive Core](docs/genesis.svg)

**English** · [Português do Brasil](README.pt-BR.md) · [Guide](docs/GUIDE.md) · [Contribute](CONTRIBUTING.md) · [Security](SECURITY.md)

# GENESIS

GENESIS is a local Python automation framework for people who want to see what a task will do, approve changes and check the result. Describe a mission in JSON, inspect its branches, then run it with a local SQLite history. The core works offline using the Python standard library.

**0.3.0 · Alpha**  |  **Python 3.11+**  |  **MIT**  |  **Windows integrations are experimental**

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

## What you can run

| Command after `python -m genesis` | What happens |
| --- | --- |
| `list` and `tools` | List packaged missions and trusted capabilities. |
| `check path.json` | Validate a mission before dispatch. |
| `run "@software"` | With your approval, create a small timer in the local workspace and test its known source. |
| `run "@analisar"` | Analyze a **synthetic** race dataset without starting a game. |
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

## Scope and privacy

Local state lives in `~/.genesis` unless you set `GENESIS_HOME`. The database can contain arguments and observations. Review missions and exported summaries before sharing them. The workspace is a storage location, not an operating system security boundary.

DeskDive and Roblox Studio are optional Windows integrations. The standalone Studio test requires a specific local test place that is **not distributed**. Its transport has automated coverage with a simulated MCP server. Independent control of a live Studio session remains unverified. No production game, account configuration, local database or private recording is included.

## Development

Run `python -m unittest discover -v` from the source root. The offline tests use synthetic fixtures and disposable workspaces. [Contributing](CONTRIBUTING.md) covers linting, testing and safe pull requests. See the [changelog](CHANGELOG.md) and [code of conduct](CODE_OF_CONDUCT.md).

Created by Luis Augusto Gomes. Distributed under the [MIT License](LICENSE).
