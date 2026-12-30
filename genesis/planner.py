"""Offline goal interpretation. Compose declared tool contracts into Mission V2 data.

Proposals are never trusted: Engine or Agent compiles the whole plan, asks authorization
for every write and accepts only independently verified observations.
"""

import hashlib
import re
import unicodedata

from .planning import Deterministic, check

SEPARATOR = re.compile(r"\s*(?:;|->|\be\s+depois\b|\bdepois\b|\bthen\b|\n)\s*", re.IGNORECASE)
SKILL = re.compile(
    r"^(?:(?:usar|use|executar|execute|rodar|run)\s+(?:a\s+)?habilidade|habilidade|skill)\s+"
    r"([a-zA-Z][a-zA-Z_0-9-]{0,47})$",
    re.IGNORECASE,
)


class UnsupportedGoal(ValueError):
    """The planner does not understand the objective; nothing was executed."""


def normalize(text):
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", plain).strip().lower()


class Builder:
    def __init__(self, catalog):
        self.catalog = catalog
        self.steps, self.skills, self.vars = [], {}, {}
        self.used, self.requirements = set(), set()
        self.world_sources, self.environment = set(), {}

    def need(self, *names):
        missing = [n for n in names if n not in self.catalog]
        if missing:
            raise UnsupportedGoal("ferramenta ausente no catálogo: " + ", ".join(missing))
        self.requirements.update(names)

    def world(self, *sources):
        """Declare environment sources whose fresh facts this operator consults."""
        self.world_sources.update(sources)

    def var(self, ns, name, typ, value):
        key = f"{ns}_{name}"
        self.vars[key] = {"type": typ, "value": value}
        return "$vars." + key

    def add(self, step):
        if step["id"] in self.used:
            raise ValueError("internal step id collision")
        self.used.add(step["id"])
        self.steps.append(step)
        return step["id"]


def world_fact(ctx, source):
    """Return fresh facts for a source from the planner context, if any."""
    world = (ctx or {}).get("world")
    facts = world.get("facts") if isinstance(world, dict) else None
    if isinstance(facts, dict):
        value = facts.get(source)
        if isinstance(value, dict):
            return value
    return None


def op_sum(b, ns, match, ctx):
    b.need("math.sum")
    nums = [int(x) for x in re.findall(r"-?\d+", match.group(1))]
    if not 2 <= len(nums) <= 12:
        raise UnsupportedGoal("informe de 2 a 12 inteiros para somar")
    if any(abs(x) > 10**9 for x in nums):
        raise UnsupportedGoal("inteiro grande demais")
    prev, acc = None, nums[0]
    for i, number in enumerate(nums[1:], 1):
        sid = f"{ns}_sum{i}"
        acc += number
        step = {
            "id": sid,
            "tool": "math.sum",
            "args": {"a": nums[0] if prev is None else f"$results.{prev}.total", "b": number},
            "after": ["$last.total", "eq", acc],
        }
        if prev:
            step["needs"] = [prev]
        b.add(step)
        prev = sid
    b.add({"id": f"{ns}_check", "assert": [f"$results.{prev}.total", "eq", acc], "needs": [prev]})
    return "sum"


