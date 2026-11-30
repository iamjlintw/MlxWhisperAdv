---
name: transcribe-audio
description: 把影片或音檔轉成字幕（srt/vtt）或聽打純文字稿，在本機跑、不外傳。中文一律用 Qwen3-ASR、英文用 Whisper。當使用者說「幫我聽打」「把這段影片轉文字」「產生字幕」「轉逐字稿」「這支影片講什麼（要完整內容）」「mp4 轉 srt」，或要把長錄音整理成一句一行的文字稿時使用。
---

# 影音轉文字（本機）

走 `MlxWhisperAdv`（本 skill 所屬的專案）。所有辨識都在這台機器上跑，音檔不外傳。

**路徑說明**：以下用 `<repo>` 代表 MlxWhisperAdv 的專案根目錄，也就是
`SKILL.md` 往上三層（`skills/transcribe-audio/` → `skills/` → `<repo>`）。
專案已經 clone 在哪裡就用哪裡，不要假設固定路徑。

| 東西 | 位置 |
|---|---|
| 入口腳本 | `<repo>/skills/transcribe-audio/scripts/transcribe.sh` |
| 實際呼叫 | `<repo>/.venv/bin/python <repo>/main.py ...` |
| 輔助工具 | `<repo>/check_hallucination.py`、`<repo>/split_by_silence.py`、`<repo>/merge_chunks.py` |

前置條件：`<repo>/.venv` 必須存在（否則先照 `<repo>/README.md` 的安裝段做），
且系統有 `ffmpeg`。跑之前先確認這兩個，不要再花時間除錯「找不到虛擬環境」。

> 若某台機器故意把 repo 移到別處，`transcribe.sh` 會自行以腳本位置推算 repo，
> 不需要改任何程式碼。

## 選引擎（重要）

| 語言 | 引擎 | 理由 |
|---|---|---|
| 中文 | `--engine qwen` | Qwen3-ASR 中文 CER 約為 Whisper 的 1/2～1/3 |
| 英文 | `--engine whisper` | Whisper 英文很穩 |
| 不確定 | 不指定 `--engine`，但給 `--language zh` | 會自動選 qwen |

**不要用 Whisper large-v3 跑中文長音檔。** 它會反覆輸出同一句（跳針），實測 43 分鐘的獨白有 29 分鐘全毀、只吐出同一句話上千次。中文一律 Qwen。

## 兩種輸出模式

| 模式 | 參數 | 輸出 | 用途 |
|---|---|---|---|
| 字幕 | `--format srt` / `vtt` / `both` | 含序號與時間軸 | 上字幕、對時間 |
| 聽打 | `--dictation`（等同 `--format txt`） | 一句一行、無時間軸 | 逐字稿、餵給寫作流程 |

聽打模式的形狀：一條一句、不含序號與時間軸，可以直接給後續的寫作或整理流程用。

## 常用指令

```bash
# 中文聽打（最常用）；<repo> 換成實際的專案路徑
<repo>/skills/transcribe-audio/scripts/transcribe.sh 影片.mp4 --dictation --language zh

# 中文聽打 + 領域熱詞（專有名詞更準）
<repo>/skills/transcribe-audio/scripts/transcribe.sh 影片.mp4 --dictation --language zh \
    --context "顯化 量子 觀察者 陽性粒子"

# 英文字幕
<repo>/skills/transcribe-audio/scripts/transcribe.sh talk.mp4 --language en \
    --engine whisper --format srt

# 指定輸出位置
<repo>/skills/transcribe-audio/scripts/transcribe.sh talk.mp4 --dictation \
    --language zh --out /path/to/name

# 給程式／agent 解析：結尾多印一行 JSON
<repo>/skills/transcribe-audio/scripts/transcribe.sh talk.mp4 --dictation \
    --language zh --json
```

`--json` 成功時 stdout 最後一行是 `{"ok": true, "outputs": ["..."]}`，失敗是 `{"ok": false, "error": "..."}`。

## 其他參數

| 參數 | 說明 |
|---|---|
| `--model` | 指定模型 id；省略用引擎預設（qwen 為 `Qwen/Qwen3-ASR-0.6B`） |
| `--context` | 領域熱詞，空白分隔，僅 qwen 引擎使用 |
| `--no-separation` | 略過人聲分離。背景乾淨的錄音可開，快很多 |
| `--no-zhtw` | 不做簡轉繁（預設會做） |
| `-o / --output` | 輸出路徑前綴（不含副檔名） |

## 長音檔處理

超過約 20 分鐘的檔案，先確認模型沒有跳針：

```bash
<repo>/.venv/bin/python <repo>/check_hallucination.py 輸出.srt
```

它會列出「同一句重複 >3 次」的條數與佔比。超過 30% 就是跳針，得換引擎或重新切段。

真的需要切段時用 `split_by_silence.py`，它會找停頓點下刀、不切斷句子：

```bash
<repo>/.venv/bin/python <repo>/split_by_silence.py 音檔.mp3          # 每段約 10 分鐘
<repo>/.venv/bin/python <repo>/split_by_silence.py 音檔.mp3 --target 600 --window 60
```

輸出到音檔旁的 `chunks/`。切完逐段辨識，再用 `merge_chunks.py` 合併並補上各段的時間偏移：

```bash
<repo>/.venv/bin/python <repo>/merge_chunks.py -o out.srt \
    --chunk a_01.srt:0 --chunk a_02.srt:598.374 --chunk a_03.srt:1182.994
```

## 注意

- 第一次用某個模型會下載權重（qwen 0.6B 約 1.2 GB），需要網路；之後全離線。
- 一次跑很久的檔案用背景執行，不要卡在原地等。
- 辨識結果務必要驗：中文偶有錯字、人名地名常不準，交付前抽查前後段。
- 不要自己改 `config.py` 的預設值來符合單次需求，用參數指定。
