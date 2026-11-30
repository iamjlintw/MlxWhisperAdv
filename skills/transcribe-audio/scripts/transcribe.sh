#!/usr/bin/env bash
# 供 AI agent 呼叫的穩定入口。
#
# 特性（與互動式 TUI 不同）：
#   - 一次吃完參數就退出，不進選單、不讀 stdin
#   - 結果路徑印在 stdout 最後一行（前綴 OUT:），其餘訊息走 stderr
#   - 辨識引擎預設依語言自動選：zh → qwen、其他 → whisper
#
# 用法：
#   transcribe.sh <音檔或影片> [--dictation] [--language zh] [--engine qwen]
#                 [--model ...] [--context "熱詞 熱詞"] [--out 路徑前綴]
#                 [--no-separation]
#
# 例：
#   transcribe.sh talk.mp4 --dictation --language zh
#   transcribe.sh ep01.mp3 --language zh --context "顯化 量子 觀察者"
#   transcribe.sh lecture.wav --language en --engine whisper --model mlx-community/whisper-large-v3-turbo

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
PY="$REPO/.venv/bin/python"

if [ ! -x "$PY" ]; then
  echo "找不到虛擬環境：$REPO/.venv，請先執行 setup_mac.sh" >&2
  exit 1
fi
if [ $# -lt 1 ]; then
  echo "用法：transcribe.sh <音檔或影片> [選項]" >&2
  exit 2
fi

exec "$PY" "$REPO/main.py" "$@" --no-tui
