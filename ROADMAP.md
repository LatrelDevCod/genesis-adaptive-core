# ROADMAP · GENESIS

[Início](README.pt-BR.md) · [Guia](docs/pt-BR/GUIA.md) · [Arquitetura](ARCHITECTURE.md) · [Testes](TESTES.md) · [Handoff](GENESIS_HANDOFF.md)

## 0.5.0 · Entregue (base cumulativa sobre 0.4.1)

- **Planejamento sensível ao ambiente:** `World.context` fornece ao planejador apenas fatos de fontes frescas; `World.invalidate` e `Memory.world_del` removem fatos vencidos/duvidosos; `Agent` atualiza fontes declaradas em `rationale["world"]` que estejam ausentes ou vencidas com `World.refresh` (somente leitura), registra o evento de objetivo `world_refresh` e replaneja com os fatos frescos (uma tentativa por fonte e por tentativa, limite 8).
- **Operadores usam o mundo:** `oficina` declara `oficina` — fato fresco `fixed`/`buggy`/`changed` vai direto para a árvore de inspeção (fixed é retestado sem escritas nem autorizações; changed é recusado sem sobrescrever); `absent` mantém o plano normal de seed. `software` declara `project` — fato fresco `matches: true` roda apenas `project.test` (+ assert), sem inspecionar/construir; adulteração depois do fato fresco faz o teste recusar, invalida `project` e o refresh seguinte mostra `matches: false` sem sobrescrever. Eventos `goal/plan` registram `world` e `environment`.
- **Falha invalida o mundo:** toda tentativa `failed` (run novo ou retomada) apaga as entradas das fontes tocadas pelas ferramentas do run antes de replanejar; execuções `complete`/`paused`/`uncertain` continuam alimentando o mundo só com observações verificadas.
- **Compatibilidade:** sem `World` ou sem `rationale["world"]`, o comportamento anterior é preservado. `Adapters.test()` inclui `project: "cronometro"` e `matches: True` nos fatos observados.
- 9 testes automatizados novos (262 no total; 37 em `tests/test_operational.py`) e validação real no Windows com processos separados registrada em [TESTES.md](TESTES.md).

## 0.4.1 · Entregue (base cumulativa sobre 0.4.0)

- **Retomada robusta com múltiplas escritas:** `Tool.scope` declara escopos de escrita (`oficina` para seed/fix, `lab` para press, `project` para build). Na retomada, o motor reobserva apenas a escrita mais recente de cada escopo e confere pós-condição + `matches`; escritas sem escopo e escopos independentes continuam estritos. Entradas antigas de undo (5 campos) retomam de forma estrita.
- Pausa no meio de `corrigir oficina` (entre `oficina.seed` e `oficina.fix`) e retomada em outro processo funcionam sem repetir autorizações; estado adulterado é recusado com `checkpoint diverged` e código 2, mantendo o objetivo pausado e os arquivos intactos; restaurar o estado permite retomar.
- 6 testes automatizados novos (253 no total) e validação real no Windows registrada em [TESTES.md](TESTES.md).

## 0.4.0 · Entregue (base cumulativa sobre 0.3.0)

- Supervisor de objetivos com replanejamento limitado, bloqueio de repetição idêntica, parada em negação de permissão e retomada de pausados.
- Planejador offline por regras para objetivos PT/EN componíveis + `AutoPlanner` para JSON e provedor opcional desacoplado (chat-completions via stdlib).
- Modelo de ambiente `world` em SQLite com TTL/`stale`, resumo, fontes ausentes e refresh somente leitura.
- Oficina com falha proposital (`media()`), teste independente real em subprocesso, correção verificada, rollback por recibos e recuperação adaptativa por inspeção (fixed/buggy/absent/changed).
- Comandos `goal`, `goals`, `world`; `--pause-after`, `--max-attempts`, `--resume`; `derive` para execuções de objetivo e `--allow-writes`.
- 247 testes automatizados e validação real no Windows registrada em [TESTES.md](TESTES.md); documentação e handoff atualizados.

## Próximas prioridades (0.6.0 e além)

