# Changelog · Histórico de versões

## 0.5.0 · Unreleased / Em preparação

### English

- **Environment-aware planning.** Planners may declare the environment sources their decision depends on (`rationale["world"]`). `Agent` checks those sources with `World.missing`; when a source is missing or stale it runs `World.refresh` (read-only probes only), emits a `world_refresh` goal event and asks the planner again with fresh facts. `context["world"]` now carries `facts` for fresh sources only (`World.context`), so stale facts never reach a decision. At most one refresh per source per attempt.
- **Operators use fresh facts.** `oficina` declares `oficina`: an absent workshop keeps the normal seed plan, while fresh `buggy`/`fixed`/`changed` facts go straight to the inspection tree (fixed is retested with no writes or approvals; buggy is repaired; changed is refused). `software` declares `project`: fresh matching project facts run only the fixed tests, skipping inspect/build. Plan events record `world` and `environment` in their rationale.
- **Failure invalidates stale knowledge.** A failed attempt deletes the world entries of the sources touched by the run (`World.invalidate`), so the next attempt refreshes the real state before planning. A tampered project is refused without overwriting edits.
- Added 9 offline tests (262 total): fresh-only world context and invalidation, planner decisions from fresh facts, stale-source refresh before planning, failed refresh fallback, custom planner world protocol, world invalidation after failed attempts, project world reuse and tamper refusal, plus a CLI second run with no approvals. Cross-process live validation on Windows is recorded in [TESTES.md](TESTES.md).
- Updated version labels to 0.5.0.

### Português

- **Planejamento sensível ao ambiente.** Planejadores podem declarar as fontes de ambiente das quais a decisão depende (`rationale["world"]`). O `Agent` consulta essas fontes com `World.missing`; quando uma fonte está ausente ou vencida, executa `World.refresh` (somente consultas de leitura), emite o evento de objetivo `world_refresh` e pede nova proposta ao planejador com fatos frescos. `context["world"]` agora traz `facts` apenas das fontes frescas (`World.context`), então fatos vencidos nunca chegam a uma decisão. No máximo um refresh por fonte por tentativa.
- **Operadores usam fatos frescos.** `oficina` declara `oficina`: oficina ausente mantém o plano normal de seed, enquanto fatos frescos `buggy`/`fixed`/`changed` vão direto para a árvore de inspeção (fixed é retestado sem escritas nem autorizações; buggy é corrigido; changed é recusado). `software` declara `project`: fatos frescos de projeto que confere rodam apenas os testes fixos, sem inspecionar/construir. Eventos de plano registram `world` e `environment` na justificativa.
- **Falha invalida conhecimento vencido.** Uma tentativa falha apaga as entradas do mundo das fontes tocadas pelo run (`World.invalidate`), então a próxima tentativa atualiza o estado real antes de planejar. Projeto adulterado é recusado sem sobrescrever edições.
- Incluídos 9 testes offline (262 no total): contexto do mundo só com fatos frescos e invalidação, decisões do planejador a partir de fatos frescos, refresh de fonte vencida antes de planejar, fallback quando o refresh falha, protocolo de mundo para planejador customizado, invalidação após tentativas falhas, reuso do mundo de projeto e recusa de adulteração, além de segunda execução pela CLI sem autorizações. A validação real entre processos no Windows está registrada em [TESTES.md](TESTES.md).
- Rótulos de versão atualizados para 0.5.0.

## 0.4.1 · Unreleased / Em preparação

### English

- Added `Tool.scope` for checkpoint revalidation of chained writes. On resume, the engine re-observes the latest verified write of each declared resource scope instead of requiring intermediate postconditions that later writes legitimately replaced. Built-in scopes: `oficina` (`oficina.seed`/`oficina.fix`), `lab` (`lab.press`) and `project` (`project.build`). Tools without a scope keep strict per-call validation, independent scopes are always checked and legacy 5-field undo entries still resume strictly.
- Chained workshop goals can now pause between `oficina.seed` and `oficina.fix` and resume across processes without repeating approved writes. A changed, rolled-back or tampered state is still refused with `checkpoint diverged`/`context diverged`, leaves the goal paused and preserves files. The CLI reports verification errors without a traceback and exits with code 2.
- Added 6 offline tests (253 total): shared-scope chaining, independent-scope tampering, conservative default scope, workshop pause/resume, chained divergence refusal and a CLI end-to-end pause/resume/divergence flow. Cross-process live validation on Windows is recorded in [TESTES.md](TESTES.md).
- Updated version labels to 0.4.1.

### Português

- Novo `Tool.scope` para revalidação de checkpoint em escritas encadeadas. Na retomada, o motor reobserva a última escrita verificada de cada escopo de recurso declarado em vez de exigir pós-condições intermediárias que escritas posteriores substituíram legitimamente. Escopos incluídos: `oficina` (`oficina.seed`/`oficina.fix`), `lab` (`lab.press`) e `project` (`project.build`). Ferramentas sem escopo mantêm validação estrita por chamada, escopos independentes são sempre conferidos e entradas antigas de undo com 5 campos continuam retomando de forma estrita.
- Objetivos encadeados da oficina agora podem pausar entre `oficina.seed` e `oficina.fix` e retomar entre processos sem repetir escritas já autorizadas. Estado alterado, revertido ou adulterado continua sendo recusado com `checkpoint diverged`/`context diverged`, mantém o objetivo pausado e preserva os arquivos. A linha de comando informa erros de verificação sem traceback e sai com código 2.
- Incluídos 6 testes offline (253 no total): encadeamento por escopo compartilhado, adulteração de escopo independente, escopo padrão conservador, pausa/retomada da oficina, recusa de divergência encadeada e fluxo completo de pausa/retomada/divergência pela CLI. A validação real entre processos no Windows está registrada em [TESTES.md](TESTES.md).
- Rótulos de versão atualizados para 0.4.1.

