# Contrato: pagamentos (`payments`)

Convenções comuns (tempo, dinheiro, versão, linhagem, quarentena) estão em [README.md](README.md).

## 1. Resumo

| Item | Valor |
|---|---|
| Sistema de origem | `gateway-pagamentos` (fictício) |
| Formato | CSV com cabeçalho, gzip |
| Frequência | 1 arquivo por dia |
| Volume com 10 mil pedidos | ver "Volumes de referência" no [README](README.md): cerca de 11,7 mil linhas em 30 dias (9,9 mil cobranças aprovadas, 1,35 mil recusadas, 400 estornos); cerca de 1% dos pedidos fica sem cobrança aprovada. 30 arquivos de dados, cerca de 400 linhas por arquivo |

Cada linha é uma **tentativa de movimentação de dinheiro**: uma cobrança (`charge`) ou um estorno (`refund`). Aprovação e recusa são o resultado (`status`) da tentativa.

## 2. Entrega

- Caminho: `payments/dt=YYYY-MM-DD/payments_YYYYMMDD.csv.gz`. A data é UTC e é o dia da janela de emissão (`emitted_at` de 00:00:00Z a 23:59:59Z). Exemplo: `payments/dt=2026-03-14/payments_20260314.csv.gz`.
- Manifesto ao lado, com `.manifest.json` no fim do nome.
- CSV conforme RFC 4180: separador vírgula, aspas duplas quando necessário, primeira linha é o cabeçalho com os nomes exatos abaixo, na ordem da tabela, `\n` entre linhas, UTF-8 sem BOM.
- Célula vazia é nulo. Não existe a string `NULL`.
- Completo = manifesto presente, `sha256` e `row_count` conferem (`row_count` não conta o cabeçalho).
- O arquivo do dia é publicado depois das 02:00Z do dia seguinte. `FILE_EMPTY_UNEXPECTED` dispara para arquivo com 0 linhas, pois o gateway tem movimento todos os dias.

## 3. Schema

| Campo | Tipo lógico | Nulo | Regra de validação | Exemplo |
|---|---|---|---|---|
| `payment_attempt_id` | string | não | `^PAY-[0-9]{12}$` | `PAY-000000007310` |
| `record_version` | inteiro | não | maior ou igual a 1 | `1` |
| `order_id` | string | não | `^ORD-[0-9]{10}$` | `ORD-0000004821` |
| `transaction_type` | string | não | `charge` ou `refund` | `charge` |
| `status` | string | não | `approved` ou `declined` | `approved` |
| `amount` | decimal(2) | não | formato de dinheiro, maior que 0 | `239.90` |
| `currency` | string | não | `BRL` ou `USD` | `BRL` |
| `payment_method` | string | não | `credit_card`, `debit_card`, `pix` ou `boleto` | `pix` |
| `decline_reason` | string | condicional | obrigatório se `status = declined`; nulo caso contrário. Valores: `insufficient_funds`, `card_expired`, `suspected_fraud`, `issuer_unavailable`, `invalid_card_data`, `limit_exceeded` | vazio |
| `original_payment_attempt_id` | string | condicional | obrigatório se `transaction_type = refund`; nulo se `charge`. Padrão `^PAY-[0-9]{12}$` | vazio |
| `event_time` | instante | não | ISO-8601 com offset; menor ou igual a `emitted_at` | `2026-03-14T12:31:09Z` |
| `emitted_at` | instante | não | ISO-8601 com offset | `2026-03-14T12:31:10Z` |

Regras de coerência entre campos:

- Estorno só pode ter `status = approved` (uma recusa de estorno não existe neste modelo).
- `decline_reason` nunca aparece em linha aprovada.
- `currency` de um estorno é a de sua cobrança original, e `amount` do estorno é menor ou igual ao da cobrança original. Essas duas regras cruzam linhas e por isso são testes de qualidade da conciliação (gold) sobre a versão vigente, não quarentena. O mesmo vale para a regra de que `original_payment_attempt_id` aponta para uma cobrança aprovada.

Exemplo de linhas:

```csv
payment_attempt_id,record_version,order_id,transaction_type,status,amount,currency,payment_method,decline_reason,original_payment_attempt_id,event_time,emitted_at
PAY-000000007309,1,ORD-0000004821,charge,declined,239.90,BRL,credit_card,insufficient_funds,,2026-03-14T12:29:40Z,2026-03-14T12:29:41Z
PAY-000000007310,1,ORD-0000004821,charge,approved,239.90,BRL,pix,,,2026-03-14T12:31:09Z,2026-03-14T12:31:10Z
PAY-000000009002,1,ORD-0000004821,refund,approved,239.90,BRL,pix,,PAY-000000007310,2026-03-16T15:02:44Z,2026-03-16T15:02:45Z
```

## 4. Chaves

| Tipo | Chave |
|---|---|
| Chave natural | `payment_attempt_id` (vale para cobranças e estornos) |
| Chave primária da tabela silver (histórico) | `(payment_attempt_id, record_version)` |
| Chave de deduplicação | `(payment_attempt_id, record_version)` |
| Versão vigente | maior `record_version` por `payment_attempt_id`. Entre cópias da mesma versão, vale a de menor `(emitted_at, _source_file, _source_row_number)` (ver README) |
| Chaves estrangeiras | `order_id` referencia `orders.order_id`; `original_payment_attempt_id` referencia `payment_attempt_id` de uma cobrança aprovada da mesma fonte |

Chave de conciliação com pedidos: `order_id`. Os pagamentos de um pedido são todas as linhas com esse `order_id`.

## 5. Semântica temporal

