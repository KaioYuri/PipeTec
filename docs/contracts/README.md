# Contratos de dados das fontes

Resumo em inglês: data contracts for the three simulated sources (orders, payments, shipments) and the conventions they share. The FX source is documented in [fx-ptax.md](fx-ptax.md).

Pedidos, pagamentos e entregas são **simulados** pelo gerador do projeto, com semente fixa. Nenhum dado vem de pessoas ou empresas reais. O pipeline trata os arquivos como se viessem de sistemas externos e conhece apenas estes contratos, nunca o código do gerador.

## Fontes

| Fonte | Sistema de origem (fictício) | Formato | Entrega | Contrato |
|---|---|---|---|---|
| Pedidos | `loja-web` | JSON Lines, gzip | 1 arquivo por hora | [orders.md](orders.md) |
| Pagamentos | `gateway-pagamentos` | CSV, gzip | 1 arquivo por dia | [payments.md](payments.md) |
| Entregas | `logistica-rastreio` | JSON Lines, gzip | 1 arquivo por hora, eventos | [shipments.md](shipments.md) |
| Câmbio | API PTAX do Banco Central | API pública | sob demanda | [fx-ptax.md](fx-ptax.md) |

## Volumes de referência

Números aproximados para 10 mil pedidos em 30 dias. O valor exato é determinado pela semente. Os contratos de cada fonte usam estes mesmos números.

| Item | Pedidos | Pagamentos | Entregas |
|---|---|---|---|
| Registros distintos | cerca de 10 000 pedidos | cerca de 11 650 linhas: 9 900 cobranças aprovadas (99% dos pedidos), 1 350 cobranças recusadas (12% das tentativas de cobrança) e 400 estornos (4% das cobranças aprovadas) | cerca de 9 800 envios e 33 000 eventos (média de 3,4 por envio) |
| Arquivos de dados | 720 (média de 14 linhas) | 30 (cerca de 400 linhas) | 720 (média de 46 linhas) |
| Correções (nova versão) | 3% dos pedidos: 2% cancelamentos (cerca de 200) e 1% ajustes de desconto | 2% das linhas | 1,5% dos eventos |
| Duplicatas exatas | 1% das linhas | 1,5% das linhas | 1% dos eventos |
| Emissão atrasada | 5%, de 1 a 6 h | 4%, de 1 a 20 h | 6%, de 2 a 24 h |

Consequências para a conciliação: cerca de 100 pedidos (1%) ficam sem cobrança aprovada (`unpaid`); cerca de 200 pedidos não têm envio (cerca de 150 cancelados antes da postagem e cerca de 50 nunca pagos que não chegam a ser postados); cerca de 50 pedidos são cancelados depois da postagem, e uma dezena deles chega a `delivered`; cerca de 8% dos pedidos são em USD.

## Convenções comuns

### Tempo

- Todo instante é ISO-8601 com offset explícito, por exemplo `2026-03-14T09:30:00-03:00` ou `2026-03-14T12:30:00Z`. Instante sem offset é inválido.
- Cada fonte usa um offset próprio, de propósito: pedidos e entregas em `-03:00`, pagamentos em `Z`. A silver converte tudo para UTC. O Brasil não tem horário de verão desde 2019, então `-03:00` é fixo.
- Nomes de arquivo e partições usam UTC.
- "Dia" nas perguntas de negócio é o dia civil em `America/Sao_Paulo`, calculado a partir do horário do evento convertido.
- Cada registro tem um **horário do evento** (quando o fato aconteceu) e um **horário de emissão** `emitted_at` (quando a fonte gerou a linha). A emissão é sempre maior ou igual ao evento. A diferença é o atraso.

### Dinheiro

Valores monetários são **decimais com escala fixa de 2 casas, ponto como separador, sem separador de milhar e sem símbolo**: `129.90`. No JSON o valor é uma **string**, no CSV é o texto da célula. Nunca `float`.

Por que não inteiro em centavos: o CSV é lido por pessoas e por ferramentas de planilha, e o JSON deve ser conferível a olho. Por que string no JSON: números JSON viram `float` em muitos leitores e perdem exatidão. As duas moedas do projeto (BRL e USD) têm 2 casas decimais, então a escala fixa é segura. Na silver o tipo é `DECIMAL(18,2)`.

