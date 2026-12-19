# Segurança

Nenhum controle zera o risco. Este documento diz o que o projeto protege, de quem, como, e o que sobra. Os riscos detalhados, com a fase de cada redução, estão em [risks.md](risks.md).

## Modelo de ameaças

### O que protegemos

| Ativo | Por que importa |
|---|---|
| Credenciais: token do Databricks, chave do LLM, chave privada do GitHub App, acesso ao GCP | Dão acesso a dados, a computação e ao repositório |
| Branch `main` e os workflows | O que entra na `main` é implantado |
| Dados no Databricks e a cópia bruta no Cloud Storage | Apagar ou alterar esconde um incidente ou quebra a avaliação |
| Custo das contas | A meta é R$ 0 por mês, e o alerta de orçamento não bloqueia a cobrança |
| Cenários reservados da avaliação | Se vazarem para o agente, os resultados perdem o valor |

### De quem

| Ameaça | Exemplo |
|---|---|
| Conteúdo malicioso nos dados ou no repositório | Texto em log, nome de coluna, issue ou comentário que tenta dirigir o agente |
| Dependência ou Action comprometida | Uma tag de Action trocada para roubar segredos no CI |
| Vazamento acidental | Segredo commitado, impresso em log ou copiado para a imagem |
| Colaborador externo no repositório público | PR que tenta rodar código com acesso a segredos |
| O próprio agente errando | Proposta que enfraquece um teste ou mexe fora do escopo |

### Como

| Controle | Onde | Fase |
|---|---|---|
| Actions fixadas por SHA completo e permissões mínimas do `GITHUB_TOKEN` por workflow | `.github/workflows/` | 1 |
| Dependências travadas com hash, versão nova só depois de 7 dias, auditoria no CI | `uv.lock`, CI | 1 |
| Busca de segredos no CI, push protection no GitHub e hook local | CI, GitHub, hook | 1 |
| Lista de caminhos permitidos no repositório, conferida no hook e no CI | hook, CI | 1 |
| `main` protegida: PR obrigatório e checks verdes | GitHub | 1 |
| Segredos só no Secret Manager ou em environment protegido do GitHub | GCP, GitHub | 4 |
| Workload Identity Federation preso ao repositório e à `main`, sem chave JSON | GCP, CI | 4 |
| Uma service account por componente, sem Owner nem Editor | Terraform | 4 |
| Imagem mínima, fixada por digest, usuário não root | `Dockerfile` | 2 |
| Agente só com leitura, evidência estruturada, PR em rascunho, sem merge e sem deploy | `src/pipetec/agent/` | 3 e 6 |

### Riscos que restam

- **Token do Databricks com direitos de administrador.** Se a Free Edition só permitir o token pessoal do dono do workspace, quem obtiver esse token pode apagar dados. A decisão de 2026-12-19 é não criar um segundo usuário. O token terá a menor validade possível e não ficará disponível para workflows de PR. Ver risco 15.
- **Revisores humanos do provedor do LLM** podem ler o que é enviado na camada gratuita. Só vão dados simulados ou públicos, sem identificadores. Ver risco 10.
- **O alerta de orçamento não bloqueia a cobrança.** Um erro de configuração no GCP pode gerar custo até alguém agir. Ver risco 4.
- **Push protection e busca de segredos** reconhecem padrões conhecidos. Um segredo em formato incomum pode passar.

## Exceções

Toda exceção a uma regra de segurança fica aqui, com justificativa e data de validade. Na data de validade, a exceção é renovada com nova justificativa ou removida.

| Regra | Exceção | Justificativa | Válida até |
|---|---|---|---|
| — | Nenhuma até agora | — | — |
