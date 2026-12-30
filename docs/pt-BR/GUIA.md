# Guia de uso da GENESIS

[Início](../../README.pt-BR.md) · [English](../GUIDE.md)

## Instalação e dados locais

A linha de comando offline precisa de Python 3.11 ou superior com SQLite. Na pasta do código-fonte, execute `python -m genesis demo` sem instalar nada. Para instalar em um ambiente virtual, comece na raiz do projeto.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\genesis.exe demo
```

**Linux ou macOS**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/genesis demo
```

O instalador pode baixar o setuptools. Use o mesmo interpretador nos próximos comandos ou ative o ambiente virtual. Verifique a versão com `python -m genesis --version`. A central gráfica exige Tkinter e uma sessão com interface gráfica. Os menus e parte das mensagens de diagnóstico estão em português.

Por padrão, o programa usa a pasta `.genesis` dentro da sua pasta de usuário. Para isolar um teste, configure `$env:GENESIS_HOME = "$HOME/genesis-teste"` no PowerShell ou `export GENESIS_HOME="$HOME/genesis-teste"` em um terminal POSIX antes de iniciar. Escolha uma pasta privada com permissão de escrita, fora do repositório.

## Crie sua primeira missão

Salve o trecho abaixo em `score.json` no diretório atual.

```json
{
  "schema": 2,
  "id": "score",
  "vars": {
    "bonus": {
      "type": "int",
      "value": 5
    }
  },
  "steps": [
    {
      "id": "base",
      "tool": "math.sum",
      "args": {
        "a": 20,
        "b": 17
      }
    },
    {
      "id": "final",
      "needs": [
        "base"
      ],
      "tool": "math.sum",
      "args": {
        "a": "$results.base.total",
        "b": "$vars.bonus"
      },
      "after": [
        "$last.total",
        "eq",
        42
      ]
    }
  ]
}
```

```sh
python -m genesis check score.json
python -m genesis plan score.json
python -m genesis run score.json
python -m genesis history
```

A primeira etapa produz 37. A segunda usa esse resultado e o bônus para chegar a 42. Troque o bônus por 6 para observar a falha da pós-condição. A execução mostra um evento JSON por linha. O código de saída é 0 ao concluir, 1 quando a execução para ou falha e 2 quando a entrada é inválida. Pedidos de autorização também podem aparecer. Substitua ID em `python -m genesis report --run-id ID` pelo identificador encontrado no histórico. O resumo omite os valores brutos das observações. Revise os metadados antes de compartilhar.

### Referência do formato 2

| Campo | Comportamento |
| --- | --- |
| `schema`, `id`, `steps` | Use versão 2, um identificador iniciado por letra ASCII e uma lista de etapas preenchida. O identificador aceita letras ASCII, números, hífen e sublinhado, até 48 caracteres. |
| `vars` | Valores nomeados dos tipos int, float, bool e str. |
| `needs`, `when`, `repeat` | Ordenam etapas no mesmo bloco, permitem pular uma etapa por condição ou repetir até 20 vezes. |
| `tool`, `args`, `before`, `after` | Chamam uma ferramenta registrada com argumentos verificados. Escritas exigem autorização, leitura do resultado e uma condição after. |
| `wait`, `until`, `attempts` | Consultam uma ferramenta de leitura até a condição ser atendida. Máximo de 25 tentativas. |
| `branch`, `then`, `else` | Escolhem um de dois blocos preenchidos. O compilador verifica ambos. |
| `assert`, `skill` | Conferem uma condição ou chamam uma composição pelo nome. Use uma operação por etapa. |
| `fallback` | Até quatro alternativas de leitura. A memória só prioriza as alternativas declaradas. |
| `budget`, `timeout` | A missão começa por padrão com 80 unidades e 60 segundos. Os máximos são 300 unidades e 600 segundos. |

As condições usam três itens e os operadores eq, ne, lt, le, gt, ge ou in. As referências aceitas são `$vars.nome`, `$last.campo`, `$results.etapa.campo` e `$index`, que começa em zero. Um ID repetido substitui o resultado anterior. Prefira IDs únicos entre blocos. O limite por arquivo é 128 KiB. A linha de comando pública só valida arquivos da versão 1.

