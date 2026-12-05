#!/bin/bash
set -euo pipefail
umask 022

app_dir=/opt/datalake-grafana
set -a
. "$app_dir/.env"
set +a

csv_path="$app_dir/data/censo-pns_gold.csv"
temporary_path="$app_dir/data/.censo-pns_gold.csv.$$"
hash_path="$app_dir/data/.censo-pns_gold.sha256"
temporary_hash_path="$app_dir/data/.censo-pns_gold.sha256.$$"
trap 'rm -f "$temporary_path" "$temporary_hash_path"' EXIT

aws s3 cp \
  "s3://$ANALISE_BUCKET/gold/censo-pns_gold.csv" \
  "$temporary_path" \
  --region "$AWS_REGION"

header="$(head -n 1 "$temporary_path" | tr -d '\r')"
if ! printf '%s\n' "$header" | grep -q 'faixa_etaria,populacao_sao_caetano,prevalencia_dor_cronica_sp_pct,estimativa_pessoas_com_dor'; then
  echo "O objeto Gold tem um cabecalho inesperado." >&2
  exit 1
fi

current_hash="$(sha256sum "$temporary_path" | cut -d' ' -f1)"
if [ -f "$hash_path" ] && [ "$(cat "$hash_path")" = "$current_hash" ]; then
  exit 0
fi

for attempt in $(seq 1 60); do
  if docker exec datalake-postgres pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null 2>&1; then
    break
  fi
  if [ "$attempt" -eq 60 ]; then
    echo "PostgreSQL nao ficou pronto para importar Gold." >&2
    exit 1
  fi
  sleep 2
done

mv -f "$temporary_path" "$csv_path"
chmod 644 "$csv_path"
trap 'rm -f "$temporary_hash_path"' EXIT

docker exec -i datalake-postgres psql \
  --set=ON_ERROR_STOP=1 \
  --username="$POSTGRES_USER" \
  --dbname="$POSTGRES_DB" <<'SQL'
BEGIN;
TRUNCATE TABLE public.censo_pns_gold;
\copy public.censo_pns_gold (faixa_etaria, populacao_sao_caetano, prevalencia_dor_cronica_sp_pct, estimativa_pessoas_com_dor) FROM '/data/censo-pns_gold.csv' WITH (FORMAT CSV, HEADER TRUE, ENCODING 'UTF8')
COMMIT;
SQL

printf '%s\n' "$current_hash" > "$temporary_hash_path"
mv -f "$temporary_hash_path" "$hash_path"
trap - EXIT

echo "Tabela censo_pns_gold atualizada a partir do bucket Gold."