def op_lab(b, ns, match, ctx):
    b.need("lab.read", "lab.press")
    found = re.search(r"\b(\d{1,3})\b", match.string)
    count = int(found.group(1)) if found else 2
    if not 1 <= count <= 20:
        raise UnsupportedGoal("a bancada aceita de 1 a 20 cliques")
    limit = b.var(ns, "limit", "int", count)
    button = b.var(ns, "button", "str", "Adicionar")
    skill = f"{ns}_add"
    b.skills[skill] = [
        {
            "id": "press",
            "tool": "lab.press",
            "args": {"name": button},
            "before": ["$last.count", "lt", limit],
            "after": ["$last.count", "gt", "$index"],
        }
    ]
    window, ready = f"{ns}_window", f"{ns}_ready"
    pair, final = f"{ns}_pair", f"{ns}_final"
    b.add({"id": window, "tool": "lab.read", "after": ["$last.count", "eq", 0]})
    b.add(
        {
            "id": ready,
            "wait": "lab.read",
            "until": ["$last.app", "eq", "GENESIS LAB"],
            "attempts": 3,
            "needs": [window],
        }
    )
    b.add({"id": pair, "repeat": count, "skill": skill, "needs": [ready]})
    b.add(
        {
            "id": final,
            "tool": "lab.read",
            "after": ["$last.count", "eq", limit],
            "needs": [pair],
        }
    )
    b.add(
        {
            "id": f"{ns}_confirmed",
            "assert": [f"$results.{final}.count", "eq", limit],
            "needs": [final],
        }
    )
    return "lab_count"


def op_software(b, ns, match, ctx):
    b.need("project.build", "project.inspect", "project.test")
    b.world("project")
    failed = any(
        str(f.get("tool", "")).startswith("project.") for f in (ctx.get("failures") or [])
    )
    facts = world_fact(ctx, "project")
    matches = facts.get("matches") if facts else None
    if isinstance(matches, bool):
        b.environment["project"] = "matches" if matches else "differs"
    if not failed and matches is True:
        # Fresh verified fact: the sample project matches. Only rerun the fixed tests.
        suite = f"{ns}_suite"
        b.add(
            {
                "id": suite,
                "tool": "project.test",
                "after": ["$last.passed", "eq", True],
            }
        )
        b.add(
            {
                "id": f"{ns}_confirmed",
                "assert": [f"$results.{suite}.passed", "eq", True],
                "needs": [suite],
            }
        )
        return "software"
    read, choose = f"{ns}_read", f"{ns}_choose"
    exists, suite = f"{ns}_exists", f"{ns}_suite"
    b.add({"id": read, "tool": "project.inspect"})
    if failed:
        # A previous build failed: inspect first and never overwrite divergent user files.
        blocked = f"{ns}_blocked"
        b.add(
            {
                "id": choose,
                "branch": [f"$results.{read}.matches", "eq", True],
                "then": [{"id": exists, "assert": ["$last.matches", "eq", True]}],
                "else": [{"id": blocked, "assert": [f"$results.{read}.matches", "eq", True]}],
                "needs": [read],
            }
        )
    else:
        create = f"{ns}_create"
        b.add(
            {
                "id": choose,
                "branch": [f"$results.{read}.matches", "eq", True],
                "then": [{"id": exists, "assert": ["$last.matches", "eq", True]}],
                "else": [
                    {
                        "id": create,
                        "tool": "project.build",
                        "after": ["$last.matches", "eq", True],
                    }
                ],
                "needs": [read],
            }
        )
    b.add(
        {
            "id": suite,
            "tool": "project.test",
            "after": ["$last.passed", "eq", True],
            "needs": [choose],
        }
    )
    b.add(
        {
            "id": f"{ns}_confirmed",
            "assert": [f"$results.{suite}.passed", "eq", True],
            "needs": [suite],
        }
    )
    return "software"


