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

### Backup do banco (Repository Variables + Secrets)

O workflow repassa as variaveis abaixo ao Terraform, que as injeta como
variavel de ambiente no container do backend (`docker run -e`). Variaveis
virtuais vazias usam o default do Terraform (ver `locals` em `ecr.tf`).

Repository Variables:

| Variavel | Default | O que controla |
|---|---|---|
| `BACKUP_ENABLED` | `true` | Liga/desliga o cron de backup |
| `BACKUP_CRON` | `0 0 3 * * *` | Quando o backup recorrente roda (cron do Spring, 6 campos) |
| `BACKUP_RETENTION_MONTHS` | `3` | Quanto tempo de dados fica no banco (meses) antes da limpeza |
| `BACKUP_TABELAS_COMPLETAS` | 21 tabelas | Do que o backup completo sera feito (lista CSV) |
| `BACKUP_TABELAS_AGENDAMENTO` | 11 tabelas | Do que o backup recorrente de agendamentos sera feito |
| `BACKUP_S3_PREFIX` | `backups` | Pasta dos dumps na bucket |
| `AWS_REGION` | `us-east-1` | Regiao do S3 |

Secrets:

- `BACKEND_AWS_ACCESS_KEY_ID` e `BACKEND_AWS_SECRET_ACCESS_KEY` - credenciais
  de um IAM **limitado a `s3:PutObject`/`s3:GetObject` na bucket
  `taotenshin-backup-<account_id>`** (criar via IAM Users/Policy). Se nao
  estiverem definidos, o container usa o instance profile da EC2.
- Nao reutilize as chaves `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` do
  workflow: elas sao temporarias (`AWS_SESSION_TOKEN`) e expiram.

Tambem vale confirmar no `rds.tf` que o RDS tem `backup_retention_period = 7`
(backups automaticos nativos da AWS) alem dos dumps logicos do backend.

`AWS_TERRAFORM_ROLE_ARN` nao e usado pelo workflow atual. Os repositorios ECR
sao consultados pelo Terraform e permanecem intactos durante a operação
`destroy`.

O workflow `.github/workflows/terraform.yml` é iniciado manualmente
(`workflow_dispatch`). Selecione `apply` para executar `plan` e `apply`, ou
`destroy` para remover a infraestrutura da stack. Os buckets S3 e seus dados
são preservados. Ambas as operações usam o ambiente `production`, sujeito às
aprovações configuradas no GitHub. Os fluxos de `apply` e `destroy` preparam o
pacote Gold antes de executar Terraform;
no `apply`, os ZIPs das Lambdas são transferidos do job de plan para o job de
apply. Se o grupo de parâmetros MySQL já existir na AWS mas não estiver no
state, o plan o importa antes de calcular as mudanças.
Antes do destroy, o workflow executa um plan/apply direcionado ao RDS para
gravar no state um identificador de snapshot final exclusivo daquela tentativa.
Em seguida, o destroy usa esse valor; snapshots de execuções anteriores são
preservados.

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
`analise/bronze/*`, `analise/silver/*` e
`backup/backups/agendamentos/*` (`s3:GetObject`), listar o prefixo
`backups/agendamentos/` no bucket de backup (`s3:ListBucket` com condição de
prefixo), escrita em `analise/silver/*`, `analise/gold/*` e `analise/clinic/*`,
e gravação no CloudWatch. A Lambda histórica percorre todos os arquivos `.sql`
desse prefixo sempre que um novo dump chega. O Terraform configura a permissão
para o S3 invocar as Lambdas. O
`LabInstanceProfile` existente, configurado em
`AWS_EC2_INSTANCE_PROFILE_NAME`, precisa manter o acesso ECR da aplicação e
permitir `s3:GetObject` em `analise/gold/*` e `analise/clinic/*` para o Grafana.
O Terraform reutiliza essas roles e não altera as políticas IAM existentes.

