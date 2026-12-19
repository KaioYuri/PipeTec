# Contrato: entregas (`shipments`)

Convenções comuns (tempo, dinheiro, versão, linhagem, quarentena) estão em [README.md](README.md).

## 1. Resumo

| Item | Valor |
|---|---|
| Sistema de origem | `logistica-rastreio` (fictício) |
| Formato | JSON Lines (um evento por linha), gzip |
| Frequência | 1 arquivo por hora, com eventos de rastreio |
| Volume com 10 mil pedidos | ver "Volumes de referência" no [README](README.md): cerca de 9,8 mil envios (pedidos cancelados antes da postagem e pedidos nunca pagos não têm envio) e cerca de 33 mil eventos em 30 dias, com 720 arquivos de dados e média de 46 linhas por arquivo |

Cada linha é um **evento de rastreio** de um envio. O ciclo normal é `posted`, depois um ou mais `in_transit`, depois `delivered`. `delayed` pode aparecer entre eles.

## 2. Entrega

- Caminho: `shipments/dt=YYYY-MM-DD/hour=HH/shipments_YYYYMMDDTHHMMSSZ.jsonl.gz`. Data e hora em UTC do início da janela de emissão. Exemplo: `shipments/dt=2026-03-14/hour=15/shipments_20260314T150000Z.jsonl.gz`.
- Manifesto ao lado, com `.manifest.json` no fim do nome.
- gzip, UTF-8, `\n` entre registros.
- Completo = manifesto presente, `sha256` e `row_count` conferem.
- `FILE_EMPTY_UNEXPECTED` dispara para arquivo vazio entre 08:00 e 23:59 em `-03:00` em dia em que a fonte teve eventos em outras janelas.

## 3. Schema

| Campo | Tipo lógico | Nulo | Regra de validação | Exemplo |
|---|---|---|---|---|
| `shipment_event_id` | string | não | `^SHE-[0-9]{12}$` | `SHE-000000019055` |
| `record_version` | inteiro | não | maior ou igual a 1 | `1` |
| `shipment_id` | string | não | `^SHP-[0-9]{10}$` | `SHP-0000004821` |
| `order_id` | string | não | `^ORD-[0-9]{10}$` | `ORD-0000004821` |
| `event_type` | string | não | `posted`, `in_transit`, `delivered` ou `delayed` | `in_transit` |
| `event_time` | instante | não | ISO-8601 com offset; menor ou igual a `emitted_at` | `2026-03-15T08:14:00-03:00` |
| `emitted_at` | instante | não | ISO-8601 com offset | `2026-03-15T08:20:31-03:00` |
| `region_uf` | string | não | UF de destino válida, em maiúsculas; igual para todos os eventos do mesmo `shipment_id` (verificado em teste de qualidade, ver seção 7) | `SP` |
| `carrier_code` | string | não | `^CAR-[A-C]$` (três transportadoras fictícias) | `CAR-B` |
| `expected_delivery_at` | instante | não | ISO-8601 com offset; posterior ao `event_time` do próprio evento; é a promessa vigente no momento do evento | `2026-03-18T23:59:59-03:00` |
| `delay_reason` | string | condicional | obrigatório se `event_type = delayed`; nulo caso contrário. Valores: `carrier_capacity`, `weather`, `address_not_found`, `recipient_absent`, `route_blocked` | vazio |

Exemplo:

```json
{"shipment_event_id": "SHE-000000019055", "record_version": 1, "shipment_id": "SHP-0000004821", "order_id": "ORD-0000004821", "event_type": "in_transit", "event_time": "2026-03-15T08:14:00-03:00", "emitted_at": "2026-03-15T08:20:31-03:00", "region_uf": "SP", "carrier_code": "CAR-B", "expected_delivery_at": "2026-03-18T23:59:59-03:00", "delay_reason": null}
```

Em JSON, o nulo é o literal `null`. Campo ausente em todas as linhas do arquivo é `FILE_MISSING_REQUIRED_COLUMN`; ausente em só algumas, a linha é quarentenada como `SHP_INVALID_TYPE` (regra comum no README).

## 4. Chaves

| Tipo | Chave |
|---|---|
| Chave natural do evento | `shipment_event_id` |
| Chave primária da tabela silver (histórico) | `(shipment_event_id, record_version)` |
| Chave de deduplicação | `(shipment_event_id, record_version)` |
| Versão vigente | maior `record_version` por `shipment_event_id`. Entre cópias da mesma versão, vale a de menor `(emitted_at, _source_file, _source_row_number)` (ver README) |
| Identificador do envio | `shipment_id`, repetido em todos os eventos dele |
| Chaves estrangeiras | `order_id` referencia `orders.order_id` |

Chave de conciliação com pedidos: `order_id`. Chave própria de entregas: `shipment_id`, que agrupa os eventos de um envio. Um `order_id` tem no máximo um `shipment_id`.

## 5. Semântica temporal

| Campo | Papel | Offset |
|---|---|---|
| `event_time` | horário do evento (quando o fato físico ocorreu: postagem, passagem, entrega, atraso) | `-03:00` |
| `emitted_at` | horário de emissão (quando o sistema de rastreio enviou o evento) | `-03:00` |
| `expected_delivery_at` | promessa de entrega vigente, não é horário de evento | `-03:00` |

