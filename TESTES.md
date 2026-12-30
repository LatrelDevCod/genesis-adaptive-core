# Testes e evidências · GENESIS 0.4.0

[Início](README.pt-BR.md) · [Guia](docs/pt-BR/GUIA.md) · [Arquitetura](ARCHITECTURE.md) · [Handoff](GENESIS_HANDOFF.md)

Este arquivo separa **testes automatizados**, **validação real no Windows** e **itens não comprovados**. Toda evidência abaixo foi produzida pela GENESIS (`python -m genesis ...` / `python -m unittest`), não por execução manual do OpenCode.

## 1. Suíte automatizada

Comando: `python -m unittest discover` na raiz de `genesis-open-source`.

| Data | Ambiente | Resultado |
| --- | --- | --- |
| 29/12/2026 | Windows 11, Python 3.12 | **247 testes, OK** (225 anteriores + 22 novos), ~8 s |

Os logs de alguns testes de integração simulada saem em `stderr` e o PowerShell pode marcá-los como `NativeCommandError`; o resultado do `unittest` é `OK`.

### Cobertura nova em [tests/test_operational.py](tests/test_operational.py) (22 testes)

- **Planejador:** composição de cláusulas (`somar ...; ...`, `e depois`), todas as famílias de objetivo (soma, bancada, software, oficina, desktop, studio, ambiente, análise, aprendizado), rejeição de objetivos inválidos/desconhecidos, composição com habilidade aprovada, JSON determinístico pelo `AutoPlanner`.
- **Mundo:** TTL e `stale`, `summary`, `missing`, persistência SQLite, `refresh` somente com ferramentas de leitura, confiança baixa → `uncertain`, erro de conexão → `error`, ferramenta ausente/escrita → `unavailable`.
- **Oficina:** estado ausente → `seed` → teste com falha observada → `fix` → teste aprovado; recusa de sobrescrita, undo de `seed`/`fix`, preservação de arquivo editado pelo usuário.
- **Supervisor:** primeira execução completa; segunda execução falha em `oficina.seed` (`tool`/`FileExistsError`), replaneja com operadores `oficina_recovery` e conclui sem reescrever; recuperação de estado `buggy`; recuperação após rollback para `absent` com `oficina.fix` transitório falhando; estado `changed` encerra `stalled` sem tocar no arquivo; negação de permissão encerra `denied` em 1 tentativa; plano repetido para em `stalled` (com uma tentativa extra apenas para `communication`); pausa e retomada com totais 17 e 42 e regras de checkpoint; objetivo não reconhecido fica `unplanned`.
- **Habilidades:** `derive` sem arquivo de missão a partir de execução de objetivo; proposta, revisão e uso via `usar habilidade`; habilidade de escrita recusada sem `--allow-writes`/`allow_writes=True`, aceita com opt-in e uso exigindo autorização de runtime.
- **Provedores:** validação de configuração (`http` só loopback, HTTPS remoto aceito), `from_env`, servidor HTTP local de teste com roundtrip real de `OpenAICompatible` + `LLMPlanner` + execução pelo `Agent` (confiança 0.6), resposta inválida registrada como `invalid_plan` e não repetida.
- **CLI fim a fim:** `goal` com `--pause-after 1` → `goal --resume` → `goals` → `world` → `derive` → `propose`/`review` → `goal "usar habilidade ..."`; `goal "corrigir oficina"` com respostas `SIM`; `world` populado; `derive` de escrita recusado sem `--allow-writes` e aceito com a opção; objetivo com habilidade inexistente fica `unplanned`.

### Suítes anteriores preservadas

`test_avancado`, `test_bridge`, `test_chegada`, `test_core`, `test_escada`, `test_executor`, `test_gameplay`, `test_independent`, `test_navigation`, `test_percurso`, `test_play_format`, `test_public`, `test_real_format`, `test_repetir`, `test_salto` continuam passando. O catálogo público continua com 7 missões e `derive` sem opt-in continua recusando escrita.

## 2. Validação real no Windows (0.4.0)

Ambiente: Windows 11, Python 3.12, i5-9600K, RTX 2060 6GB, 16GB; DeskDive 0.5.2; Roblox Studio aberto em Edit com cópia local `MORRO_FREEROAM_TESTE.rbxl` (arquivo de teste não distribuído). `GENESIS_HOME` isolado em pasta temporária (`%TEMP%\opencode\genesis-040-live` e `%TEMP%\opencode\genesis-040-studio`).

