# Datalake IBGE: Bronze → Silver → Gold

Este Terraform provisiona o fluxo do datalake e uma instância EC2 com o
dashboard Grafana do projeto `Analise-de-dados`.

## Arquitetura

1. Os buckets privados Bronze, Silver e Gold são criados ou reutilizados.
2. `scripts/bronze.py` envia os dados Bronze; a Lambda Bronze→Silver existente
   transforma os CSVs e os grava no bucket Silver.
3. Uma segunda Lambda executa a transformação de `scripts/gold.py` quando um
   CSV Silver é criado e grava `gold/censo-pns_gold.csv` no bucket Gold.
4. A EC2 executa PostgreSQL e Grafana em containers. Um timer busca a Gold no
   S3 a cada cinco minutos e atualiza a tabela consultada pelo dashboard
   original `Admin - Censo e PNS`.

O dashboard e seus arquivos de provisionamento estão em `grafana/`. Os dados
permanecem em buckets privados; a EC2 recebe somente acesso de leitura ao
objeto Gold por meio de um instance profile. O dashboard inclui um gráfico
comparativo de população total e estimativa de pessoas com dor por faixa etária,
além de uma tabela Gold em largura total.

## Pré-requisitos

- Windows com Git, Terraform >= 1.4, Python >= 3.10 e AWS CLI v2.
- Credenciais AWS autorizadas a criar buckets, Lambdas, notificações S3,
  instância EC2, security group e Elastic IP.
- O instance profile indicado em `ec2_instance_profile_name` já deve existir e
  permitir `s3:GetObject` no bucket Gold. O padrão é `LabInstanceProfile`.
- `LabRole` deve permitir leitura de Bronze e Silver, gravação em Silver e
  Gold e logs no CloudWatch.
- A conta/região precisa disponibilizar VPC padrão e AMIs Amazon Linux 2023.

No PowerShell:

```powershell
aws configure
aws sts get-caller-identity
Copy-Item terraform.tfvars.example terraform.tfvars
```

Edite `terraform.tfvars` antes de aplicar: substitua a senha demonstrativa por
uma senha exclusiva de pelo menos 16 caracteres (letras, números, ponto, hífen
ou underscore) e confirme o nome do instance profile existente. Não versione
`terraform.tfvars`.

```powershell
terraform init
terraform apply
```

O apply instala as dependências Python compatíveis com Linux/Python 3.12 para o
pacote da Lambda Gold, cria/reutiliza os buckets, configura as duas Lambdas e
envia os dados Bronze. O processamento Silver e Gold ocorre de forma
assíncrona; a EC2 pode levar alguns minutos para iniciar os containers e
sincronizar a Gold.

## Acessar o Grafana

Depois do apply:

```powershell
terraform output -raw grafana_url
terraform output -raw grafana_admin_user
terraform output -raw grafana_admin_password
```

Abra a URL no navegador e entre com o usuário `admin` e a senha configurada em
`terraform.tfvars`. O dashboard estará na pasta **Admin**, com o nome
**Admin - Censo e PNS**. O IP é reservado por Elastic IP e não muda quando a
instância reinicia.

**Atenção:** por escolha de configuração, o Grafana é acessível publicamente
por HTTP na porta 80, com autenticação obrigatória, mas sem criptografia TLS.
O tráfego, inclusive a senha de login, pode ser interceptado. Não reutilize
essa senha em outros serviços. Para proteger o acesso, substitua essa
configuração por HTTPS com domínio/certificado ou restrinja o security group ao
seu IP antes de usar dados sensíveis.

A EC2 fica ligada continuamente e gera custos de instância, disco, Elastic IP
e tráfego AWS. É uma instância única: reinicia automaticamente os containers,
mas não oferece alta disponibilidade. O state Terraform contém a senha e
outros identificadores; mantenha-o privado. A senha também é usada no
user-data da EC2.

## Diagnóstico

```powershell
$logs = terraform output -raw gold_log_group
aws logs tail $logs --since 30m
$instance = terraform output -raw grafana_instance_id
aws ec2 get-console-output --instance-id $instance --latest
```

Na EC2, os containers podem ser verificados com `docker ps` e seus logs com
`docker logs datalake-grafana` ou `docker logs datalake-postgres`. O timer de
sincronização pode ser inspecionado com
`systemctl status gold-sync.timer` e `journalctl -u gold-sync.service`.

Se a Lambda Gold iniciar antes de os dois arquivos Silver estarem disponíveis,
o erro aparecerá nos logs; uma nova notificação Silver ou uma nova execução da
ETL tentará novamente. A EC2 também tenta buscar a Gold a cada cinco minutos.

## Testes locais

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
terraform fmt -check
terraform validate
```

## Remover os recursos

```powershell
terraform destroy
```

O bootstrap não remove os buckets nem seus dados. Confirme que não são usados
por outro fluxo antes de removê-los manualmente.
