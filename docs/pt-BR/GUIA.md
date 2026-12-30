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

Para ver uma pausa, abra `python -m genesis gui`, selecione **Soma em etapas**, marque **Uma etapa** e clique em **Executar**. Desmarque a opção e clique em **Retomar**. Para retomar pelo terminal, use `python -m genesis run "@retomar" --resume ID` com a mesma missão e a mesma pasta de dados. O programa compara a assinatura do plano e confere os efeitos anteriores. Escritas que compartilham um escopo declarado são validadas pela última escrita verificada, então escritas encadeadas podem retomar; uma pasta alterada ou janela fechada ainda invalida o ponto de retomada.

O cancelamento ocorre entre operações. Uma chamada em andamento pode ultrapassar o prazo. Somente execuções pausadas podem ser retomadas. Após queda, falha ou escrita com efeito incerto, verifique o aplicativo antes de tentar novamente. O desfazimento depende da operação e dos recibos disponíveis.

## Objetivos em palavras

Em vez de escrever JSON, você pode dizer um objetivo. O planejador de regras offline reconhece estas famílias em português e inglês:

```sh
python -m genesis goal "somar 10 e 7; somar 25 e 17"
python -m genesis goal "contar 2 cliques na bancada"
python -m genesis goal "criar projeto cronometro e testar"
python -m genesis goal "corrigir oficina"
python -m genesis goal "observar desktop"
python -m genesis goal "descobrir studio"
python -m genesis goal "mapear ambiente"
python -m genesis goal "analisar"
python -m genesis goal "aprender"
python -m genesis goal "usar habilidade NOME"
```

Junte até oito cláusulas com `;`, `depois`, `then` ou quebra de linha. Um objetivo numérico como `somar 10, 7 e 25` monta uma cadeia de passos `math.sum` com pós-condição; `bancada` ou `contar N cliques` monta um plano de leitura, espera, repetição e conferência. `criar projeto cronometro e testar` confere o projeto cronômetro, cria apenas se estiver ausente e roda os testes fixos depois da autorização; quando o fato fresco de `project` já indica que os arquivos conferem, roda apenas os testes fixos, sem etapa de construção e sem autorização de escrita. `corrigir oficina` é explicado abaixo. Objetivos desconhecidos mostram `status: unplanned` e não executam nada. Um objeto JSON passado ao `goal` continua aceito pelo planejador determinístico; todos os planos são compilados contra o catálogo de ferramentas antes do primeiro efeito.

Toda escrita continua pedindo autorização uma vez. O supervisor de objetivos registra cada tentativa no SQLite, incluindo o motivo do plano (planejador, operadores, confiança, `world` e `environment`) e a falha classificada. Os planejadores recebem `context["world"]` apenas com fatos de fontes frescas; quando um plano declara as fontes das quais depende (`rationale["world"]`) e alguma está ausente ou vencida, o supervisor a atualiza com consultas de leitura (evento de objetivo `world_refresh`, no máximo uma vez por fonte e por tentativa) e pede nova proposta ao planejador antes de qualquer efeito. Numa falha, ele invalida as fontes do mundo tocadas pelo run falho e replaneja até `--max-attempts` (padrão 3, faixa 1–5), passando o histórico de falhas e o contexto atualizado do ambiente ao planejador. Negação de permissão termina com `status: denied` sem nova tentativa. Um plano que falhou nunca é repetido sem mudança, exceto uma tentativa extra para falha transitória de comunicação; plano repetido para com `status: stalled`. Execuções `paused` e `uncertain` não são repetidas automaticamente. O código de saída é 0 para `complete` e 1 para os outros estados de objetivo.

### Pausar, retomar e consultar objetivos

```sh
python -m genesis goal "somar 10 e 7; somar 25 e 17" --pause-after 1
python -m genesis goal --resume ID_DO_OBJETIVO
python -m genesis goals
```

