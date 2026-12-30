# Contributing · Como contribuir

[English guide](docs/GUIDE.md) · [Guia em português](docs/pt-BR/GUIA.md) · [Security / Segurança](SECURITY.md)

## English

Small, reproducible changes are welcome. A good first contribution is a failing test for a parser edge case, a clearer example or a translation correction. For a new adapter, first describe the task, observable success condition, permission boundary and a way to test offline.

1. Start from a clean branch and use Python 3.11 or later in a virtual environment.
2. Add a regression test with invented data. Keep desktop calls, real accounts, paid APIs and production services out of the suite.
3. Run the checks below. Stage only the files you intend to submit. The audit checks the Git index and local Markdown links. Review the diff manually too.
4. In the pull request, explain the problem, what changed, what you tested and any remaining uncertainty. Update both languages when behavior changes.

Adapters must declare effects and parameter types, enforce their own input boundaries and verify writes independently. Bump the tool version if its semantics change. Never dispatch a command from mission content. Include a test for denial, failure or ambiguity. Proposals must not silently modify the core or promote a skill.

## Português

Contribuições pequenas e reproduzíveis são bem-vindas. Para começar, cubra uma entrada inválida com um teste, melhore um exemplo ou corrija uma tradução. Para integrar um aplicativo, descreva primeiro a tarefa, a evidência de sucesso, a permissão e o teste offline.

1. Abra uma branch limpa e use Python 3.11 ou superior em um ambiente virtual.
2. Acrescente um teste de regressão com dados fictícios. Mantenha a suíte sem desktop real, contas, APIs pagas ou serviços de produção.
3. Rode as verificações abaixo. Adicione ao Git apenas os arquivos que deseja enviar. A auditoria verifica o índice do Git e os links locais em Markdown. Revise também as diferenças manualmente.
4. Explique no pull request o problema, a mudança, os testes e os pontos ainda incertos. Atualize ambos os idiomas quando o comportamento mudar.

Adaptadores precisam declarar efeitos e tipos, limitar entradas e verificar as escritas por uma leitura independente. Atualize a versão da ferramenta quando o comportamento mudar. Nunca execute comandos recebidos em uma missão. Inclua um teste de recusa, falha ou ambiguidade. Propostas não podem modificar o núcleo nem aprovar habilidades automaticamente.

## Checks / Verificações

```sh
python -m pip install ruff==0.17.8
python -m ruff check .
python -m ruff format --check .
python -m unittest discover -v
python -m genesis demo
python tools/audit.py
git diff --cached --check
```

[Code of conduct / Código de conduta](CODE_OF_CONDUCT.md) · [MIT](LICENSE)
