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

For a visible pause, open `python -m genesis gui`, choose **Soma em etapas**, enable **Uma etapa**, then **Executar**. Disable the checkbox and choose **Retomar**. The CLI equivalent for an existing pause is `python -m genesis run "@retomar" --resume ID`. Use the same mission and home. Resume checks the plan signature and re-observes previous effects. Writes sharing a declared scope are validated by their latest verified write, so chained writes can resume; a changed workspace or closed test window still invalidates a checkpoint.

Cancellation is cooperative. A blocking call can outlast its deadline. Only paused runs can resume. Inspect the application before retrying after a crash, failure or uncertain write. Rollback is best effort and depends on adapter receipts.

## Goals in words

Instead of writing JSON, you can state a goal. The offline rules planner recognizes these families in Portuguese and English:

```sh
python -m genesis goal "somar 10 e 7; somar 25 e 17"
python -m genesis goal "contar 2 cliques na bancada"
python -m genesis goal "criar projeto cronometro e testar"
python -m genesis goal "corrigir oficina"
python -m genesis goal "observar desktop"
python -m genesis goal "descobrir studio"
python -m genesis goal "mapear ambiente"
python -m genesis goal "analisar"
python -m genesis goal "aprender"
python -m genesis goal "usar habilidade NOME"
```

Join up to eight clauses with `;`, `depois`, `then` or a newline. A numeric goal such as `somar 10, 7 e 25` builds a chain of `math.sum` steps with a postcondition; `bancada` or `contar N cliques` builds a read-wait-repeat-check plan. `criar projeto cronometro e testar` checks the timer project, creates it only when absent and runs its fixed tests after approval; when the fresh `project` fact already says the files match, it reruns only the fixed tests with no build step and no write approval. `corrigir oficina` is described below. Unknown objectives print `status: unplanned` and execute nothing. A JSON object passed to `goal` is still accepted through the deterministic planner; all plans are compiled against the tool catalog before the first side effect.

Every write still asks for authorization once. The goal supervisor records each attempt in SQLite, including the plan rationale (planner, operators, confidence, `world` and `environment`) and classified failure. Planners receive `context["world"]` with facts from fresh sources only; when a plan declares the sources it depends on (`rationale["world"]`) and one is missing or stale, the supervisor refreshes it with read-only probes (`world_refresh` goal event, at most once per source per attempt) and asks the planner again before any side effect. On failure it invalidates the world sources touched by the failed run, then replans up to `--max-attempts` (default 3, range 1–5), passing the failure history and the updated environment context to the planner. A permission denial ends with `status: denied` without retrying. A failed plan is never repeated unchanged, except one extra try for a transient communication failure; a repeated plan stops with `status: stalled`. `paused` and `uncertain` runs are not retried automatically. The exit code is 0 for `complete` and 1 for other goal states.

### Pause, resume and inspect goals

```sh
python -m genesis goal "somar 10 e 7; somar 25 e 17" --pause-after 1
python -m genesis goal --resume GOAL_ID
python -m genesis goals
```

`--pause-after N` stops before the next step once N verified steps were emitted; the goal is saved as `paused` with the mission and run checkpoint. `goal --resume ID` re-validates the checkpoint and re-observes prior effects before continuing; it only accepts a paused goal. A goal can also pause from a resumed state when `--pause-after` is supplied again. On resume the engine re-observes the latest verified write of each declared resource scope and checks its postcondition and `matches`; earlier writes in the same scope were verified when they ran and were superseded by later writes on that state (for example `oficina.seed` → `oficina.fix`, or `lab.press` repetitions). Independent scopes and tools without a declared scope keep strict per-call validation. A changed workspace, closed test window or tampered value still makes resume fail with `checkpoint diverged`/`context diverged` (CLI exit code 2), leaving the goal paused, files untouched and earlier approvals not repeated; restoring the expected state allows resuming. For example, pause the workshop between seed and fix with `python -m genesis goal "corrigir oficina" --pause-after 3`, approve both writes, then run `python -m genesis goal --resume ID`.

### Workshop with a deliberate fault

`corrigir oficina` uses a small sandbox under `GENESIS_HOME/oficina` with two known files: `media.py` and `test_media.py`. The initial `media()` returns the sum instead of the arithmetic mean, so the independent test command observes exactly one failure among three tests. The plan is:

1. `oficina.seed` (write, approved) writes the buggy files.
2. `oficina.test` runs the fixed test source in an isolated `python -I -S -` child process and must observe `passed: false`.
3. `oficina.fix` (write, approved) replaces only `media.py`; its verification re-runs the tests and expects `state: fixed` and `passed: true`.
4. `oficina.test` and an assertion confirm the fixed result again.

Run the goal a second time: the fresh environment fact reports the workshop as `fixed`, so the supervisor plans the inspection tree directly — it inspects the real state and reruns `oficina.test` (plus the final assertion) with no writes and no new approvals. Buggy content is fixed and retested; an absent workshop (for example after a rollback or a false stale fact) is seeded and repaired; changed or unknown content is never overwritten and the goal ends `stalled` after the recovery branch refuses to proceed. If the world entry is missing or stale, it is refreshed with the read-only `oficina.inspect` probe before planning, and a failed attempt invalidates the source so the next attempt re-observes reality. Without a world model, the second run keeps the legacy behavior: `oficina.seed` fails safely because the directory already exists and the supervisor plans the recovery tree from the failure. No arbitrary code or path from the goal text reaches the filesystem or a shell; only the fixed sandbox templates and tool contracts are used.

