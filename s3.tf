# 1. Bucket de backup geral do projeto
resource "aws_s3_bucket" "backup_geral" {
  bucket        = "taotenshin-backup-${data.aws_caller_identity.current.account_id}"
  force_destroy = false

  tags = {
    Name = "taotenshin-backup"
  }
}

resource "aws_s3_bucket_versioning" "backup_geral" {
  bucket = aws_s3_bucket.backup_geral.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_public_access_block" "backup_geral" {
  bucket = aws_s3_bucket.backup_geral.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# 2. Bucket com dados destinados a analise
resource "aws_s3_bucket" "analise" {
  bucket        = "taotenshin-analise-${data.aws_caller_identity.current.account_id}"
  force_destroy = false

  tags = {
    Name = "taotenshin-analise"
  }
}

resource "aws_s3_bucket_versioning" "analise" {
  bucket = aws_s3_bucket.analise.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_public_access_block" "analise" {
  bucket = aws_s3_bucket.analise.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# 3. Criptografia em repouso (SSE-S3) nas duas buckets
resource "aws_s3_bucket_server_side_encryption_configuration" "backup_geral" {
  bucket = aws_s3_bucket.backup_geral.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "analise" {
  bucket = aws_s3_bucket.analise.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# 4. Endpoint gateway do S3 na route table das subnets do banco.
#    Os recursos na mesma sub-net do RDS alcancam as buckets de forma
#    privada, sem trafegar pela NAT Gateway ou pela internet.
resource "aws_vpc_endpoint" "s3" {
  vpc_id            = aws_vpc.vpc_taotenshin.id
  service_name      = "com.amazonaws.${data.aws_region.current.name}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [aws_route_table.banco.id]

  tags = {
    Name = "taotenshin-s3-endpoint"
  }
}