`--pause-after N` para antes do próximo passo assim que N passos verificados forem emitidos; o objetivo fica salvo como `paused` com a missão e o checkpoint da execução. `goal --resume ID` revalida o checkpoint e reobserva os efeitos anteriores antes de continuar; só aceita objetivo pausado. Um objetivo também pode pausar de novo ao retomar se `--pause-after` for informado outra vez. Na retomada, o motor reobserva a última escrita verificada de cada escopo de recurso declarado e confere sua pós-condição e `matches`; escritas anteriores do mesmo escopo foram verificadas quando executaram e foram substituídas por escritas posteriores sobre aquele estado (por exemplo `oficina.seed` → `oficina.fix`, ou repetições de `lab.press`). Escopos independentes e ferramentas sem escopo declarado mantêm validação estrita por chamada. Pasta alterada, janela de teste fechada ou valor adulterado ainda fazem a retomada falhar com `checkpoint diverged`/`context diverged` (código de saída 2 na CLI), mantendo o objetivo pausado, os arquivos intactos e sem repetir autorizações anteriores; restaurar o estado esperado permite retomar. Por exemplo, pause a oficina entre seed e fix com `python -m genesis goal "corrigir oficina" --pause-after 3`, autorize as duas escritas e rode `python -m genesis goal --resume ID`.

### Oficina com falha proposital

`corrigir oficina` usa uma pequena pasta sandbox em `GENESIS_HOME/oficina` com dois arquivos conhecidos: `media.py` e `test_media.py`. No início, `media()` retorna a soma em vez da média aritmética, então o comando de teste independente observa exatamente uma falha entre três testes. O plano é:

1. `oficina.seed` (escrita, autorizada) grava os arquivos com falha.
2. `oficina.test` roda o código de teste fixo em um processo filho isolado `python -I -S -` e precisa observar `passed: false`.
3. `oficina.fix` (escrita, autorizada) substitui apenas `media.py`; a verificação roda os testes de novo e espera `state: fixed` e `passed: true`.
4. `oficina.test` e uma afirmação confirmam o resultado corrigido outra vez.

Execute o objetivo uma segunda vez: o fato fresco do ambiente informa que a oficina está `fixed`, então o supervisor planeja direto a árvore de inspeção — inspeciona o estado real e roda `oficina.test` de novo (mais a afirmação final), sem escritas e sem novas autorizações. Conteúdo com falha é corrigido e testado; oficina ausente (por exemplo após um desfazimento ou um fato vencido falso) é criada e reparada; conteúdo alterado ou desconhecido nunca é sobrescrito e o objetivo termina `stalled` depois que o ramo de recuperação recusa continuar. Se a entrada do mundo estiver ausente ou vencida, ela é atualizada pela consulta de leitura `oficina.inspect` antes de planejar, e uma tentativa falha invalida a fonte para que a próxima tentativa reobserve a realidade. Sem modelo de ambiente, a segunda execução mantém o comportamento legado: `oficina.seed` falha com segurança porque a pasta já existe e o supervisor planeja a árvore de recuperação a partir da falha. Nenhum código ou caminho arbitrário do texto do objetivo chega ao sistema de arquivos ou a um shell; só os modelos fixos do sandbox e os contratos de ferramenta são usados.

### Modelo de ambiente

```sh
python -m genesis world
python -m genesis world --refresh
```

A tabela `world` guarda um retrato com fonte por área do ambiente (`desktop`, `studio`, `project`, `oficina`, `lab`), com fatos normalizados, confiança, horário da observação e situação de validade (`fresh` ou `stale`). Execuções de objetivos alimentam o modelo somente a partir de eventos verificados de forma independente (execuções completas, pausadas ou incertas; tentativas falhas não alimentam e invalidam as fontes que tocaram). `World.context()` expõe aos planejadores apenas os fatos de fontes frescas; `World.invalidate()` remove as entradas das fontes indicadas. `world --refresh` e o refresh pré-planejamento chamam apenas consultas de leitura já presentes no catálogo (`desktop.observe`, `studio.discover`, `project.inspect`, `oficina.inspect`), relatando `fresh`, `uncertain` abaixo de 0,8 de confiança, `error` ou `unavailable`; ferramentas de escrita nunca são chamadas pelo refresh. `world` sem a opção apenas lê os fatos guardados e não contata integrações. Se a consulta de refresh falhar, o planejador é chamado de novo com os fatos frescos disponíveis e cai no plano legado seguro para aquela fonte.

### Provedores opcionais de planejamento

O planejador padrão é offline e determinístico. Para permitir que um endpoint compatível com chat completions proponha JSON Mission V2 para objetivos que o planejador de regras não reconhece, configure o provedor e ative por comando:

```powershell
$env:GENESIS_LLM_URL = "http://127.0.0.1:11434/v1"
$env:GENESIS_LLM_MODEL = "seu-modelo-local"
python -m genesis goal "seu objetivo aqui" --provider llm
```

