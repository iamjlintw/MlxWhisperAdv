#!/bin/bash
# 批次把 /Volumes/sam128g/uz 下每支 P01.mp4 轉字幕：
#   turbo 辨識 → 幻覺檢查 → 簡轉繁（保留「台」）→ 輸出到 output/uz/
# 已完成的會跳過，可重複執行續跑。
#
# 為何用 turbo 而非 large-v3：large-v3 在 V1 上嗝 4 分鐘幻覺跳針
# （同一句重複 574 次，佔 35.5%），turbo 無此問題且快 2.7 倍。

set -u
ROOT="/Volumes/sam128g/uz"
OUT="/Users/jlin/codes/tool/MlxWhisperAdv/output/uz"
cd /Users/jlin/codes/tool/MlxWhisperAdv || exit 1
WHISPER=".venv/bin/mlx_whisper"
PY=".venv/bin/python"
MODEL="mlx-community/whisper-large-v3-turbo"

mkdir -p "$OUT"

# 依 V1..V33 數字排序，最後是那個中文名的資料夾
# macOS 內建的 bash 3.2 沒有 mapfile，用逐行讀取
DIRS=()
for i in $(seq 1 33); do
  [ -d "$ROOT/V$i" ] && DIRS[${#DIRS[@]}]="$ROOT/V$i"
done
[ -d "$ROOT/煜子 1.宇宙一切的源头" ] && DIRS[${#DIRS[@]}]="$ROOT/煜子 1.宇宙一切的源头"

TOTAL=${#DIRS[@]}
IDX=0

for d in "${DIRS[@]}"; do
  IDX=$((IDX + 1))
  NAME=$(basename "$d")
  SRC="$d/P01.mp4"
  [ -f "$SRC" ] || { echo "[${IDX}/${TOTAL}] ${NAME}：沒有 P01.mp4，跳過"; continue; }

  SIMP="$OUT/${NAME}.srt"
  TRAD="$OUT/${NAME}_zhTW.srt"

  if [ -s "$TRAD" ]; then
    echo "[${IDX}/${TOTAL}] ${NAME}：繁體檔已存在，跳過"
    continue
  fi

  # 1) 辨識
  if [ ! -s "$SIMP" ]; then
    echo "[${IDX}/${TOTAL}] ${NAME}：turbo 辨識中…"
    START=$(date +%s)
    "$WHISPER" "$SRC" --model "$MODEL" --language zh \
      --output-dir "$OUT" --output-name "$NAME" \
      --output-format srt --verbose False > /dev/null 2>&1
    RC=$?
    ELAPSED=$(( $(date +%s) - START ))
    if [ $RC -ne 0 ] || [ ! -s "$SIMP" ]; then
      echo "[${IDX}/${TOTAL}] ${NAME}：辨識失敗（結束碼 ${RC}），略過"
      continue
    fi
    echo "[${IDX}/${TOTAL}] ${NAME}：辨識完成，耗時 ${ELAPSED} 秒"
  else
    echo "[${IDX}/${TOTAL}] ${NAME}：簡體檔已存在，只做繁體轉換"
  fi

  # 2) 幻覺檢查（只警告，不塊掉，保証產出齊全）
  if ! "$PY" check_hallucination.py "$SIMP" > "$OUT/${NAME}.check.txt" 2>&1; then
    echo "[${IDX}/${TOTAL}] ${NAME}：⚠️ 幻覺檢查有問題，詳見 ${NAME}.check.txt"
  fi

  # 3) 簡轉繁
  "$PY" srt_zhTW.py "$SIMP" "$TRAD" > /dev/null 2>&1
  if [ -s "$TRAD" ]; then
    echo "[${IDX}/${TOTAL}] ${NAME}：繁體轉換完成 → ${TRAD##*/}"
  else
    echo "[${IDX}/${TOTAL}] ${NAME}：繁體轉換失敗"
  fi
done

echo "全部處理完畢。輸出在 $OUT"
