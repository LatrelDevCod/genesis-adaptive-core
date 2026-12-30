![GENESIS · Adaptive Core](docs/genesis.svg)

[English](README.md) · **Português do Brasil** · [Guia](docs/pt-BR/GUIA.md) · [Como contribuir](CONTRIBUTING.md) · [Segurança](SECURITY.md)

# GENESIS

[![Testes automatizados](https://github.com/LatrelDevCod/genesis-adaptive-core/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/LatrelDevCod/genesis-adaptive-core/actions/workflows/ci.yml)

A GENESIS é uma ferramenta de automação local em Python. Você descreve a tarefa em JSON ou diz um objetivo em português ou inglês, confere o plano, autoriza alterações e verifica o resultado. Um supervisor de objetivos pode replanejar após uma falha e retomar trabalhos pausados, enquanto um modelo de ambiente com fontes guarda observações verificadas. O histórico fica em um banco SQLite no seu computador. O núcleo funciona offline com a biblioteca padrão do Python.

**0.5.0 · Alfa**  |  **Python 3.11+**  |  **MIT**  |  **Integrações experimentais no Windows**

## Experimente em um minuto

Baixe o repositório ou extraia o arquivo de código-fonte. Abra um terminal na pasta que contém `pyproject.toml`. Para este roteiro, basta ter Python instalado. Você pode começar sem conta, modelo de IA ou jogo.

```sh
python -m genesis demo
python -m genesis plan "@software"
python -m genesis run "@retomar"
```

1. **Aprenda com exemplos.** A demonstração descobre três regras e treina um agente em três labirintos simulados. Procure `"held_out": 9` e `"maze_steps": [8, 8, 18]`. Cada mapa tem seu próprio treino.
2. **Confira o plano.** A segunda linha mostra os dois caminhos da missão de criar um projeto. Procure `project.build` e o indicador de autorização. O planejamento não executa as ferramentas da missão.
3. **Verifique o resultado.** O último comando executa outra missão, só de aritmética. Ela soma 10 e 7, acrescenta 25 e confere se o total é 42. O último evento deve conter `"kind": "complete"`.

Para mudar a tarefa, copie o [exemplo de aprendizado](genesis/data/exemplo_aprender.json), altere os pares de entrada e saída e execute `python -m genesis learn meus-exemplos.json`.

### Peça um objetivo

```sh
python -m genesis goal "somar 10 e 7; somar 25 e 17"
python -m genesis goal "corrigir oficina"
```

4. **Diga o objetivo.** O primeiro comando separa duas etapas de soma, verifica cada resultado e mostra um resumo com `"status": "complete"`. O segundo pede autorização para duas escritas, cria uma pequena oficina com falha proposital em `media()`, observa o teste falhando, corrige o arquivo e testa de novo. Execute outra vez: o fato fresco do ambiente mostra que a oficina já está corrigida, então o supervisor inspeciona o estado real e testa de novo o projeto existente sem novas escritas nem autorizações; se a fonte estiver ausente ou vencida, ela é atualizada com consultas de leitura antes da decisão, e arquivos editados nunca são sobrescritos. O [guia](docs/pt-BR/GUIA.md) explica os objetivos aceitos, `--pause-after`, `goal --resume ID` e `world`.

## Comandos disponíveis

| Comando após `python -m genesis` | O que acontece |
| --- | --- |
| `list` e `tools` | Listam as missões instaladas e as ferramentas permitidas. |
| `check caminho.json` | Valida a missão antes de executá-la. |
| `run "@software"` | Com sua autorização, cria um cronômetro na pasta local e testa o código conhecido. |
| `run "@analisar"` | Analisa dados **fictícios** de uma corrida sem abrir o jogo. |
| `goal "objetivo" [--pause-after N]` | Interpreta um objetivo em português ou inglês, planeja, autoriza escritas, executa, verifica e replaneja dentro de um limite de tentativas. `goal --resume ID` retoma um objetivo pausado. |
| `goal "corrigir oficina"` | Executa o cenário da oficina: teste que falha de propósito, correção, novo teste e recuperação adaptativa quando o estado já existe. |
| `goals` | Lista objetivos recentes, estados e identificadores. |
| `world` e `world --refresh` | Mostram o retrato do ambiente com fontes ou o atualizam com consultas somente de leitura. |
| `derive --run-id ID --name NAME` | Propõe uma habilidade reutilizável a partir de uma execução linear concluída; use `--allow-writes` apenas para composições de escrita revisadas. |
| `history` e `report --run-id ID` | Localizam uma execução e mostram um resumo dos eventos. |
| `gui` | Abre a central gráfica opcional em português com Tkinter. |

Para instalar o comando, use `python -m pip install .` em um ambiente virtual e execute `genesis demo`. A instalação pode baixar ferramentas de compilação. O [guia](docs/pt-BR/GUIA.md) explica instalação, missões, autorizações e recuperação.

## Como funciona

```mermaid
flowchart LR
    M[Missão JSON] --> P[Validar e expandir]
    P --> A{Vai alterar dados?}
    A -->|Sim| G[Pedir autorização]
    A -->|Não| T[Adaptador permitido]
    G -->|Autorizado| T
    T --> V[Verificar resultado observado]
    V --> S[(Checkpoint SQLite)]
    V -->|Falha de leitura| R[Alternativa com limite]
    R --> T
```

O motor prioriza as alternativas de leitura declaradas com base nos resultados anteriores. Um laboratório separado combina operações e aprende movimentos em um simulador. Ele não tem acesso ao teclado, ao desktop ou ao Studio. Uma regra descoberta não concede novas permissões.

Acima do motor, o supervisor de objetivos pede um plano Mission V2 ao planejador, compila e valida tudo antes de qualquer efeito e registra cada tentativa. As falhas são classificadas (permissão, comunicação, ambiente, ferramenta, planejamento, implementação). Falhas de planejamento são limitadas por `--max-attempts`; o mesmo plano que falhou não é repetido, exceto uma nova tentativa transitória de comunicação; negação de permissão encerra na hora; execuções pausadas ou incertas nunca são repetidas automaticamente. Objetivos pausados retomam do checkpoint salvo do motor depois de reobservar a última escrita verificada de cada escopo de recurso declarado: escritas encadeadas como seed → fix da oficina retomam com segurança, enquanto escopos independentes e ferramentas sem escopo declarado são conferidos de forma estrita e a divergência externa é recusada. O planejador de regras incluído funciona offline. Um provedor opcional compatível com chat completions só é usado com `--provider llm` e as variáveis `GENESIS_LLM_URL`, `GENESIS_LLM_MODEL` e, se preciso, `GENESIS_LLM_KEY`; a saída dele não recebe confiança especial.

O modelo de ambiente guarda fatos com fonte, confiança, horário de observação e situação de validade (TTL) no SQLite. Execuções de objetivos só o atualizam com observações verificadas de forma independente, e `world --refresh` chama apenas consultas de leitura. Uma observação não verificada nunca vira fato confiável. O planejamento é sensível ao ambiente: planejadores declaram as fontes que consultam, o supervisor atualiza fontes ausentes ou vencidas com consultas de leitura antes de decidir, fatos vencidos nunca chegam a uma decisão, tentativas falhas invalidam as fontes que tocaram e operadores como oficina e projeto cronômetro usam fatos frescos para evitar escritas redundantes. Veja [ARCHITECTURE.md](ARCHITECTURE.md) para o mapa de módulos e fronteiras de confiança.

## Escopo e privacidade

O estado local fica em `~/.genesis`. Para escolher outra pasta, defina `GENESIS_HOME`. O banco guarda missões, objetivos, tentativas, eventos, fatos do ambiente e habilidades, podendo conter argumentos e observações normalizadas. Revise missões e resumos antes de compartilhar. A pasta de trabalho não oferece isolamento de segurança do sistema operacional. A observação do desktop registra fatos normalizados sem capturas de tela, texto digitado, títulos de janela ou nomes de processos de nós protegidos. Chamadas a provedores são opcionais: só então o objetivo, o catálogo de ferramentas, nomes de habilidades aprovadas, o contexto das tentativas e o resumo do ambiente são enviados ao endpoint configurado. A GENESIS não automatiza a interface do ChatGPT.

DeskDive e Roblox Studio são integrações opcionais para Windows. O teste independente do Studio exige um mapa local específico, **ausente da distribuição**. O transporte foi testado com um servidor MCP simulado; o ciclo Edit → Play → Edit e a observação pelo DeskDive foram exercitados localmente no Windows na validação da 0.4.0 (veja [GENESIS_HANDOFF.md](GENESIS_HANDOFF.md)). Os resultados podem variar conforme a versão do Studio/DeskDive e outras plataformas continuam sem confirmação. O pacote exclui o jogo em produção, configurações de conta, bancos locais e gravações privadas.

## Desenvolvimento

Na raiz do projeto, rode `python -m unittest discover -v`. Os testes offline usam dados fictícios e diretórios temporários; os detalhes estão em [TESTES.md](TESTES.md) e [ROADMAP.md](ROADMAP.md). Consulte [como contribuir](CONTRIBUTING.md), as [orientações para agentes](AGENTS.md), a [arquitetura](ARCHITECTURE.md), o [histórico de versões](CHANGELOG.md) e o [código de conduta](CODE_OF_CONDUCT.md).

Criado por Luis Augusto Gomes. Distribuído sob a [licença MIT](LICENSE).