| # | Comando (via `python -m genesis ...`) | Resultado observado |
| --- | --- | --- |
| 1 | `--version` | `GENESIS 0.4.0`, código 0. |
| 2 | `goal "somar 10 e 7; somar 25 e 17" --pause-after 1` | `status: paused`, código 1, run salvo com checkpoint após a primeira soma. |
| 3 | `goal --resume ID` | `status: complete`, confiança 1.0, totais 17 e 42 no mesmo run; `goals` mostra `complete`. |
| 4 | `derive --run-id RUN --name somar_quatro` → `propose` → `review` (`APROVAR`) → `goal "usar habilidade somar_quatro"` | Proposta gerada sem arquivo de missão; habilidade aprovada; execução `complete`, confiança 1.0. |
| 5 | `goal "criar projeto cronometro e testar"` (`SIM`) | `complete`, confiança 1.0; `cronometro/tempo.py` e `test_tempo.py` criados e testados. |
| 6 | `goal "corrigir oficina"` (`SIM`, `SIM`) | `complete` em 1 tentativa; testes: `oficina.test` observou `passed: false` no estado `buggy`, depois `oficina.fix` e novo `oficina.test` com `passed: true` e estado `fixed`. |
| 7 | `goal "corrigir oficina"` de novo (`SIM`) | 2 tentativas: tentativa 1 `failed` em `oficina.seed` (`FileExistsError`, categoria `tool`); evento `goal/replan`; tentativa 2 com operadores `oficina_recovery`, verificações `oficina.inspect` (`scope fixed, matches true`) e `oficina.test` (`passed true`); `complete`. Nenhum arquivo sobrescrito. |
| 8 | `goal "contar 2 cliques na bancada"` (`SIM`, `SIM`) | `complete`; janela Tk real da bancada aberta e fechada pelo adaptador; contagem final 2 verificada; mundo atualizado com `lab.facts.count == 2`. |
| 9 | `goal "analisar"` e `goal "aprender"` | Ambos `complete`, confiança 1.0. |
| 10 | `goal "observar desktop"` | `complete`; DeskDive retornou 2 monitores 1920×1080 (DPI 96), modo semântico sem imagem, `available: true`, ferramentas `desktop_act`, `desktop_observe`, `overlay_annotate`, `session_resume`, `session_status`, `session_stop`. |
| 11 | `goal "descobrir studio"` | `complete`; Roblox MCP com catálogo de 50 ferramentas, 1 instância e 1 cópia local. |
| 12 | `world` | Snapshot com fontes `desktop`, `lab`, `oficina`, `project`, `studio`, confiança 1.0; `oficina` com `state: fixed` e `passed: true`; `studio` com `catalog_size: 50`, `local_count: 1`; TTL/idade calculados. |
| 13 | `world --refresh` | `desktop`, `studio`, `project`, `oficina` todos `fresh`, confiança 1.0; somente consultas de leitura chamadas. |
| 14 | `python -m genesis.studio --test-local-play` | `{'tools': 50, 'race_tools': True}`; Edit verificado → `start` → Play verificado com `Client` e `Server` → `stop` → Edit verificado; `Resultado complete`; relatório em `GENESIS_HOME/reports/standalone-*.json`. |

Observações operacionais:

- Não ficaram processos `deskdive` órfãos após as execuções; o bloqueio `runtime.lock` só impedia quando outro cliente DeskDive estava ativo.
- O Studio foi deixado em Edit após o teste; nenhum mapa foi salvo, publicado ou alterado no teste standalone.
- Os artefatos de banco/relatório ficam apenas no `GENESIS_HOME` temporário, fora do repositório.

## 3. O que NÃO foi comprovado

- **Modelo de LLM real:** o caminho de provedor foi testado com servidor HTTP local simulando chat completions; nenhum modelo real (local ou API oficial) foi chamado nem avaliado quanto à qualidade dos planos.
- **Outras plataformas:** DeskDive e robô MCP do Studio são integrações Windows; Linux/macOS não foram validados ao vivo.
- **Retomada multi-escrita:** pausa/retomada foi comprovada em objetivo aritmético linear; um plano com várias escritas cujas pós-condições mudam entre si pode invalidar checkpoint (limitação descrita em [ARCHITECTURE.md](ARCHITECTURE.md)).
- **MORRO/Festival:** recuperação adaptativa do salto da 8ª pipa e corrida completa de 2 voltas com a 0.4.0 não foram executadas nesta etapa; o mapa de teste é externo ao repositório.
- **GUI:** a central Tkinter não foi aberta nesta validação; apenas o rótulo de versão foi alterado e a suíte cobre os módulos usados por ela.
- **Estresse e segurança ampla:** não houve teste de longa duração, concorrência de múltiplos processos GENESIS no mesmo `GENESIS_HOME`, nem auditoria de segurança contra conteúdo hostil além das validações de esquema/limites existentes.

## 4. Como repetir

```powershell
python -m unittest discover -v
$env:GENESIS_HOME = "$env:TEMP\genesis-trial"
python -m genesis goal "somar 10 e 7; somar 25 e 17" --pause-after 1
python -m genesis goal --resume ID_RETORNADO
python -m genesis goal "corrigir oficina"
python -m genesis world
python -m tools.audit
```

Antes de `observar desktop`, feche outros clientes DeskDive. Antes de `descobrir studio` ou do teste standalone, deixe o Studio aberto em Edit com a cópia local de teste.
