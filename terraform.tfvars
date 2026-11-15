# Copie este arquivo como terraform.tfvars e preencha os valores.
# terraform.tfvars esta no .gitignore e nao deve ser enviado ao Git.

frontend_repository_name = "tao-tenshin-frontend"
backend_repository_name  = "tao-tenshin-backend"
filamq_repository_name   = "tao-tenshin-filamq"
image_tag                = "latest"
database_init_sql_url    = "https://raw.githubusercontent.com/Grupo-1PI/Banco-de-dados/refs/heads/production/script_completo.sql"

db_name     = "taotenshin"
db_username = "taotenshin"
db_password = "TaoTenshin2026SenhaForte123"
jwt_secret  = "TaoTenshinJWT2026SenhaSeguraComMaisDe32Chars"

twilio_account_sid  = ""
twilio_auth_token   = ""
twilio_phone_number = ""
twilio_content_sid  = ""

# Descubra em https://checkip.amazonaws.com e acrescente /32.
ssh_allowed_cidr          = "203.0.113.10/32"
key_name                  = "vockey"
ecr_instance_profile_name = "LabInstanceProfile"