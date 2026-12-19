# Contrato: câmbio PTAX (Banco Central do Brasil)

Única fonte real do projeto. Os valores são públicos e servem para converter em reais os pedidos feitos em dólar.

## Resumo

| Item | Valor |
|---|---|
| Origem | API Olinda do Banco Central, serviço PTAX v1 (OData) |
| URL base | `https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/` |
| Autenticação | Nenhuma exigida nas consultas feitas em 2026-12-19 |
| Formato | JSON (`$format=json`) |
| Frequência | Um boletim de fechamento por dia útil |
| Volume | Cerca de 250 linhas por ano para USD |

## Consulta usada pela ingestão

```text
CotacaoDolarPeriodo(dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)
  ?@dataInicial='MM-DD-AAAA'&@dataFinalCotacao='MM-DD-AAAA'&$format=json
```

Essa função devolve só o boletim de fechamento. A função `CotacaoMoedaPeriodo` com `@moeda='USD'` devolve também os boletins de abertura e os intermediários, que o projeto não usa.

As datas dos parâmetros seguem o formato `MM-DD-AAAA`. A consulta de 10 a 18 de dezembro de 2026 só deu resultado correto nesse formato.

## Schema da resposta (`value[]`)

Os tipos vêm do `$metadata` do serviço.

| Campo de origem | Tipo OData | Nulo | Campo na bronze | Exemplo |
|---|---|---|---|---|
| `cotacaoCompra` | `Edm.Decimal`, escala 5 | não | `buy_rate` decimal(10,5) | `5.73380` |
| `cotacaoVenda` | `Edm.Decimal`, escala 5 | não | `sell_rate` decimal(10,5) | `5.73440` |
| `dataHoraCotacao` | `Edm.String` | não | `quoted_at` timestamp com fuso | `2026-12-10 13:06:31.34112` |

Campos derivados na silver:
- `quote_date` (date): data de `quoted_at` no fuso `America/Sao_Paulo`.
- `currency_code`: sempre `USD`.

Chave: `quote_date`. Um dia útil tem exatamente um fechamento.

## Semântica temporal

- `dataHoraCotacao` vem **sem fuso**. Assumimos o horário de Brasília (`America/Sao_Paulo`, UTC-3, sem horário de verão desde 2019). O que sustenta isso: os fechamentos saem por volta das 13h. Entre outubro e dezembro de 2026, os horários observados ficaram entre 13:02 e 13:12. Ainda **não confirmado** na documentação oficial.
- Antes do fechamento do dia D, D ainda não tem cotação.
- Fins de semana e feriados nacionais não têm cotação. Isso foi observado em 2026: não houve fechamento em 02/11 nem em 20/11.

## Regra de conversão (decisão)

Um valor em USD com data local D usa o `sell_rate` (PTAX de venda) do fechamento do **dia útil anterior a D**. Para pedidos, a data é a de `order_created_at`. Para pagamentos e estornos, é a de `event_time`. A conversão é feita por linha, com arredondamento para 2 casas (`ROUND_HALF_EVEN`), e só depois os valores são somados.

**Como saber qual é o dia útil anterior, sem depender de um calendário de feriados:**
- Cada execução da ingestão registra no manifesto o intervalo consultado (`requested_from`, `requested_to`) e o instante da captura (`generated_at`).
- Uma data X é **dia não útil comprovado** quando há uma resposta que passou em toda a validação da silver, cobre X, não traz cotação para X e foi capturada num dia local **posterior** a X. A API é a fonte de verdade para isso.
- A data do próprio dia da captura nunca comprova dia não útil, porque o fechamento pode só não ter saído ainda. O mesmo vale para uma data cuja cotação foi para a validação com erro (`FX_RATE_INVALID`, `FX_DUPLICATE_QUOTE`) e para respostas com `FX_RESPONSE_INVALID`.
- O dia útil anterior a D é a maior data P menor que D que tem fechamento válido, desde que todas as datas entre P e D sejam dias não úteis comprovados.
- Se alguma data do intervalo não estiver comprovada, por exemplo porque a API falhou ou o fechamento atrasou, a conversão fica **pendente**. O valor recebe o estado `fx_pending` na gold, e o caso abre um incidente. O sistema nunca recua para uma taxa mais velha.

