# Arquitetura · GENESIS 0.5.0

[Início](README.pt-BR.md) · [Guia](docs/pt-BR/GUIA.md) · [Testes](TESTES.md) · [Handoff](GENESIS_HANDOFF.md)

A GENESIS separa interpretação de objetivo, supervisão de tentativas, execução verificada e memória. O núcleo é offline e determinístico; integrações externas ficam atrás de adaptadores opcionais.

```mermaid
flowchart TD
    G[Objetivo PT/EN ou JSON] --> A[Agent · supervisor de objetivos]
    A --> P[AutoPlanner: RulePlanner → provedor opcional]
    A <--> W[World · fatos com fonte, confiança e TTL]
    P -. "rationale.world" .-> A
    A -->|fonte ausente/vencida| RW[refresh somente leitura + evento world_refresh]
    RW --> P
    P --> M[Mission V2 proposta]
    M --> C[compile_plan · validação sem efeitos]
    C --> E[Engine · autorização, execução, observação, pós-condição]
    E --> V[Verificação independente e checkpoint SQLite]
    V --> W
    E --> F{Falha?}
    F -->|não| OK[complete / paused]
    F -->|sim| I[Invalidar fontes tocadas no World]
    I --> R[Classificar falha e replanejar com limite]
    R --> P
    F -->|permissão| D[denied sem retry]
```

## Camadas e módulos

| Camada | Arquivo | Responsabilidade |
| --- | --- | --- |
| Interpretação | [genesis/planner.py](genesis/planner.py) | `RulePlanner` reconhece objetivos PT/EN e compõe passos a partir de contratos declarados; operadores declaram fontes de ambiente via `Builder.world` e consultam apenas fatos frescos (`world_fact`); `AutoPlanner` envia JSON ao planejador determinístico e texto não reconhecido a um provedor opcional. `last` guarda operadores, planejador, confiança, `world` e `environment`. |
| Supervisão | [genesis/agent.py](genesis/agent.py) | `Agent.achieve(goal, resume)` planeja, compila, executa, classifica falhas, limita tentativas, bloqueia planos repetidos, retoma pausas e alimenta o `World` com observações verificadas. Antes de decidir, atualiza fontes declaradas em `rationale["world"]` que estejam ausentes/vencidas (`world_refresh`); em falha, invalida as fontes tocadas pelo run. |
| Ambiente | [genesis/world.py](genesis/world.py) | Fatos normalizados por fonte (`desktop`, `studio`, `project`, `oficina`, `lab`), confiança, idade, TTL (`fresh`/`stale`), `summary`, `context` (fatos somente de fontes frescas), `missing`, `invalidate` e `refresh` apenas com ferramentas de leitura. |
| Provedores | [genesis/providers.py](genesis/providers.py) | Protocolo mínimo `complete(system, prompt)`; `OpenAICompatible` via `urllib` da biblioteca padrão, HTTP só para loopback e HTTPS para o resto; `LLMPlanner` extrai JSON e devolve proposta não confiável. |
| Planejamento | [genesis/planning.py](genesis/planning.py) | Validação estrutural de Mission V2, ordenação por dependências, expansão de habilidades, referências, condições, limites e orçamento. |
| Execução | [genesis/engine.py](genesis/engine.py) | Fila de passos, autorização de escrita, tentativas limitadas, observação com `confidence >= 0.8`, predicados, `matches`, estratégia por contexto, checkpoint com escopo de escrita (`Tool.scope`) e rollback por recibos. |
| Memória | [genesis/memory.py](genesis/memory.py) | SQLite local: execuções, eventos, estratégias, habilidades, mundo, objetivos e missões; `last_failure` combina o evento de missão falha com a falha de passo imediatamente anterior. |
| Aprendizado | [genesis/learning.py](genesis/learning.py) | `derive` extrai proposta de episódio linear verificado (somente leitura por padrão; escrita com `allow_writes=True`), `summary` exporta eventos. Inferência e reforço ficam isolados em `inference.py` e `reinforcement.py`. |
| Adaptadores | [genesis/adapters.py](genesis/adapters.py) | Ferramentas confiáveis: cálculo, análise sintética, projeto cronômetro, bancada Tk, oficina, observação DeskDive e descoberta Roblox MCP. Integrações são conectadas sob demanda. |
| Interface | [genesis/cli.py](genesis/cli.py) e [genesis/console.py](genesis/console.py) | CLI com `goal`, `goals`, `world`, `derive`, `run`, `plan`, `check`, `report`; central Tkinter existente preservada (rótulo de versão dinâmico). |

## Ciclo de um objetivo