O comando `plan` mostra caminhos possíveis, ferramentas e autorizações. Ele pode inicializar o banco local, sem chamar as ferramentas da missão. Uma leitura pode abrir a janela de teste, consultar metadados da área de trabalho ou iniciar um cliente local. Confira também o arquivo original.

## Autorização e recuperação

Experimente `python -m genesis run "@software"`. O cronômetro pede autorização antes de criar arquivos em `cronometro`. Responda SIM ou YES para autorizar uma vez. O adaptador compara os dois arquivos com o modelo conhecido e executa os testes fixos em um processo Python separado. Arquivos divergentes são preservados.

Para ver uma pausa, abra `python -m genesis gui`, selecione **Soma em etapas**, marque **Uma etapa** e clique em **Executar**. Desmarque a opção e clique em **Retomar**. Para retomar pelo terminal, use `python -m genesis run "@retomar" --resume ID` com a mesma missão e a mesma pasta de dados. O programa compara a assinatura do plano e confere os efeitos anteriores. Uma janela fechada ou substituída pode invalidar o ponto de retomada.

O cancelamento ocorre entre operações. Uma chamada em andamento pode ultrapassar o prazo. Somente execuções pausadas podem ser retomadas. Após queda, falha ou escrita com efeito incerto, verifique o aplicativo antes de tentar novamente. O desfazimento depende da operação e dos recibos disponíveis.

## Aprendizado e habilidades

Execute `python -m genesis learn genesis/data/exemplo_aprender.json` na raiz do código. Faça uma cópia e informe de 3 a 16 pares em `examples` e até 64 valores novos em `inputs`. Mantenha os tipos consistentes. A busca combina até quatro operações conhecidas. A regra encontrada é uma hipótese. Quando regras mínimas divergem, a resposta pode sugerir uma entrada para você informar o resultado correto. Os mesmos exemplos podem reutilizar a regra armazenada por 30 dias.

O laboratório usa Q-learning com estados identificados por números e quatro ações. Cada mapa é treinado separadamente em uma pasta temporária. Execute `python -m tools.benchmark` na raiz para comparar 30 ensaios com um cálculo independente do menor caminho. O laboratório não aciona ferramentas MCP.

Para registrar uma composição, use `python -m genesis propose genesis/data/habilidade.json` e depois `python -m genesis review genesis/data/habilidade.json`. Leia as etapas. Digite APROVAR ou APPROVE apenas se quiser registrar a versão exibida. Execute `python -m genesis run genesis/data/usar_habilidade.json`. O resultado é 42. Cada nome é único. Também é possível obter uma proposta de uma missão linear de leitura concluída com `python -m genesis derive score.json --run-id ID --name score42`. Use propose e review no arquivo gerado.

## Integrações opcionais

A observação da área de trabalho usa o DeskDive no Windows. O botão do laboratório é acionado pela interface de teste do próprio aplicativo. A descoberta do Studio usa o [inicializador MCP oficial](https://create.roblox.com/docs/studio/mcp). O teste em **Descobrir Studio → Testar Play** exige a cópia local `MORRO_FREEROAM_TESTE.rbxl` em Edit. Esse arquivo não está incluído. Não use um mapa de produção. O Play executa os próprios scripts do mapa. Se perder a conexão, confira o Studio antes de repetir. Uma recusa de autenticação é informada sem copiar dados de acesso. A validação independente em uma sessão real continua pendente.

## Onde encontrar o código

| Arquivo | Responsabilidade |
| --- | --- |
| [planning](../../genesis/planning.py) e [engine](../../genesis/engine.py) | Compilar, ordenar, autorizar, executar e verificar. |
| [memory](../../genesis/memory.py) e [learning](../../genesis/learning.py) | SQLite, pontuação de estratégias e propostas para revisão. |
| [inference](../../genesis/inference.py) e [reinforcement](../../genesis/reinforcement.py) | Inferência limitada e treino simulado. |
| [adapters](../../genesis/adapters.py) e [studio](../../genesis/studio.py) | Ferramentas permitidas e controle do Studio local. |
