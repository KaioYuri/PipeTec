# Custos

Meta: R$ 0 por mês em uso normal. Limites conferidos em 2026-12-19 em documentação oficial; as fontes e as ressalvas estão em `docs/platform-limits.md`. Os limites do GCP são mensais, por conta de faturamento, e não acumulam. O Google pode alterá-los com 30 dias de aviso.

| Recurso | Limite gratuito | Uso esperado no projeto | Uso medido |
|---|---|---|---|
| Databricks Free Edition | Gratuito; serverless apenas; 1 warehouse 2X-Small; 5 tarefas de job simultâneas; 1 pipeline ativo por tipo; cota de uso justo sem valor publicado | Pipelines e jobs curtos, com 10 mil pedidos no início | ainda não medido |
| Cloud Run Jobs, CPU | 240.000 vCPU-s por mês | Alguns jobs curtos por dia (ingestão e agente), 1 vCPU | ainda não medido |
| Cloud Run Jobs, memória | 450.000 GiB-s por mês | Mesma execução, com 512 MiB a 1 GiB | ainda não medido |
| Cloud Storage, armazenamento | 5 GB-mês, Standard, em us-central1, us-east1 ou us-west1 | Cópia bruta de dados simulados, com expiração | ainda não medido |
| Cloud Storage, operações | 5.000 Classe A e 50.000 Classe B por mês | Pacote diário na cópia bruta (ver conta abaixo): cerca de 240 Classe A por mês | ainda não medido |
| Cloud Storage, saída | 100 GB da América do Norte por mês (exceto para Austrália e China) | Quase nenhuma | ainda não medido |
| Artifact Registry | 0,5 GiB por mês | Uma imagem pequena, com política de limpeza | ainda não medido |
| Secret Manager | 6 versões ativas; 10.000 acessos; 3 notificações de rotação | Até 4 segredos, acessados poucas vezes ao dia | ainda não medido |
| Cloud Logging | 50 GiB por projeto por mês; retenção padrão de 30 dias | Logs estruturados de poucos MB | ainda não medido |
| Cloud Build | 2.500 min por mês em `e2-standard-2` | Não usado (build no GitHub Actions); se usado, com service account dedicada | ainda não medido |
| IAM e Workload Identity Federation | Uso da API do IAM é gratuito | Um pool e um provedor para o GitHub Actions | ainda não medido |
| GitHub (repositório público) | Secret scanning gratuito; push protection disponível por padrão | Ativado | ainda não medido |
| API de LLM (Gemini, camada gratuita) | A camada gratuita existe (ver `docs/adr/0005-llm-provider.md`). Os limites por modelo (RPM, TPM, RPD) não estão confirmados: só aparecem no painel do AI Studio, que exige login. Registrar aqui os valores lidos no painel antes da primeira execução real | Poucas chamadas por incidente; 40 execuções da avaliação (30 cenários de falha e 10 saudáveis), em lotes | ainda não medido |

## O que pode gerar cobrança

