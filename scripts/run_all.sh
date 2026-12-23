#!/usr/bin/env bash
# PolicyRadar — one-command local bootstrap
#
#   bash scripts/run_all.sh
#
# 1) (optional) clone kgs3770/laws-radar reference data if missing
# 2) migrate SQLite schema
# 3) ETL  : laws-radar CSVs -> data/policyradar.sqlite3   (~45s)
# 4) analytics: TF-IDF + KMeans + MDS + cosine + trends    (~30s)
# 5) print the command to launch the dashboard
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

LAWS_RADAR_DIR="${LAWS_RADAR_DIR:-$ROOT/../laws-radar-ref}"

if [ ! -d "$LAWS_RADAR_DIR/_01_save_bill_ids" ]; then
  echo "[policy-radar] laws-radar 데이터가 없어 클론합니다 → $LAWS_RADAR_DIR"
  mkdir -p "$(dirname "$LAWS_RADAR_DIR")"
  git clone --depth 1 https://github.com/kgs3770/laws-radar.git "$LAWS_RADAR_DIR"
fi

python3 manage.py migrate --noinput
python3 scripts/ingest_laws_radar.py --source "$LAWS_RADAR_DIR"
LOKY_MAX_CPU_COUNT="${LOKY_MAX_CPU_COUNT:-2}" python3 scripts/build_analytics.py

echo
echo "[policy-radar] 완료! 아래 명령으로 대시보드를 실행하세요:"
echo "    python3 manage.py runserver 127.0.0.1:8000"
echo "    → http://127.0.0.1:8000/"