Para a consolidação histórica, a policy do `LabRole` deve incluir uma permissão
de listagem restrita ao prefixo e leitura dos arquivos atuais, além das
permissões já necessárias às outras Lambdas:

```json
{
  "Effect": "Allow",
  "Action": "s3:ListBucket",
  "Resource": "arn:aws:s3:::taotenshin-backup-<conta>",
  "Condition": {
    "StringLike": {
      "s3:prefix": ["backups/agendamentos/", "backups/agendamentos/*"]
    }
  }
}
```

Também é necessário `s3:GetObject` em
`arn:aws:s3:::taotenshin-backup-<conta>/backups/agendamentos/*`.

A operação `destroy` não remove `LabRole`, `LabInstanceProfile` nem outros
recursos compartilhados preexistentes da conta.

### Implantação e carga da Bronze

O state é persistido no bucket `taotenshin-backup-<conta>`, na chave
`terraform/ComboAnalizeApp.tfstate`, com criptografia e lock nativo do S3. Ele
guarda o mapeamento entre a infraestrutura e o Terraform; o S3 é necessário
porque os runners do GitHub Actions são temporários e não compartilham arquivos
locais. O state pode conter valores sensíveis, por isso o bucket é privado e
não deve ser versionado no Git.

Depois do `terraform apply`, o workflow espera a ETL produzir o arquivo Gold e
consulta o datasource PostgreSQL do Grafana até confirmar que a tabela
`censo_pns_gold` contém dados. O job só termina com sucesso quando essa leitura
funciona; se exceder o tempo limite, confira a permissão `s3:GetObject` do
instance profile e os logs do serviço `gold-sync` na EC2.

### Dashboard histórico da equipe

Após o `apply` terminar, envie os arquivos de backup para o bucket de backup no
caminho:

```text
s3://taotenshin-backup-<conta>/backups/agendamentos/backup-agendamentos-20261205-190605.sql
```

A cada upload de um arquivo `.sql`, a Lambda
`taotenshin-clinic-backup-aggregator` percorre todos os dumps atuais em
`backups/agendamentos/`, deduplica agendamentos repetidos entre backups semanais
por ID do agendamento e ID do cliente, e considera a situação do snapshot mais
recente. Agendamentos antigos que deixarem de aparecer em dumps posteriores
continuam no histórico. O resultado contém apenas contagens mensais, por dia
da semana, hora e sala, além de taxas de conclusão/cancelamento/ausência,
clientes distintos por mês e a quantidade de arquivos lidos.

O agregado atualizado é gravado em
`s3://taotenshin-analise-<conta>/clinic/appointments/aggregates-v2.json`.
Identificadores usados na deduplicação, nomes, contatos, endereços, senhas,
observações e dados financeiros não são publicados. A EC2 do Grafana lê apenas
esse JSON agregado, nunca os dumps SQL. A sincronização para o PostgreSQL ocorre
em até cinco minutos.

No Grafana, abra a pasta **Equipe** e o dashboard **Equipe - Histórico de
Agendamentos**. Ele abre no ano atual e mostra total de agendamentos, taxa de
cancelamento, taxa de não comparecimento, taxa de conclusão, evolução mensal e
anual por situação, demanda por dia da semana e hora, uso das salas, clientes
distintos por mês e quantos arquivos foram consolidados. O seletor de período
filtra todos os painéis por meses completos que intersectam o intervalo
selecionado; os dados são agregados por mês para proteger a privacidade. O
dashboard continua separado da visualização Censo/PNS.

O arquivo `samples/backup-agendamentos-historico-sintetico.sql` contém milhares
de agendamentos fictícios de 2019 a 2026 para validar a aparência da dashboard.
Ele não é restaurável no banco de produção e não contém dados pessoais. Se
enviado ao prefixo de produção, seus dados sintéticos passam a fazer parte do
histórico consolidado; remova esse arquivo do bucket depois do teste para não
misturá-lo permanentemente com os dados reais. A exclusão de um arquivo `.sql`
nesse prefixo também aciona a consolidação, que refaz as métricas sem o arquivo
removido.

