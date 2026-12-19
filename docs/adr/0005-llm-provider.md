# ADR 0005: Provedor de LLM do agente

Status: Proposto
Data: 2026-12-19

## Contexto

O agente de diagnóstico precisa de um LLM com SDK oficial de Python, saída estruturada por schema JSON, custo zero em uso normal e uso a partir do Brasil. Os fatos abaixo foram consultados em 2026-12-19 nas páginas oficiais. Nenhuma API de LLM foi chamada. Latência, taxa de acerto e custo por incidente: ainda não medido.

## Decisão

1. Usar a API do Gemini na camada gratuita, pelo SDK oficial `google-genai`.
2. O modelo é configurável por ambiente e validado na inicialização, sem identificador fixo no código. Valor inicial: `gemini-3.8-flash` (estável, gratuito, sem desligamento anunciado). Evitar `gemini-3.1-flash-lite` (desligamento em 2027-05-07) e modelos em preview.
3. O adaptador fica atrás de uma interface do projeto. Os testes usam um LLM falso. Trocar de provedor muda só o adaptador.
4. A resposta é sempre validada pelo schema local, porque o Gemini ignora `minLength`, `maxLength` e outras restrições.
5. A chave do Gemini fica em um projeto do GCP separado, **sem faturamento**, restrita à API de linguagem e guardada no Secret Manager. Motivo: o nível de uso da API acompanha a conta de faturamento do projeto, e o projeto principal terá faturamento ativo por causa do Cloud Run.

## Alternativas consideradas

| Alternativa | Motivo de não ser a escolha inicial |
|---|---|
| Groq, camada gratuita, SDK `groq` | Termos proíbem treino com entradas e saídas, mas só há modelos abertos, limites baixos e a disponibilidade no Brasil não foi confirmada. Segunda opção, trocável pelo adaptador. |
| Provedores sem camada gratuita | Saem da meta de R$ 0 por mês. |
| Agregadores ou proxies | A política de dependências exige o SDK oficial do provedor. |
| Modelo local | Sem infraestrutura gratuita adequada na versão 1.0. |

## Consequências

- Na camada gratuita, o Google usa o conteúdo enviado para melhorar seus produtos e revisores humanos podem lê-lo desde já. Só vão ao LLM dados simulados, dados públicos e código deste repositório. A evidência segue o resumo estruturado de `docs/contracts/README.md` (seção "Conteúdo não confiável"), nunca texto bruto.
- Antes da chamada são removidos: segredos, e-mail de autor de commit, nome de usuário e hostname do Databricks, ID de projeto e e-mails de service account do GCP. Testes com valores-isca comprovam a remoção.
- Os limites gratuitos dos modelos de texto não são publicados e podem mudar. O limite lido no painel do AI Studio é registrado em `docs/costs.md` antes da primeira execução real. O executor da avaliação trata `429 RESOURCE_EXHAUSTED` e retoma sem repetir cenários medidos. Resultados publicados indicam modelo e data.
- Se a camada gratuita acabar: trocar de provedor pelo adaptador, ou ativar faturamento, o que sai da meta de custo e exige decisão do mantenedor.
- Dependência nova: `google-genai`, adicionada conforme a política de dependências (lockfile com hashes e espera de 7 dias).

## Fatos verificados (consulta em 2026-12-19)

| Item | Valor | URL oficial |
|---|---|---|
| Modelos e estado | Gratuitos: `gemini-3.8-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, entre outros. Os três "Stable". `gemini-3.1-flash-lite` desliga em 2027-05-07. | https://aistudio.google.com/docs/pricing ; https://aistudio.google.com/docs/models/gemini-3.8-flash ; https://aistudio.google.com/docs/deprecations |
| Saída estruturada | Subconjunto de JSON Schema e Pydantic. `minLength`, `maxLength` e `uniqueItems` são removidos sem erro. | https://aistudio.google.com/docs/structured-output |
| SDK e repositório | `google-genai`, repositório `googleapis/python-genai`, licença Apache-2.0 (arquivo LICENSE). `google-generativeai` está descontinuado. | https://aistudio.google.com/docs/libraries ; https://github.com/googleapis/python-genai/blob/main/LICENSE |
| Termos de uso | Na camada gratuita o conteúdo é usado para melhorar produtos, revisores humanos podem lê-lo e não se deve enviar dado sensível ou pessoal. Exige 18 anos e uso profissional. | https://aistudio.google.com/docs/terms |
| Brasil | Consta da lista de países disponíveis. | https://aistudio.google.com/docs/available-regions |
| Limites e faturamento | Limites por projeto. "Rate limits are tied to your billing account's usage tier." Números da camada gratuita dos modelos de texto: não confirmado (só no painel, com login). | https://aistudio.google.com/docs/rate-limits |
| Groq | Termos proíbem treino com entradas e saídas; camada gratuita com 8K TPM e 100 RPD. Disponibilidade no Brasil: não confirmado. | https://console.groq.com/docs/legal/services-agreement ; https://console.groq.com/docs/rate-limits |
