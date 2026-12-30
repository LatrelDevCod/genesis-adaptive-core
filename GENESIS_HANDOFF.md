# GENESIS_HANDOFF · 0.4.0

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
4. **Limitação conhecida:** retomada de checkpoint em plano com múltiplas escritas cujas pós-condições mudam entre si (ex.: pausa no meio de `corrigir oficina`) pode falhar na reobservação; próximo alvo técnico sugerido em [ROADMAP.md](ROADMAP.md).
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
