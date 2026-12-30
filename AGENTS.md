# AGENTS.md · Guia para agentes e mantenedores

Este arquivo vale para todo o repositório `genesis-open-source`, a cópia canônica da GENESIS. Leia também [GENESIS_HANDOFF.md](GENESIS_HANDOFF.md) antes de continuar uma etapa.

## Escopo

- A GENESIS é uma plataforma local e generalista de inteligência operacional: interpretar objetivo → planejar → executar → observar → verificar → aprender → corrigir.
- O núcleo deve funcionar offline, sem conta, Ollama, API paga ou dependências externas obrigatórias. Integrações opcionais (DeskDive, Roblox MCP, provedor de planejamento) ficam isoladas e são resolvidas apenas quando usadas.
- Não criar funções específicas para um único pedido. Prefira ferramentas, operadores, contratos e composições reutilizáveis.
- MORRO FREEROAM é apenas um laboratório opcional de validação; nada no núcleo pode depender dele. Não confundir execução do OpenCode com execução da GENESIS: as evidências precisam vir de processos `python -m genesis ...` ou `python -m genesis.studio ...`.

## Invariantes que não podem ser enfraquecidos

1. **Escrita exige autorização.** Toda ferramenta com `write=True` precisa de verificação independente, uma única tentativa, pós-condição `after` e autorização explícita em tempo de execução, mesmo quando vem de habilidade aprovada ou de provedor.
2. **Ação não é prova.** Só uma `Observation` com `confidence >= 0.8` e predicados atendidos confirmam um passo. `matches` da ferramenta precisa concordar com a observação.
3. **Falha não vira repetição cega.** O supervisor não repete o mesmo plano que falhou, exceto uma tentativa extra para falha transitória de `communication`. Negação de permissão encerra com `denied`; `paused` e `uncertain` não são retomados automaticamente.
4. **Retomada revalida.** Checkpoints só são aceitos com a mesma assinatura de plano, mesmo estado salvo e efeitos anteriores reconferidos. Na retomada, o motor reobserva a escrita mais recente de cada escopo declarado (`Tool.scope`); escritas sem escopo continuam estritas por chamada e escopos independentes são sempre conferidos. Divergência vira `VerificationError` antes de qualquer efeito, mantém o objetivo `paused` e não toca nos arquivos. Nunca contornar `claim`/`resume` do motor.
5. **Provedor não tem confiança especial.** Saída de LLM ou de arquivo JSON passa por `compile_plan` antes de qualquer efeito; nunca executar comando, URL, caminho ou nome de ferramenta inventado. Não automatizar a interface do ChatGPT nem extrair respostas dela.
6. **Ambiente verificado.** O modelo `world` só recebe observações verificadas de execuções ou consultas de leitura; `world --refresh` e o refresh pré-decisão do `Agent` nunca chamam ferramenta de escrita. Observação não verificada não vira fato confiável. Fatos vencidos não chegam ao planejador (`World.context` filtra `fresh`); fonte declarada em `rationale["world"]` e ausente/vencida é atualizada antes de decidir e cada fonte é tentada no máximo uma vez por tentativa.
7. **Arquivos do usuário preservados.** Ferramentas de escrita comparam conteúdo com modelos fixos, recusam sobrescrever divergências e tentam rollback apenas com recibos válidos.
8. **Sem dados privados no repositório.** Não indexar credenciais, tokens, caminhos pessoais absolutos, bancos locais, capturas privadas, artefatos de build ou logs. Use dados sintéticos e `GENESIS_HOME` temporário nos testes.
9. **Sem publicação sem autorização.** Commits locais são permitidos para manter recuperabilidade; `git push`, publicação de pacote, doação de Robux ou envio externo só com pedido específico do usuário.
10. **Escopo de escrita é contrato.** Só declare `Tool.scope` compartilhado quando `verify` + `matches` da última escrita cobrirem todo o recurso compartilhado (como `oficina.seed`/`oficina.fix` → `oficina`). Ferramentas sem escopo usam identidade `nome + args` e nunca perdem a checagem estrita. Alterar `scope` muda a assinatura do catálogo e invalida checkpoints antigos daquela ferramenta.
11. **Planejamento sensível ao ambiente é contrato.** Operador que decide pelo ambiente declara a fonte com `Builder.world(...)`, consulta apenas `world_fact` (fato fresco) e mantém o caminho legado seguro quando não há fato ou ele está vencido. `oficina` com fato fresco `buggy`/`fixed`/`changed` (ou após falha `oficina.*`) inspeciona antes; `fixed` nunca exige nova escrita e nunca sobrescreve conteúdo alterado. `software` com `project.matches == true` roda só `project.test`. Tentativa falha invalida as fontes tocadas (`Agent._invalidate_world` → `World.invalidate`), nunca o contrário.

## Contratos e testes que precisam continuar válidos

