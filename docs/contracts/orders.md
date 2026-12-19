# Contrato: pedidos (`orders`)

Convenções comuns (tempo, dinheiro, versão, linhagem, quarentena) estão em [README.md](README.md).

## 1. Resumo

| Item | Valor |
|---|---|
| Sistema de origem | `loja-web` (fictício) |
| Formato | JSON Lines (um pedido por linha), gzip |
| Frequência | 1 arquivo por hora |
| Volume com 10 mil pedidos | ver "Volumes de referência" no [README](README.md): cerca de 10 mil pedidos distintos em 30 dias, 3% de correções (2% cancelamentos e 1% ajustes de desconto), 1% de duplicatas; 720 arquivos de dados, média de 14 linhas por arquivo |

Um pedido tem de 1 a 20 itens, em média 2,3.

## 2. Entrega

- Caminho: `orders/dt=YYYY-MM-DD/hour=HH/orders_YYYYMMDDTHHMMSSZ.jsonl.gz`. Data e hora em UTC, referentes ao início da janela de uma hora. Exemplo: `orders/dt=2026-03-14/hour=15/orders_20260314T150000Z.jsonl.gz` (arquivo de 15:00Z, que é 12:00 em -03:00).
- Manifesto ao lado: mesmo nome com `.manifest.json` no fim.
- Compressão gzip, UTF-8, `\n` entre registros, sem linha em branco.
- Completo = manifesto presente, `sha256` e `row_count` conferem.
- Uma janela sem pedidos gera arquivo vazio com manifesto de `row_count` 0. `FILE_EMPTY_UNEXPECTED` dispara quando o arquivo está vazio entre 08:00 e 23:59 em `-03:00` de um dia em que a fonte teve pedidos em outras janelas.

A janela, em UTC, contém os pedidos com `emitted_at` dentro dela. Um pedido criado às 11:50 em -03:00 e emitido às 12:10 em -03:00 (15:10Z) está no arquivo de 15:00Z (12:00 em -03:00).

## 3. Schema

Campos do registro. `items` é uma lista; seus campos são descritos como `items[].campo`.

| Campo | Tipo lógico | Nulo | Regra de validação | Exemplo |
|---|---|---|---|---|
| `order_id` | string | não | `^ORD-[0-9]{10}$` | `ORD-0000004821` |
| `record_version` | inteiro | não | maior ou igual a 1 | `1` |
| `order_status` | string | não | `placed` ou `cancelled` | `placed` |
| `customer_id` | string | não | `^CUS-[0-9a-f]{12}$` | `CUS-3fa91c07b2de` |
| `region_uf` | string | não | UF válida em maiúsculas | `SP` |
| `order_created_at` | instante | não | ISO-8601 com offset; menor ou igual a `emitted_at` | `2026-03-14T11:50:12-03:00` |
| `emitted_at` | instante | não | ISO-8601 com offset | `2026-03-14T12:10:03-03:00` |
| `currency` | string | não | `BRL` ou `USD` | `BRL` |
| `shipping_amount` | decimal(2) | não | formato de dinheiro, maior ou igual a 0 | `19.90` |
| `discount_amount` | decimal(2) | não | formato de dinheiro, maior ou igual a 0 | `10.00` |
| `gross_amount` | decimal(2) | não | formato de dinheiro, maior que 0; igual a soma de `quantity * unit_price` dos itens, mais `shipping_amount`, menos `discount_amount` | `239.90` |
| `items` | lista | não | de 1 a 20 elementos | ver abaixo |
| `items[].line_number` | inteiro | não | de 1 a N, sem repetição dentro do pedido | `1` |
| `items[].sku` | string | não | `^SKU-[0-9]{5}$` | `SKU-00412` |
| `items[].quantity` | inteiro | não | de 1 a 99; tipo inteiro JSON, nunca string | `2` |
| `items[].unit_price` | decimal(2) | não | formato de dinheiro, maior que 0 | `115.00` |

Notas:

- `gross_amount` é o valor cobrado do cliente, na moeda `currency`. **Inclui o frete e desconta o desconto.** Não é receita líquida; as definições de receita estão no [README](README.md).
- No exemplo completo, 2 x 115.00 = 230.00, mais 19.90 de frete, menos 10.00 de desconto, dá 239.90.
- `order_status = cancelled` só aparece como correção (`record_version` maior que 1) de um pedido `placed`.
- Os instantes e valores em string usam as convenções do README.

Exemplo de linha (formatada em várias linhas só para leitura; no arquivo é uma linha):

```json
{
  "order_id": "ORD-0000004821",
  "record_version": 1,
  "order_status": "placed",
  "customer_id": "CUS-3fa91c07b2de",
  "region_uf": "SP",
  "order_created_at": "2026-03-14T11:50:12-03:00",
  "emitted_at": "2026-03-14T12:10:03-03:00",
  "currency": "BRL",
  "shipping_amount": "19.90",
  "discount_amount": "10.00",
  "gross_amount": "239.90",
  "items": [
    {"line_number": 1, "sku": "SKU-00412", "quantity": 2, "unit_price": "115.00"}
  ]
}
```

## 4. Chaves

| Tipo | Chave |
|---|---|
| Chave natural | `order_id` |
| Chave primária da tabela silver (histórico) | `(order_id, record_version)` |
| Chave de deduplicação | `(order_id, record_version)` |
| Versão vigente | maior `record_version` por `order_id`. Entre cópias da mesma versão, vale a de menor `(emitted_at, _source_file, _source_row_number)` (ver README) |
| Chave estrangeira | `customer_id` não aponta para outra fonte; é só um pseudônimo. `order_id` é referenciado por `payments.order_id` e `shipments.order_id` |