| Campo | Papel | Offset |
|---|---|---|
| `event_time` | horário do evento (quando o gateway decidiu aprovar ou recusar, ou quando o estorno foi efetivado) | `Z` |
| `emitted_at` | horário de emissão (linha gerada para o arquivo) | `Z` |

O dia da receita é a data de `event_time` convertida para `America/Sao_Paulo`. Um pagamento às 02:30Z pertence ao dia civil anterior em São Paulo (3 horas antes). O dia de UTC e o dia local são diferentes e o contrato usa o local.

## 6. Comportamentos simulados

- **Atraso:** cerca de 4% das linhas têm `emitted_at` de 1 a 20 horas depois de `event_time` e por isso aparecem em arquivo diário posterior. A cobrança aprovada ocorre até 1 hora depois do pedido, para que tudo caiba na tolerância de conciliação (ver README). Um pagamento pode chegar antes do pedido correspondente: o contrato não impede isso.
- **Duplicidade:** cerca de 1,5% das linhas é reenviada idêntica, no mesmo arquivo ou em arquivo posterior.
- **Correção posterior:** cerca de 2% das linhas recebem nova linha com o mesmo `payment_attempt_id` e `record_version` maior, repetindo todos os campos. Casos típicos: `payment_method` corrigido, ou `status` de `approved` para `declined` por fraude detectada depois. A versão vigente prevalece.
- **Sazonalidade:** acompanha o volume de pedidos (dias úteis, picos de horário, pico sazonal). A taxa de recusa sobe 3 a 5 pontos percentuais nos picos. `suspected_fraud` e `issuer_unavailable` aumentam nesses picos.

## 7. Motivos de quarentena

Além dos códigos `FILE_*` do README. Avaliados nesta ordem; vale o primeiro que dispara.

| Código | Regra que dispara |
|---|---|
| `PAY_INVALID_COLUMN_COUNT` | Linha com número de colunas diferente do cabeçalho |
| `PAY_INVALID_ID` | `payment_attempt_id`, `order_id` ou `original_payment_attempt_id` (quando preenchido) fora do padrão |
| `PAY_INVALID_TYPE` | `record_version` não inteiro ou campo obrigatório vazio |
| `PAY_INVALID_TIMESTAMP` | `event_time` ou `emitted_at` sem offset, ilegível, ou `event_time` posterior a `emitted_at` |
| `PAY_INVALID_AMOUNT_FORMAT` | `amount` fora de `^-?[0-9]{1,16}\.[0-9]{2}$` (por exemplo `239,90`, `R$ 239.90`, `239.9`) |
| `PAY_NON_POSITIVE_AMOUNT` | `amount` menor ou igual a 0 |
| `PAY_INVALID_CURRENCY` | `currency` diferente de `BRL` e `USD` |
| `PAY_INVALID_TRANSACTION_TYPE` | `transaction_type` fora de `charge` e `refund` |
| `PAY_INVALID_STATUS` | `status` fora de `approved` e `declined`, ou estorno com `status = declined` |
| `PAY_INVALID_METHOD` | `payment_method` fora da lista |
| `PAY_INVALID_DECLINE_REASON` | `declined` sem `decline_reason`, `decline_reason` fora da lista, ou `decline_reason` preenchido em linha aprovada |
| `PAY_MISSING_REFUND_REFERENCE` | `refund` sem `original_payment_attempt_id`, ou `charge` com ele preenchido |
| `PAY_DUPLICATE_EXACT` | Mesmo `(payment_attempt_id, record_version)` com conteúdo idêntico ao da cópia vigente (registrado só para contagem; ver README) |
| `PAY_KEY_CONFLICT` | Mesmo `(payment_attempt_id, record_version)` com conteúdo diferente do da cópia vigente, a de menor `(emitted_at, _source_file, _source_row_number)`, independentemente da ordem de chegada (ver README) |

Quarentena não cobre: pagamento sem pedido, soma divergente do pedido e estorno maior que a cobrança. Esses casos são resultados de conciliação ou testes de qualidade na gold (ver README). Coluna ausente ou renomeada no cabeçalho é `FILE_MISSING_REQUIRED_COLUMN`.

## 8. Privacidade

O pagamento só referencia o pedido por `order_id`; não há campo de cliente, portador do cartão, número de cartão, últimos dígitos, chave Pix, código de barras de boleto nem texto livre. `payment_method` é apenas o tipo. Como no pedido, o repositório é público e o conteúdo da evidência pode ser enviado a um provedor de LLM. A lista fechada de colunas faz com que uma coluna extra seja **detectada** (aviso `FILE_UNEXPECTED_COLUMN`); ela não impede que o valor seja guardado na coluna de dados resgatados da bronze. O valor **não é propagado**: não vai para a silver, logs, `reason_detail` nem LLM. `raw_payload`, nomes de coluna e nomes de arquivo são conteúdo não confiável (ver README).

## 9. Perguntas da gold que dependem desta fonte

- **Qual foi a receita líquida do dia?** Definição única no [README](README.md): cobranças aprovadas menos estornos aprovados, versão vigente, pelo dia local de `event_time`, em BRL. Esta fonte fornece todas as linhas dessa conta; a conversão de USD usa `currency` da linha e [fx-ptax.md](fx-ptax.md).
- **Quantos pagamentos são recusados, e por qual motivo?** Contagem de `charge` com `status = declined` por `decline_reason`, na versão vigente. Taxa de recusa = recusadas dividido por todas as tentativas de cobrança.
- **Pedidos e pagamentos batem?** Por `order_id`: cobranças aprovadas contra `gross_amount` de [orders.md](orders.md), na mesma moeda; estornos aprovados à parte. Estados no README.
