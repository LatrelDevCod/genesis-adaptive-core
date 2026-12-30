# Security · Segurança

## English

The 0.3.x line is experimental. Treat mission files, external tool responses and local datasets as untrusted input. Use a private workspace, check the complete JSON and inspect `plan` before running it. Do not run as administrator. Do not put secrets in commands, examples or mission variables. Read actions can launch local processes and observe metadata. Local state and exported diagnostics may contain sensitive information.

Never attach the SQLite database, screenshots, tokens, Studio logs, game files or personal paths to a public issue. To report a suspected vulnerability, use **Security → Report a vulnerability** on the repository if enabled. If unavailable, open a public issue requesting a private contact channel without details of the flaw. Send reproduction steps, affected version, impact and a synthetic example through the private channel only.

## Português

A série 0.3.x é experimental. Trate arquivos de missão, respostas externas e dados locais como entradas não confiáveis. Use uma pasta privada, confira o JSON completo e examine o `plan` antes de executar. Evite usar privilégios de administrador. Não inclua segredos em comandos, exemplos ou variáveis. Leituras podem abrir processos locais e observar metadados. O estado local e os diagnósticos exportados podem conter informações sensíveis.

Não anexe bancos SQLite, capturas de tela, chaves, logs do Studio, mapas ou caminhos pessoais em uma issue pública. Para relatar uma vulnerabilidade, use **Security → Report a vulnerability** se estiver disponível. Caso contrário, abra uma issue pedindo um contato privado sem descrever a falha. Envie reprodução, versão, impacto e exemplo fictício apenas pelo canal privado.
