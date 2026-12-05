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

O workflow `.github/workflows/terraform.yml` é iniciado manualmente (`workflow_dispatch`).
Ele executa `terraform plan` e, em seguida, aplica no ambiente `production`,
sujeito às aprovações configuradas no GitHub.

Configure estes Secrets no repositório:

- As credenciais AWS temporarias sao configuradas nos Secrets listados abaixo.
- `DB_PASSWORD` e `JWT_SECRET`.
- `DATABASE_INIT_SQL_URL`, `SSH_ALLOWED_CIDR` e `AWS_KEY_NAME`.
- `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER` e `TWILIO_CONTENT_SID`.

As credenciais AWS temporárias devem ser atualizadas quando a sessão da conta
de estudante expirar. Não versione `terraform.tfvars` nem credenciais AWS.

## Camada analítica Bronze → Silver → Gold e Grafana

A integração analítica usa o bucket existente `taotenshin-analise-<conta>`; não
cria, renomeia nem substitui buckets da aplicação. Os arquivos ficam separados
por prefixo nesse mesmo bucket:

- `bronze/`: captura original do Censo e da PNS.
- `silver/`: dados padronizados pelas Lambdas.
- `gold/`: arquivo agregado que alimenta o dashboard.

O bucket `taotenshin-backup-<conta>`, o RDS MySQL, os serviços da aplicação e
seus grupos de segurança permanecem separados da stack analítica. O Grafana
usa uma instância EC2 nova com PostgreSQL em container próprio; os dados Gold
são sincronizados do bucket existente a cada cinco minutos.

### Acesso e permissões

Configure o Secret `GRAFANA_ADMIN_PASSWORD` no repositório GitHub. Use uma
senha exclusiva de pelo menos 16 caracteres: letras, números, ponto, hífen ou
underscore. O workflow também precisa dos secrets e da Repository Variable
descritos acima.

O `LabRole` usado pelas Lambdas precisa permitir leitura dos objetos em
`analise/bronze/*` e `analise/silver/*`, escrita em `analise/silver/*` e
`analise/gold/*`, e gravação no CloudWatch. O Terraform configura a permissão
para o S3 invocar as Lambdas. O
`LabInstanceProfile` existente, configurado em
`AWS_EC2_INSTANCE_PROFILE_NAME`, precisa manter o acesso ECR da aplicação e
permitir `s3:GetObject` em `analise/gold/*` para o Grafana. O Terraform reutiliza
essas roles e não altera as políticas IAM existentes.

### Implantação e carga da Bronze

O state é persistido no bucket `taotenshin-backup-<conta>`, na chave
`terraform/ComboAnalizeApp.tfstate`, com criptografia e lock nativo do S3. O
workflow configura esse backend automaticamente. Não versione nem remova cópias
locais do state.

O perfil do laboratório bloqueia `s3:GetBucketObjectLockConfiguration`, que o
provider consulta ao gerenciar diretamente um bucket. Por isso, crie os dois
buckets nominais uma vez antes do primeiro `terraform init`; o Terraform os
consulta como data sources e administra versionamento, bloqueio de acesso
público e criptografia:

```powershell
$accountId = aws sts get-caller-identity --query Account --output text
$bucketNames = @("taotenshin-backup-$accountId", "taotenshin-analise-$accountId")
foreach ($name in $bucketNames) {
    aws s3api head-bucket --bucket $name --region us-east-1 2>$null
    if ($LASTEXITCODE -ne 0) {
        aws s3api create-bucket --bucket $name --region us-east-1
        if ($LASTEXITCODE -ne 0) { throw "Falha ao criar o bucket $name" }
    }
}
```

Para inicializar manualmente em um clone novo, use a mesma conta AWS e estes
parâmetros do backend:

```powershell
$stateBucket = "taotenshin-backup-$accountId"
terraform init -input=false `
  -backend-config="bucket=$stateBucket" `
  -backend-config="key=terraform/ComboAnalizeApp.tfstate" `
  -backend-config="region=us-east-1" `
  -backend-config="encrypt=true" `
  -backend-config="use_lockfile=true"
```

Após a implantação, capture e envie os dados Bronze:

```powershell
python -m pip install --disable-pip-version-check -r requirements-datalake.txt
$bucket = terraform output -raw analise_bucket_name
python .\scripts\bronze.py --bucket $bucket --region us-east-1
```

O envio da Bronze aciona a transformação Bronze→Silver; a criação dos objetos
Silver aciona Silver→Gold no mesmo bucket. A EC2 do Grafana atualiza o
PostgreSQL automaticamente em até cinco minutos.

Verifique os objetos e logs com:

```powershell
aws s3 ls "s3://$bucket/bronze/"
aws s3 ls "s3://$bucket/silver/"
aws s3 ls "s3://$bucket/gold/"
aws logs tail /aws/lambda/taotenshin-combo-silver-to-gold --since 30m
```

### Abrir o Grafana

```powershell
terraform output -raw grafana_url
```

Entre com o usuário `admin` e o Secret `GRAFANA_ADMIN_PASSWORD`. O dashboard
**Admin - Censo e PNS** mantém a tabela Gold e os gráficos comparativos.
Enquanto o acesso público estiver configurado em HTTP, a conexão não usa TLS;
não reutilize a senha em outros serviços.

A disposição dos painéis e as larguras da tabela são definidas em
`grafana/dashboards/admin-censo-pns.json`. Para preservar o PostgreSQL local da
EC2, alterações nesse arquivo não substituem a instância; em uma instância
existente, atualize o dashboard provisionado via SSM. Instâncias novas já usam
o JSON atual no bootstrap.

A EC2, o Elastic IP e o volume geram custos contínuos. Remover a infraestrutura
Terraform não apaga os buckets; os objetos Bronze, Silver e Gold continuam no
bucket `analise`.