Para enviar o arquivo sintético para teste pelo PowerShell, na raiz do
repositório:

```powershell
$accountId = aws sts get-caller-identity --query Account --output text
$bucket = "taotenshin-backup-$accountId"
aws s3 cp .\samples\backup-agendamentos-historico-sintetico.sql `
  "s3://$bucket/backups/agendamentos/backup-agendamentos-historico-sintetico.sql" `
  --region us-east-1
```

Envie também o dump real guardado localmente se quiser incluir aqueles
agendamentos. Após validar a dashboard, remova o arquivo sintético do prefixo
`backups/agendamentos/`; a Lambda recalculará o histórico a partir dos demais
dumps.

O perfil do laboratório bloqueia `s3:GetBucketObjectLockConfiguration`, que o
provider consulta ao gerenciar diretamente um bucket. Por isso, os buckets são
consultados como data sources e o Terraform administra versionamento, bloqueio
de acesso público e criptografia. No fluxo de `apply`, o job de plan cria os
buckets `backup` e `analise` se estiverem ausentes, antes do `terraform init`;
as credenciais AWS do GitHub precisam permitir verificar e criar buckets. Para
executar o Terraform manualmente, crie-os antes do `terraform init` com:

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

Para remover a infraestrutura pelo GitHub Actions, inicie o workflow nesta
branch, selecione `destroy` e escreva exatamente `DESTROY` no campo de
confirmação. O job executa
`terraform destroy` para remover os recursos gerenciados pelo Terraform. Os
buckets `analise` e `backup` não são removidos nem têm seus objetos, versões,
marcadores ou uploads multipart alterados; isso preserva também os dados Bronze,
Silver e Gold, os dumps em `backups/` e o state remoto. Os repositórios ECR e
suas imagens também permanecem. A operação requer a aprovação do ambiente
`production`; os dados nos buckets permanecem disponíveis para um deploy futuro.
A cobrança pelo armazenamento S3 pode continuar enquanto esses dados existirem.

Se o bucket/state já tiver sido apagado manualmente, selecione também
`recover_without_state`. Esse caminho de emergência remove recursos da stack
pelos nomes/tags conhecidos, verifica a conta AWS antes de agir e preserva os
buckets S3, seus dados, os repositórios ECR, `LabRole`, `LabInstanceProfile` e
snapshots RDS. Se algum recurso não puder ser removido, o workflow falha. Não
use esse modo para recuperar ou reconciliar uma stack que ainda queira manter.

O `terraform destroy` executado sozinho não apaga buckets consultados como data
sources. O workflow também os preserva porque o perfil do laboratório não tem
permissão para apagar buckets e versões. Para um novo deploy, os buckets e
objetos existentes continuam disponíveis. Os repositórios ECR precisam existir
e conter as imagens da aplicação; se tiverem sido removidos separadamente,
recrie-os e publique as imagens antes do `apply`.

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

Antes de executar `terraform plan` ou `terraform apply` manualmente, empacote a
Lambda Gold:

```powershell
python .\scripts\package_gold_lambda.py `
  --package-dir .\.terraform\datalake_gold_lambda `
  --source .\scripts\gold.py `
  --requirements .\requirements-lambda.txt
```

No `apply`, o workflow verifica se os dados esperados existem nos prefixos
Bronze, Silver e Gold. Se estiverem ausentes, instala as dependências, executa a
carga Bronze e aguarda até 45 minutos pela geração do Gold. Se todos os objetos
já existirem, pula a recarga para evitar baixar novamente os microdados grandes
da PNS em todo apply. Para executar essa carga manualmente:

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

A EC2, o Elastic IP e o volume geram custos contínuos enquanto a stack está
ativa. A operação `destroy` do workflow remove a infraestrutura gerenciada, mas
preserva os buckets `analise` e `backup` e todos os seus dados, incluindo Bronze,
Silver, Gold, dumps e state. Os repositórios ECR também são preservados.
