# ADR 0004: Terraform só para o GCP e bundles só para o Databricks

Status: Proposto. Depende do teste de `databricks bundle deploy` na Free Edition.
Data: 2026-12-19

## Contexto

Há recursos em duas plataformas:
- **GCP:** buckets, Cloud Run Jobs, Secret Manager, Artifact Registry, service accounts e Workload Identity Federation.
- **Databricks:** pipelines, jobs e schemas.

O Terraform tem um provedor para o Databricks, mas os bundles foram feitos para versionar pipelines e jobs junto com o código. O nome atual dos bundles é "Declarative Automation Bundles" (ver [platform-limits.md](../platform-limits.md)).

## Decisão

- **Terraform:** só recursos do GCP, com o state em bucket privado com versionamento e fora do Git.
- **Bundles (`databricks.yml`):** só recursos do Databricks, com deploy pelo CI depois da revisão humana.

## Alternativas consideradas

- **Terraform para tudo:** um só state, mas a definição de pipelines e jobs teria um ciclo de deploy separado do código que eles executam.
- **Bundles e `gcloud` em scripts:** sem plano nem state, o que torna `make destroy` pouco confiável.

## Consequências

- Duas ferramentas de deploy, cada uma com uma responsabilidade que a outra não cobre.
- O apagamento do workspace se resolve com um novo deploy do bundle.
- Ainda não está confirmado que o bundle funciona na Free Edition. Se não funcionar, a alternativa é a CLI do Databricks em um script idempotente, e este ADR é revisto.