- `tests/test_public.py::test_catalog` espera exatamente **7 missões** incluídas em `genesis/data/missions`. Novos cenários entram como ferramentas/operadores ou missões externas, não como uma oitava missão empacotada.
- `tests/test_core.py` depende de `Adapters.build/project/inspect/test/rollback`, `Engine.run_goal`, `compile_plan` e das regras de checkpoint. Não mudar assinaturas ou semântica sem atualizar testes e documentação.
- `derive` continua somente leitura por padrão (`test_no_derive_writes` espera `ValueError`); escrita exige `allow_writes=True`/`--allow-writes`, origem linear com passo de escrita único e pós-condição, e revisão humana antes do uso.
- Falhas de planejamento em `Agent` são registradas como tentativa `invalid_plan` e o mesmo erro não é repetido indefinidamente.
- A suíte inteira precisa passar: `python -m unittest discover -v` (262 testes na 0.5.0; 37 em `tests/test_operational.py`).

## Fluxo de trabalho

1. Ler [GENESIS_HANDOFF.md](GENESIS_HANDOFF.md), [ARCHITECTURE.md](ARCHITECTURE.md) e `git status`; não descartar alterações existentes.
2. Fazer mudanças cumulativas sobre a versão atual (0.5.0 preserva 0.4.1, 0.4.0, 0.3.0 e anteriores). Registrar a versão em `genesis/__init__.py`, `pyproject.toml` e `genesis/console.py` (a central lê `VERSION`).
3. Escrever testes automatizados junto com o código (`tests/test_operational.py` para o núcleo operacional).
4. Executar testes, `python -m tools.audit` (com arquivos novos adicionados ao índice Git) e, quando a etapa tocar integrações reais, validação ao vivo com `GENESIS_HOME` isolado.
5. Atualizar obrigatoriamente: [GENESIS_HANDOFF.md](GENESIS_HANDOFF.md), `CHANGELOG.md`, `README.md`, `README.pt-BR.md`, [docs/GUIDE.md](docs/GUIDE.md), [docs/pt-BR/GUIA.md](docs/pt-BR/GUIA.md), [ARCHITECTURE.md](ARCHITECTURE.md), [TESTES.md](TESTES.md) e [ROADMAP.md](ROADMAP.md) quando a etapa mudar comportamento, testes ou prioridades.
6. Separar sempre o que foi comprovado por teste automatizado, o que foi comprovado ao vivo no Windows e o que continua pendente. Não inventar métricas nem declarar capacidade não observada.

## Comandos úteis

```sh
python -m unittest discover -v
python -m tools.audit
python -m genesis goal "somar 10 e 7; somar 25 e 17"
python -m genesis goal "corrigir oficina"
python -m genesis goal "corrigir oficina" --pause-after 3
python -m genesis goal --resume ID_DO_OBJETIVO
python -m genesis world
python -m genesis goals
```

Para isolar dados: `$env:GENESIS_HOME = "$env:TEMP\genesis-trial"` no PowerShell. Antes de usar `desktop.observe`, garanta que nenhum outro cliente DeskDive esteja segurando o `runtime.lock`; só uma sessão atuante por vez. Em integrações Studio, use apenas cópia local de teste em Edit (o caminho do mapa não é distribuído) e confira o estado antes de repetir após queda de conexão.

## Mapa rápido

| Arquivo | Papel |
| --- | --- |
| [genesis/planner.py](genesis/planner.py) | Operadores de objetivo em PT/EN e composição de Mission V2. |
| [genesis/agent.py](genesis/agent.py) | Supervisor de objetivos, tentativas, replanejamento, pausa/retomada e aprendizado do ambiente. |
| [genesis/world.py](genesis/world.py) | Modelo de ambiente com fonte, TTL, resumo e atualização somente leitura. |
| [genesis/providers.py](genesis/providers.py) | Protocolo desacoplado de provedor e transporte chat-completions opcional. |
| [genesis/engine.py](genesis/engine.py) / [genesis/planning.py](genesis/planning.py) | Execução verificada, checkpoints e compilação de planos. |
| [genesis/adapters.py](genesis/adapters.py) | Ferramentas permitidas, sandbox `oficina`, projeto cronômetro e adaptadores opcionais. |
| [genesis/memory.py](genesis/memory.py) | SQLite: execuções, eventos, estratégias, habilidades, mundo, objetivos e missões. |
| [genesis/cli.py](genesis/cli.py) | Comandos `goal`, `goals`, `world`, `derive` e missões. |
| [tests/test_operational.py](tests/test_operational.py) | Contratos do núcleo operacional 0.5.x, incluindo retomada por escopo de escrita e planejamento sensível ao ambiente. |

## Estilo

- Python 3.11+, somente biblioteca padrão, `unittest`, SQLite.
- `ruff`: largura 100, regras E4/E7/E9/F/I. Imports ordenados, sem código morto.
- Mensagens de erro e documentos podem ser em português; mantenha os dois idiomas nos arquivos bilíngues principais.
- Prefira edições pequenas e rastreáveis; preserve a identidade visual da central Tkinter (fundo escuro, verde de destaque, indicadores de atividade, autorizações e progresso).