**Por quê:**
- Em dias normais, a taxa já existe quando o lote horário de D é processado: o fechamento de D-1 foi capturado às 14h de D-1.
- Custo aceito: depois de um feriado em dia de semana, ou se o fechamento de D-1 sair depois das 14h, os valores de D ficam `fx_pending` até a execução das 14h de D.
- Com uma taxa definida, o valor em reais não muda depois de publicado, e a conversão é determinística, como a idempotência exige.
- Pendente é melhor que errado: uma receita convertida com uma taxa velha passaria sem alarme.

**Alternativas descartadas:**
- Fechamento do próprio dia D: obrigaria a recalcular a receita depois das 13h, e os números da manhã ficariam provisórios.
- Recuar até 7 dias até achar uma taxa: com a API fora do ar, converteria com a taxa errada, sem alarme, e mudaria o número publicado quando o dado chegasse.
- Calendário de feriados próprio: é mais uma fonte para manter, e ainda poderia divergir do Banco Central.

## Validação

A validação é feita por arquivo e por linha, na silver do câmbio. A falta de cotação para um pedido não entra na quarentena: o pedido é válido, e o caso aparece como `fx_pending` na gold.

| Código | Regra |
|---|---|
| `FX_RATE_INVALID` | `buy_rate` ou `sell_rate` menor ou igual a zero, ou `sell_rate` menor que `buy_rate` |
| `FX_DUPLICATE_QUOTE` | Mais de um fechamento para a mesma `quote_date` na mesma resposta |
| `FX_QUOTE_CHANGED` | Uma resposta posterior traz para uma `quote_date` já carregada um valor diferente. Vale o valor do arquivo de menor `generated_at` (horário de captura no nome do arquivo), independentemente da ordem de carga, e o caso abre um incidente |
| `FX_RESPONSE_INVALID` | A resposta não tem a estrutura OData esperada, ou os tipos não conferem com o schema |

## Ingestão

- A Free Edition restringe o acesso à internet. Por isso a chamada sai da ingestão, fora do Databricks, e a resposta bruta vai para o Volume. A confirmação do limite está em `docs/platform-limits.md`.
- A ingestão roda uma vez por dia, às 14h de Brasília, depois do horário habitual do fechamento. Cada execução consulta os últimos 10 dias corridos e grava **um novo arquivo**, com o JSON da resposta, e o seu manifesto.
- Caminho: `fx_ptax/dt=YYYY-MM-DD/fx_ptax_YYYYMMDDTHHMMSSZ.json`, com `dt` igual à data local da captura e o horário da captura em UTC no nome. O nome segue as mesmas regras de validação de caminho do [README.md](README.md) (`FILE_NAME_INVALID`).
- Manifesto: os campos comuns do README (`file_name`, `sha256`, `row_count`, `generated_at`). No câmbio, `window_start` e `window_end` são o instante da captura, e o intervalo consultado vai em `requested_from` e `requested_to`.
- A bronze só recebe acréscimos e tem as mesmas colunas de linhagem das outras fontes (ver [README.md](README.md)). A silver fica com um fechamento por `quote_date`.
- Reprocessar os mesmos arquivos produz a mesma silver.
- Uma falha da API (timeout, HTTP 4xx ou 5xx, ou resposta inválida) é um incidente do tipo "arquivo ausente ou atrasado".
- Nessa falha, a evidência traz só o status HTTP, o tempo de resposta e o intervalo pedido. O corpo da resposta não entra na evidência.

## Privacidade

São dados públicos e agregados, sem dados de pessoas.

## Não confirmado na documentação oficial

O portal `dadosabertos.bcb.gov.br` recusou o acesso automatizado em 2026-12-19, tanto pela página quanto pela API de metadados. Falta confirmar:
- o fuso de `dataHoraCotacao`;
- a licença de uso dos dados;
- se a API tem limite de requisições;
- a metodologia e o horário oficial do fechamento.

## Perguntas da gold que dependem desta fonte

- Receita líquida do dia, em reais.
