output "bronze_bucket" {
  value = local.bronze_bucket_name
}

output "silver_bucket" {
  value = local.silver_bucket_name
}

output "gold_bucket" {
  value = local.gold_bucket_name
}

output "silver_lambda_name" {
  value = aws_lambda_function.silver.function_name
}

output "gold_lambda_name" {
  value = aws_lambda_function.gold.function_name
}

output "silver_log_group" {
  value = aws_cloudwatch_log_group.silver.name
}

output "gold_log_group" {
  value = aws_cloudwatch_log_group.gold.name
}

output "grafana_url" {
  value = "http://${aws_eip.grafana.public_ip}"
}

output "grafana_admin_user" {
  value = "admin"
}

output "grafana_admin_password" {
  value     = var.grafana_admin_password
  sensitive = true
}

output "grafana_instance_id" {
  value = aws_instance.grafana.id
}

output "grafana_public_ip" {
  value = aws_eip.grafana.public_ip
}