- Qualquer recurso criado fora de us-central1, us-east1 ou us-west1 no Cloud Storage, ou fora das regiões listadas para Cloud Run Jobs.
- Imagens acima de 0,5 GiB no Artifact Registry (cerca de US$ 0,10 por GiB-mês) e transferência entre locais diferentes.
- Mais de 6 versões ativas no Secret Manager (cerca de US$ 0,06 por versão por mês) ou mais de 10.000 acessos.
- Mais de 5.000 operações Classe A no Cloud Storage em um mês.
- Logs acima de 50 GiB por projeto (US$ 0,50 por GiB) ou retenção além de 30 dias.
- Cloud Run Jobs acima das cotas de vCPU e de memória, ou serviço com instâncias mínimas.
- Saída de dados para a internet acima das cotas.
- Recursos esquecidos depois do uso. `make destroy` remove o que o Terraform criou, depois de pedir confirmação.
- Se a conta de faturamento for de avaliação gratuita, o excesso consome o crédito de boas-vindas (US$ 300, válidos por 90 dias, segundo https://docs.cloud.google.com/free/docs/free-cloud-features, consulta de 2026-12-19); em conta paga, é cobrado. Esse crédito não paga a Gemini API no AI Studio, segundo a mesma página.
- Ativar faturamento no projeto da chave do LLM (ver abaixo).

O alerta de orçamento do Cloud Billing avisa por e-mail (50%, 90% e 100% do gasto real), mas não bloqueia a cobrança nem o uso. O relatório de uso tem atraso, então o gasto pode ultrapassar o valor antes do aviso.

## Chave do LLM em projeto separado e sem faturamento

A chave da API do Gemini fica em um projeto do GCP separado, sem conta de faturamento vinculada. Motivo, conforme as páginas oficiais consultadas em 2026-12-19:

- https://aistudio.google.com/docs/rate-limits: "Rate limits are tied to your billing account's usage tier." O nível de uso acompanha a conta de faturamento, e a conta sobe de nível automaticamente ao cumprir os critérios.
- https://aistudio.google.com/docs/billing: "All projects linked to a Cloud Billing account inherit the billing account's usage tier." Passar da camada gratuita para a paga significa vincular uma conta de faturamento, e "You can unlink a project from its billing account to return to the free tier."
- Inferência a partir dessas páginas: um projeto vinculado a uma conta de faturamento deixa de estar na camada gratuita e passa a ter uso cobrado. A página de limites não afirma isso com essas palavras; ela só descreve os níveis pagos e os tetos de gasto. Com projeto separado e sem faturamento, a chave não consegue gerar cobrança.
- Consequência: a infraestrutura (Cloud Run, Storage, Artifact Registry, Secret Manager) fica em outro projeto, esse sim com faturamento ativo para o Free Tier.
- Na camada gratuita, o conteúdo enviado pode ser usado pelo Google para melhorar produtos (ADR 0005). Só dados simulados e públicos são enviados.

## Cloud Storage: operações Classe A em 30 dias

Cota: 5.000 operações Classe A por mês, agregadas em us-west1, us-central1 e us-east1 e somadas a todos os buckets da conta (inclusive o do state do Terraform). Fonte: https://cloud.google.com/storage/pricing (consulta de 2026-12-19). A página informa que cada gravação de objeto (`storage.*.insert`) e cada listagem (`storage.objects.list`) são Classe A, e que um upload resumível ou um rewrite de um objeto conta como uma só operação. Não está confirmado se a exclusão por ciclo de vida gera operação cobrada: a página não é clara.

Cadência lida nos contratos de `docs/contracts/`. Cada arquivo de dados tem um manifesto, e cada um dos dois é uma gravação.

| Fonte | Cadência no contrato | Arquivos de dados em 30 dias | Manifestos | Gravações |
|---|---|---|---|---|
| Pedidos | 1 arquivo por hora | 24 x 30 = 720 | 720 | 1.440 |
| Pagamentos | 1 arquivo por dia | 30 | 30 | 60 |
| Entregas | 1 arquivo por hora, com eventos de rastreio (não um arquivo por evento) | 24 x 30 = 720 | 720 | 1.440 |
| **Total dos contratos** | | 1.470 | 1.470 | **2.940** |

- 2.940 de 5.000 = 58,8% da cota. Sobram 2.060 (41,2%).
- Câmbio PTAX: o contrato não define a entrega na cópia bruta. Hipótese: 1 arquivo JSON por dia mais manifesto, 60 gravações. Com isso o total sobe para 3.000 (60%), e sobram 2.000.
- Listagens: se a ingestão listar o bucket uma vez por hora para achar arquivos novos, são mais 720 operações Classe A (3.720 no total, 74%). A ingestão deve listar a origem da entrega ou o Volume, não o bucket da cópia bruta.
- O state do Terraform no GCS também grava e lista; reservar uma margem (por exemplo 100).

Reexecuções da avaliação. Um dia completo de dados no bucket custa 24 x 2 x 2 (pedidos e entregas, dado mais manifesto) + 2 (pagamentos) = 98 gravações. Com cerca de 2.000 sobrando, cabem cerca de 20 dias de dados reescritos. Reenviar o pacote inteiro de 30 dias (3.000) estoura a cota em uma única reexecução. Se cada uma das 40 execuções da avaliação (30 cenários de falha e 10 saudáveis) regravasse um dia no GCS, 40 x 98 = 3.920 operações: não cabe.

Decisão (ADR 0002): o GCS guarda só um pacote diário por fonte: um arquivo `.tar.gz` por dia com todos os arquivos do dia, mais um manifesto. São 2 gravações por dia e por fonte; em 30 dias, 3 fontes x 30 x 2 = 180, mais PTAX 60, no total cerca de 240 (4,8% da cota). Os arquivos individuais continuam indo ao Volume do Databricks, que não conta no GCS. Além disso, os cenários da avaliação não devem gravar no GCS: são injetados direto no Volume ou em disco local. Troca: a cópia bruta só fica disponível depois do fim do dia.

## Pendências de custo

- Valor numérico da cota de uso justo da Free Edition: não publicado.
- Limites por modelo da camada gratuita do Gemini: ler no painel e registrar aqui antes da primeira execução real.
- Se a exclusão por ciclo de vida do Cloud Storage conta como operação: não confirmado.

A coluna "uso medido" só será preenchida com medições reais. Enquanto não houver, fica "ainda não medido".
