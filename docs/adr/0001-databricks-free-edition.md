# ADR 0001: Databricks Free Edition como plataforma de dados

Status: Aceito
Data: 2026-12-19

## Contexto

O projeto precisa de Spark, Delta Lake, Auto Loader, pipelines declarativos e Unity Catalog, e a meta de custo é R$ 0 por mês. Os limites da Free Edition estão em [platform-limits.md](../platform-limits.md):
- só computação serverless;
- um SQL warehouse 2X-Small;
- até 5 tarefas de job simultâneas;
- um pipeline ativo por tipo;
- saída para a internet restrita a domínios confiáveis;
- cota de uso justo sem valor publicado;
- uso não comercial.

## Decisão

Bronze, silver e gold rodam na Databricks Free Edition. A ingestão e o agente de IA rodam fora dela, em contêiner: localmente nas fases 2 e 3 e no Cloud Run Jobs a partir da fase 4.

## Alternativas consideradas

- **Spark local com Delta Lake:** custo zero e sem cota, mas não exercita Unity Catalog, Auto Loader nem Lakeflow, que são parte do objetivo do projeto.
- **Avaliação paga do Databricks:** os créditos acabam, e depois disso surge custo.
- **BigQuery como plataforma principal:** é SQL gerenciado, sem PySpark nem Delta. Fica como extensão depois da versão 1.0.

## Consequências

- Como a saída para a internet é restrita, o PTAX e os arquivos simulados chegam ao Databricks pela ingestão externa, conforme o [ADR 0002](0002-ingestion-to-volume.md).
- A cota não tem número publicado e, se estourar, a computação para no dia. A avaliação de 30 cenários roda em lotes e registra o tempo de cada um.
- Uma conta inativa pode ser apagada. Por isso, tudo no workspace precisa ser recriável a partir do repositório, por bundle e documentação.
- Credenciais do Databricks terão validade curta, o que exige um processo de rotação documentado no runbook.