1. `Agent.achieve` cria um registro `goals` (`running`) e emite evento `goal`.
2. O planejador recebe `context["world"]` = `World.context()` (fonte, validade e fatos apenas das fontes frescas) e propõe uma missão. Se o `rationale` declarar `world`, o `Agent` confere essas fontes com `World.missing`; cada fonte ausente/vencida ainda não tentada na tentativa é atualizada com `World.refresh` (somente leitura), gera o evento de objetivo `world_refresh` e o planejador é chamado de novo com fatos frescos (limite de 8 fontes por tentativa). O `Agent` compila com `compile_plan` e calcula uma impressão digital de `[missão, plano expandido, catálogo]`.
3. Antes de executar, verifica se o mesmo plano já falhou com a mesma impressão digital (exceto uma repetição transitória de comunicação); caso contrário, encerra `stalled` sem executar de novo.
4. `Engine.run` executa passos em ordem topológica, pede autorização em toda escrita, valida argumentos dinâmicos e pós-condições e salva checkpoint a cada passo concluído.
5. Em sucesso verificado, `Agent._learn_world` lê os eventos `observation`/`verified` do run e atualiza o `World` apenas quando o estado final é `complete`, `paused` ou `uncertain` (evitando fatos de escritas já desfeitas por rollback).
6. Em falha, `Agent._invalidate_world` remove do `World` as fontes mapeadas pelas ferramentas usadas no run (uma tentativa falha pode ter alterado o ambiente), e `mem.last_failure` retorna categoria, ferramenta, passo e tipo. `permission` encerra `denied`; caso contrário, registra `replan` e tenta de novo com `context.failures`, `context.previous`, habilidades aprovadas e o contexto do ambiente atualizado até `max_attempts`. O evento `goal/plan` registra `planner`, `operators`, `world` e `environment`.
7. Em pausa, estado do objetivo, missão e run id são salvos. `resume=ID` aceita apenas `paused`, revalida o checkpoint no motor reobservando a última escrita verificada de cada escopo e continua; se o run retomado falhar, o ciclo de replanejamento segue normalmente. Divergência na revalidação interrompe a retomada com `checkpoint diverged`/`context diverged` antes de qualquer novo efeito; o objetivo permanece `paused` e a CLI sai com código 2.

### Estados de objetivo

| Estado | Significado |
| --- | --- |
| `complete` | Missão atual concluiu com observações e predicados atendidos. |
| `paused` | Interrompida cooperativamente antes de um passo; retomável se o checkpoint ainda for válido. |
| `uncertain` | Interrupção durante escrita ou falha de comunicação após escrita; não é retomada nem repetida automaticamente. |
| `failed` | Tentativas esgotadas ou falha sem replanejamento possível. |
| `denied` | Autorização de escrita negada; nenhuma nova tentativa é feita. |
| `stalled` | O mesmo plano falho ou erro de planejamento repetido seria reexecutado; o supervisor para. |
| `unplanned` | Objetivo não reconhecido pelo planejador disponível; nada foi executado. |
| `invalid_plan` (tentativa) | Proposta do planejador não compilou; registrada como tentativa de planejamento, limitada por `max_attempts` e deduplicada. |

Categorias de falha do motor: `permission`, `communication`, `environment`, `planning`, `tool`, `implementation`. O planejador de regras usa a falha anterior para escolher variantes de recuperação (por exemplo, `oficina_recovery`, plano de software que não reconstrói quando já falhou, `oficina` ausente após rollback).

## Retomada com múltiplas escritas (escopos)

- `Tool.scope` (string ou função `args -> str`) declara quais escritas compartilham o mesmo estado observável e podem ser substituídas por uma escrita posterior verificada. O campo entra no `schema()` somente quando declarado, então ferramentas sem escopo mantêm a assinatura de catálogo anterior.
- Escopos incluídos: `oficina.seed`/`oficina.fix` → `oficina` (a verificação de cada uma lê o conjunto completo de arquivos e conteúdos); `lab.press` → `lab` (a observação confere janela/pid e contagem); `project.build` → `project` (inspeção confere o modelo de arquivos).
- Cada escrita confirmada acrescenta `[nome, args, recibo, after, index, scope_key]` a `st["undo"]`. Na retomada, o motor percorre o undo em ordem reversa e valida apenas a primeira entrada de cada escopo (a mais recente): chama `verify`, confere a pós-condição `after` com os fatos atuais e `matches(recibo, fatos)`. Escritas anteriores do mesmo escopo foram verificadas quando executaram e foram substituídas; não têm a pós-condição intermediária reaplicada.
- Ferramentas sem escopo usam chave de identidade `nome + args`; cada chamada distinta continua validada estritamente como antes. Isso é conservador de propósito: um escopo só pode ser compartilhado quando o autor da ferramenta garante que a verificação da última escrita cobre todo o recurso compartilhado (por exemplo, não compartilhar escopo entre arquivos independentes de uma ferramenta genérica).
- Entradas antigas de undo com 5 campos (checkpoints da 0.4.0) caem na validação estrita por identidade. Exceções ao reobservar durante a retomada (por exemplo, arquivo alterado que faz o verificador recusar) viram `VerificationError("checkpoint diverged")`, sem tocar nos arquivos. Se o estado for restaurado ao esperado, a mesma retomada pode ser tentada de novo; o rollback de falhas continua percorrendo todas as entradas do undo em ordem reversa.
- Limite do contrato: recursos efêmeros continuam não retomáveis entre processos — a janela Tk da bancada fecha com o processo, então a reobservação de `lab.press` falha como divergência por design. Um escopo mal declarado (verificação da última escrita que não cubra todo o recurso) enfraqueceria a checagem; por isso os escopos ficam restritos às ferramentas conhecidas e documentados em [AGENTS.md](AGENTS.md).