## 0.4.0 · Unreleased / Em preparação

### English

- Added a goal supervisor (`genesis/agent.py`) that plans, executes, verifies, classifies failures, replans within a bounded number of attempts, blocks repeated failed plans and resumes paused goals from saved checkpoints. Permission denial stops without retry; uncertain outcomes are not retried automatically.
- Added an offline goal interpreter (`genesis/planner.py`) that composes declared tools for common Portuguese and English objectives, including arithmetic chains, lab counting, timer project creation/testing, workshop repair, environment observation, analysis, learning and approved skills. JSON goals remain available through `AutoPlanner`.
- Added a persistent environment model (`genesis/world.py`, SQLite `world` table) with sourced facts, confidence, age and TTL-based stale detection. `world --refresh` uses read-only probes only; goal runs feed it only independently verified observations.
- Added an optional, decoupled provider layer (`genesis/providers.py`). The offline rules planner is the default; `goal --provider llm` can use a chat-completions compatible local or HTTPS endpoint configured by environment variables. Provider proposals are still compiled, validated, approval-gated and verified.
- Added the `oficina` sandbox domain with a deliberate fault in `media()`. `corrigir oficina` seeds the files, observes the failing test, fixes and retests, then verifies; a second run fails safely on the existing directory, inspects real state and replans through explicit branches without overwriting changed files. Failed writes roll back known receipts when possible.
- Added goal/mission persistence (`goals`, `missions` tables), `goal`/`goals`/`world` CLI commands, `--pause-after` for `run` and `goal`, and `derive --run-id ID --name NAME` without a mission file. Write-skill derivation requires an explicit `--allow-writes` opt-in and still requires runtime approval when used.
- Updated version labels to 0.4.0. The bundled mission catalog remains seven missions; the workshop is available through tools and goals. Added 22 offline tests (247 total), including a local HTTP provider roundtrip and an end-to-end CLI flow.

### Português

- Novo supervisor de objetivos (`genesis/agent.py`) que planeja, executa, verifica, classifica falhas, replaneja com limite de tentativas, bloqueia planos falhos repetidos e retoma objetivos pausados a partir de checkpoints salvos. Negação de permissão encerra sem nova tentativa; resultados incertos não são repetidos automaticamente.
- Novo interpretador offline de objetivos (`genesis/planner.py`) que compõe ferramentas declaradas para objetivos comuns em português e inglês, incluindo cadeias aritméticas, contagem na bancada, criação/teste do projeto cronômetro, correção da oficina, observação do ambiente, análise, aprendizado e habilidades aprovadas. Objetivos em JSON continuam disponíveis pelo `AutoPlanner`.
- Novo modelo persistente de ambiente (`genesis/world.py`, tabela SQLite `world`) com fatos com fonte, confiança, idade e detecção de dados vencidos por TTL. `world --refresh` usa apenas consultas de leitura; execuções de objetivos só o alimentam com observações verificadas de forma independente.
- Nova camada opcional e desacoplada de provedores (`genesis/providers.py`). O planejador de regras offline é o padrão; `goal --provider llm` pode usar um endpoint compatível com chat completions, local ou HTTPS, configurado por variáveis de ambiente. Propostas de provedores continuam sendo compiladas, validadas, autorizadas e verificadas.
- Novo domínio sandbox `oficina` com falha proposital em `media()`. `corrigir oficina` cria os arquivos, observa o teste falhando, corrige e testa de novo, depois verifica; uma segunda execução falha com segurança porque a pasta já existe, inspeciona o estado real e replaneja por ramificações explícitas sem sobrescrever arquivos alterados. Escritas com falha desfazem recibos conhecidos quando possível.
- Novas tabelas de persistência (`goals`, `missions`), comandos `goal`/`goals`/`world`, opção `--pause-after` para `run` e `goal`, e `derive --run-id ID --name NAME` sem arquivo de missão. Derivação de habilidade com escrita exige `--allow-writes` explícito e continua exigindo autorização em tempo de execução.
- Rótulos de versão atualizados para 0.4.0. O catálogo de missões incluídas permanece com sete missões; a oficina fica disponível por ferramentas e objetivos. Incluídos 22 testes offline (247 no total), com roundtrip HTTP local de provedor e fluxo completo pela linha de comando.

## 0.3.0 · Unreleased / Em preparação

### English

- Packaged the Python application and seven example missions. Added a command-line entry point, a plan preview, a standalone demo and a configurable data directory.
- Replaced private recordings and project-specific test inputs with synthetic data. Kept V1 validation and isolated compatibility code.
- Added offline package tests, bilingual documentation, repository checks and a proposed Windows/Linux CI matrix. Independent live Studio control remains unverified.

### Português

- Empacotamento da aplicação Python e de sete missões. Inclusão de comando instalado, prévia do plano, demonstração offline e diretório de dados configurável.
- Substituição de gravações e entradas privadas por dados fictícios. Manutenção da validação V1 e separação do código de compatibilidade.
- Inclusão de testes do pacote, documentação bilíngue, verificações do repositório e matriz de CI para Windows e Linux. O controle independente de uma sessão real do Studio segue sem confirmação.
