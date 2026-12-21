# ADR 0002: Ingestão externa envia os arquivos a um Volume do Unity Catalog

Status: Aceito em 2026-12-21, depois do teste de upload externo na Free Edition.
Data: 2026-12-19

## Contexto

A Free Edition restringe o acesso de saída à internet, e a lista de domínios liberados não é publicada. Por isso, o Databricks não deve buscar o PTAX nem ler um bucket externo. O Auto Loader aceita Volumes do Unity Catalog como origem.

O upload para Volumes existe pela Files API, pelo `databricks fs` e pelo SDK. Mas nenhuma página oficial consultada diz se esse upload funciona na Free Edition com uma credencial externa (ver [platform-limits.md](../platform-limits.md)).

## Decisão

A ingestão roda fora do Databricks e, para cada arquivo:
1. calcula o checksum e confere o manifesto;
2. a partir da fase 4, grava a cópia bruta no Cloud Storage num pacote diário por fonte (`.tar.gz` com os arquivos e manifestos do dia), para caber na cota de operações Classe A (ver [costs.md](../costs.md));
3. envia o arquivo ao Volume, de onde o Auto Loader carrega a bronze.

A cópia bruta no Cloud Storage permite reprocessar tudo mesmo se o workspace for apagado.

## Alternativas consideradas

- **Databricks lendo o Cloud Storage direto:** a Free Edition não permite locais de armazenamento customizados (ver [platform-limits.md](../platform-limits.md)). Além disso, dependeria de saída para um domínio talvez não liberado e de credencial do GCP dentro do workspace.
- **Upload manual pela interface:** não é reproduzível e não serve para a ingestão horária.

## Consequências

- O upload externo foi testado em 2026-12-21 com uma conta real e o Databricks CLI 1.32.0: um arquivo gzip enviado a um Volume gerenciado voltou com o mesmo SHA-256. O teste usou o login interativo de um administrador; a credencial da ingestão automática ainda não foi testada.
- Sem a opção de sobrescrever, o `databricks fs cp` pula um arquivo que já existe e termina com sucesso. A ingestão não pode tratar esse sucesso como prova de envio: ela compara o checksum com o do recibo ([ADR 0006](0006-ingestion-receipts.md)).
- A ingestão precisa de uma credencial do Databricks própria. O ideal é um service principal com `READ VOLUME` e `WRITE VOLUME` só no Volume de entrada. Se a Free Edition só oferecer o PAT do usuário, que herda os direitos de administrador do workspace, o risco fica registrado em [risks.md](../risks.md), com validade curta e exceção datada em `docs/security.md`.
- O GCS recebe cerca de 240 gravações Classe A por mês, contra cerca de 2.940 se cada arquivo fosse gravado separado. A conta está em [costs.md](../costs.md). Troca: a cópia bruta de um dia só existe depois do fim do dia.
- O job diário de empacotamento lê os arquivos do dia na origem da entrega, que precisa mantê-los até o pacote ser gravado. Onde essa origem fica na nuvem é decidido na Fase 4.