Regra de formato: `^-?[0-9]{1,16}\.[0-9]{2}$`. Os contratos dizem quando negativo é permitido (na prática, nunca: estorno é uma linha positiva do tipo `refund`). Formatos como `129,90`, `R$ 129.90`, `129.9` ou `1e2` violam o contrato.

### Moeda e câmbio

Código ISO 4217 em maiúsculas. Valores aceitos: `BRL` e `USD`. Valores em USD são convertidos para BRL na gold com a PTAX de venda do fechamento do dia útil anterior à data de referência da linha, conforme [fx-ptax.md](fx-ptax.md). Os valores de origem nunca são alterados.

- Dia sem cotação numa resposta bem-sucedida da API é dia não útil. Falha da API gera incidente e a conversão fica **pendente**, sem recuar para uma taxa mais velha.
- A falta de câmbio é um estado da gold (`fx_pending`), não motivo de quarentena do pedido nem do pagamento. Linhas em `fx_pending` ficam fora dos totais em BRL e aparecem contadas à parte, até a cotação existir.
- Os códigos de erro do câmbio são `FX_*`, definidos em [fx-ptax.md](fx-ptax.md).

**Arredondamento.** A conversão é feita **por linha** (cada cobrança, cada estorno, cada pedido), com `ROUND_HALF_EVEN` para 2 casas, e só depois as linhas são agregadas. Nunca se converte um total.

**Diferença cambial.** Uma cobrança e o seu estorno em USD podem cair em dias locais diferentes e usar PTAX diferentes. Um pedido estornado por inteiro não zera em BRL: o resíduo é a diferença cambial. Exemplo: cobrança de 100.00 USD a 5,20 dá 520.00 BRL; estorno de 100.00 USD a 5,15 dá 515.00 BRL; o resíduo é 5.00 BRL. A gold não esconde esse valor: ele permanece na receita líquida do dia (que é a soma das linhas convertidas) e é exposto por pedido numa coluna própria de diferença cambial, para que ninguém o confunda com venda.

### Regiões

`region_uf` é a sigla de uma das 27 unidades federativas (`AC` a `TO`), em maiúsculas. Não há endereço, CEP nem município. A região usada nas perguntas de entrega vem de `shipments.region_uf`, que é obrigatório.

### Identificadores

| Campo | Padrão | Exemplo |
|---|---|---|
| `order_id` | `^ORD-[0-9]{10}$` | `ORD-0000004821` |
| `customer_id` | `^CUS-[0-9a-f]{12}$` | `CUS-3fa91c07b2de` |
| `payment_attempt_id` | `^PAY-[0-9]{12}$` | `PAY-000000007310` |
| `shipment_id` | `^SHP-[0-9]{10}$` | `SHP-0000004821` |
| `shipment_event_id` | `^SHE-[0-9]{12}$` | `SHE-000000019055` |
| `sku` | `^SKU-[0-9]{5}$` | `SKU-00412` |

### Versão do registro e correção

Os três contratos usam o mesmo mecanismo. Cada registro tem uma chave natural e um inteiro `record_version` (começa em 1). Uma **correção** é uma nova linha com a **mesma chave natural e `record_version` maior**. A versão vigente é a de maior `record_version`. Lacunas são permitidas (a versão 2 pode chegar antes da 1, ou a 1 nunca chegar). A chave de deduplicação é sempre `(chave natural, record_version)`.

- **Conteúdo idêntico** compara todos os campos da fonte, inclusive `emitted_at`, e ignora as colunas de linhagem. Uma linha reenviada mantém o `emitted_at` original, mesmo quando sai em arquivo de janela posterior.
- **Duplicata exata:** mesma chave, mesma versão e conteúdo idêntico. Mantém-se uma cópia (a vigente, definida abaixo). As outras são contadas e registradas na quarentena de auditoria com o código `*_DUPLICATE_EXACT`. Isso não é erro de dado.
- **Conflito de chave:** mesma chave, mesma versão e conteúdo diferente. A cópia vigente é a de **menor `(emitted_at, _source_file, _source_row_number)`**, comparado nessa ordem, **independentemente da ordem de chegada**. As demais vão para a quarentena com `*_KEY_CONFLICT`.
- **Cópia anterior que chega depois.** Se uma cópia com tupla menor chega depois de a cópia atualmente aceita já ter sido carregada, o resultado é um **reprocessamento pela versão vigente**: a nova cópia passa a ser a vigente, a antes aceita é movida para a quarentena como `*_KEY_CONFLICT`, e as tabelas dependentes são recalculadas. Não é uma quarentena tardia de um registro bom: o estado final depende só do conjunto de cópias, nunca da ordem em que elas chegaram.