### Environment model

```sh
python -m genesis world
python -m genesis world --refresh
```

The `world` table stores a sourced snapshot per environment area (`desktop`, `studio`, `project`, `oficina`, `lab`), with normalized facts, confidence, observation time and TTL status (`fresh` or `stale`). Goal executions feed the model only from independently verified events (complete, paused or uncertain runs; failed attempts do not populate it and instead invalidate the sources they touched). `World.context()` exposes to planners only the facts of fresh sources; `World.invalidate()` removes entries for the given sources. `world --refresh` and the pre-planning refresh call only read-only probes already in the catalog (`desktop.observe`, `studio.discover`, `project.inspect`, `oficina.inspect`), reporting `fresh`, `uncertain` below 0.8 confidence, `error` or `unavailable`; write tools are never invoked by refresh. `world` without the flag only reads stored facts and never contacts integrations. If a refresh probe fails, the planner is called again with whatever fresh facts are available and falls back to the safe legacy plan for that source.

### Optional planning providers

The default planner is offline and deterministic. To let a chat-completions compatible endpoint propose Mission V2 JSON for goals the rules planner does not recognize, configure a provider and opt in per command:

```powershell
$env:GENESIS_LLM_URL = "http://127.0.0.1:11434/v1"
$env:GENESIS_LLM_MODEL = "your-local-model"
python -m genesis goal "your objective here" --provider llm
```

The URL may be HTTPS or HTTP only for localhost/loopback; `GENESIS_LLM_KEY` is optional and becomes a Bearer token. The provider receives the goal, tool catalog, approved skill names, attempt context and world summary. Its answer is parsed strictly, compiled with `compile_plan`, still subject to write approvals and postcondition verification, and planning errors are recorded and bounded like any other planning failure. No provider is bundled or required, and model quality is not guaranteed. Without `--provider llm`, no network request is made.

## Learning and skills

Run `python -m genesis learn genesis/data/exemplo_aprender.json` from the checkout. Replace the contents of a copy with 3–16 input/output pairs in `examples` and up to 64 new values in `inputs`. Use consistent types. The bounded search tries up to four built-in transformations. A candidate is a hypothesis. If minimal rules disagree, the result may suggest a new input to label. Matching examples can reuse a cached rule for 30 days.

The maze lab uses Q-learning with opaque states and four actions. It trains each layout separately in a temporary workspace. Run `python -m tools.benchmark` from the checkout to compare 30 trials against an independent shortest-path calculation. The lab has no MCP actions.

For a reusable composition, run `propose genesis/data/habilidade.json`, then `review genesis/data/habilidade.json` after `python -m genesis`. Inspect the exact steps. Type APPROVE or APROVAR only to register that version. Then run `python -m genesis run genesis/data/usar_habilidade.json`. The result is 42. Skill names are unique. A completed linear read-only run can instead supply a proposal through `python -m genesis derive score.json --run-id ID --name score42`, or without a mission file for a goal run with `python -m genesis derive --run-id ID --name NAME`. Review and register the printed proposal file separately. Deriving a skill that contains a verified write requires the explicit `--allow-writes` flag; a write skill can only be derived from a single-attempt write step with a postcondition, and using it still asks for runtime approval. Once approved, run it with `python -m genesis goal "usar habilidade NAME"`. Failed or branching runs are rejected as skill sources instead of guessing an episode.

## Optional adapters

Desktop observation uses DeskDive on Windows. The lab button is invoked through the lab's own interface. Studio discovery uses the [official MCP launcher](https://create.roblox.com/docs/studio/mcp). The standalone smoke test (`python -m genesis.studio --test-local-play`) is restricted to a local copy named `MORRO_FREEROAM_TESTE.rbxl` in Edit mode. The file is not included. Do not substitute a production place. Play runs the place's own code. If a connection drops, check Studio before retrying. A rejected session is reported without copying login material. The Edit → Play → Edit lifecycle was exercised locally on a Windows machine with Studio during 0.4.0 validation; other machines, versions or places remain unverified. Only one acting DeskDive session can hold its runtime lock at a time, so finish other DeskDive clients before running a GENESIS desktop goal.

## Source map

| Path | Responsibility |
| --- | --- |
| [planner](../genesis/planner.py) and [agent](../genesis/agent.py) | Interpret goals, compose declared tools, supervise attempts, replan and resume. |
| [world](../genesis/world.py) and [providers](../genesis/providers.py) | Sourced environment snapshot and optional planning provider transport. |
| [planning](../genesis/planning.py) and [engine](../genesis/engine.py) | Compile, order, authorize, execute and verify. |
| [memory](../genesis/memory.py) and [learning](../genesis/learning.py) | SQLite, strategy scores, goals, missions and reviewable proposals. |
| [inference](../genesis/inference.py) and [reinforcement](../genesis/reinforcement.py) | Bounded inference and simulated training. |
| [adapters](../genesis/adapters.py) and [studio](../genesis/studio.py) | Trusted tools, workshop sandbox and local Studio lifecycle. |
