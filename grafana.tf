locals {
  datalake_grafana_user_data = templatefile("${path.module}/ec2/user_data.sh.tftpl", {
    grafana_admin_password      = var.grafana_admin_password
    analise_bucket              = data.aws_s3_bucket.analise.id
    aws_account_id              = data.aws_caller_identity.current.account_id
    aws_region                  = data.aws_region.current.name
    dashboard_gzip_b64          = base64gzip(file("${path.module}/grafana/dashboards/admin-censo-pns.json"))
    clinic_dashboard_gzip_b64   = base64gzip(file("${path.module}/grafana/dashboards/clinic/operations.json"))
    dashboard_provider_gzip_b64 = base64gzip(file("${path.module}/grafana/provisioning/dashboards/provider.yml"))
    datasource_gzip_b64         = base64gzip(file("${path.module}/grafana/provisioning/datasources/postgres.yml"))
    postgres_init_gzip_b64      = base64gzip(file("${path.module}/grafana/postgres-init.sql"))
    sync_script_gzip_b64        = base64gzip(file("${path.module}/ec2/sync_gold.sh"))
    clinic_sync_script_gzip_b64 = base64gzip(file("${path.module}/ec2/sync_clinic.sh"))
  })
}

resource "aws_security_group" "grafana" {
  name        = "taotenshin-grafana-sg"
  description = "Public Grafana HTTP access; authentication is required."
  vpc_id      = aws_vpc.vpc_taotenshin.id

  ingress {
    description = "Grafana HTTP"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "taotenshin-grafana-sg"
  }
}

resource "aws_instance" "grafana" {
  ami                         = "ami-0b6d9d3d33ba97d99"
  instance_type               = var.grafana_instance_type
  iam_instance_profile        = var.ecr_instance_profile_name
  subnet_id                   = aws_subnet.publica_1.id
  vpc_security_group_ids      = [aws_security_group.grafana.id]
  associate_public_ip_address = true
  user_data                   = local.datalake_grafana_user_data
  user_data_replace_on_change = true

  lifecycle {
    # Dashboard updates must not replace the instance and its local PostgreSQL data.
    ignore_changes = [user_data]
  }

  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }

  root_block_device {
    encrypted             = true
    volume_size           = 20
    volume_type           = "gp3"
    delete_on_termination = true
  }

  tags = {
    Name = "taotenshin-grafana"
    Role = "grafana"
  }

  depends_on = [
    aws_route_table_association.publica_1,
    aws_s3_bucket_public_access_block.analise,
  ]
}

resource "aws_eip" "grafana" {
  domain = "vpc"

  tags = {
    Name = "taotenshin-grafana"
  }
}

resource "aws_eip_association" "grafana" {
  allocation_id = aws_eip.grafana.id
  instance_id   = aws_instance.grafana.id
}
