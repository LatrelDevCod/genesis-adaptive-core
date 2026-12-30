![GENESIS · Adaptive Core](docs/genesis.svg)

[English](README.md) · **Português do Brasil** · [Guia](docs/pt-BR/GUIA.md) · [Como contribuir](CONTRIBUTING.md) · [Segurança](SECURITY.md)

# GENESIS

A GENESIS é uma ferramenta de automação local em Python. Você descreve a tarefa em JSON, confere as etapas, autoriza alterações e verifica o resultado. O histórico fica em um banco SQLite no seu computador. O núcleo funciona offline com a biblioteca padrão do Python.

**0.3.0 · Alfa**  |  **Python 3.11+**  |  **MIT**  |  **Integrações experimentais no Windows**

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

## Comandos disponíveis

| Comando após `python -m genesis` | O que acontece |
| --- | --- |
| `list` e `tools` | Listam as missões instaladas e as ferramentas permitidas. |
| `check caminho.json` | Valida a missão antes de executá-la. |
| `run "@software"` | Com sua autorização, cria um cronômetro na pasta local e testa o código conhecido. |
| `run "@analisar"` | Analisa dados **fictícios** de uma corrida sem abrir o jogo. |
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

## Escopo e privacidade

O estado local fica em `~/.genesis`. Para escolher outra pasta, defina `GENESIS_HOME`. O banco pode conter argumentos e observações. Revise as missões e os resumos antes de compartilhar. A pasta de trabalho não oferece isolamento de segurança do sistema operacional.

DeskDive e Roblox Studio são integrações opcionais para Windows. O teste independente do Studio exige um mapa local específico, **ausente da distribuição**. O transporte foi testado com um servidor MCP simulado. A confirmação do controle independente em uma sessão real continua pendente. O pacote exclui o jogo em produção, configurações de conta, bancos locais e gravações privadas.

## Desenvolvimento

Na raiz do projeto, rode `python -m unittest discover -v`. Os testes offline usam dados fictícios e diretórios temporários. Consulte [como contribuir](CONTRIBUTING.md), o [histórico de versões](CHANGELOG.md) e o [código de conduta](CODE_OF_CONDUCT.md).

Criado por Luis Augusto Gomes. Distribuído sob a [licença MIT](LICENSE).