### Colunas técnicas de linhagem

A ingestão e a bronze acrescentam estas colunas a cada registro. Elas não existem nos arquivos de origem, e um arquivo que as traga é inválido.

| Coluna | Tipo | Conteúdo |
|---|---|---|
| `_source_file` | string | Caminho relativo do arquivo no Volume, como entregue |
| `_source_file_sha256` | string | SHA-256 do arquivo em hexadecimal minúsculo, calculado pela ingestão |
| `_ingested_at` | timestamp (UTC) | Instante da carga |
| `_ingestion_run_id` | string | Identificador da execução, o mesmo dos logs |
| `_source_row_number` | int | Posição do registro dentro do arquivo, começando em 1 (no CSV, sem contar o cabeçalho) |

`_source_file_sha256` e `_source_file` identificam o arquivo; carregar o mesmo checksum de novo não produz linhas novas (idempotência). O checksum, o instante da carga e o identificador da execução vêm do recibo de ingestão ([ADR 0006](../adr/0006-ingestion-receipts.md)).

### Arquivos e completude

- Todo arquivo de dados é acompanhado de um **manifesto** `<nome-do-arquivo>.manifest.json`, escrito pela fonte depois do arquivo de dados:

```json
{"file_name": "orders_20260314T120000Z.jsonl.gz", "row_count": 14, "sha256": "<hex>", "window_start": "2026-03-14T12:00:00Z", "window_end": "2026-03-14T13:00:00Z", "generated_at": "2026-03-14T13:05:11Z"}
```

- Arquivo sem manifesto ainda não está completo e não é carregado; passado o prazo de atraso de cada fonte, vira o incidente de arquivo ausente.
- A ingestão verifica `sha256` e `row_count` do manifesto. Divergência: arquivo inteiro para a quarentena com `FILE_CHECKSUM_MISMATCH` ou `FILE_ROW_COUNT_MISMATCH`.
- O manifesto não é um dado de negócio e não entra na bronze.
- Encoding sempre UTF-8, sem BOM, fim de linha `\n`.

