# GENESIS user guide

[Home](../README.md) · [Português](pt-BR/GUIA.md)

## Install and isolate

The offline CLI requires Python 3.11 or newer with SQLite. In a source checkout, `python -m genesis demo` needs no installation. For an installed copy, start in the source root.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\genesis.exe demo
```

**Linux or macOS**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/genesis demo
```

The installer may fetch setuptools. For subsequent commands, use the same interpreter or activate the environment. Run `python -m genesis --version` to check the active copy. The desktop console requires Tkinter and a graphical session. Most interface labels and some diagnostic messages are in Portuguese.

By default, data goes to the current user's home under `.genesis`. To isolate a trial, set `$env:GENESIS_HOME = "$HOME/genesis-trial"` in PowerShell or `export GENESIS_HOME="$HOME/genesis-trial"` in a POSIX shell before launching. Use a private, writable directory outside the checkout.

## Write a first mission

Save this as `score.json` in your working directory.

```json
{
  "schema": 2,
  "id": "score",
  "vars": {
    "bonus": {
      "type": "int",
      "value": 5
    }
  },
  "steps": [
    {
      "id": "base",
      "tool": "math.sum",
      "args": {
        "a": 20,
        "b": 17
      }
    },
    {
      "id": "final",
      "needs": [
        "base"
      ],
      "tool": "math.sum",
      "args": {
        "a": "$results.base.total",
        "b": "$vars.bonus"
      },
      "after": [
        "$last.total",
        "eq",
        42
      ]
    }
  ]
}
```

```sh
python -m genesis check score.json
python -m genesis plan score.json
python -m genesis run score.json
python -m genesis history
```

The first step observes 37. The next uses that observation and a typed bonus to produce 42. Set the bonus to 6 to exercise a failed postcondition. A run prints one JSON event per line and exits with 0 on completion, 1 for a stopped or unsuccessful run, or 2 for invalid input. Interactive approval prompts may also appear. Replace ID in `python -m genesis report --run-id ID` with the run identifier from history. Reports omit raw observations. Check the metadata before sharing.

### Schema 2 reference

| Field | Behavior |
| --- | --- |
| `schema`, `id`, `steps` | Use version 2, an ASCII identifier starting with a letter and a nonempty step list. IDs allow letters, digits, hyphens and underscores up to 48 characters. |
| `vars` | Named typed values. Supported types are int, float, bool and str. |
| `needs`, `when`, `repeat` | Order steps within a block, skip by predicate or repeat up to 20 times. |
| `tool`, `args`, `before`, `after` | Invoke a registered adapter with checked arguments. A write needs explicit approval, an observation and an after predicate. |
| `wait`, `until`, `attempts` | Poll a read adapter for an observed condition. Maximum 25 attempts. |
| `branch`, `then`, `else` | Choose one of two nonempty blocks. The compiler checks both. |
| `assert`, `skill` | Test a predicate or invoke a named composition. Use one operation per step. |
| `fallback` | Up to four alternative reads. Prior outcomes rank declared options only. |
| `budget`, `timeout` | Mission defaults of 80 units and 60 seconds. Upper bounds are 300 units and 600 seconds. |

Predicates are three-item arrays using eq, ne, lt, le, gt, ge or in. Reference `$vars.name`, `$last.field`, `$results.step.field` or the zero-based `$index`. Repeated IDs overwrite their previous result. Use unique names when referring across blocks. Files are limited to 128 KiB. V1 is validation-only in the public CLI.

`plan` displays possible paths, tools and approval flags. It can initialize local state but never calls mission tools. Read operations may open a test window, inspect desktop metadata or launch a local client. Inspect the file as well as the plan.

## Approval and recovery

Try `python -m genesis run "@software"`. The timer example asks before creating files under `cronometro`. Reply YES or SIM to approve once. The adapter checks both sources before running the fixed tests in a child interpreter. A mismatched file is preserved.

For a visible pause, open `python -m genesis gui`, choose **Soma em etapas**, enable **Uma etapa**, then **Executar**. Disable the checkbox and choose **Retomar**. The CLI equivalent for an existing pause is `python -m genesis run "@retomar" --resume ID`. Use the same mission and home. Resume checks the plan signature and re-observes previous effects. A changed or closed test window can invalidate a checkpoint.

Cancellation is cooperative. A blocking call can outlast its deadline. Only paused runs can resume. Inspect the application before retrying after a crash, failure or uncertain write. Rollback is best effort and depends on adapter receipts.

## Learning and skills

Run `python -m genesis learn genesis/data/exemplo_aprender.json` from the checkout. Replace the contents of a copy with 3–16 input/output pairs in `examples` and up to 64 new values in `inputs`. Use consistent types. The bounded search tries up to four built-in transformations. A candidate is a hypothesis. If minimal rules disagree, the result may suggest a new input to label. Matching examples can reuse a cached rule for 30 days.

The maze lab uses Q-learning with opaque states and four actions. It trains each layout separately in a temporary workspace. Run `python -m tools.benchmark` from the checkout to compare 30 trials against an independent shortest-path calculation. The lab has no MCP actions.

For a reusable composition, run `propose genesis/data/habilidade.json`, then `review genesis/data/habilidade.json` after `python -m genesis`. Inspect the exact steps. Type APPROVE or APROVAR only to register that version. Then run `python -m genesis run genesis/data/usar_habilidade.json`. The result is 42. Skill names are unique. A completed linear read-only run can instead supply a proposal through `python -m genesis derive score.json --run-id ID --name score42`. Review and register the printed proposal file separately.

## Optional adapters

Desktop observation uses DeskDive on Windows. The lab button is invoked through the lab's own interface. Studio discovery uses the [official MCP launcher](https://create.roblox.com/docs/studio/mcp). The smoke test in **Descobrir Studio → Testar Play** is restricted to a local copy named `MORRO_FREEROAM_TESTE.rbxl` in Edit. The file is not included. Do not substitute a production place. Play runs the place's own code. If a connection drops, check Studio before retrying. A rejected session is reported without copying login material. Live independent control is unverified.

## Source map

| Path | Responsibility |
| --- | --- |
| [planning](../genesis/planning.py) and [engine](../genesis/engine.py) | Compile, order, authorize, execute and verify. |
| [memory](../genesis/memory.py) and [learning](../genesis/learning.py) | SQLite, strategy scores and reviewable proposals. |
| [inference](../genesis/inference.py) and [reinforcement](../genesis/reinforcement.py) | Bounded inference and simulated training. |
| [adapters](../genesis/adapters.py) and [studio](../genesis/studio.py) | Trusted tools and local Studio lifecycle. |