| Prioridade | Item | Critério de conclusão |
| --- | --- | --- |
| Alta | **Avaliação de provedor real (opcional)** | Harness que compare RulesPlanner e um provedor configurado em casos controlados, com métricas de plano válido/execução verificada; nunca tornar provedor obrigatório. |
| Média | **Mais operadores componíveis e parametrizados** | Operadores declarativos reutilizáveis (sem funções por pedido), com pré-condições, ramificações e habilidades aprovadas; testes de composição e limites. |
| Média | **Recuperação adaptativa de salto (laboratório MORRO)** | Em `navigation.py`/`festival.py`: após incerteza de pouso, reobservar e aumentar a margem (sigma maior) em vez de abortar, sem teletransporte, fraude de pontuação ou física falsa; validar em cópia local. |
| Média | **Painel de objetivos na central Tkinter** | Campo de objetivo e acompanhamento de tentativas/status preservando a identidade visual (Aura, indicadores, autorizações e progresso); testes de lógica sem exigir display. |
| Baixa | **Empacotamento e distribuição** | Revisão de `MANIFEST.in`/wheel/ZIP, SHA256 e auditoria antes de publicação; publicação somente com autorização explícita. |
| Baixa | **CI e limpeza de estilo** | Rodar `ruff` (regras configuradas) e testes em Windows/Linux na matriz proposta; manter 7 missões do catálogo. |

## Fora de escopo / não objetivos

- Treinamento neural ou promoção automática de código/habilidades sem revisão.
- Automação da interface do ChatGPT ou extração de respostas dela.
- Publicação de jogos, compras com Robux, credenciais ou envio externo não autorizado.
- Tornar Ollama, API paga ou qualquer modelo obrigatório para o núcleo.
- Dependência do MORRO FREEROAM no núcleo: ele é apenas laboratório de validação.

## Pendências conhecidas ao fechar a 0.5.0

- Código-fonte no [GitHub](https://github.com/LatrelDevCod/genesis-adaptive-core). A distribuição pelo PyPI continua pendente.
- Provedor real de LLM não exercitado (apenas servidor HTTP local de teste); o protocolo `rationale["world"]` para planejadores customizados foi testado offline, não com um modelo real.
- Planejamento sensível ao ambiente validado ao vivo para as fontes `oficina` e `project`; `desktop`/`studio` dependem de integrações externas e não foram exercitados nesta etapa (o mecanismo de refresh é o mesmo, coberto por testes unitários).
- Corrida real de 2 voltas e recuperação do salto da 8ª pipa no laboratório MORRO não reexecutadas.
- Retomada multi-escrita validada ao vivo apenas no escopo `oficina`; a janela Tk efêmera da bancada não retoma entre processos (recusa por divergência, por design).
- Validação de MORRO 0.31.1 (Detain/soltura 45 s, Upgrade via prompt E, Pool Leave 2 jogadores, scratch, UI Civil sem Rádio, dica 53) continua pausada e fora deste repositório.

## Critérios propostos para novas automações

Queremos que estudantes e desenvolvedores independentes consigam avaliar cada automação em um computador comum. Para comparar versões, use dados sintéticos em uma pasta temporária e registre o sistema operacional, a versão do Python e o resultado observado.

| Cenário | Como testar | O que verificar |
| --- | --- | --- |
| Acesso offline | Execute a mesma tarefa em português e inglês, sem rede, chaves de API ou servidor MCP. | Compare o resultado verificado nas duas execuções. Registre o tempo e o pico de memória para acompanhar o custo em máquinas modestas. |
| Permissão de escrita | Negue a primeira alteração de arquivo, inclusive ao testar um plano sugerido por um provedor opcional. | O objetivo termina em `denied`. Compare os arquivos antes e depois e confirme que nenhuma nova tentativa alterou o destino. |
| Recuperação | Pause após uma escrita verificada. Edite o arquivo manualmente e tente retomar em outro processo. | A retomada detecta a divergência, mantém o objetivo pausado e preserva a edição. Repita sem editar e confirme que a escrita anterior ocorre uma única vez. |

## Proposed acceptance checks for new automations

Students and independent developers should be able to evaluate each automation on an ordinary computer. To compare releases, use synthetic data in a temporary directory and record the operating system, Python version and observed outcome.

| Scenario | How to test | What to verify |
| --- | --- | --- |
| Offline access | Run the same task in Portuguese and English with no network, API keys or MCP server. | Compare verified outcomes across both runs. Record elapsed time and peak memory to track the cost on modest hardware. |
| Write permission | Deny the first file change, including when testing a plan from an optional provider. | The goal ends in `denied`. Compare files before and after and confirm that no retry changed the target. |
| Recovery | Pause after a verified write. Edit the file by hand and resume in a new process. | Resume detects the mismatch, keeps the goal paused and preserves the edit. Repeat without editing and confirm that the original write happens only once. |