**Caminhos.** O nome do arquivo é validado pelo padrão do contrato da fonte (`FILE_NAME_INVALID`) **antes de qualquer leitura ou gravação**. O caminho de destino nunca é montado a partir do manifesto (`file_name` do manifesto só é comparado com o nome real). São rejeitados: `..`, caminho absoluto, a barra invertida `\` e link simbólico.

### Colunas ausentes

A regra vale para pedidos e entregas (JSON). No CSV de pagamentos o cabeçalho define as colunas, então coluna ausente ou renomeada é sempre erro de arquivo.

- Campo ausente em **todas** as linhas do arquivo: erro de arquivo, `FILE_MISSING_REQUIRED_COLUMN`. Isso cobre coluna renomeada ou removida.
- Campo ausente em **algumas** linhas: erro de linha, `*_INVALID_TYPE`.
- Campo aninhado (por exemplo `items[].quantity`): vale a mesma regra, avaliada sobre todos os elementos de todas as linhas. Ausente em todos os elementos do arquivo é erro de arquivo; ausente em alguns é erro da linha que o contém. Uma lista `items` vazia não conta como ausência do campo aninhado; ela é `ORD_INVALID_ITEMS`.

### Conteúdo não confiável

`raw_payload`, a coluna de dados resgatados, **nomes de coluna**, nomes de arquivo e o `file_name` do manifesto vêm da fonte e são conteúdo não confiável. Podem trazer instruções disfarçadas, dado pessoal ou lixo. Regras:

- Esse conteúdo **nunca vai literalmente a um LLM**, nem ao diagnóstico automatizado, nem em log, mensagem de incidente ou texto de issue.
- A evidência enviada é um **resumo estruturado**: código de quarentena, nome do campo, tipo e tamanho observados.
- O nome de uma coluna só entra na evidência se casar com `^[a-z][a-z0-9_]{0,63}$`. Caso contrário vira `<invalid_column:sha256[:8]>` (os 8 primeiros caracteres hexadecimais do SHA-256 do nome).
- `reason_detail` é montado só com códigos e nomes validados. **Nunca com valores** do registro.

### Quarentena

Registro inválido nunca é descartado. Vai para uma tabela de quarentena por fonte com: `quarantine_reason` (código estável), `reason_detail` (texto curto montado conforme a seção anterior), `raw_payload` (linha original como texto, não confiável), as colunas de linhagem e `quarantined_at`. Um registro recebe o **primeiro** código que dispara na ordem em que aparecem em cada contrato; os demais códigos disparados vão em `reason_detail`.

Códigos de arquivo, comuns às três fontes. Eles quarentenam o **arquivo inteiro** e abrem incidente:

| Código | Regra que dispara |
|---|---|
| `FILE_UNREADABLE` | Gzip inválido, truncado, ou conteúdo que não é UTF-8, JSON ou CSV legível |
| `FILE_CHECKSUM_MISMATCH` | SHA-256 calculado difere do manifesto |
| `FILE_ROW_COUNT_MISMATCH` | Quantidade de registros lidos difere de `row_count` |
| `FILE_MISSING_REQUIRED_COLUMN` | Campo obrigatório ausente em todas as linhas (JSON) ou no cabeçalho (CSV); inclui coluna renomeada |
| `FILE_NAME_INVALID` | Nome ou caminho fora do padrão, caminho inseguro (ver Caminhos), ou janela do nome diferente de `window_start` do manifesto |
| `FILE_EMPTY_UNEXPECTED` | Arquivo com zero registros em janela em que a fonte sempre tem registros (ver cada contrato) |
| `FILE_CONTENT_CONFLICT` | Arquivo com o mesmo nome de um já carregado e checksum diferente. O primeiro carregado permanece; correção de dado chega como `record_version` maior, nunca como arquivo reescrito |

`FILE_MISSING_REQUIRED_COLUMN` é avaliado nas transformações, entre a bronze e a silver, porque depende do schema. Os demais códigos `FILE_*` são avaliados pela ingestão, antes da bronze.

Campos desconhecidos (colunas a mais) não quarentenam o registro: a bronze os guarda em coluna de dados resgatados, a execução registra o aviso `FILE_UNEXPECTED_COLUMN` e o valor **não é propagado** para a silver, para logs nem para o LLM.

## Receita e conciliação

### Duas métricas, dois nomes

**Receita líquida** tem uma só definição, aqui. Os contratos de cada fonte apontam para esta seção e não a redefinem.

> Receita líquida do dia = soma das cobranças (`transaction_type = charge`) com `status = approved` menos a soma dos estornos (`refund`) com `status = approved`, na versão vigente de cada linha, agrupadas pelo dia local (`America/Sao_Paulo`) de `event_time`, em BRL (USD convertido por linha, conforme Moeda e câmbio).

Cada linha cai no dia do seu próprio `event_time`: um estorno de março reduz a receita do dia do estorno, e não a do dia da cobrança. Linhas em `fx_pending` ficam fora do total e são contadas à parte.

**Receita bruta pedida** é outra métrica, com outro nome: soma de `gross_amount` dos pedidos não cancelados (versão vigente), agrupada pelo dia local de `order_created_at`, em BRL. Ela mede o que foi pedido, não o que foi pago. As duas não devem ser comparadas como se fossem a mesma coisa.

`gross_amount` **inclui o frete e desconta o desconto**: soma de `quantity * unit_price` dos itens, mais `shipping_amount`, menos `discount_amount`. Como a cobrança é do valor total do pedido, o frete entra também na receita líquida.

### Relações

```text
orders.order_id  1 ──── 0..n  payments.order_id
orders.order_id  1 ──── 0..1  shipments.order_id   (um envio por pedido)
shipments.shipment_id 1 ──── 1..n shipments.shipment_event_id
```

- Pedidos e pagamentos se ligam por `order_id`. Estornos apontam para a cobrança por `original_payment_attempt_id`.
- Pedidos e entregas se ligam por `order_id`; o envio é identificado por `shipment_id`. Pedido e envio têm relação 1:1 neste projeto; envio parcial está fora do escopo.
- A ligação é feita na gold, não na silver, porque as fontes chegam em ordens e atrasos diferentes. Um pagamento sem pedido, ou um pedido sem pagamento, **não é erro de registro**: é resultado de conciliação, e só vira divergência depois do prazo de tolerância (`reconciliation_grace_hours`, 48 h contadas de `order_created_at`).
- **Por que 48 h bastam:** a cobrança aprovada ocorre até 1 h depois do pedido, é emitida até 20 h depois de ocorrer, e o arquivo diário sai até 26 h depois da emissão. O pior caso é 47 h.

### Estados de conciliação

A conciliação compara a soma das **cobranças aprovadas** (versão vigente, mesma moeda) com `gross_amount`. Os **estornos aprovados entram à parte**, em coluna própria, e não alteram a comparação. Cada pedido recebe o primeiro estado que se aplica, nesta ordem:

| Estado | Condição |
|---|---|
| `cancelled_delivered` | Pedido cancelado (versão vigente) e envio com evento `delivered` |
| `cancelled_with_payment` | Pedido cancelado e há cobrança aprovada **não estornada por inteiro** (estornos aprovados menores que as cobranças aprovadas) |
| `refunded` | Há cobrança aprovada e os estornos aprovados somam o mesmo valor, na mesma moeda (estorno total), esteja o pedido cancelado ou não |
| `currency_mismatch` | A moeda da cobrança aprovada difere da moeda do pedido |
| `amount_mismatch` | A soma das cobranças aprovadas difere de `gross_amount` |
| `unpaid` | Nenhuma cobrança aprovada depois da tolerância (pedido não cancelado) |
| `pending_reconciliation` | Nenhuma cobrança aprovada, ainda dentro da tolerância |
| `matched` | A soma das cobranças aprovadas é igual a `gross_amount` na mesma moeda |

- **Cancelado e reembolsado:** é `refunded`, não `cancelled_with_payment`, porque o dinheiro já voltou. Fica em `cancelled_with_payment` só enquanto o estorno estiver ausente ou parcial. Se além disso houve `delivered`, o estado é `cancelled_delivered`.
- Pedido cancelado sem cobrança aprovada não gera divergência e não entra nesses estados.
- Estorno parcial de pedido não cancelado mantém `matched`; o valor estornado aparece na coluna própria.
- `payment_without_order` é um estado do **pagamento** (a `order_id` não existe em pedidos), não do pedido.

## Cobertura dos cenários de falha

O contrato é o que torna cada violação detectável. A causa verdadeira de cada cenário é registrada separadamente, fora desta documentação; a tabela só indica por onde cada categoria de violação aparece.

| Categoria de falha | Como aparece |
|---|---|
| Coluna renomeada ou removida | `FILE_MISSING_REQUIRED_COLUMN` (todas as linhas) ou `*_INVALID_TYPE` (algumas linhas) |
| Tipo ou formato alterado | `*_INVALID_AMOUNT_FORMAT`, `*_INVALID_TIMESTAMP`, `*_INVALID_TYPE` |
| Arquivo ausente, atrasado ou corrompido | verificação de frescor, `FILE_UNREADABLE`, `FILE_CHECKSUM_MISMATCH`, `FILE_ROW_COUNT_MISMATCH` |
| Duplicidade ou violação de chave | `*_DUPLICATE_EXACT`, `*_KEY_CONFLICT` |
| Erro de lógica na transformação | não há quarentena: aparece em testes de reconciliação e em regras da gold |
| Violação de regra de qualidade | `ORD_AMOUNT_MISMATCH` na quarentena e, para regras entre linhas, testes de qualidade sobre a versão vigente (ver cada contrato) |

## Decisões em aberto

1. **Prazo de atraso por fonte** (quando "atrasado" vira incidente de arquivo ausente). Valor inicial: 2 h para pedidos e entregas, 12 h para pagamentos. Confirmar com o agendamento real dos jobs.
2. **Envio parcial.** Fora do escopo; se for incluído depois, a relação pedido-envio passa a 1:n e `shipments.md` muda.