def op_oficina(b, ns, match, ctx):
    b.need("oficina.seed", "oficina.inspect", "oficina.test", "oficina.fix")
    b.world("oficina")
    failed = any(
        str(f.get("tool", "")).startswith("oficina.") for f in (ctx.get("failures") or [])
    )
    facts = world_fact(ctx, "oficina")
    state = facts.get("state") if facts else None
    if isinstance(state, str):
        b.environment["oficina"] = state
    # Fresh facts saying files already exist (buggy/fixed/changed) must not trigger a blind
    # seed: inspect the live state and adapt. Absent, unknown or stale facts keep the normal
    # seed plan; any earlier failure always plans from inspection.
    if not failed and state not in ("buggy", "fixed", "changed"):
        seed, first = f"{ns}_seed", f"{ns}_first"
        repair, retest = f"{ns}_repair", f"{ns}_retest"
        b.add(
            {
                "id": seed,
                "tool": "oficina.seed",
                "after": ["$last.state", "eq", "buggy"],
            }
        )
        # Observe the deliberate failure instead of presuming it.
        b.add(
            {
                "id": first,
                "tool": "oficina.test",
                "after": ["$last.passed", "eq", False],
                "needs": [seed],
            }
        )
        b.add(
            {
                "id": repair,
                "tool": "oficina.fix",
                "after": ["$last.passed", "eq", True],
                "needs": [first],
            }
        )
        b.add(
            {
                "id": retest,
                "tool": "oficina.test",
                "after": ["$last.passed", "eq", True],
                "needs": [repair],
            }
        )
        b.add(
            {
                "id": f"{ns}_confirmed",
                "assert": [f"$results.{retest}.passed", "eq", True],
                "needs": [retest],
            }
        )
        return "oficina"

    # Recovery after a failed attempt: inspect the real state and adapt, never overwrite edits.
    read, choose = f"{ns}_read", f"{ns}_choose"
    suite, diagnose = f"{ns}_suite", f"{ns}_diagnose"
    repair, retest, blocked = f"{ns}_repair", f"{ns}_retest", f"{ns}_blocked"
    seed, first, repair2, retest2 = (
        f"{ns}_seed_again",
        f"{ns}_first_again",
        f"{ns}_repair_again",
        f"{ns}_retest_again",
    )
    b.add({"id": read, "tool": "oficina.inspect"})
    b.add(
        {
            "id": choose,
            "branch": [f"$results.{read}.state", "eq", "fixed"],
            "then": [
                {
                    "id": suite,
                    "tool": "oficina.test",
                    "after": ["$last.passed", "eq", True],
                }
            ],
            "else": [
                {
                    "id": diagnose,
                    "branch": [f"$results.{read}.state", "eq", "buggy"],
                    "then": [
                        {
                            "id": repair,
                            "tool": "oficina.fix",
                            "after": ["$last.passed", "eq", True],
                        },
                        {
                            "id": retest,
                            "tool": "oficina.test",
                            "after": ["$last.passed", "eq", True],
                            "needs": [repair],
                        },
                    ],
                    "else": [
                        {
                            "id": f"{ns}_absent",
                            "branch": [f"$results.{read}.state", "eq", "absent"],
                            "then": [
                                {
                                    "id": seed,
                                    "tool": "oficina.seed",
                                    "after": ["$last.state", "eq", "buggy"],
                                },
                                {
                                    "id": first,
                                    "tool": "oficina.test",
                                    "after": ["$last.passed", "eq", False],
                                    "needs": [seed],
                                },
                                {
                                    "id": repair2,
                                    "tool": "oficina.fix",
                                    "after": ["$last.passed", "eq", True],
                                    "needs": [first],
                                },
                                {
                                    "id": retest2,
                                    "tool": "oficina.test",
                                    "after": ["$last.passed", "eq", True],
                                    "needs": [repair2],
                                },
                            ],
                            "else": [
                                {
                                    "id": blocked,
                                    "assert": [f"$results.{read}.matches", "eq", True],
                                }
                            ],
                        }
                    ],
                }
            ],
            "needs": [read],
        }
    )
    b.add(
        {
            "id": f"{ns}_confirmed",
            "assert": ["$last.passed", "eq", True],
            "needs": [choose],
        }
    )
    return "oficina_recovery"


def op_desktop(b, ns, match, ctx):
    b.need("desktop.observe")
    b.add(
        {
            "id": f"{ns}_observe",
            "tool": "desktop.observe",
            "after": ["$last.available", "eq", True],
        }
    )
    return "desktop"