Definição de entrega atrasada: um envio está atrasado quando **existe** um evento `delayed` na versão vigente, ou quando o `event_time` do `delivered` é posterior ao `expected_delivery_at` do mesmo evento. Envio sem `delivered` e com `expected_delivery_at` já passado em relação ao instante de corte da análise também é atrasado.

## 6. Comportamentos simulados

- **Atraso de emissão:** cerca de 6% dos eventos chegam de 2 a 24 horas depois do `event_time`. A ordem de chegada não segue a ordem dos eventos: um `delivered` pode chegar antes de um `in_transit`.
- **Atraso de entrega (negócio):** cerca de 12% dos envios têm evento `delayed` e `expected_delivery_at` renovado em eventos seguintes. A taxa é maior para as UFs do Norte e Nordeste e para a transportadora `CAR-C`, o que é o sinal que a pergunta de regiões deve encontrar.
- **Duplicidade:** cerca de 1% dos eventos é reenviado idêntico.
- **Correção posterior:** cerca de 1,5% dos eventos recebem nova linha com o mesmo `shipment_event_id` e `record_version` maior (por exemplo, `event_time` corrigido).
- **Sazonalidade:** acompanha pedidos, com defasagem de 1 a 3 dias para `posted` e mais atrasos no pico sazonal.

## 7. Motivos de quarentena

Além dos códigos `FILE_*` do README. Avaliados nesta ordem; vale o primeiro que dispara.

| Código | Regra que dispara |
|---|---|
| `SHP_INVALID_TYPE` | Campo com tipo JSON errado, campo obrigatório nulo (exceto `delay_reason`) ou ausente em algumas linhas (ausente em todas é erro de arquivo) |
| `SHP_INVALID_ID` | `shipment_event_id`, `shipment_id` ou `order_id` fora do padrão |
| `SHP_INVALID_TIMESTAMP` | Instante sem offset, ilegível, `event_time` posterior a `emitted_at`, ou `expected_delivery_at` não posterior ao `event_time` do próprio evento |
| `SHP_INVALID_EVENT_TYPE` | `event_type` fora da lista |
| `SHP_INVALID_REGION` | `region_uf` fora das 27 UFs |
| `SHP_INVALID_CARRIER` | `carrier_code` fora do padrão |
| `SHP_INVALID_DELAY_REASON` | `delayed` sem `delay_reason`, motivo fora da lista, ou motivo preenchido em evento que não é `delayed` |
| `SHP_DUPLICATE_EXACT` | Mesmo `(shipment_event_id, record_version)` com conteúdo idêntico ao da cópia vigente (registrado só para contagem; ver README) |
| `SHP_KEY_CONFLICT` | Mesmo `(shipment_event_id, record_version)` com conteúdo diferente do da cópia vigente, a de menor `(emitted_at, _source_file, _source_row_number)`, independentemente da ordem de chegada (ver README) |

### Regras entre linhas: testes de qualidade

Estas regras dependem de outras linhas do mesmo envio e as fontes chegam fora de ordem. Por isso **não são quarentena por ordem de chegada**. São testes de qualidade sobre a versão vigente, rodados depois da carga; o resultado é o mesmo qualquer que seja a ordem de chegada. As linhas que violam são sinalizadas numa tabela de achados, e continuam na silver. Os códigos abaixo identificam o teste.

| Código do teste | Regra que falha |
|---|---|
| `SHP_REGION_CONFLICT` | Eventos do mesmo `shipment_id` com `region_uf` diferentes |
| `SHP_ORDER_CONFLICT` | Eventos do mesmo `shipment_id` com `order_id` diferentes, ou um `order_id` com mais de um `shipment_id` |
| `SHP_EVENT_BEFORE_POSTING` | `event_time` de `in_transit` ou `delivered` anterior ao `event_time` de `posted` do mesmo envio. Sem `posted` recebido, o teste não se aplica ao envio |

## 8. Privacidade

O envio é descrito por `shipment_id`, `order_id`, UF e transportadora fictícia (`CAR-A` a `CAR-C`). Não há endereço, CEP, município, nome do destinatário, telefone, código de rastreio real nem texto livre. `delay_reason` é um valor de lista, nunca descrição. A UF é a menor granularidade geográfica do projeto, para que nenhuma combinação de campos aponte para uma pessoa real. O repositório é público e a evidência pode ir a um provedor de LLM. A lista fechada de campos faz com que um campo extra seja **detectado** (aviso `FILE_UNEXPECTED_COLUMN`); não impede que o valor seja guardado na coluna de dados resgatados da bronze, mas ele **não é propagado** (silver, logs, `reason_detail`, LLM). `raw_payload`, nomes de coluna e de arquivo são conteúdo não confiável (ver README).

## 9. Perguntas da gold que dependem desta fonte

- **Quais regiões têm mais entregas atrasadas?** Envios atrasados (definição na seção 5) por `region_uf`, com a taxa sobre o total de envios da região, na versão vigente dos eventos. A contagem bruta favorece regiões grandes; a gold deve expor os dois números.
- **Pedidos e pagamentos batem?** Esta fonte participa como contexto: um pedido cancelado com envio `delivered` recebe o estado de conciliação `cancelled_delivered` (precedência no README). É resultado de conciliação, não quarentena.
- **Qual foi a receita líquida do dia?** Não depende de entregas; definição no [README](README.md).
