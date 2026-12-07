data "aws_iam_role" "datalake_lambda_execution" {
  name = "LabRole"
}

data "archive_file" "datalake_silver" {
  type        = "zip"
  source_file = "${path.module}/scripts/silver.py"
  output_path = "${path.module}/.terraform/datalake_silver_lambda.zip"
}

data "archive_file" "datalake_gold" {
  type        = "zip"
  source_dir  = "${path.module}/.terraform/datalake_gold_lambda"
  output_path = "${path.module}/.terraform/datalake_gold_lambda.zip"
}

data "archive_file" "clinic_backup" {
  type        = "zip"
  source_file = "${path.module}/scripts/clinic_backup.py"
  output_path = "${path.module}/.terraform/clinic_backup_lambda.zip"
}

resource "aws_cloudwatch_log_group" "datalake_silver" {
  name              = "/aws/lambda/taotenshin-combo-bronze-to-silver"
  retention_in_days = 7
}

resource "aws_cloudwatch_log_group" "datalake_gold" {
  name              = "/aws/lambda/taotenshin-combo-silver-to-gold"
  retention_in_days = 7
}

resource "aws_cloudwatch_log_group" "clinic_backup" {
  name              = "/aws/lambda/taotenshin-clinic-backup-aggregator"
  retention_in_days = 14
}

resource "aws_lambda_function" "datalake_silver" {
  function_name    = "taotenshin-combo-bronze-to-silver"
  role             = data.aws_iam_role.datalake_lambda_execution.arn
  runtime          = "python3.12"
  handler          = "silver.lambda_handler"
  filename         = data.archive_file.datalake_silver.output_path
  source_code_hash = data.archive_file.datalake_silver.output_base64sha256
  timeout          = 900
  memory_size      = 1024

  ephemeral_storage {
    size = 2048
  }

  environment {
    variables = {
      ANALISE_BUCKET          = data.aws_s3_bucket.analise.id
      BUCKET_OWNER_ACCOUNT_ID = data.aws_caller_identity.current.account_id
    }
  }

  depends_on = [aws_cloudwatch_log_group.datalake_silver]
}

resource "aws_lambda_function" "datalake_gold" {
  function_name    = "taotenshin-combo-silver-to-gold"
  role             = data.aws_iam_role.datalake_lambda_execution.arn
  runtime          = "python3.12"
  handler          = "gold.lambda_handler"
  filename         = data.archive_file.datalake_gold.output_path
  source_code_hash = data.archive_file.datalake_gold.output_base64sha256
  timeout          = 900
  memory_size      = 4096

  ephemeral_storage {
    size = 4096
  }

  environment {
    variables = {
      ANALISE_BUCKET          = data.aws_s3_bucket.analise.id
      BUCKET_OWNER_ACCOUNT_ID = data.aws_caller_identity.current.account_id
    }
  }

  depends_on = [aws_cloudwatch_log_group.datalake_gold]
}

resource "aws_lambda_function" "clinic_backup" {
  function_name    = "taotenshin-clinic-backup-aggregator"
  role             = data.aws_iam_role.datalake_lambda_execution.arn
  runtime          = "python3.12"
  handler          = "clinic_backup.lambda_handler"
  filename         = data.archive_file.clinic_backup.output_path
  source_code_hash = data.archive_file.clinic_backup.output_base64sha256
  timeout          = 900
  memory_size      = 1024

  ephemeral_storage {
    size = 1024
  }

  environment {
    variables = {
      BACKUP_BUCKET           = data.aws_s3_bucket.backup_geral.id
      ANALISE_BUCKET          = data.aws_s3_bucket.analise.id
      BUCKET_OWNER_ACCOUNT_ID = data.aws_caller_identity.current.account_id
    }
  }

  depends_on = [aws_cloudwatch_log_group.clinic_backup]
}

resource "aws_lambda_permission" "datalake_bronze" {
  statement_id   = "AllowAnaliseBucketBronzeInvoke"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.datalake_silver.function_name
  principal      = "s3.amazonaws.com"
  source_arn     = data.aws_s3_bucket.analise.arn
  source_account = data.aws_caller_identity.current.account_id
}

resource "aws_lambda_permission" "datalake_silver" {
  statement_id   = "AllowAnaliseBucketSilverInvoke"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.datalake_gold.function_name
  principal      = "s3.amazonaws.com"
  source_arn     = data.aws_s3_bucket.analise.arn
  source_account = data.aws_caller_identity.current.account_id
}

resource "aws_lambda_permission" "clinic_backup" {
  statement_id   = "AllowBackupBucketClinicAggregation"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.clinic_backup.function_name
  principal      = "s3.amazonaws.com"
  source_arn     = data.aws_s3_bucket.backup_geral.arn
  source_account = data.aws_caller_identity.current.account_id
}

resource "aws_s3_bucket_notification" "analise_datalake" {
  bucket = data.aws_s3_bucket.analise.id

  lambda_function {
    lambda_function_arn = aws_lambda_function.datalake_silver.arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "bronze/"
  }

  lambda_function {
    lambda_function_arn = aws_lambda_function.datalake_gold.arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "silver/"
  }

  depends_on = [
    aws_lambda_permission.datalake_bronze,
    aws_lambda_permission.datalake_silver,
    aws_s3_bucket_public_access_block.analise,
  ]
}

resource "aws_s3_bucket_notification" "backup_agendamentos" {
  bucket = data.aws_s3_bucket.backup_geral.id

  lambda_function {
    lambda_function_arn = aws_lambda_function.clinic_backup.arn
    events              = ["s3:ObjectCreated:*", "s3:ObjectRemoved:*"]
    filter_prefix       = "backups/agendamentos/"
    filter_suffix       = ".sql"
  }

  depends_on = [
    aws_lambda_permission.clinic_backup,
    aws_s3_bucket_public_access_block.backup_geral,
  ]
}
