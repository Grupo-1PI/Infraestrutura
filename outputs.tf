output "application_url" {
  description = "URL publica da aplicacao. A API fica no mesmo endereco, sob /api."
  value       = "http://${aws_lb.taotenshin.dns_name}"
}

output "rds_endpoint" {
  description = "Endpoint privado do RDS, usado somente para diagnostico administrativo."
  value       = aws_db_instance.taotenshin.address
}

output "frontend_ecr_repository_url" {
  description = "URL do repositorio ECR do frontend."
  value       = data.aws_ecr_repository.frontend.repository_url
}

output "backend_ecr_repository_url" {
  description = "URL do repositorio ECR do backend."
  value       = data.aws_ecr_repository.backend.repository_url
}

output "filamq_ecr_repository_url" {
  description = "URL do repositorio ECR do filaMQ."
  value       = data.aws_ecr_repository.filamq.repository_url
}

output "backup_bucket_name" {
  description = "Nome do bucket S3 de backup geral."
  value       = data.aws_s3_bucket.backup_geral.id
}

output "analise_bucket_name" {
  description = "Nome do bucket S3 de dados para analise."
  value       = data.aws_s3_bucket.analise.id
}

output "datalake_silver_lambda_name" {
  description = "Lambda que transforma bronze/ em silver/ no bucket de analise existente."
  value       = aws_lambda_function.datalake_silver.function_name
}

output "datalake_gold_lambda_name" {
  description = "Lambda que transforma silver/ em gold/ no bucket de analise existente."
  value       = aws_lambda_function.datalake_gold.function_name
}

output "datalake_gold_log_group" {
  description = "CloudWatch log group da ETL Silver-to-Gold."
  value       = aws_cloudwatch_log_group.datalake_gold.name
}

output "clinic_backup_lambda_name" {
  description = "Lambda que agrega os dumps SQL do prefixo backups/agendamentos/."
  value       = aws_lambda_function.clinic_backup.function_name
}

output "grafana_url" {
  description = "URL HTTP do Grafana no Elastic IP dedicado."
  value       = "http://${aws_eip.grafana.public_ip}"
}

output "grafana_instance_id" {
  description = "ID da instancia EC2 dedicada ao Grafana."
  value       = aws_instance.grafana.id
}