## Modelo de ambiente

- `Memory.world_set(source, doc)` persiste `{source, facts, confidence, observed}` na tabela `world`.
- `World.snapshot(now, ttl)` calcula idade e validade; TTLs padrão: `desktop` 60 s, `studio` 30 s, `project` 120 s, `oficina` 30 s, `lab` 20 s, demais 60 s.
- `World.summary` lista fontes frescas/vencidas e permanece no formato `{sources, fresh, stale}`; `missing(sources)` aponta ausentes ou não frescas.
- `World.context(now=None)` retorna `{sources, fresh, stale, facts}`; `facts` contém somente os fatos das fontes `fresh` — fatos vencidos nunca chegam a uma decisão de planejamento. `World.invalidate(sources)` apaga entradas via `Memory.world_del` e devolve as fontes efetivamente removidas.
- `World.refresh(tools, sources=None)` percorre apenas `desktop.observe`, `studio.discover`, `project.inspect`, `oficina.inspect`, recusa ferramenta ausente ou com `write=True`, e relata `fresh`, `uncertain` (confiança < 0.8), `error` ou `unavailable`.
- `Agent._learn_world` mapeia ferramentas verificadas para fontes: `desktop.observe`→`desktop`; `studio.discover`→`studio`; `project.inspect/build/test`→`project`; `oficina.inspect/seed/fix/test`→`oficina`; `lab.read/press`→`lab`. O último fato verificado de cada fonte prevalece em execuções `complete`, `paused` ou `uncertain`; tentativas `failed` invalidam as fontes tocadas.

## Planejamento sensível ao ambiente

- **Contrato do planejador:** `Builder.world(*sources)` declara as fontes consultadas; `RulePlanner.propose` grava `last["world"] = sorted(sources)` e `last["environment"]` com os fatos usados na decisão. `world_fact(ctx, source)` lê `ctx["world"]["facts"][source]` e devolve `None` quando a fonte está ausente, vencida ou o contexto não traz `world`. Planejadores customizados e o `LLMPlanner` seguem o mesmo protocolo: se `rationale["world"]` listar fontes, o supervisor as atualiza antes de aceitar a proposta.
- **Operador `oficina`:** sempre declara `oficina`. Com fato fresco `absent` (ou sem fato), mantém o plano normal `seed → test(fail) → fix → test → assert`. Com fato fresco `buggy`, `fixed` ou `changed`, usa direto a árvore de inspeção (`oficina_recovery` — `inspect` e depois testar/corrigir/recusar sem escrever seed). Qualquer tentativa após falha `oficina.*` também usa a árvore de inspeção. `environment["oficina"]` registra o estado fresco observado.
- **Operador `software`:** sempre declara `project`. Com fato fresco `matches: true` e sem falha anterior `project.*`, o plano é apenas `project.test` + assert (sem `inspect`/`build` e sem autorização de escrita). Com `matches: false`, ausente ou vencido, mantém `inspect → branch → build se divergente → test → assert`. `Adapters.test()` inclui `project: "cronometro", matches: True` nos fatos observados, então um teste bem-sucedido deixa o fato fresco com `matches: true`; arquivo adulterado depois disso faz `project.test` levantar `PermissionError` ("project changed") antes de rodar os testes, a tentativa falha, `project` é invalidado e o refresh seguinte mostra `matches: false` sem sobrescrever a edição.
- **Falha de refresh:** erro de conexão ou exceção durante `World.refresh` vira relatório `{"error": ...}` ou `{"status": "error", ...}`, registrado no evento `world_refresh`; o planejador é chamado de novo com o que houver e, sem fato fresco, usa o caminho legado seguro. A fonte não é tentada de novo na mesma tentativa.
- **Sem `world`:** com `Agent(..., world=None)` ou planejador sem `rationale["world"]`, nenhum refresh ou invalidação ocorre e o comportamento anterior é preservado.

## Oficina (falha proposital)

