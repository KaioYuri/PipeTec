# ADR 0003: dbt só na camada gold

Status: Proposto. Depende do teste de `dbt debug` no warehouse da Free Edition.
Data: 2026-12-19

## Contexto

Bronze e silver lidam com arquivos chegando aos poucos, com schema que pode mudar, quarentena e deduplicação por versão. A gold é feita de agregações e junções em SQL que respondem às perguntas de negócio. Usar duas ferramentas na mesma camada duplicaria responsabilidades.

## Decisão

- **Bronze e silver:** Lakeflow Declarative Pipelines com funções PySpark puras, testáveis sem Databricks.
- **Gold:** modelos dbt Core com o adaptador Databricks, rodando no SQL warehouse, com testes e documentação do dbt. A linhagem da gold vem da documentação do dbt.

## Alternativas consideradas

- **Tudo em Lakeflow:** uma ferramenta a menos, mas perde os testes, a documentação e a linhagem do dbt, que cobrem exatamente o que a camada de negócio precisa mostrar.
- **Tudo em dbt:** o dbt não faz ingestão incremental de arquivos com Auto Loader nem quarentena por registro com a mesma clareza.

## Consequências

- O dbt depende do warehouse 2X-Small e da cota da Free Edition. Ainda não está confirmado que o adaptador funciona nesse warehouse, por isso o teste entra na Fase 1, antes de qualquer modelo ser escrito.
- Uma falha pode acontecer no pipeline ou no dbt. O agente precisa coletar evidências das duas origens.