A URL pode ser HTTPS ou HTTP apenas para localhost/loopback; `GENESIS_LLM_KEY` é opcional e vira token Bearer. O provedor recebe o objetivo, o catálogo de ferramentas, nomes de habilidades aprovadas, o contexto das tentativas e o resumo do ambiente. A resposta é interpretada com rigor, compilada por `compile_plan`, continua sujeita à autorização de escritas e à verificação de pós-condições, e erros de planejamento são registrados e limitados como qualquer falha de planejamento. Nenhum provedor é incluído ou obrigatório, e a qualidade do modelo não é garantida. Sem `--provider llm`, nenhuma requisição de rede é feita.

## Aprendizado e habilidades

Execute `python -m genesis learn genesis/data/exemplo_aprender.json` na raiz do código. Faça uma cópia e informe de 3 a 16 pares em `examples` e até 64 valores novos em `inputs`. Mantenha os tipos consistentes. A busca combina até quatro operações conhecidas. A regra encontrada é uma hipótese. Quando regras mínimas divergem, a resposta pode sugerir uma entrada para você informar o resultado correto. Os mesmos exemplos podem reutilizar a regra armazenada por 30 dias.

O laboratório usa Q-learning com estados identificados por números e quatro ações. Cada mapa é treinado separadamente em uma pasta temporária. Execute `python -m tools.benchmark` na raiz para comparar 30 ensaios com um cálculo independente do menor caminho. O laboratório não aciona ferramentas MCP.

Para registrar uma composição, use `python -m genesis propose genesis/data/habilidade.json` e depois `python -m genesis review genesis/data/habilidade.json`. Leia as etapas. Digite APROVAR ou APPROVE apenas se quiser registrar a versão exibida. Execute `python -m genesis run genesis/data/usar_habilidade.json`. O resultado é 42. Cada nome é único. Também é possível obter uma proposta de uma missão linear de leitura concluída com `python -m genesis derive score.json --run-id ID --name score42`, ou sem arquivo de missão para uma execução de objetivo com `python -m genesis derive --run-id ID --name NOME`. Use propose e review no arquivo gerado. Derivar uma habilidade que contém escrita verificada exige a opção explícita `--allow-writes`; uma habilidade de escrita só pode ser derivada de um passo de escrita com uma tentativa e pós-condição, e usá-la continua pedindo autorização em tempo de execução. Depois de aprovada, execute com `python -m genesis goal "usar habilidade NOME"`. Execuções com falha ou com ramificações são recusadas como fonte de habilidade em vez de adivinhar um episódio.

## Integrações opcionais

A observação da área de trabalho usa o DeskDive no Windows. O botão do laboratório é acionado pela interface de teste do próprio aplicativo. A descoberta do Studio usa o [inicializador MCP oficial](https://create.roblox.com/docs/studio/mcp). O teste independente (`python -m genesis.studio --test-local-play`) exige a cópia local `MORRO_FREEROAM_TESTE.rbxl` em modo Edit. Esse arquivo não está incluído. Não use um mapa de produção. O Play executa os próprios scripts do mapa. Se perder a conexão, confira o Studio antes de repetir. Uma recusa de autenticação é informada sem copiar dados de acesso. O ciclo Edit → Play → Edit foi exercitado localmente em uma máquina Windows com o Studio durante a validação da 0.4.0; outras máquinas, versões ou mapas continuam sem confirmação. Só uma sessão atuante do DeskDive pode segurar o bloqueio de execução por vez, então termine outros clientes DeskDive antes de rodar um objetivo de desktop da GENESIS.

## Onde encontrar o código

| Arquivo | Responsabilidade |
| --- | --- |
| [planner](../../genesis/planner.py) e [agent](../../genesis/agent.py) | Interpretar objetivos, compor ferramentas declaradas, supervisionar tentativas, replanejar e retomar. |
| [world](../../genesis/world.py) e [providers](../../genesis/providers.py) | Retrato do ambiente com fontes e transporte opcional de provedor de planejamento. |
| [planning](../../genesis/planning.py) e [engine](../../genesis/engine.py) | Compilar, ordenar, autorizar, executar e verificar. |
| [memory](../../genesis/memory.py) e [learning](../../genesis/learning.py) | SQLite, pontuação de estratégias, objetivos, missões e propostas para revisão. |
| [inference](../../genesis/inference.py) e [reinforcement](../../genesis/reinforcement.py) | Inferência limitada e treino simulado. |
| [adapters](../../genesis/adapters.py) e [studio](../../genesis/studio.py) | Ferramentas permitidas, sandbox da oficina e controle do Studio local. |
