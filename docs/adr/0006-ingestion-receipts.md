# ADR 0006: Recibo de ingestão e bronze em texto bruto

Status: Proposto. O envio ao Volume já foi testado ([ADR 0002](0002-ingestion-to-volume.md)); falta testar a leitura pelo Auto Loader na Free Edition.
Data: 2026-12-21

## Contexto

Cada registro precisa guardar o arquivo de origem, o checksum, a data de carga, o identificador da execução e o número da linha. O checksum e o identificador nascem na ingestão, fora do Databricks, e o Spark não tem como conhecê-los. O leitor de CSV e o de JSON também não informam o número da linha nem preservam a linha original, exigida pela quarentena.

## Decisão

1. Para cada arquivo, a ingestão envia ao Volume primeiro os dados e depois um **recibo** JSON, com nome do arquivo, checksum, quantidade de registros, instante da carga, identificador da execução e resultado (`accepted` ou `rejected`, com o código `FILE_*`).
2. O recibo tem caminho determinístico. Se já existe um recibo com o mesmo checksum, o arquivo é ignorado. Com checksum diferente, é `FILE_CONTENT_CONFLICT`.
3. A bronze lê cada arquivo inteiro como texto e o separa em linhas com a posição de cada uma. O significado das colunas só é interpretado na passagem para a silver.
4. A silver só considera arquivos com recibo `accepted`. Silver e quarentena são calculadas a partir de toda a bronze, e não acrescentadas a cada execução.

## Alternativas consideradas

- **Acrescentar as colunas dentro do arquivo:** muda o conteúdo recebido e invalida o checksum da fonte.
- **Ler com o schema direto na bronze:** perde a linha original e transforma coluna renomeada em nulo silencioso.
- **Silver incremental com `MERGE`:** processa menos dados, mas uma cópia anterior que chega depois exige desfazer o que já foi gravado. Só vale a troca se o volume medido pedir.

## Consequências

- Uma falha entre o envio dos dados e o do recibo não deixa dado parcial visível: a próxima execução reenvia os mesmos bytes e grava o recibo.
- O estado final depende do conjunto de arquivos, não da ordem de chegada.
- Cada arquivo gera uma gravação a mais no Volume.
- Um arquivo inteiro precisa caber na memória de uma tarefa do Spark. Com 10 mil pedidos são poucos kilobytes; o limite precisa ser medido antes de ir a milhões.
- Recalcular tudo a cada execução consome cota da Free Edition em proporção ao histórico. O tempo será medido nesta fase.
