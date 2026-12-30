"""Central local. A fila mantém as chamadas de Tk exclusivamente na thread da janela."""

import json
import queue
import threading
import tkinter as tk
from contextlib import closing
from tkinter import filedialog, messagebox, ttk

from . import VERSION
from .adapters import Adapters
from .engine import Engine
from .memory import Memory
from .paths import DATA, DB, ROOT, prepare
from .planning import load

BG = "#08101c"
SIDE = "#101e2e"
CARD = "#16283a"
TEXT = "#e7efff"
DIM = "#9db4cd"
GREEN = "#56e7c4"
RED = "#ff947e"
TITLES = {
    "bancada": "Bancada Windows",
    "software": "Criar cronômetro",
    "retomar": "Soma em etapas",
    "desk": "Observar desktop",
    "studio": "Descobrir Studio",
    "analisar": "Analisar voltas",
    "aprender": "Aprender tarefas",
}
STATUS = {
    "complete": "Concluída",
    "paused": "Pausada",
    "failed": "Falhou",
    "uncertain": "Conferir efeito",
    "running": "Em andamento",
    "error": "Bloqueada",
}


def box(parent, bg=BG, **kw):
    return tk.Frame(parent, bg=bg, **kw)


def label(parent, title="", size=10, fg=TEXT, bold=False, **kw):
    return tk.Label(
        parent,
        text=title,
        bg=parent.cget("bg"),
        fg=fg,
        anchor="w",
        font=("Segoe UI", size, "bold" if bold else "normal"),
        **kw,
    )


def button(parent, title, cmd, color=CARD):
    return tk.Button(
        parent,
        text=title,
        font=("Segoe UI", 10, "bold"),
        bg=color,
        bd=0,
        fg=TEXT if color == CARD else BG,
        activebackground="#92d8ff",
        activeforeground=BG,
        disabledforeground="#61798b",
        padx=15,
        pady=8,
        cursor="hand2",
        command=cmd,
    )


EVENTS = {
    "verified": "Confirmado",
    "failed": "Falha",
    "failure": "Erro",
    "observation": "Leitura",
    "authorization": "Permissão",
    "granted": "Autorizada",
    "denied": "Negada",
    "skipped": "Ignorada",
    "replan": "Nova tentativa",
    "rollback": "Desfeito",
    "rollback_failed": "Falha ao desfazer",
    "dispatch": "Ação",
    **STATUS,
}