- Fica em `GENESIS_HOME/oficina`, com modelos fixos em `adapters.py`: `media.py` (com bug `return sum(values)`) e `test_media.py` (três testes). O estado é derivado do conteúdo real: `absent`, `buggy`, `fixed` ou `changed`; links simbólicos e caminhos divergentes são recusados.
- `oficina.seed` (escrita) cria apenas quando `absent`; rollback remove os arquivos se ainda forem idênticos ao modelo. `oficina.fix` (escrita) exige `buggy`, grava a versão corrigida e sua verificação roda os testes; `oficina.inspect` nunca lança para estado ausente/alterado e retorna `state` e `matches`; `oficina.test` exige `buggy` ou `fixed` e executa `sys.executable -I -S -` com código e teste fixos (sem importar módulos do projeto). `oficina.fix` desfaz somente se o estado ainda for `fixed`.
- `op_oficina` (normal, sem fato fresco de oficina existente): `seed → test (espera passed=false) → fix (verificação espera passed=true) → test → assert`.
- `op_oficina` (árvore de inspeção; usada após falha `oficina.*` ou com fato fresco `buggy`/`fixed`/`changed`): `inspect → branch` em árvore: `fixed` testa de novo; `buggy` corrige e testa; `absent` (por exemplo após rollback) cria, observa falha, corrige e testa; `changed` tenta `assert matches == true` e falha sem tocar nos arquivos. A repetição do mesmo plano de recuperação após nova falha é bloqueada pelo supervisor.
- `Adapters.test()` (projeto cronômetro) retorna `passed`, `summary`, `project: "cronometro"` e `matches: True` quando os testes passam; `project.inspect` retorna `project: "cronometro"` e `matches` booleano comparando o modelo fixo com os arquivos atuais.

## Persistência SQLite

| Tabela | Conteúdo |
| --- | --- |
| `runs` | id, missão, assinatura, status, snapshot do estado e atualização. |
| `events` | run, passo, tipo, ferramenta, valor JSON, latência e horário. |
| `strategies` | contexto, ferramenta, vitórias/derrotas e atualização. |
| `skills` | nome, corpo, status (`pending`/`approved`) e atualização. |
| `world` | fonte, documento JSON e atualização. |
| `goals` | id, objetivo, status, snapshot com tentativas/missão atual e atualização. |
| `missions` | run, missão JSON e atualização (permite `derive` sem arquivo). |

Limites: `compile_plan` restringe 64 passos por bloco, 256 expansões, 6 níveis de habilidade, 20 repetições, orçamento 300 e timeout 600 s; arquivos JSON até 128 KiB; respostas de provedor até 128 KiB; argumentos e variáveis têm tipos e tamanhos checados.

## Fronteiras de confiança e segurança

- O catálogo de ferramentas é fechado; nenhum nome de comando, caminho ou URL vindo do objetivo/JSON é executado diretamente.
- Escritas exigem autorização interativa; habilidades aprovadas e planos de provedor não herdam permissão.
- Observações externas são normalizadas em `Observation`; o adaptador DeskDive pede modo semântico sem imagem e remove campos protegidos antes de guardar nós.
- O provedor opcional só é chamado com `--provider llm`; envia objetivo, catálogo, nomes de habilidades aprovadas, contexto de tentativas e resumo do ambiente; não envia banco bruto nem capturas.
- Segredos não são gravados: a chave do provedor vem de variável de ambiente e só é usada no cabeçalho da requisição.
- Limitações conhecidas: a retomada multi-escrita depende do contrato `Tool.scope` (ferramentas sem escopo continuam estritas por chamada; recursos efêmeros como a janela da bancada não retomam entre processos); o planejador de regras cobre famílias declaradas, não linguagem aberta; a qualidade de modelos reais de LLM não é avaliada pelos testes offline.

## Pontos de extensão

- **Nova ferramenta confiável:** adicionar em `Adapters.tools()` com `params`, verificação, `undo` e `matches` quando for escrita; declarar `scope` somente se várias escritas compartilham o mesmo recurso e a verificação da mais recente cobre todo ele; incluir em `cli.EFFECTS` para prévia; mapear em `Agent.WORLD_SOURCES` e `World.TTLs`/`REFRESH` se produzir fato de ambiente; adicionar testes em `tests/test_operational.py`.
- **Novo operador de objetivo:** criar `op_*` em `planner.py` usando `Builder.need`/`Builder.var`/`Builder.world`, ler fatos frescos com `world_fact`, registrar em `RULES` e testar composição, compilação, execução e decisão com fato fresco/vencido. Preferir cláusulas declarativas e pós-condições verificáveis.
- **Novo provedor:** implementar `complete(system, prompt)` e ligar em `LLMPlanner`; a saída continua sendo Mission V2 validada por `compile_plan`.
- **Nova integração:** manter conexão sob demanda em `connect.py`/`adapters.py`, sem tornar dependência obrigatória e sem segredos no repositório.
