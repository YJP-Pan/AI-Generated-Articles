#!/usr/bin/env bash
#
# 備份與還原：資料庫 + .env。這兩個檔案刻意不在版控裡
# （.env 有金鑰、資料庫有已產出的內容），所以搬到新主機要靠這支。
#
#   ./backup.sh                    建立備份檔
#   ./backup.sh --no-env           只備份資料庫，不含金鑰
#   ./backup.sh restore <檔案>      還原到目前這台
#
set -euo pipefail
cd "$(dirname "$0")"

DB="backend/cyber.db"
ENV="backend/.env"
PY="backend/.venv/bin/python"
[ -x "$PY" ] || PY=python3

snapshot() {  # SQLite 線上快照：伺服器在跑也能取得一致的複本
  "$PY" - "$1" "$2" <<'PYEOF'
import sqlite3, sys
src, dst = sys.argv[1], sys.argv[2]
s = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
d = sqlite3.connect(dst)
with d:
    s.backup(d)          # 用 SQLite 的備份 API，不是直接複製檔案
d.close(); s.close()
PYEOF
}

case "${1:-backup}" in
  restore)
    ARCHIVE="${2:-}"
    [ -n "$ARCHIVE" ] && [ -f "$ARCHIVE" ] || { echo "用法：./backup.sh restore <備份檔.tar.gz>"; exit 1; }

    if [ -f "$DB" ]; then
      echo "⚠ 這台已經有資料庫（$(du -h "$DB" | cut -f1)）。"
      echo "  還原會覆蓋掉它。現有的會先備份成 ${DB}.bak"
      read -r -p "  繼續？(yes/no) " ans
      [ "$ans" = "yes" ] || { echo "已取消。"; exit 1; }
      cp "$DB" "${DB}.bak"
    fi

    TMP=$(mktemp -d)
    trap 'rm -rf "$TMP"' EXIT
    tar -xzf "$ARCHIVE" -C "$TMP"

    mkdir -p backend
    [ -f "$TMP/cyber.db" ] && cp "$TMP/cyber.db" "$DB" && echo "  ✓ 資料庫已還原"
    if [ -f "$TMP/.env" ]; then
      if [ -f "$ENV" ]; then
        cp "$TMP/.env" "${ENV}.from-backup"
        echo "  ! 這台已有 .env，備份裡那份存成 .env.from-backup（沒有直接覆蓋）"
      else
        cp "$TMP/.env" "$ENV"; chmod 600 "$ENV"; echo "  ✓ .env 已還原"
      fi
    fi
    echo
    echo "重啟後端即可。"
    ;;

  *)
    INCLUDE_ENV=1
    [ "${1:-}" = "--no-env" ] && INCLUDE_ENV=0

    [ -f "$DB" ] || { echo "找不到 $DB —— 這台還沒有資料。"; exit 1; }

    STAMP=$(date +%Y%m%d-%H%M%S)
    OUT="backup-${STAMP}.tar.gz"
    TMP=$(mktemp -d)
    trap 'rm -rf "$TMP"' EXIT

    snapshot "$DB" "$TMP/cyber.db"
    if [ "$INCLUDE_ENV" = "1" ] && [ -f "$ENV" ]; then
      cp "$ENV" "$TMP/.env"
    fi

    tar -czf "$OUT" -C "$TMP" .
    chmod 600 "$OUT"

    echo "  ✓ $OUT  ($(du -h "$OUT" | cut -f1))"
    "$PY" - "$TMP/cyber.db" <<'PYEOF'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
for label, t in [("情報來源","sources"),("情報主題","topics"),("選題","ideas"),
                 ("文章","articles"),("發布渠道","publishing_channels"),("排程","scheduled_jobs")]:
    try:
        print(f"     {label:<8} {c.execute(f'select count(*) from {t}').fetchone()[0]}")
    except sqlite3.Error:
        pass
PYEOF
    if [ "$INCLUDE_ENV" = "1" ] && [ -f "$ENV" ]; then
      echo
      echo "  ⚠ 這個備份檔含 .env（裡面有 API 金鑰）。"
      echo "    不要放進 git、不要用郵件或聊天軟體傳。"
      echo "    只要資料庫的話用：./backup.sh --no-env"
    fi
    ;;
esac