class Console:
    def __init__(self, win, db=DB):
        self.win, self.db = win, db
        self.q = queue.Queue()
        self.stop = threading.Event()
        self.busy = self.closing = False
        self.pending = None
        self.paused = {}
        win.title("GENESIS   /   Central de missões")
        win.geometry("1010x735")
        win.minsize(900, 665)
        win.configure(bg=BG)
        win.protocol("WM_DELETE_WINDOW", self.close)
        rail = box(win, SIDE, padx=18, pady=22)
        rail.pack(side="left", fill="y")
        label(rail, "G E N E S I S", 18, GREEN, True).pack(fill="x")
        label(rail, f"ADAPTIVE CORE    /    {VERSION}", 9, DIM).pack(fill="x")
        label(rail, "MISSÕES LOCAIS", 9, DIM, True).pack(fill="x", pady=(32, 9))
        self.items = []
        for f in sorted((ROOT / "missions").glob("*.json")):
            try:
                self.items.append((f, load(f)["id"]))
            except Exception:
                continue
        self.choices = []
        for i, (_, name) in enumerate(self.items):
            b = button(rail, f"{i + 1:02}    {TITLES.get(name, name)}", lambda i=i: self.select(i))
            b.configure(anchor="w", width=24)
            b.pack(fill="x", pady=3)
            self.choices.append(b)
        label(rail, "MEMÓRIA  /  SQLite", 9, DIM, True).pack(fill="x", pady=(24, 6))
        self.stats = label(rail, size=10, fg=GREEN)
        self.stats.pack(fill="x")
        self.history = label(rail, size=9, fg=DIM, justify="left")
        self.history.pack(fill="x", pady=6)
        main = box(win, padx=25, pady=21)
        main.pack(fill="both", expand=True)
        top = box(main)
        top.pack(fill="x")
        self.status = label(top, "Pronta", 11, GREEN, True)
        self.status.pack(side="right")
        self.title = label(top, size=21, bold=True)
        self.title.pack(side="left")
        self.tools = label(main, size=10, fg=DIM)
        self.tools.pack(fill="x", pady=(6, 19))
        self.progress = label(main, "Aguardando início", 11)
        self.progress.pack(fill="x")
        self.bar = ttk.Progressbar(main, mode="determinate", maximum=100)
        self.bar.pack(fill="x", pady=9)
        controls = box(main)
        controls.pack(fill="x", pady=5)
        self.run = button(controls, "Executar", lambda: self.start(False), GREEN)
        self.resume = button(controls, "Retomar", lambda: self.start(True))
        self.cancel = button(controls, "Interromper", self.interrupt, RED)
        for b in [self.run, self.resume, self.cancel]:
            b.pack(side="left", padx=(0, 9))
        self.cancel.configure(state="disabled")
        self.single = tk.BooleanVar(value=False)
        self.stepmode = tk.Checkbutton(
            controls,
            text="Uma etapa",
            variable=self.single,
            bg=BG,
            fg=TEXT,
            activebackground=BG,
            activeforeground=GREEN,
            selectcolor=CARD,
            font=("Segoe UI", 10),
        )
        self.stepmode.pack(side="right")
        self.extra = button(controls, "", self.special)
        perm = box(main, SIDE, padx=9, pady=9)
        perm.pack(fill="x", pady=12)
        self.request = label(
            perm, "Sem autorização pendente", 10, DIM, wraplength=355, justify="left"
        )
        self.request.pack(side="left", fill="x", expand=True)
        self.deny = button(perm, "Negar", lambda: self.reply(False))
        self.accept = button(perm, "Autorizar", lambda: self.reply(True), GREEN)
        for b in [self.accept, self.deny]:
            b.pack(side="right", padx=3)
            b.configure(state="disabled")
        label(main, "EVIDÊNCIAS   /   execução atual", 9, DIM, True).pack(fill="x", pady=(5, 7))
        self.log = tk.Text(
            main,
            bg=SIDE,
            fg=TEXT,
            padx=13,
            pady=11,
            bd=0,
            wrap="word",
            font=("Consolas", 10),
            state="disabled",
            height=7,
            width=40,
        )
        self.log.pack(fill="both", expand=True)
        for tag, color in [
            ("verified", GREEN),
            ("failed", RED),
            ("failure", RED),
            ("observation", DIM),
        ]:
            self.log.tag_configure(tag, foreground=color)
        self.refresh()
        self.select(next((i for i, (_, name) in enumerate(self.items) if name == "aprender"), 0))
        win.after(50, self.pump)

    def refresh(self):
        with closing(Memory(self.db)) as mem:
            self.paused = {}
            for rid, m, status in mem.history(100):
                if status == "paused":
                    self.paused.setdefault(m, rid)
            wins, losses = mem.db.execute("SELECT SUM(wins),SUM(losses) FROM strategies").fetchone()
            self.stats.configure(
                text=f"{wins or 0} acertos   /   {losses or 0} falhas\n{len(mem.approved())} habilidades aprovadas"
            )
            self.history.configure(
                text="\n".join(f"{m[:11]}   {STATUS.get(s, s)}" for _, m, s in mem.history(4))
            )

    def select(self, i):
        if self.busy:
            return
        self.index = i
        self.file, self.name = self.items[i]
        self.title.configure(text=TITLES.get(self.name, self.name))
        self.status.configure(text="Pronta", fg=GREEN)
        self.extra.pack_forget()
        if self.name in ("studio", "aprender"):
            self.extra.configure(text="Testar Play" if self.name == "studio" else "Meus exemplos")
            self.extra.pack(side="left")
        self.progress.configure(
            text={
                "analisar": "Análise offline de dados simulados",
                "aprender": "Três regras por exemplos e três labirintos por recompensa",
            }.get(self.name, self.file.name)
        )
        self.tools.configure(text="Núcleo local   •   MCP sob demanda")
        self.bar["value"] = 0
        self.resume.configure(state="normal" if self.name in self.paused else "disabled")
        for j, b in enumerate(self.choices):
            b.configure(fg=GREEN if i == j else TEXT)
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.write("Plano  /  " + "  →  ".join(s["id"] for s in load(self.file)["steps"]))

    def write(self, msg, tag=""):
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n", tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def reply(self, yes):
        if self.pending:
            self.pending.put(yes)
        self.pending = None
        self.request.configure(text="Sem autorização pendente", fg=DIM)
        for b in [self.accept, self.deny]:
            b.configure(state="disabled")

    def interrupt(self):
        self.stop.set()
        self.reply(False)
        self.status.configure(text="Interrompendo", fg=RED)

    def close(self):
        if self.busy:
            self.closing = True
            self.interrupt()
        else:
            self.win.destroy()

    def special(self):
        if self.busy:
            return
        if self.name == "studio":
            if messagebox.askokcancel(
                "GENESIS  /  Studio local",
                "Iniciar e encerrar o Play em MORRO_FREEROAM_TESTE.rbxl?\n"
                "Use a cópia local salva, sem APIs de produção. A janela precisa estar no modo Edit.",
            ):
                self.start(False, "studio")
        elif self.name == "aprender":
            path = filedialog.askopenfilename(
                title="Exemplos e entradas para previsão",
                initialdir=str(ROOT),
                filetypes=[("Exemplos JSON", "*.json")],
            )
            if path:
                self.start(False, "examples", path)

    def start(self, resume, action=None, path=None):
        if self.busy:
            return
        self.busy = True
        self.stop.clear()
        self.status.configure(text="Executando", fg=GREEN)
        self.extra.configure(state="disabled")
        if action:
            self.progress.configure(
                text="Verificando Edit, Play e retorno a Edit"
                if action == "studio"
                else "Inferindo regra a partir dos exemplos"
            )
        self.bar["value"] = 0
        for b in [self.run, self.resume, *self.choices]:
            b.configure(state="disabled")
        self.cancel.configure(state="normal")
        rid = self.paused.get(self.name) if resume else None
        single = self.single.get()
        self.stepmode.configure(state="disabled")

        def receive(e):
            self.q.put(("event", e))
            if single and e["kind"] == "checkpoint":
                self.stop.set()

        def ask(name, args):
            answer = queue.Queue()
            self.q.put(("ask", (name, args, answer)))
            while not self.stop.is_set():
                try:
                    return answer.get(timeout=0.1)
                except queue.Empty:
                    continue
            return False

        def work():
            status = "error"
            try:
                if action == "studio":
                    from .studio import check

                    r = check(True, lambda msg: self.q.put(("info", msg)), self.stop.is_set)
                    status = r["status"]
                    return
                if action == "examples":
                    from pathlib import Path

                    from .inference import experiment

                    if self.stop.is_set():
                        return
                    with closing(Memory(self.db)) as mem:
                        result = experiment(mem, load(Path(path)))
                    self.q.put(("info", json.dumps(result, indent=2, ensure_ascii=False)))
                    status = "complete" if result["status"] == "candidate" else "error"
                    return
                with closing(Memory(self.db)) as mem, Adapters(DATA) as env:
                    engine = Engine(mem, env.tools(), ask, self.stop.is_set, receive)
                    result = engine.run(load(self.file), rid)
                    status = result["status"]
            except Exception as exc:
                self.q.put(("error", str(exc)))
            finally:
                self.q.put(("end", status))

        threading.Thread(target=work, daemon=False).start()

    def pump(self):
        while not self.q.empty():
            kind, d = self.q.get()
            if kind == "ask":
                name, args, self.pending = d
                if self.stop.is_set():
                    self.reply(False)
                else:
                    self.request.configure(text=f"Permitir uma vez?  {name}  {args}", fg=GREEN)
                    for b in [self.accept, self.deny]:
                        b.configure(state="normal")
            elif kind == "event":
                tag = d["kind"]
                data = d["data"]
                if tag == "observation":
                    facts = data["facts"]
                    self.tools.configure(
                        text=f"Última leitura confirmada   •   {data['source']}   /   {len(facts.get('tools', [])) or '–'} ferramentas MCP"
                    )
                    data = {"mudanças": data["changes"]}
                if tag == "checkpoint":
                    self.bar["value"] = d["data"]["percent"]
                    continue
                self.progress.configure(text=f"{d['count']} etapas concluídas   /   {d['path']}")
                if tag == "verified" and isinstance(data, dict):
                    if "count" in data and "app" in data:
                        data = {"contador": data["count"]}
                    elif "tools" in data:
                        data = {"MCP": data["tools"], "monitores": len(data["monitors"])}
                desc = "" if data is None else json.dumps(data, ensure_ascii=False)[:350]
                self.write(f"{EVENTS.get(tag, tag)}   {d['tool']}   {desc}", tag)
            elif kind == "info":
                self.write(d)
            elif kind == "error":
                self.write(d, "failed")
            elif kind == "end":
                self.busy = False
                self.stepmode.configure(state="normal")
                self.extra.configure(state="normal")
                self.reply(False)
                self.status.configure(text=STATUS.get(d, d), fg=GREEN if d == "complete" else RED)
                if d == "complete":
                    self.bar["value"] = 100
                self.refresh()
                for b in [self.run, *self.choices]:
                    b.configure(state="normal")
                self.cancel.configure(state="disabled")
                self.resume.configure(state="normal" if self.name in self.paused else "disabled")
                if self.closing:
                    self.win.destroy()
                    return
        self.win.after(50, self.pump)


def main():
    prepare()
    app = Console(tk.Tk())
    app.win.mainloop()


if __name__ == "__main__":
    main()
