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
}
