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
| Busca de segredos no CI, que ignora marcações de supressão inline em todo o histórico (`--ignore-gitleaks-allow`), e push protection no GitHub. Hook local opcional (`make hooks`), que só avisa se o gitleaks não estiver instalado. O bloqueio definitivo é o CI | CI, GitHub, hook | 1 |
| Lista de caminhos permitidos no repositório, sem links simbólicos, submódulos (gitlinks), chaves e arquivos de credencial, conferida no hook e no CI. A lista local de nomes proibidos (`.git/info/forbidden-names`) só vale no clone onde foi criada; o CI não a conhece | hook, CI | 1 |
| `main` protegida: PR obrigatório, checks verdes, sem force push nem exclusão | GitHub | 1 |
| Logs com lista de campos permitidos (só esses mostram o valor, em qualquer profundidade; nomes de chave fora do padrão viram um hash), argumentos de mensagem só de tipos simples e mascaramento de formatos conhecidos de segredo | `src/pipetec/logs.py` | 1 |
| Segredos só no Secret Manager ou em environment protegido do GitHub | GCP, GitHub | 4 |
| Workload Identity Federation preso ao repositório e à `main`, sem chave JSON | GCP, CI | 4 |
| Uma service account por componente, sem Owner nem Editor | Terraform | 4 |
| Imagem mínima, fixada por digest, usuário não root | `Dockerfile` | 2 |
| Agente só com leitura, evidência estruturada, PR em rascunho, sem merge e sem deploy | `src/pipetec/agent/` | 3 e 6 |

### Riscos que restam

- **Token do Databricks com direitos de administrador.** Se a Free Edition só permitir o token pessoal do dono do workspace, quem obtiver esse token pode apagar dados. A decisão de 2026-12-19 é não criar um segundo usuário. O token terá a menor validade possível e não ficará disponível para workflows de PR. Ver risco 15.
- **Revisores humanos do provedor do LLM** podem ler o que é enviado na camada gratuita. Só vão dados simulados ou públicos, sem identificadores. Ver risco 10.
- **O alerta de orçamento não bloqueia a cobrança.** Um erro de configuração no GCP pode gerar custo até alguém agir. Ver risco 4.
- **Push protection e busca de segredos** reconhecem padrões conhecidos. Um segredo em formato incomum pode passar. Sem o gitleaks instalado localmente, um segredo só é detectado depois do push, quando já está público.
- **Os checks obrigatórios rodam o workflow da própria branch do PR.** Quem tem escrita no repositório pode alterá-los. Hoje só o mantenedor tem escrita. Antes da Fase 6, o GitHub App do agente fica sem a permissão Workflows, `.github/` ganha CODEOWNERS e a `main` passa a exigir uma aprovação. Ver risco 11.

## Exceções

Toda exceção a uma regra de segurança fica aqui, com justificativa e data de validade. Na data de validade, a exceção é renovada com nova justificativa ou removida.

| Regra | Exceção | Justificativa | Válida até |
|---|---|---|---|
| — | Nenhuma até agora | — | — |
