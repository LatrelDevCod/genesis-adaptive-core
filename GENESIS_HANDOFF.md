# GENESIS_HANDOFF · 0.5.0

[Repositório público](https://github.com/LatrelDevCod/genesis-adaptive-core) · [Testes no GitHub Actions](https://github.com/LatrelDevCod/genesis-adaptive-core/actions)

As notas abaixo descrevem os testes e o estado local antes do primeiro envio ao GitHub.

**Data:** 29/12/2026 · **Versão:** `0.5.0` · **Repositório canônico:** `genesis-open-source` (local, branch `main`, sem remoto configurado) · **Publicação:** não realizada (aguardando autorização específica)

Leia também: [README.pt-BR.md](README.pt-BR.md) · [Guia](docs/pt-BR/GUIA.md) · [Arquitetura](ARCHITECTURE.md) · [Testes](TESTES.md) · [ROADMAP.md](ROADMAP.md) · [AGENTS.md](AGENTS.md) · [CHANGELOG.md](CHANGELOG.md)

## Objetivo da etapa

Entregar a primeira prioridade alta do roadmap: **planejamento sensível ao ambiente**. O planejador deve decidir a partir de fatos frescos do `World`; fontes ausentes ou vencidas são atualizadas com sondas de leitura antes da decisão; falhas invalidam o que pode ter mudado; e os operadores `oficina` e `software` deixam de reescrever ou reconstruir o que já está comprovadamente pronto — sem nunca sobrescrever edições do usuário e preservando o comportamento legado quando não há mundo. Base cumulativa: 0.4.1, 0.4.0, 0.3.0 e anteriores preservados.

## O que foi entregue na 0.5.0

### Código alterado

- [genesis/world.py](genesis/world.py): `World.context(now=None)` retorna `{sources, fresh, stale, facts}` com fatos apenas das fontes frescas; `World.invalidate(sources)` apaga entradas via `Memory.world_del` e devolve as fontes removidas.
- [genesis/memory.py](genesis/memory.py): `Memory.world_del(sources)` remove linhas da tabela `world`.
- [genesis/agent.py](genesis/agent.py): `_snapshot()` passa a retornar `World.context()`; após cada proposta, lê `rationale.get("world")`, consulta `World.missing`, executa `World.refresh` (somente leitura) para fontes ausentes/vencidas ainda não tentadas na tentativa, emite evento de objetivo `world_refresh` com `{"attempt", "sources", "report"}`, atualiza `context["world"]` e re-propõe (limite de 8 fontes por tentativa); falha de refresh vira relatório de erro e o planejador decide com o que houver. `_invalidate_world(run_id)` remove as fontes mapeadas por `WORLD_SOURCES` a partir das ferramentas usadas no run quando a tentativa termina `failed`, tanto em run novo quanto em retomada. O evento `goal/plan` inclui `world` e `environment`.
- [genesis/planner.py](genesis/planner.py): `Builder` ganhou `world_sources`, `environment` e `world(*sources)`; helper `world_fact(ctx, source)` lê somente `ctx["world"]["facts"][source]`. `RulePlanner.propose` registra `last["world"]` e `last["environment"]` quando presentes. `op_oficina` declara `oficina`: sem falha e sem fato fresco de estado existente mantém o plano normal de seed; com fato fresco `buggy`/`fixed`/`changed` (ou após falha `oficina.*`) usa a árvore de inspeção (`oficina_recovery`). `op_software` declara `project`: com fato fresco `matches == True` e sem falha anterior `project.*`, planeja apenas `project.test` com pós-condição + assert; caso contrário mantém `inspect → branch → build/test → assert`.
- [genesis/adapters.py](genesis/adapters.py): `Adapters.test()` (projeto cronômetro) retorna também `project="cronometro"` e `matches=True`, então um teste bem-sucedido deixa o fato fresco de `project` com `matches: true`.
- [genesis/__init__.py](genesis/__init__.py) e [pyproject.toml](pyproject.toml): versão 0.5.0.
- [tests/test_operational.py](tests/test_operational.py): 37 testes no arquivo (9 novos; 262 no total): `World.context`/`invalidate`; decisões do `RulePlanner` com fatos frescos (oficina fixed/buggy/absent/ausente/vencido; projeto matches/differs); `Agent` refrescando fonte vencida antes de decidir; fallback quando o refresh falha; protocolo `rationale.world` para planejador customizado; invalidação após tentativa falha sem sobrescrever `changed`; reuso do projeto cronômetro só com `project.test`, recusa de adulteração e recuperação sem sobrescrita; CLI em duas execuções no mesmo home sem autorizações na segunda. O teste da segunda execução com mundo fresco foi renomeado/atualizado (`test_agent_completes_workshop_then_uses_fresh_world_on_second_run`); o replanejamento legado sem mundo continua coberto em `test_agent_without_world_replans_on_existing_workshop`.
- Documentação: [CHANGELOG.md](CHANGELOG.md), [README.md](README.md), [README.pt-BR.md](README.pt-BR.md), [docs/GUIDE.md](docs/GUIDE.md), [docs/pt-BR/GUIA.md](docs/pt-BR/GUIA.md), [ARCHITECTURE.md](ARCHITECTURE.md), [AGENTS.md](AGENTS.md), [TESTES.md](TESTES.md), [ROADMAP.md](ROADMAP.md) e este handoff.

### Decisões de projeto

- **O planejador declara a dependência, o supervisor garante o frescor.** `rationale["world"]` é o contrato comum a operadores de regras, planejadores customizados e LLM (que pode preencher a mesma chave). O `Agent` atualiza apenas fontes declaradas, somente com ferramentas `write=False` do `REFRESH` já existente, no máximo uma vez por fonte e por tentativa; sem `rationale["world"]` nada muda.
- **Fato vencido nunca chega à decisão.** `World.context` filtra `fresh`; o resumo exibido por `world` continua com o formato anterior (`summary()`), e `World.refresh`/`context` permanecem separados.
- **Falha desconfia do mundo.** Uma tentativa `failed` pode ter alterado arquivos antes do rollback ou da recusa; por isso as fontes das ferramentas usadas no run são invalidadas antes do replanejamento, forçando uma nova leitura na tentativa seguinte. Execuções `complete`/`paused`/`uncertain` seguem sendo a única fonte de alimentação do mundo (`verified`).
- **`oficina`:** estado fresco `fixed` usa a árvore de inspeção (`inspect` → testa), sem seed nem fix, e portanto sem autorizações; `buggy` inspeciona, corrige e testa; `changed` inspeciona e recusa sem tocar no arquivo; `absent` mantém o plano normal curto de seed. O mesmo plano de recuperação que falhar é bloqueado pelo supervisor (`stalled`).
- **`software`:** `matches: true` fresco evita `inspect`/`build` e roda só `project.test` (sem autorização de escrita). `project.test` recusa com `PermissionError("project changed")` se o modelo de arquivos divergir, então uma adulteração posterior ao fato fresco nunca é executada como se fosse o projeto original; a falha invalida `project`, o próximo refresh mostra `matches: false` e o plano de recuperação continua sem autorização para sobrescrever. `project.build` continua exigindo autorização e recusando sobrescrita.
- **Compatibilidade:** `Adapters.test` ganhou campos extras nos fatos observados (mesma ferramenta, mesma verificação; nenhum campo de `schema()` mudou). `RulePlanner.last` ganhou chaves opcionais. `World.summary` e o catálogo de 7 missões permanecem intactos.

## Testes e evidências reais (0.5.0)

- **Automatizados:** `python -m unittest discover` → **262 testes OK** (~12 s) no Windows 11, Python 3.12; `python -m unittest tests.test_operational` → 37 testes OK.
- **Validação real no Windows** (`GENESIS_HOME` isolado em `%TEMP%\opencode\genesis-050-live`, `genesis-050-stale`, `genesis-050-project`, processos `python -m genesis ...` separados; detalhes em [TESTES.md](TESTES.md)):
  - `--version` → `GENESIS 0.5.0`.
  - `goal "corrigir oficina"` (`SIM`, `SIM`) em home novo → `world_refresh` inicial de `oficina` (`fresh`), plano `oficina` com `environment: {oficina: absent}`, `complete` em 1 tentativa; no banco, o run registrou `granted` apenas para `oficina.seed` e `oficina.fix`.
  - Segunda execução de `goal "corrigir oficina"` sem nenhuma resposta → `complete` em 1 tentativa, sem `world_refresh` e sem `authorization`/`granted` no run (conferido na saída e no SQLite); plano `oficina_recovery` com `environment: {oficina: fixed}`, verificações `oficina.inspect` e `oficina.test`.
  - Fato vencido: `oficina` `fixed` com 500 s inserido no SQLite (`world` mostra `stale`) → `goal "corrigir oficina"` dispara `world_refresh` e o `oficina.inspect` real mostra `absent`; plano normal `oficina` com `seed`/`fix`; `complete`. O fato falso vencido não influenciou a decisão.
  - `goal "criar projeto cronometro e testar"` (`SIM`) em home novo → `world_refresh` inicial de `project` (`matches: false`), plano `software` com `environment: {project: differs}`, autorização `project.build` (único `granted` do run no SQLite), `complete`.
  - Segunda execução do projeto sem resposta → `complete` em 1 tentativa, sem `world_refresh` e sem `authorization`/`granted` no run; plano `environment: {project: matches}`, verificações apenas `project.test` e asserção.
  - Adulterar `cronometro/tempo.py` com `# custom edit\n` e repetir sem resposta → `denied`, 1 tentativa `failed` em `project.test` (`PermissionError`, `project changed`), sem `authorization`/`granted` no run; `project` invalidado (`world` vazio) e arquivo preservado. Um novo objetivo refresca `project` → `matches: false`, tenta recuperação sem autorização e termina `stalled` sem sobrescrever. Restaurar os bytes originais e repetir → `complete`.
- **Auditoria, pacote e commit:** `python -m tools.audit` sem problemas; artefatos 0.5.0 (ZIP do código, wheel, sdist e `GENESIS-0.5.0-SHA256SUMS.txt`) gerados em `outputs/`, fora do repositório; wheel validado fora do repositório; commit local sem push e sem remoto configurado.

## Erros encontrados e corrigidos nesta etapa

- `Adapters.test()` inicialmente não incluía `project`/`matches` nos fatos, então um teste bem-sucedido não deixava o fato fresco necessário para o próximo planejamento pular `inspect`/`build`; corrigido no adaptador.
- O teste existente da segunda execução da oficina esperava `failed` → `complete`; com mundo fresco `fixed` o plano correto passou a ser a árvore de inspeção em 1 tentativa, sem autorização. O teste foi atualizado para o novo contrato e o caminho legado sem mundo ganhou teste próprio.
- O refresh pré-decisão pode rodar de novo após uma tentativa falha porque `_invalidate_world` apaga a fonte; os testes foram ajustados para contar dois `world_refresh` no cenário `changed`/`stalled` e para conferir `world` vazio após o `denied` do projeto adulterado.
- No projeto cronômetro o arquivo fixo é `cronometro/tempo.py` (não `cronometro.py`); o teste de adulteração foi corrigido para o caminho real.

## Pendências e próximos passos

1. **Publicação:** não houve `git push`, criação de repositório remoto, envio ao GitHub nem publicação de pacote; aguardar autorização específica.
2. **Provedor real (próxima prioridade alta do roadmap):** testar, se desejado, endpoint real compatível com chat completions e comparar `RulePlanner` × provedor em casos controlados; os testes atuais usam servidor HTTP local simulado e o protocolo `rationale["world"]` foi exercitado com planejador customizado offline. Manter o modo offline como padrão.
3. **Fontes `desktop`/`studio`:** o refresh pré-decisão é o mesmo para todas as fontes, mas a validação ao vivo desta etapa cobriu apenas `oficina` e `project`; exercitar `desktop`/`studio` quando DeskDive/Studio estiverem disponíveis.
4. **MORRO (laboratório, pausado):** implementar recuperação adaptativa do salto da 8ª pipa em `navigation.py`/`festival.py` e reexecutar corrida real de 2 voltas em cópia local; validar MORRO 0.31.1 no Studio quando o usuário pedir. Nada disso bloqueia o núcleo.
5. **Central Tkinter:** não foi adicionado painel de objetivos nem aberta a GUI nesta etapa; rótulo de versão dinâmico preservado.
6. **Limites restantes da retomada por escopo:** validação ao vivo apenas no escopo `oficina`; `lab`/`project` cobertos por testes unitários; escopos de terceiros dependem do contrato documentado; a bancada Tk efêmera não retoma entre processos; checkpoints antigos de ferramentas que ganharam `scope` precisam de nova execução.

## Reprodução rápida

```powershell
cd genesis-open-source
python -m unittest discover -v
$env:GENESIS_HOME = "$env:TEMP\genesis-050-trial"
python -m genesis --version
python -m genesis goal "corrigir oficina"
python -m genesis goal "corrigir oficina"
python -m genesis goal "criar projeto cronometro e testar"
python -m genesis goal "criar projeto cronometro e testar"
python -m genesis world
python -m genesis goals
python -m tools.audit
```

A primeira execução de `corrigir oficina` pede duas autorizações (`oficina.seed`, `oficina.fix`); a segunda deve concluir em 1 tentativa sem pedir nada. O mesmo para o projeto cronômetro (primeira pede `project.build`; segunda só roda `project.test`). Para o cenário de fato vencido, insira um `oficina` com `observed` antigo no SQLite do `GENESIS_HOME` antes de executar. Para divergência de retomada: pause com `--pause-after 3`, altere `oficina/media.py`, rode `goal --resume ID` (código 2, `checkpoint diverged`), restaure e repita.

---

# Histórico · GENESIS_HANDOFF 0.4.1

**Data:** 29/12/2026 · **Versão:** `0.4.1` · **Repositório canônico:** `genesis-open-source` (local, branch `main`, sem remoto configurado) · **Publicação:** não realizada (aguardando autorização específica)

Leia também: [README.pt-BR.md](README.pt-BR.md) · [Guia](docs/pt-BR/GUIA.md) · [Arquitetura](ARCHITECTURE.md) · [Testes](TESTES.md) · [ROADMAP.md](ROADMAP.md) · [AGENTS.md](AGENTS.md) · [CHANGELOG.md](CHANGELOG.md)

## Objetivo da etapa

Eliminar a limitação de retomada com múltiplas escritas registrada na 0.4.0 (pausa no meio de planos como `corrigir oficina`), mantendo a recusa quando o estado realmente divergiu e sem enfraquecer a verificação de escopos independentes. Base cumulativa: 0.4.0, 0.3.0 e anteriores preservados.

## O que foi entregue na 0.4.1

### Código alterado

- [genesis/engine.py](genesis/engine.py): novo campo `Tool.scope` (string ou `args -> str`), incluído em `Tool.schema()` somente quando declarado; `Engine.scope_key()` agrupa escritas por escopo explícito ou por identidade `nome + args`; cada escrita confirmada grava `[nome, args, recibo, after, index, scope_key]` em `st["undo"]`; na retomada, o motor percorre o undo em ordem reversa e valida somente a entrada mais recente de cada escopo (reobserva com `verify`, confere `after` e `matches`), convertendo exceções de reobservação em `VerificationError("checkpoint diverged")`; o rollback aceita entradas de 5 ou 6 campos; entradas antigas sem escopo usam identidade estrita.
- [genesis/adapters.py](genesis/adapters.py): escopos declarados — `oficina.seed`/`oficina.fix` → `oficina`, `lab.press` → `lab`, `project.build` → `project`.
- [genesis/cli.py](genesis/cli.py): `main` captura `VerificationError` e imprime `GENESIS | ...` com código 2, sem traceback; o objetivo permanece `paused`.
- [genesis/__init__.py](genesis/__init__.py) e [pyproject.toml](pyproject.toml): versão 0.4.1.
- [tests/test_operational.py](tests/test_operational.py): 6 testes novos (28 no arquivo; 253 no total): escopo compartilhado genérico, escopo independente adulterado, escopo padrão conservador por argumento, pausa/retomada da oficina pelo `Agent`, divergência encadeada recusada e fluxo CLI pausa/retomada/divergência/restauração.
- Documentação: [CHANGELOG.md](CHANGELOG.md), [README.md](README.md), [README.pt-BR.md](README.pt-BR.md), [docs/GUIDE.md](docs/GUIDE.md), [docs/pt-BR/GUIA.md](docs/pt-BR/GUIA.md), [ARCHITECTURE.md](ARCHITECTURE.md), [AGENTS.md](AGENTS.md), [TESTES.md](TESTES.md), [ROADMAP.md](ROADMAP.md) e este handoff. Ponteiro da cópia legada `GENESIS\GENESIS_HANDOFF.md` atualizado.

### Decisões de projeto

- O escopo é um contrato explícito do autor da ferramenta: a verificação da última escrita precisa cobrir todo o recurso compartilhado. Sem `scope`, o motor mantém a validação estrita por `nome + args`, conservadora em relação à 0.4.0; `scope` declarado altera a assinatura do catálogo e invalida checkpoints antigos apenas das ferramentas que o declararam.
- `oficina` agrupa seed e fix porque `oficina_state`/`oficina_test` leem o conjunto completo de arquivos e conteúdos; `lab` agrupa cliques porque `lab.observe` + `matches` conferem pid e contagem; `project` cobre a inspeção do modelo de arquivos.
- A recusa por divergência não altera o objetivo nem faz rollback: mantém `paused`, preserva arquivos e permite nova tentativa depois que o estado esperado for restaurado.
- A janela Tk efêmera da bancada continua não retomável entre processos: a reobservação falha como divergência, por design.

## Testes e evidências reais (0.4.1)

- **Automatizados:** `python -m unittest discover` → **253 testes OK** (~10 s) no Windows 11, Python 3.12. `python -m unittest tests.test_operational` → 28 testes OK.
- **Validação real no Windows** (`GENESIS_HOME` isolado em `%TEMP%\opencode\genesis-041-live` e `%TEMP%\opencode\genesis-041-diverge`, processos `python -m genesis ...` separados; detalhes em [TESTES.md](TESTES.md)):
  - `--version` → `GENESIS 0.4.1`.
  - `goal "corrigir oficina" --pause-after 3` (`SIM`, `SIM`) → `paused` rc 1; snapshot do run com 2 entradas de undo, ambas `scope:oficina`; `media.py` já corrigido.
  - `goal --resume ID` em novo processo → `complete` rc 0, confiança 1.0; nenhum `granted` na retomada; run com autorizações apenas `oficina.seed`/`oficina.fix`, verificações `oficina.test` + asserção na retomada; `world` com `oficina` fresco `state: fixed`, `passed: true`.
  - Segundo `goal "corrigir oficina" --pause-after 1` (`SIM`) → tentativa 1 `failed` (`oficina.seed`, `FileExistsError`), tentativa 2 `paused`; `goal --resume` → `complete` com tentativas `failed`/`complete`.
  - Divergência: pausa após 3, `media.py` alterado para `# custom edit\n`, `goal --resume ID` → rc 2, stderr `GENESIS | checkpoint diverged` sem traceback; `goals` mantém `paused`; arquivo preservado. Restaurando os bytes originais, o mesmo `--resume` conclui `complete`.
- **Auditoria, pacote e commit:** `python -m tools.audit` sem problemas; artefatos 0.4.1 (ZIP do código, wheel, sdist e `GENESIS-0.4.1-SHA256SUMS.txt`) gerados em `outputs/`, fora do repositório; commit local sem push e sem remoto configurado.

## Erros encontrados e corrigidos nesta etapa

- A retomada da 0.4.0 revalidava todas as escritas do undo com a pós-condição intermediária; após `oficina.seed` → `oficina.fix`, o seed falhava (`checkpoint diverged`) mesmo com o estado legítimo. Corrigido com escopos e validação da escrita mais recente por escopo.
- `--resume` divergente deixava `VerificationError` subir como traceback na CLI; agora é capturado no topo, imprime `GENESIS | ...` e retorna código 2 sem alterar o objetivo pausado.

## Pendências e próximos passos

1. **Publicação:** não houve `git push`, criação de repositório remoto, envio ao GitHub nem publicação de pacote; aguardar autorização específica.
2. **Planejamento sensível ao ambiente (próxima prioridade alta):** operadores que consultem `World.missing`/fatos vencidos e usem `world.refresh` ou leitura específica antes de decidir; testes com TTL e fontes `stale`.
3. **Provedor real:** testar, se desejado, um endpoint real compatível com chat completions; os testes atuais usam servidor HTTP local simulado. Manter o modo offline como padrão.
4. **MORRO (laboratório, pausado):** implementar recuperação adaptativa do salto da 8ª pipa em `navigation.py`/`festival.py` e reexecutar corrida real de 2 voltas em cópia local; validar MORRO 0.31.1 no Studio quando o usuário pedir. Nada disso bloqueia o núcleo.
5. **Central Tkinter:** não foi adicionado painel de objetivos nem aberta a GUI nesta etapa; rótulo de versão dinâmico preservado.
6. **Limites restantes da retomada por escopo:** validação ao vivo apenas no escopo `oficina`; `lab`/`project` cobertos por testes unitários; escopos de terceiros dependem do contrato documentado; a bancada Tk efêmera não retoma entre processos; checkpoints antigos de ferramentas que ganharam `scope` precisam de nova execução.

## Reprodução rápida

```powershell
cd genesis-open-source
python -m unittest discover -v
$env:GENESIS_HOME = "$env:TEMP\genesis-041-trial"
python -m genesis --version
python -m genesis goal "corrigir oficina" --pause-after 3
python -m genesis goal --resume ID_DO_OBJETIVO
python -m genesis goal "corrigir oficina" --pause-after 1
python -m genesis goal --resume ID_DO_OBJETIVO
python -m genesis world
python -m genesis goals
python -m tools.audit
```

Para divergência: pause com `--pause-after 3`, altere `oficina/media.py`, rode `goal --resume ID` (código 2, `checkpoint diverged`), restaure o arquivo e repita `--resume` (código 0, `complete`).

---

# Histórico · GENESIS_HANDOFF 0.4.0

**Data:** 29/12/2026 · **Versão:** `0.4.0` · **Repositório canônico:** `genesis-open-source` (local, branch `main`, sem remoto configurado) · **Publicação:** não realizada (aguardando autorização específica)

Leia também: [README.pt-BR.md](README.pt-BR.md) · [Guia](docs/pt-BR/GUIA.md) · [Arquitetura](ARCHITECTURE.md) · [Testes](TESTES.md) · [ROADMAP.md](ROADMAP.md) · [AGENTS.md](AGENTS.md) · [CHANGELOG.md](CHANGELOG.md)

## Objetivo da etapa

Continuar a GENESIS como plataforma generalista de inteligência operacional sobre a base cumulativa 0.3.0: interpretar objetivo → planejar → executar → observar → verificar → aprender → corrigir, com replanejamento em falha, retomada, modelo de ambiente verificado, aprendizado reutilizável e prova real no Windows — sem tornar o núcleo dependente do MORRO, de Ollama, de API paga ou de serviços externos.

## O que foi entregue

### Código novo

| Arquivo | Conteúdo |
| --- | --- |
| [genesis/planner.py](genesis/planner.py) | `RulePlanner` offline para objetivos PT/EN componíveis (até 8 cláusulas separadas por `;`, `depois`, `then` ou linha), com `Builder` declarativo, `UnsupportedGoal`, operadores `sum`, `lab_count`, `software` (normal e recuperação), `oficina` (normal e recuperação por inspeção em árvore), `desktop`, `studio`, `ambiente`, `records`, `learning`, `skill`; `AutoPlanner` (JSON → determinístico; texto → regras → provedor opcional); `compile_goal`. |
| [genesis/agent.py](genesis/agent.py) | `Agent.achieve(goal, resume)` com persistência em `goals`, impressão digital de plano, tentativas com histórico de falhas, limite `max_attempts` (1–5), bloqueio de repetição idêntica (uma exceção transitória para `communication`), `denied` imediato para permissão, `paused`/`uncertain` sem retry automático, retomada de objetivo pausado, registro de eventos `goal` e alimentação do `World` somente com observações verificadas. |
| [genesis/world.py](genesis/world.py) | `World` com `observe`, `snapshot`, `summary`, `missing`, `refresh`; TTLs por fonte (`desktop` 60 s, `studio` 30 s, `project` 120 s, `oficina` 30 s, `lab` 20 s); refresh só usa sondas de leitura e recusa ferramentas de escrita/ausentes; relata `fresh`/`uncertain`/`error`/`unavailable`. |
| [genesis/providers.py](genesis/providers.py) | Protocolo desacoplado `complete(system, prompt)`; `OpenAICompatible` via `urllib` da stdlib (HTTP só loopback, HTTPS remoto, Bearer opcional via `GENESIS_LLM_KEY`, timeout, limite de 128 KiB); `LLMPlanner` que extrai JSON e devolve proposta a ser compilada/revalidada. |
| [tests/test_operational.py](tests/test_operational.py) | 22 testes novos cobrindo planejador, mundo, oficina, supervisor, habilidades, provedores (servidor HTTP local real) e CLI fim a fim. |

### Código alterado

- [genesis/adapters.py](genesis/adapters.py): domínio `oficina` (`oficina.seed`, `oficina.inspect`, `oficina.test`, `oficina.fix` com verificação, `matches` e undo), modelos fixos com bug proposital em `media()`, teste executado em `python -I -S -` com código+teste fixos (sem importar `media`), preservação de links/arquivos alterados; conexão diferida de integrações (`connect(domain)` resolve `.connect` só sob demanda); correção do import legado `from .legacy.bridge import pick_studios` (bug da 0.3.0 que quebrava `@studio`).
- [genesis/memory.py](genesis/memory.py): tabelas `world`, `goals`, `missions`; métodos `world_set/all`, `goal_save/get/list`, `mission_put/get`; `last_failure` corrigido para combinar o evento de missão `failed` (categoria) com a falha de passo anterior (ferramenta/tipo/passo), ignorando eventos de status sem dicionário.
- [genesis/learning.py](genesis/learning.py): `derive(..., allow_writes=False)` aceita `m=None` (busca missão salva do run), permite escrita somente com `allow_writes=True` e passo linear de tentativa única com `after`; padrão somente leitura preservado.
- [genesis/cli.py](genesis/cli.py): comandos `goal` (`--resume`, `--max-attempts`, `--pause-after`, `--provider offline|llm`), `goals`, `world` (`--refresh`); `run --pause-after`; `derive` com arquivo opcional, `--run-id`, `--name`, `--allow-writes`; `EFFECTS` atualizado para prévia de planos.
- [genesis/console.py](genesis/console.py): rótulo de versão dinâmico (`ADAPTIVE CORE / {VERSION}`), sem mudar o visual/identidade.
- [genesis/__init__.py](genesis/__init__.py), [pyproject.toml](pyproject.toml), [MANIFEST.in](MANIFEST.in): versão 0.4.0; manifesto inclui os novos documentos de continuidade.
- Documentação: [README.md](README.md), [README.pt-BR.md](README.pt-BR.md), [CHANGELOG.md](CHANGELOG.md), [docs/GUIDE.md](docs/GUIDE.md), [docs/pt-BR/GUIA.md](docs/pt-BR/GUIA.md); novos [AGENTS.md](AGENTS.md), [ARCHITECTURE.md](ARCHITECTURE.md), [TESTES.md](TESTES.md), [ROADMAP.md](ROADMAP.md) e este handoff. Ponteiro adicionado em `GENESIS/GENESIS_HANDOFF.md` da pasta legada 0.2.0.

### Decisões de projeto

- O catálogo empacotado permanece com **7 missões** (`test_public.test_catalog`); a oficina e os novos cenários são ferramentas/operadores de objetivo, não uma oitava missão.
- O `World` só é alimentado por observações verificadas de execuções `complete`/`paused` (e `uncertain` na primeira execução), nunca por tentativas falhas que sofreram rollback; `lab` fica fora do `world --refresh` para não abrir janela Tk na atualização.
- Recuperação da oficina é uma árvore explícita de inspeção: `fixed` testa; `buggy` corrige/testa; `absent` (após rollback) cria/observa falha/corrige/testa; `changed` falha sem sobrescrever.
- O planejador de regras decide recuperação quando há falha anterior de ferramenta `oficina.*`/`project.*`; o supervisor bloqueia a repetição idêntica do plano de recuperação que falhar (termina `stalled`).
- Nenhum provedor padrão é usado: `goal --provider llm` é opt-in e exige `GENESIS_LLM_URL` e `GENESIS_LLM_MODEL`; a resposta é sempre compilada e verificada.

## Testes e evidências reais

- **Automatizados:** `python -m unittest discover` → **247 testes OK** (~8 s) no Windows 11 com Python 3.12; 225 anteriores + 22 novos. Saída detalhada em [TESTES.md](TESTES.md).
- **Validação real Windows 0.4.0 (GENESIS_HOME temporário isolado):**
  - `goal "somar 10 e 7; somar 25 e 17" --pause-after 1` → `paused` (rc 1); `goal --resume ID` → `complete`, confiança 1.0, totais 17 e 42; `goals` lista `complete`.
  - `derive` sem arquivo de missão → `propose` → `review` (`APROVAR`) → `goal "usar habilidade somar_quatro"` → `complete`.
  - `goal "criar projeto cronometro e testar"` → `complete`; `cronometro/tempo.py` e `test_tempo.py` criados e testados.
  - `goal "corrigir oficina"` (1ª vez) → `complete` com `oficina.test` observando `passed: false` em `buggy` e, após `oficina.fix`, `passed: true` em `fixed`.
  - `goal "corrigir oficina"` (2ª vez) → tentativa 1 falha em `oficina.seed` (`FileExistsError`, categoria `tool`), evento `replan`, tentativa 2 com operadores `oficina_recovery`, verificações `oficina.inspect` e `oficina.test` → `complete`; nenhum arquivo sobrescrito.
  - `goal "contar 2 cliques na bancada"` → `complete` com janela Tk real; `lab.facts.count == 2` no mundo.
  - `goal "analisar"` e `goal "aprender"` → `complete`.
  - `goal "observar desktop"` → `complete`; DeskDive 0.5.2 retornou 2 monitores 1920×1080, modo semântico sem imagem, `available: true`, 6 ferramentas (`desktop_act`, `desktop_observe`, `overlay_annotate`, `session_resume`, `session_status`, `session_stop`).
  - `goal "descobrir studio"` → `complete`; Roblox MCP com 50 ferramentas, 1 instância, 1 cópia local.
  - `world` → fontes `desktop`, `lab`, `oficina`, `project`, `studio` frescas com confiança 1.0; `world --refresh` → `desktop`, `studio`, `project`, `oficina` `fresh`.
  - `python -m genesis.studio --test-local-play` → `{'tools': 50, 'race_tools': True}`; Edit verificado → Play (`Client`, `Server`) → `stop` → Edit verificado; `Resultado complete`; relatório em `GENESIS_HOME/reports/standalone-*.json`.
- Evidências de banco: tabelas `runs`, `events`, `strategies`, `skills`, `world`, `goals`, `missions`; 10 objetivos registrados, 11 missões salvas, habilidade `somar_quatro` aprovada; arquivos gerados apenas no `GENESIS_HOME` temporário (`cronometro/`, `oficina/`, `proposal-*.json`, `genesis.sqlite3`).
- Artefatos de distribuição preparados fora do repositório em `outputs/`: ZIP do código 0.4.0, wheel e `GENESIS-0.4.0-SHA256SUMS.txt`, sem publicação. O repositório está commitado localmente (sem push; sem remoto configurado).

## Erros encontrados e corrigidos nesta etapa

- `genesis/adapters.py`: import legado absoluto `from bridge import pick_studios` quebrava `@studio` (corrigido para `.legacy.bridge`; falha real observada na validação 0.3.0 e mantida corrigida na 0.4.0).
- `genesis/memory.py::last_failure`: consulta anterior pegava o último evento `failed` (o registro de status com `detail=rid`, não um dicionário), classificando permissão como `implementation` e impedindo `denied`; agora localiza o evento de missão com `category` e a falha de passo anterior.
- `genesis/world.py::missing`: comparava chave `stale` inexistente em vez de `status == "fresh"`; corrigido.
- `genesis/world.py::refresh`: passou a recusar ferramenta de escrita além de ausente.
- `genesis/planner.py`: referências de branch para `$results.read...` estavam com ID fixo; corrigido para `$results.{read}...`; `op_lab` lia dígitos só do trecho capturado pelo match (agora usa a cláusula completa); recuperação da oficina ganhou o ramo `absent` para o caso de rollback; `op_skill` passou a ser avaliado por cláusula com regex case-insensitive.
- `genesis/adapters.py::oficina_test`: teste importava `media` em `python -I -S -` (módulo inexistente no stdin); passou a concatenar código e teste fixos sem import.
- `tests/test_operational.py`: ajustes de expectativas de caminhos de plano e de leitura da saída JSON de eventos.
- `genesis/learning.py`: `derive` de missão de objetivo com `m=None` e opt-in de escrita; `genesis/agent.py`: falhas de provedor (`OSError`) tratadas como falha de planejamento registrada e limitada.

## Pendências e próximos passos

1. **Publicação:** não houve `git push`, criação de repositório remoto, envio ao GitHub nem publicação de pacote; aguardar autorização específica.
2. **Provedor real:** testar, se desejado, um endpoint real compatível com chat completions; os testes atuais usam servidor HTTP local simulado. Manter o modo offline como padrão.
3. **MORRO (laboratório, pausado):** implementar recuperação adaptativa do salto da 8ª pipa em `navigation.py`/`festival.py` (reobservar após incerteza, aumentar sigma/margem, sem fraude) e reexecutar corrida real de 2 voltas em cópia local; validar MORRO 0.31.1 no Studio quando o usuário pedir. Nada disso bloqueia o núcleo.
4. **Limitação conhecida (resolvida na 0.4.1):** retomada de checkpoint em plano com múltiplas escritas cujas pós-condições mudam entre si (ex.: pausa no meio de `corrigir oficina`) falhava na reobservação; ver seção 0.4.1 acima ([ROADMAP.md](ROADMAP.md)).
5. **Central Tkinter:** não foi adicionado painel de objetivos nem aberta a GUI nesta etapa; rótulo de versão atualizado; próximo passo sugerido no roadmap.
6. **Higiene:** `python -m tools.audit` deve ser executado com todos os arquivos novos no índice Git antes do commit; nenhum banco, relatório, captura ou credencial deve entrar no repositório.

## Reprodução rápida

```powershell
cd genesis-open-source
python -m unittest discover -v
$env:GENESIS_HOME = "$env:TEMP\genesis-040-trial"
python -m genesis --version
python -m genesis goal "somar 10 e 7; somar 25 e 17" --pause-after 1
python -m genesis goal --resume ID_DO_OBJETIVO
python -m genesis goal "criar projeto cronometro e testar"
python -m genesis goal "corrigir oficina"
python -m genesis goal "corrigir oficina"
python -m genesis world
python -m genesis goals
python -m tools.audit
```

Para `observar desktop`/`descobrir studio`/`world --refresh`: garantir que nenhum outro cliente DeskDive esteja ativo e que o Studio esteja aberto em Edit com a cópia local de teste. Para o teste standalone: `python -m genesis.studio --test-local-play`.
