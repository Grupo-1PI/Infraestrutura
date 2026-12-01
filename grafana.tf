data "aws_ami" "amazon_linux" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["al2023-ami-2023.*-kernel-6.*-x86_64"]
  }

  filter {
    name   = "architecture"
    values = ["x86_64"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

data "aws_vpc" "default" {
  default = true
}

data "aws_iam_instance_profile" "grafana" {
  name = var.ec2_instance_profile_name
}

locals {
  grafana_user_data = templatefile("${path.module}/ec2/user_data.sh.tftpl", {
    grafana_admin_password      = var.grafana_admin_password
    gold_bucket                 = local.gold_bucket_name
    aws_region                  = var.aws_region
    dashboard_gzip_b64          = base64gzip(file("${path.module}/grafana/dashboards/admin-censo-pns.json"))
    dashboard_provider_gzip_b64 = base64gzip(file("${path.module}/grafana/provisioning/dashboards/provider.yml"))
    datasource_gzip_b64         = base64gzip(file("${path.module}/grafana/provisioning/datasources/postgres.yml"))
    postgres_init_gzip_b64      = base64gzip(file("${path.module}/grafana/postgres-init.sql"))
    sync_script_gzip_b64        = base64gzip(file("${path.module}/ec2/sync_gold.sh"))
  })
}

resource "aws_security_group" "grafana" {
  name        = "${var.bucket_prefix}-grafana"
  description = "Grafana web access; authentication is required."
  vpc_id      = data.aws_vpc.default.id

  ingress {
    description = "Grafana HTTP (user-selected public access)"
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
    Name = "${var.bucket_prefix}-grafana"
  }
}

resource "aws_instance" "grafana" {
  ami                         = data.aws_ami.amazon_linux.id
  instance_type               = var.grafana_instance_type
  iam_instance_profile        = data.aws_iam_instance_profile.grafana.name
  vpc_security_group_ids      = [aws_security_group.grafana.id]
  associate_public_ip_address = true
  user_data                   = local.grafana_user_data
  user_data_replace_on_change = true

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
    Name = "${var.bucket_prefix}-grafana"
  }

  depends_on = [aws_s3_bucket_public_access_block.taotenshin_gold]
}

resource "aws_eip" "grafana" {
  domain = "vpc"

  tags = {
    Name = "${var.bucket_prefix}-grafana"
  }
}

resource "aws_eip_association" "grafana" {
  allocation_id = aws_eip.grafana.id
  instance_id   = aws_instance.grafana.id
}