## 5. Semântica temporal

| Campo | Papel | Offset |
|---|---|---|
| `order_created_at` | horário do evento (cliente fechou o pedido) | `-03:00` |
| `emitted_at` | horário de emissão (linha gerada pelo sistema) | `-03:00` |

O dia do pedido para a gold é a data de `order_created_at` em `America/Sao_Paulo`. A conversão usa a PTAX de venda do fechamento do dia útil anterior a essa data (ver [fx-ptax.md](fx-ptax.md)).

## 6. Comportamentos simulados

- **Atraso:** cerca de 5% dos pedidos têm `emitted_at` de 1 a 6 horas depois de `order_created_at`. Por isso um pedido pode aparecer em arquivo posterior ao da hora em que foi criado, e a partição de ingestão difere da data do evento.
- **Duplicidade:** cerca de 1% das linhas é reenviada, idêntica, no mesmo arquivo ou em outro posterior (reprocessamento da origem). Também há reenvio do arquivo inteiro com o mesmo nome e conteúdo.
- **Correção posterior:** cerca de 3% dos pedidos recebem nova linha com o mesmo `order_id` e `record_version` maior: cancelamento (`order_status = cancelled`), ou ajuste de `discount_amount` com `gross_amount` recalculado. A correção repete o registro completo, não só os campos mudados. Chega em arquivo posterior ao original.
- **Sazonalidade:** volume maior em dias úteis, picos às 12h e entre 19h e 22h (`-03:00`), e um pico sazonal de 3 a 4 vezes o volume normal em um período configurado (parecido com uma data promocional). Cerca de 8% dos pedidos são em USD.

## 7. Motivos de quarentena

Além dos códigos `FILE_*` do README. Avaliados nesta ordem; vale o primeiro que dispara.

| Código | Regra que dispara |
|---|---|
| `ORD_INVALID_TYPE` | Campo com tipo JSON errado (por exemplo `quantity` string, `items` que não é lista), campo obrigatório nulo, ou campo (inclusive aninhado, como `items[].quantity`) ausente em algumas linhas. Ausente em todas as linhas é `FILE_MISSING_REQUIRED_COLUMN` (ver README) |
| `ORD_INVALID_ID` | `order_id`, `customer_id` ou `sku` fora do padrão |
| `ORD_INVALID_TIMESTAMP` | `order_created_at` ou `emitted_at` sem offset, ilegível ou com `order_created_at` posterior a `emitted_at` |
| `ORD_INVALID_AMOUNT_FORMAT` | Algum campo de dinheiro fora de `^-?[0-9]{1,16}\.[0-9]{2}$` |
| `ORD_INVALID_CURRENCY` | `currency` diferente de `BRL` e `USD` |
| `ORD_INVALID_REGION` | `region_uf` fora das 27 UFs |
| `ORD_INVALID_STATUS` | `order_status` fora de `placed` e `cancelled`, ou `cancelled` com `record_version` igual a 1 |
| `ORD_INVALID_ITEMS` | `items` vazio, mais de 20, `line_number` repetido ou fora de sequência, `quantity` fora de 1 a 99, `unit_price` menor ou igual a 0 |
| `ORD_NON_POSITIVE_AMOUNT` | `gross_amount` menor ou igual a 0, ou `shipping_amount` ou `discount_amount` menor que 0 |
| `ORD_AMOUNT_MISMATCH` | `gross_amount` diferente de soma(`quantity * unit_price`) + `shipping_amount` - `discount_amount` |
| `ORD_DUPLICATE_EXACT` | Mesmo `(order_id, record_version)` com conteúdo idêntico ao da cópia vigente (registrado só para contagem; ver README) |
| `ORD_KEY_CONFLICT` | Mesmo `(order_id, record_version)` com conteúdo diferente do da cópia vigente, a de menor `(emitted_at, _source_file, _source_row_number)`, independentemente da ordem de chegada (ver README) |

## 8. Privacidade

O cliente aparece só como `customer_id`, um pseudônimo de 12 dígitos hexadecimais gerado a partir de um contador e da semente do gerador. Ele não é derivado de nenhum documento, e-mail ou nome, e não existe tabela que o leve de volta a uma pessoa. O contrato não tem campos de nome, documento (CPF, CNPJ), e-mail, telefone, endereço, CEP nem texto livre. O local de entrega é só `region_uf`.

A lista fechada de campos e o padrão rígido de `customer_id` fazem com que um campo extra seja **detectado** (aviso `FILE_UNEXPECTED_COLUMN`); eles não impedem que o valor seja guardado na coluna de dados resgatados da bronze. Esse valor **não é propagado**: não vai para a silver, para logs, para `reason_detail` nem para o LLM. O repositório é público e o conteúdo da evidência é enviado a um provedor de LLM na camada gratuita, que pode usá-lo para melhorar produtos; por isso `raw_payload`, a coluna resgatada e nomes de coluna ou de arquivo são conteúdo não confiável e nunca seguem literalmente (ver README).

## 9. Perguntas da gold que dependem desta fonte

- **Qual foi a receita líquida do dia?** A definição única está no [README](README.md) e usa só pagamentos ([payments.md](payments.md)). Os pedidos dão outra métrica, a **receita bruta pedida**: `gross_amount` da versão vigente dos pedidos não cancelados, pelo dia de `order_created_at`, convertido de USD por linha.
- **Pedidos e pagamentos batem?** `gross_amount`, `currency` e `order_status` da versão vigente comparados com as cobranças aprovadas; estados no README.
- **Quais regiões têm mais entregas atrasadas?** A região vem de `shipments.region_uf` (obrigatório); ver [shipments.md](shipments.md).
