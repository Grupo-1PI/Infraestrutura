# Padrão de Commits

Este projeto utiliza o padrão **Conventional Commits**
Todos os commits precisam seguir este formato:

```
Escopo: descrição curta
```

---

## Estrutura

```
Exemplos
feat: cria sistema de login
fix: corrige erro de validação
docs: adiciona instruções do projeto
```

---

## Tipos De Commit's

| Tipo     | Uso                                   |
| -------- | ------------------------------------- |
| feat     | Nova funcionalidade                   |
| fix      | Correção de bug                       |
| refactor | Refatoração sem alterar comportamento |
| perf     | Melhoria de performance               |
| style    | Formatação / UI / indentação          |
| docs     | Documentação                          |
| test     | Testes                                |
| chore    | Configuração / dependências           |
| ci       | Integração contínua                   |
| build    | Build ou ferramentas                  |
| hotfix   | Correção urgente em produção          |

---

## Escopos Comuns

| Escopo      | Quando usar          |
| ----------- | -------------------- |
| auth        | Autenticação         |
| api         | Backend / endpoints  |
| db          | Banco de dados       |
| ui          | Interface            |
| infra       | Infraestrutura       |
| docs        | Documentação         |
| config      | Configurações        |
| integration | Integrações externas |

---

## Exemplos CORRETOS

```
feat: adiciona dashboard inicial
fix: corrige retorno 500 no cadastro
refactor: melhora modelagem das tabelas
docs: adiciona diagrama de arquitetura
```

---

## Fluxo de Branch

```
main → produção
homologation → integração
development → desenvolvimento
```

## Deploy da infraestrutura

### Configuracao atual do workflow

O workflow atual usa credenciais temporarias da conta AWS de estudante, e nao
OIDC. Configure os Secrets `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`,
`AWS_SESSION_TOKEN`, `DB_PASSWORD`, `JWT_SECRET`, `DATABASE_INIT_SQL_URL`,
`SSH_ALLOWED_CIDR`, `AWS_KEY_NAME`, `TWILIO_ACCOUNT_SID`,
`TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER` e `TWILIO_CONTENT_SID`.

Configure tambem a Repository Variable `AWS_EC2_INSTANCE_PROFILE_NAME` com o
valor `LabInstanceProfile`. Esse profile usa a role `LabRole` e possui acesso
de leitura aos repositorios ECR.

`AWS_TERRAFORM_ROLE_ARN` nao e usado pelo workflow atual. Os repositorios ECR
ja existentes sao apenas consultados pelo Terraform.

O workflow `.github/workflows/terraform.yml` executa `terraform plan` em pull
requests. Em pushes para `main` ou execuções manuais, ele aplica o plano no
ambiente `production`, que deve exigir aprovação nas configurações do GitHub.

Configure estes Secrets no repositório:

- As credenciais AWS temporarias sao configuradas nos Secrets listados abaixo.
- `DB_PASSWORD` e `JWT_SECRET`.
- `DATABASE_INIT_SQL_URL`, `SSH_ALLOWED_CIDR` e `AWS_KEY_NAME`.
- `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER` e `TWILIO_CONTENT_SID`.

As credenciais AWS temporárias devem ser atualizadas quando a sessão da conta
de estudante expirar. Não versione `terraform.tfvars` nem credenciais AWS.
