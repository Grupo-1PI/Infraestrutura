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
  value       = aws_s3_bucket.backup_geral.id
}

output "analise_bucket_name" {
  description = "Nome do bucket S3 de dados para analise."
  value       = aws_s3_bucket.analise.id
}
