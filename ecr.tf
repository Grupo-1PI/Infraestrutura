data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

data "aws_ecr_repository" "frontend" {
  name = var.frontend_repository_name
}

data "aws_ecr_repository" "backend" {
  name = var.backend_repository_name
}

data "aws_ecr_repository" "filamq" {
  name = var.filamq_repository_name
}

locals {
  ecr_registry   = "${data.aws_caller_identity.current.account_id}.dkr.ecr.${data.aws_region.current.name}.amazonaws.com"
  frontend_image = "${data.aws_ecr_repository.frontend.repository_url}:${var.image_tag}"
  backend_image  = "${data.aws_ecr_repository.backend.repository_url}:${var.image_tag}"
  filamq_image   = "${data.aws_ecr_repository.filamq.repository_url}:${var.image_tag}"

  # Backup do banco: variaveis do GitHub com fallback para os mesmos defaults
  # do Backend/application.properties (GitHub vars vazias nao quebram o deploy).
  backup_enabled             = var.backup_enabled != "" ? var.backup_enabled : "true"
  backup_cron                = var.backup_cron != "" ? var.backup_cron : "0 0 3 * * *"
  backup_retention_months    = var.backup_retention_months != "" ? var.backup_retention_months : "3"
  backup_tabelas_completas   = var.backup_tabelas_completas != "" ? var.backup_tabelas_completas : "endereco,cargo,usuario,especialidade,permissoes,sala,servico,status,cliente,funcionario,permissoes_cargo,especialidade_servico,sala_servico,funcionario_especialidade,agenda_funcionario,agenda_excecao,agendamento,funcionario_agendamento,atendimento_servico,triagem_pergunta,triagem_resposta"
  backup_tabelas_agendamento = var.backup_tabelas_agendamento != "" ? var.backup_tabelas_agendamento : "endereco,usuario,cliente,sala,status,servico,cargo,funcionario,agendamento,funcionario_agendamento,atendimento_servico"
  backup_s3_prefix           = var.backup_s3_prefix != "" ? var.backup_s3_prefix : "backups"
}
