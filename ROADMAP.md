# ROADMAP · GENESIS

[Início](README.pt-BR.md) · [Guia](docs/pt-BR/GUIA.md) · [Arquitetura](ARCHITECTURE.md) · [Testes](TESTES.md) · [Handoff](GENESIS_HANDOFF.md)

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

## Próximas prioridades (0.5.0 e além)

| Prioridade | Item | Critério de conclusão |
| --- | --- | --- |
| Alta | **Planejamento sensível ao ambiente** | Operadores que consultem `World.missing`/fatos vencidos e disparem `world.refresh` (ou ferramenta de leitura específica) antes de decidir; testes com TTL e fontes `stale`. |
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

## Pendências conhecidas ao fechar a 0.4.1

- Publicação no GitHub/pacote não realizada (sem autorização específica; repositório local sem remoto configurado).
- Provedor real de LLM não exercitado (apenas servidor HTTP local de teste).
- Corrida real de 2 voltas e recuperação do salto da 8ª pipa no laboratório MORRO não reexecutadas.
- Retomada multi-escrita validada ao vivo apenas no escopo `oficina`; a janela Tk efêmera da bancada não retoma entre processos (recusa por divergência, por design).
- Validação de MORRO 0.31.1 (Detain/soltura 45 s, Upgrade via prompt E, Pool Leave 2 jogadores, scratch, UI Civil sem Rádio, dica 53) continua pausada e fora deste repositório.
