# 1. Grupo de subnets utilizado pelo RDS
resource "aws_db_subnet_group" "taotenshin" {
  name = "taotenshin-db-subnet-group"

  subnet_ids = [
    aws_subnet.banco_1.id,
    aws_subnet.banco_2.id
  ]

  tags = {
    Name = "taotenshin-db-subnet-group"
  }
}

# MySQL "utf8" suporta apenas uma parte do Unicode. utf8mb4 suporta o conjunto
# completo, incluindo acentos, emojis e caracteres de quatro bytes.
resource "aws_db_parameter_group" "taotenshin" {
  name   = "taotenshin-mysql80-utf8mb4"
  family = "mysql8.0"

  parameter {
    name         = "character_set_server"
    value        = "utf8mb4"
    apply_method = "pending-reboot"
  }

  parameter {
    name         = "collation_server"
    value        = "utf8mb4_unicode_ci"
    apply_method = "pending-reboot"
  }
}

# 2. Banco MySQL do projeto
resource "aws_db_instance" "taotenshin" {
  identifier                = "rds-taotenshin-db"
  engine                    = "mysql"
  engine_version            = "8.0"
  instance_class            = "db.t4g.micro"
  allocated_storage         = 20
  db_name                   = var.db_name
  username                  = var.db_username
  password                  = var.db_password
  parameter_group_name      = aws_db_parameter_group.taotenshin.name
  port                      = 3306
  db_subnet_group_name      = aws_db_subnet_group.taotenshin.name
  vpc_security_group_ids    = [aws_security_group.rds.id]
  publicly_accessible       = false
  skip_final_snapshot       = false
  final_snapshot_identifier = var.rds_final_snapshot_identifier

  # Backup automatico nativo do RDS (ponto de recuperacao adicional aos dumps
  # logicos gerados pelo Backend). Sem isto, backup_retention_period = 0
  # significa zero backups automaticos da AWS.
  backup_retention_period = 7
  backup_window           = "03:30-04:30" # depois do cron de dump (03:00)
  maintenance_window      = "sun:04:30-sun:05:30"

  tags = {
    Name = "rds-taotenshin-db"
  }
}
