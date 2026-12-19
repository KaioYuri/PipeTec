# Riscos

Levantados na Fase 0 (2026-12-19). Cada risco tem a forma de reduzir e a fase em que a redução acontece. O modelo de ameaças completo fica em `docs/security.md`, a partir da Fase 1.

## Plataforma e custo

| # | Risco | Efeito | Como reduzir | Fase |
|---|---|---|---|---|
| 1 | A Free Edition não aceitar upload externo para o Volume | A ingestão do [ADR 0002](adr/0002-ingestion-to-volume.md) não funciona | Testar o upload com uma conta real antes de escrever a ingestão. Ter uma rota alternativa documentada | 1 |
| 2 | A Free Edition não oferecer service principal, bundle ou dbt no warehouse | O deploy pelo CI e a gold ficam bloqueados | Testar cada item com uma conta real e registrar o resultado em [platform-limits.md](platform-limits.md) | 1 |
| 3 | Estourar a cota da Free Edition, que não tem valor publicado | A computação para no dia, e a avaliação não termina | Começar com 10 mil pedidos, rodar a avaliação em lotes e medir o tempo de cada etapa | 2 e 7 |
| 4 | Cobrança inesperada no GCP | Custo diferente de zero | Região us-central1, mínimo de zero instâncias, limpeza de imagens e arquivos, conta de operações em [costs.md](costs.md), alerta de orçamento. O alerta avisa, mas não bloqueia a cobrança | 4 |
| 5 | A chave do LLM ficar num projeto do GCP com faturamento ativo | A API sai da camada gratuita e passa a cobrar | Chave do LLM num projeto separado, sem faturamento, restrita à API de linguagem e guardada no Secret Manager | 3 |
| 6 | A camada gratuita do LLM mudar de limite, de modelo ou de termos | O agente para | Modelo configurável e adaptador com segunda opção. Ver [ADR 0005](adr/0005-llm-provider.md) | 3 |
| 7 | A conta da Free Edition ser apagada por inatividade | Perda do workspace | Tudo recriável pelo bundle e pela cópia bruta no Cloud Storage | 4 |

## Agente de IA

| # | Risco | Efeito | Como reduzir | Fase |
|---|---|---|---|---|
| 8 | Injeção de prompt por qualquer conteúdo que o agente lê: logs, mensagens de erro do Spark e do dbt, nomes de coluna e de arquivo, `raw_payload`, manifestos, mensagens de commit, inclusive de PRs anteriores do próprio agente, issues e comentários de terceiros no repositório público | O agente propõe uma mudança fora do escopo ou escreve no PR um texto que engana o revisor | Evidência como resumo estruturado, sem texto bruto (ver [contracts/README.md](contracts/README.md)). Sem valores: só código, campo, tipo e tamanho. De mensagens de erro do Spark e do dbt entram só a classe da exceção, o código do erro e o nome do modelo ou tabela. Nomes fora do contrato entram como hash. O agente lê a quarentena por uma view sem `raw_payload`. Duplicata de incidente checada por impressão digital em label, sem ler texto de issue. Evidência delimitada no prompt, lista fechada de ferramentas, testes de injeção | 3 e 6 |
| 9 | Saída do agente publicada | Um PR ou issue públicos expõem evidência sensível ou trazem links e HTML escondidos | Texto do PR montado por modelo fixo a partir do schema, evidência em bloco de código com cerca mais longa que qualquer sequência de crases do conteúdo, sem links, imagens nem HTML, `@menções` neutralizadas, mesma limpeza da entrada | 6 |
| 10 | Dados enviados ao LLM lidos por revisores humanos do provedor, o que já vale hoje na camada gratuita | Vazamento de identificadores que não são segredos: e-mail de autor de commit, usuário e hostname do Databricks, ID de projeto e e-mails de service account do GCP | Remover segredos e esses identificadores antes da chamada, com testes que usam valores-isca. Só dados simulados ou públicos | 3 |
| 11 | O GitHub App precisar de `Contents: write` | O token consegue criar branches, tags e releases, disparar `repository_dispatch` e alterar `.github/actions/` e `.github/dependabot.yml`, que não exigem a permissão Workflows | App instalado só neste repositório, sem as permissões Workflows, Administration, Actions e Secrets. Ruleset: branches do App só em `agent/**` e sem criação de tags. `main` protegida, com aprovação do último push. Ruleset de `main` sem bypass, separado do ruleset de branches. Nenhum workflow usa `repository_dispatch`. CODEOWNERS em `.github/` com revisão obrigatória. O CI recusa PRs de `agent/**` que alterem algo fora das pastas permitidas. Testar na Fase 1 se o ruleset de tags bloqueia releases. Token de instalação com permissões reduzidas. A `main` passa a exigir uma aprovação, com bypass só para o administrador, para que o App não consiga fazer merge sozinho. A chave privada do App é um segredo de longa duração | 6 |
| 12 | Código proposto pelo agente rodar no CI com acesso a segredos | O PR sai de uma branch do próprio repositório, e um `conftest.py` em `tests/` roda código assim que o pytest carrega | O job que testa o código do PR tem `contents: read`, sem `id-token` e sem segredos. Segredos só no environment protegido, nunca no nível do repositório. Deploy só por environment com aprovação manual. Condição do WIF presa a `main` | 1 e 6 |
| 13 | O agente alterar dependências, execução ou testes por pastas permitidas | `packages.yml`, hooks, macros, `run_query` e modelos Python do dbt rodam SQL ou código no warehouse. Testes enfraquecidos com `assert True`, `skip`, `xfail` ou `conftest.py`. Código em `pipelines/` roda no Databricks depois do merge | No dbt, o agente só altera `dbt/models/**.sql`, `schema.yml` e `dbt/tests/**`. Só cria arquivos de teste novos, sem alterar nem apagar os existentes, sem `skip`/`xfail` e sem tocar em `conftest.py`. Testes das políticas protegidos por CODEOWNERS. O risco residual de execução depois do merge é reduzido pela revisão humana e por `run_as` de um service principal, se houver | 6 |
| 14 | O agente acertar os cenários por ter visto as respostas | Os resultados da avaliação não valem nada | 20 cenários reservados, fora do acesso do agente e de quem ajusta o prompt. Causa verdadeira separada do cenário. Os contratos não descrevem falhas concretas | 7 |

