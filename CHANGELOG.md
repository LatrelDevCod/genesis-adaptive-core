# Changelog · Histórico de versões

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
