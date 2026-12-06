variable "frontend_repository_name" {
  description = "Nome do repositorio ECR do frontend."
  type        = string
  default     = "tao-tenshin-frontend"
}

variable "backend_repository_name" {
  description = "Nome do repositorio ECR do backend."
  type        = string
  default     = "tao-tenshin-backend"
}

variable "filamq_repository_name" {
  description = "Nome do repositorio ECR do filaMQ."
  type        = string
  default     = "tao-tenshin-filamq"
}

variable "image_tag" {
  description = "Tag publicada no ECR consumida pelas instancias."
  type        = string
  default     = "latest"
}
variable "ecr_instance_profile_name" {
  description = "Instance profile ja existente com permissao de pull no ECR."
  type        = string
  default     = null
}
variable "db_name" {
  description = "Nome do banco MySQL criado no RDS."
  type        = string
  default     = "taotenshin"
}

variable "db_username" {
  description = "Usuario administrador da aplicacao no RDS."
  type        = string
  default     = "taotenshin"
}

variable "rds_final_snapshot_identifier" {
  description = "Identificador do snapshot final do RDS criado durante o destroy."
  type        = string
  default     = "rds-taotenshin-db-final"
}

variable "db_password" {
  description = "Senha do RDS. Nao a versione no Git."
  type        = string
  sensitive   = true
}

variable "jwt_secret" {
  description = "Segredo JWT do backend, em Base64 e com no minimo 32 bytes."
  type        = string
  sensitive   = true
}

variable "database_init_sql_url" {
  description = "URL raw HTTPS do script SQL que inicializa o banco vazio."
  type        = string
}

variable "ssh_allowed_cidr" {
  description = "CIDR autorizado a acessar SSH nos frontends, por exemplo 203.0.113.10/32."
  type        = string
}

variable "key_name" {
  description = "Nome do Key Pair ja criado na AWS."
  type        = string
  default     = "vockey"
}

variable "twilio_account_sid" {
  description = "Account SID da Twilio."
  type        = string
  sensitive   = true
}

variable "twilio_auth_token" {
  description = "Auth Token da Twilio."
  type        = string
  sensitive   = true
}

variable "twilio_phone_number" {
  description = "Numero da Twilio (formato E.164, ex: +17372508034)."
  type        = string
  sensitive   = true
}

variable "twilio_content_sid" {
  description = "Content SID do template WhatsApp aprovado na Twilio."
  type        = string
  sensitive   = true
}

variable "grafana_admin_password" {
  description = "Senha forte e exclusiva para o Grafana; configure como secret, nao no codigo."
  type        = string
  sensitive   = true

  validation {
    condition     = can(regex("^[A-Za-z0-9._-]{16,128}$", var.grafana_admin_password))
    error_message = "Use entre 16 e 128 letras, numeros, pontos, hifens ou underscores."
  }
}

variable "grafana_instance_type" {
  description = "Tipo da instancia dedicada ao Grafana."
  type        = string
  default     = "t3.small"
}
# --- Backup do banco (injetado como variavel de ambiente no container do backend) ---
# Os defaults vazios sao normalizados nos locals de ecr.tf: variaveis do GitHub
# nao definidas nao quebram o deploy (ver workflow terraform.yml).

variable "backup_enabled" {
  description = "Liga/desliga o cron de backup no backend (true/false)."
  type        = string
  default     = ""
}

variable "backup_cron" {
  description = "Cron do Spring (6 campos) do backup recorrente de agendamentos. Ex.: 0 0 3 * * * = 03:00 diariamente."
  type        = string
  default     = ""
}

variable "backup_retention_months" {
  description = "Quantos meses de agendamentos sao mantidos no banco antes da limpeza automatica."
  type        = string
  default     = ""
}

variable "backup_tabelas_completas" {
  description = "Lista (CSV) das tabelas incluidas no backup completo do banco."
  type        = string
  default     = ""
}

variable "backup_tabelas_agendamento" {
  description = "Lista (CSV) das tabelas incluidas no backup recorrente de agendamentos (nucleo + contexto)."
  type        = string
  default     = ""
}

variable "backup_s3_prefix" {
  description = "Prefixo (pasta) dos dumps dentro da bucket de backup do S3."
  type        = string
  default     = ""
}

variable "app_aws_access_key_id" {
  description = "AWS_ACCESS_KEY_ID de um IAM limitado a s3:PutObject na bucket de backup (Secrets do GitHub)."
  type        = string
  sensitive   = true
  default     = ""
}

variable "app_aws_secret_access_key" {
  description = "AWS_SECRET_ACCESS_KEY correspondente ao app_aws_access_key_id."
  type        = string
  sensitive   = true
  default     = ""
}

variable "app_aws_region" {
  description = "Regiao AWS usada pelo backend para gravar os backups no S3."
  type        = string
  default     = "us-east-1"
}