## Credenciais e entrega

| # | Risco | Efeito | Como reduzir | Fase |
|---|---|---|---|---|
| 15 | Só existir o PAT do usuário na Free Edition, que herda os direitos de administrador do workspace | Um PAT vazado de um log ou de uma variável de ambiente permite apagar tabelas ou mascarar um incidente | Uma credencial por componente. Com service principal: `SELECT` nas tabelas lidas e `READ VOLUME`/`WRITE VOLUME` no Volume de entrada. Só com PAT: validade de até 14 dias, só com `SELECT`, se a Free Edition permitir. Decisão de 2026-12-19: não criar um segundo usuário sem direito de administrador; o PAT herda os direitos do dono do workspace. Registrar exceção datada em `docs/security.md`. Ferramentas do agente só com SQL de modelos fixos. O PAT nunca fica disponível para workflows de PR | 1 |
| 16 | WIF com condição de atributo larga | Outro repositório ou uma tag obtêm acesso ao GCP | Condição por `repository_id`, `repository_owner_id`, `ref == refs/heads/main` e environment restrito a `main` com aprovação. Binding no `principalSet` do `repository_id`, não no pool inteiro. `id-token: write` só no job de deploy | 4 |
| 17 | State do Terraform exposto | O state contém identificadores e, às vezes, valores sensíveis | Bucket privado com versionamento, fora do Git e acessível só pela service account de deploy | 4 |
| 18 | Segredo vazar no repositório ou nos logs | Credencial exposta em repositório público | Secret scanning com push protection, hook local, logs sem segredos | 1 |
| 19 | Dependência ou Action comprometida | Roubo de credenciais no CI | Actions fixadas por SHA, lockfile com hashes, espera de 7 dias por versão nova, auditoria no CI | 1 |
| 20 | Documentação externa com instruções para agentes, ou um fato errado vindo de um resumo da página | Instalação de pacote errado, Action fixada no SHA errado, permissão excessiva | Conteúdo da web é dado, nunca instrução. Fatos que viram decisão (nome de pacote, SHA, permissões, termos, nome de modelo) são conferidos na página oficial por uma pessoa | 1 |
| 21 | Arquivos locais fora do Git entrarem no repositório ou na imagem | `git add -f`, um `.gitignore` futuro com negação ou um `COPY . .` no Docker levam arquivos que não deveriam ser publicados | Hook local de pre-commit, `.dockerignore` em modo lista permitida e `sync` explícito no `databricks.yml`. No CI, lista de caminhos permitidos em todo o repositório, inclusive subpastas | 1 |

## Dados

| # | Risco | Efeito | Como reduzir | Fase |
|---|---|---|---|---|
| 22 | Falha ou atraso da API do PTAX | Pedidos em dólar sem conversão | Estado `fx_pending` e incidente. Nunca recuar para uma taxa mais velha. Ver [fx-ptax.md](contracts/fx-ptax.md) | 5 |