def op_studio(b, ns, match, ctx):
    b.need("studio.discover")
    b.add(
        {
            "id": f"{ns}_catalog",
            "tool": "studio.discover",
            "timeout": 45,
            "after": ["$last.catalog_size", "gt", 0],
        }
    )
    return "studio"


def op_ambiente(b, ns, match, ctx):
    b.need("desktop.observe", "studio.discover")
    desktop = f"{ns}_desktop"
    b.add(
        {
            "id": desktop,
            "tool": "desktop.observe",
            "after": ["$last.available", "eq", True],
        }
    )
    b.add(
        {
            "id": f"{ns}_studio",
            "tool": "studio.discover",
            "timeout": 45,
            "after": ["$last.catalog_size", "gt", 0],
            "needs": [desktop],
        }
    )
    return "ambiente"


def op_records(b, ns, match, ctx):
    b.need("records.stats")
    cash, jumps = f"{ns}_recompensas", f"{ns}_saltos"
    b.add(
        {
            "id": cash,
            "tool": "records.stats",
            "args": {
                "source": "studio",
                "table": "log",
                "field": "cash",
                "where": "",
                "equals": "",
            },
            "after": ["$last.delta", "eq", 450],
        }
    )
    b.add(
        {
            "id": jumps,
            "tool": "records.stats",
            "args": {
                "source": "studio",
                "table": "log",
                "field": "decision.lead",
                "where": "decision.kind",
                "equals": "jump",
            },
            "after": ["$last.count", "eq", 6],
            "needs": [cash],
        }
    )
    b.add(
        {
            "id": f"{ns}_variacao",
            "assert": ["$last.maximum", "gt", "$last.minimum"],
            "needs": [jumps],
        }
    )
    return "records"


def op_aprender(b, ns, match, ctx):
    b.need("learn.transform", "learn.lab")
    discover, train = f"{ns}_descobrir", f"{ns}_treinar"
    b.add(
        {
            "id": discover,
            "tool": "learn.transform",
            "args": {
                "examples": '[["ab-321","123"],["s52x1","125"],["9/7/2","279"]]',
                "item": '"A0B812"',
            },
            "after": ["$last.output", "eq", "2180"],
        }
    )
    b.add(
        {
            "id": train,
            "tool": "learn.lab",
            "after": ["$last.after", "eq", 3],
            "needs": [discover],
        }
    )
    b.add(
        {
            "id": f"{ns}_validar",
            "assert": ["$last.examples_correct", "eq", 9],
            "needs": [train],
        }
    )
    return "learning"


def op_skill(b, ns, match, ctx):
    name = match.group(1)
    approved = ctx.get("approved")
    if approved is not None and name not in approved:
        raise UnsupportedGoal("habilidade não aprovada: " + name)
    check(isinstance(b.catalog, dict), "catalog")
    b.add({"id": f"{ns}_use", "skill": name})
    b.requirements.add("skill:" + name)
    return "skill"


RULES = (
    (
        re.compile(r"\b(oficina|falha proposital|bug proposital|proposital)\b"),
        op_oficina,
    ),
    (
        re.compile(
            r"(?=.*\b(criar|construir|gerar|montar|build|make)\b)(?=.*\b(cronometro|projeto|software)\b)"
            r"|(?=.*\bcronometro\b)(?=.*\b(testar|teste|test|verificar|executar)\b)"
        ),
        op_software,
    ),
    (re.compile(r"^(?:somar|some|soma|sum|adicione|adicionar|add)\b(.*)$"), op_sum),
    (
        re.compile(
            r"\b(bancada|laboratorio|lab)\b"
            r"|\b(contar|pressionar|pressione|clicar|clique|cliques|botao)\b.*\d"
        ),
        op_lab,
    ),
    (re.compile(r"\bambiente\b"), op_ambiente),
    (re.compile(r"\b(desktop|area de trabalho|monitor|monitores|tela)\b"), op_desktop),
    (re.compile(r"\b(studio|estudio|estudios)\b"), op_studio),
    (
        re.compile(r"\b(analisar|analise|estatisticas?|recompensas|records|dataset)\b"),
        op_records,
    ),
    (re.compile(r"\b(aprender|aprendizado|learn|regras)\b"), op_aprender),
)

