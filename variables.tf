variable "aws_region" {
  description = "Regiao dos buckets e da Lambda."
  type        = string
  default     = "us-east-1"
}

variable "bucket_prefix" {
  description = "Prefixo dos buckets Bronze e Silver; conta e regiao sao acrescentadas ao nome."
  type        = string
  default     = "taotenshin"

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{1,14}[a-z0-9]$", var.bucket_prefix))
    error_message = "Use de 3 a 16 caracteres: letras minusculas, numeros e hifens; sem hifens nas pontas."
  }
}

variable "python_executable" {
  description = "Comando do Python instalado localmente, usado para preparar o ambiente virtual."
  type        = string
  default     = "python"
}

variable "ec2_instance_profile_name" {
  description = "Nome do instance profile da EC2 com permissao s3:GetObject no bucket Gold."
  type        = string
  default     = "LabInstanceProfile"
}

variable "grafana_admin_password" {
  description = "Senha forte para o usuario admin do Grafana (minimo 16 caracteres alfanumericos, hifens, pontos ou underscores)."
  type        = string
  sensitive   = true

  validation {
    condition = (
      can(regex("^[A-Za-z0-9._-]{16,128}$", var.grafana_admin_password))
    )
    error_message = "Use uma senha nao demonstrativa com 16 a 128 letras, numeros, pontos, hifens ou underscores."
  }
}

variable "grafana_instance_type" {
  description = "Tipo da instancia EC2 que hospeda Grafana e PostgreSQL."
  type        = string
  default     = "t3.small"
}