HELP = (
    "objetivos reconhecidos: somar N ...; contar N cliques na bancada; criar projeto cronometro "
    "e testar; corrigir oficina; observar desktop; descobrir studio; analisar; aprender; "
    "usar habilidade NOME; mapear ambiente; ou JSON de missão V2"
)


class RulePlanner:
    name = "rules"

    def __init__(self):
        self.last = None

    def _dispatch(self, text, builder, ns, ctx):
        for pattern, handler in RULES:
            match = pattern.search(text)
            if match:
                return handler(builder, ns, match, ctx)
        raise UnsupportedGoal("objetivo não reconhecido: " + text[:80] + " | " + HELP)

    def propose(self, goal, catalog, context=None):
        check(isinstance(goal, str) and 0 < len(goal.strip()) <= 2000, "objetivo")
        text = goal.replace("→", "->").strip()
        clauses = [c.strip() for c in SEPARATOR.split(text) if c.strip()]
        if not 1 <= len(clauses) <= 8:
            raise UnsupportedGoal("informe de 1 a 8 etapas separadas por ; ou depois")
        builder = Builder(catalog)
        operators = []
        for i, clause in enumerate(clauses, 1):
            skill_match = SKILL.match(clause.strip())
            if skill_match:
                operators.append(op_skill(builder, f"c{i}", skill_match, context or {}))
                continue
            normalized = normalize(clause)
            if normalized:
                operators.append(self._dispatch(normalized, builder, f"c{i}", context or {}))
        if not builder.steps:
            raise UnsupportedGoal("objetivo vazio")
        mission = {
            "schema": 2,
            "id": "goal_" + hashlib.sha256(normalize(goal).encode()).hexdigest()[:12],
            "steps": builder.steps,
        }
        if builder.vars:
            mission["vars"] = builder.vars
        if builder.skills:
            mission["skills"] = builder.skills
        self.last = {
            "planner": "rules",
            "operators": operators,
            "confidence": 1.0,
            "requires": sorted(builder.requirements),
        }
        if builder.world_sources:
            self.last["world"] = sorted(builder.world_sources)
        if builder.environment:
            self.last["environment"] = dict(builder.environment)
        return mission


class AutoPlanner:
    """JSON goals go to the deterministic planner; text goes to rules, then an optional provider."""

    name = "auto"

    def __init__(self, llm=None):
        self.rules = RulePlanner()
        self.llm = llm
        self.last = None

    def propose(self, goal, catalog, context=None):
        check(isinstance(goal, str) and 0 < len(goal.strip()) <= 2000, "objetivo")
        if goal.strip().startswith("{"):
            proposal = Deterministic().propose(goal, catalog)
            check(isinstance(proposal, dict), "JSON de missão deve ser um objeto")
            self.last = {"planner": "deterministic", "operators": ["json"], "confidence": 1.0}
            return proposal
        try:
            proposal = self.rules.propose(goal, catalog, context)
            self.last = self.rules.last
            return proposal
        except UnsupportedGoal:
            if not self.llm:
                raise
            proposal = self.llm.propose(goal, catalog, context)
            self.last = {
                "planner": "llm",
                "operators": ["provider"],
                "confidence": 0.6,
                "requires": ["provider"],
            }
            return proposal


def compile_goal(goal, catalog, planner=None, context=None):
    """Return (mission, rationale) without executing anything."""
    planner = planner or AutoPlanner()
    mission = planner.propose(goal, catalog, context)
    return mission, getattr(planner, "last", None)


__all__ = [
    "AutoPlanner",
    "Deterministic",
    "RulePlanner",
    "UnsupportedGoal",
    "compile_goal",
]
