# MlxWhisperAdv

macOS（Apple Silicon）專用的字幕與聽打工具：**影片 → 人聲分離 → 語音辨識 → WebVTT / SRT / 純文字稿**。

由 [`iamjlintw/WhisperAdv`](https://github.com/iamjlintw/WhisperAdv) 改寫而來，捨棄無法在 arm64 安裝的 conda / Spleeter / TensorFlow 架構，改用 Apple 原生加速的技術棧。

## 技術棧

| 功能 | 原專案 | 本專案 |
|---|---|---|
| 人聲分離 | Spleeter (TensorFlow) | **Demucs** (PyTorch / MPS) |
| 語音辨識（英文） | openai-whisper (CUDA/CPU) | **mlx-whisper** (Apple GPU) |
| 語音辨識（中文） | — | **Qwen3-ASR (MLX)**，中文 CER 遠勝 whisper |
| 抽音軌 | moviepy | **ffmpeg** 直呼 |
| 字幕輸出 | webvtt-py | WebVTT + SRT + 純文字稿（聽打模式） |
| 環境 | conda × 3 | 單一 venv |

## 資料夾

| 資料夾 | 用途 |
|---|---|
| `import/` | 放要處理的影片/音檔；不帶參數執行時 TUI 從這裡選 |
| `output/` | 字幕與文字稿的輸出位置（預設） |
| `skills/transcribe-audio/` | 給 AI agent 叫用的 skill（說明 + 入口腳本） |

## 環境需求

- Apple Silicon（M 系列）+ macOS
- Python 3.12
- ffmpeg（`brew install ffmpeg`）
- 網路：**只有第一次**用某個模型時需要下載權重（Whisper large-v3 約 3 GB、
  Qwen3-ASR 0.6B 約 1.2 GB），之後全離線執行。

## 安裝

```bash
git clone <this-repo>
cd MlxWhisperAdv
chmod +x setup_mac.sh && ./setup_mac.sh
```

或手動：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## 使用

### 三條路線（TUI，推薦）

不帶任何參數執行，TUI 開頭會先讓你選路線：

```bash
./run.sh
```

```
選擇要做什麼
  ❯ 產生字幕    影片/音檔 → 辨識 → 字幕檔（含時間軸）
    聽打模式    影片/音檔 → 純文字稿（一句一行、無時間軸）
    燒錄字幕    影片 + 字幕 → 內嵌字幕影片
```

- **產生字幕**：從 `import/` 選檔 → 選引擎與模型 → 字幕（含時間軸）輸出到 `output/`
- **聽打模式**：先選引擎（中文用 Qwen、英文用 Whisper）→ 選檔 → 純文字稿輸出到 `output/`
- **燒錄字幕**：從 `output/` 選一部影片 + 一份字幕 → 燒成 `output/<檔名>_內嵌字幕.mp4`
  （不跑辨識、不需模型等設定）

選單操作：`↑`/`↓`（或 `j`/`k`）移動、`Enter` 選擇、`q` 取消；
非終端機環境自動改為輸入編號。`run.sh` 會用 venv 執行並透傳參數。

### 選哪個辨識引擎

| 語言 | 引擎 | 說明 |
|---|---|---|
| 中文 | **Qwen3-ASR**（`--engine qwen`） | 中文 CER 約為 Whisper 的 1/2～1/3，長音檔不跳針 |
| 英文 | **Whisper**（`--engine whisper`） | 英文很穩，模型選擇多 |

> ⚠️ **不要用 Whisper large-v3 跑中文長音檔。** 它會反覆輸出同一句（跳針）。
> 實測 43 分鐘的單人獨白，large-v3 從第 14 分鐘起崩到結尾，反覆吐同一句話上千次；
> 同一段改用 Qwen3-ASR 則 100% 覆蓋、零跳針。

不指定 `--engine` 但給了 `--language zh` 時，會自動選 Qwen。

### 直接指定檔案（產生字幕 / 聽打）

```bash
# 指定輸入（預設輸出到 output/）
./run.sh input.mp4

# 中文聽打：一句一行的純文字稿
./run.sh talk.mp4 --dictation --language zh

# 中文聽打 + 領域熱詞（專有名詞更準，僅 Qwen 引擎用）
./run.sh talk.mp4 --dictation --language zh --context "顯化 量子 觀察者"

# 英文字幕，自訂模型與格式
./run.sh talk.mp4 --language en --engine whisper \
    --model mlx-community/whisper-base-mlx --format both

# 純語音（背景乾淨）可略過人聲分離以加速
./run.sh podcast.mp3 --no-separation --language zh
```

> 燒錄字幕是 TUI 專屬路線；指定輸入檔時一律走「產生字幕」或「聽打」。

### 參數

| 參數 | 說明 |
|---|---|
| `input` | 輸入影片或音檔 |
| `-o, --output` | 輸出前綴（不含副檔名） |
| `--engine` | 辨識引擎 `whisper` / `qwen`；省略時依語言自動選 |
| `--model` | 模型 id；省略則用引擎預設（qwen 為 `Qwen/Qwen3-ASR-0.6B`） |
| `--language` | 語言碼（`zh` / `en`…），預設自動偵測 |
| `--context` | 領域熱詞，空白分隔，僅 qwen 引擎使用 |
| `--dictation` | 聽打模式：輸出一句一行、無時間軸的純文字稿（同 `--format txt`） |
| `--format` | `vtt` / `srt` / `both` / `txt`，預設 `vtt` |
| `--device` | 人聲分離裝置 `mps` / `cpu`，預設 `mps` |
| `--no-separation` | 略過人聲分離 |
| `--json` | 給程式／AI agent 用：結尾印一行 JSON |
| `--keep-temp` | 保留暫存目錄（除錯） |
| `--no-tui` | 關閉 TUI 進度表，改純文字輸出 |
| `--no-zhtw` | 關閉中文轉繁體（預設會把中文字幕轉成繁體台灣用語） |

### 給 AI agent 使用

本專案附一個符合 Agent Skills 規範的 skill，讓 AI agent 直接叫用，不必進 TUI。

| 檔案 | 用途 |
|---|---|
| `skills/transcribe-audio/SKILL.md` | 給 agent 讀的說明：何時用、引擎怎麼選、參數、驗收方式 |
| `skills/transcribe-audio/scripts/transcribe.sh` | 入口腳本，自動推算專案位置，可整包搬移 |

#### 安裝到 agent

skill 放在 repo 的 `skills/` 下，**agent 不會自動發現**，要手動接到它會掃描的路徑：

```bash
# 1) 先取得 repo 的絕對路徑（在 repo 根目錄下執行）
REPO=$(pwd)

# 2) 全域安裝：所有專案都可用（符號連結，repo 更新後自動跟著新）
ln -s "$REPO/skills/transcribe-audio" ~/.pi/agent/skills/transcribe-audio

# 3) 或者只給某個專案用（先 cd 到那個專案，再指回 $REPO 的絕對路徑）
mkdir -p .pi/skills
ln -s "$REPO/skills/transcribe-audio" .pi/skills/transcribe-audio
```

> Pi 也接受 `.agents/skills/` 位置；其他 agent 工具請參考它自己的 skill 目錄設定。

#### 呼叫

```bash
# 相對路徑（在 repo 根目錄下）
skills/transcribe-audio/scripts/transcribe.sh 影片.mp4 --dictation --language zh --json

# 絕對路徑（從任何目錄）
/你的路徑/MlxWhisperAdv/skills/transcribe-audio/scripts/transcribe.sh 影片.mp4 --dictation --language zh
```

成功時 stdout 最後一行是 JSON，方便程式解析：

```json
{"ok": true, "outputs": ["/Users/you/MlxWhisperAdv/output/影片.txt"]}
```

失敗時一樣給 JSON，但 `ok` 為 `false`：

```json
{"ok": false, "error": "找不到輸入檔：/path/to/missing.mp4"}
```

#### 一個完整的 agent 用法範例

```bash
REPO=/你的路徑/MlxWhisperAdv
$REPO/skills/transcribe-audio/scripts/transcribe.sh talk.mp4 \
    --dictation --language zh --json \
  | tail -1 | jq -r '.outputs[]'
# → 直接拿到文字稿路徑
```

沒有 `jq` 的話，改用 python（macOS 內建）：

```bash
... --json | tail -1 | python3 -c 'import sys,json; print(json.load(sys.stdin)["outputs"][0])'
```

詳見 `skills/transcribe-audio/SKILL.md`。

### 長音檔輔助工具

專案根目錄下的獨立腳本（用 `.venv/bin/python` 執行）：

| 腳本 | 用途 |
|---|---|
| `check_hallucination.py` | 檢查 srt 有沒有跳針（同句重複 >3 次）；**驗收必跑** |
| `split_by_silence.py` | 依停頓點把長音檔切成約每 10 分鐘一段，不切斷句子 |
| `merge_chunks.py` | 清理分段結果（同句重複保留首次）並補上時間偏移合併成一份 |
| `srt_zhTW.py` | srt 簡轉繁（保留「台」不轉「臺」） |
| `clean_loop.py` | 清掉 srt 裡的重複片段與空條目 |
| `batch_uz.sh` | 批次處理一整個資料夾的 P01.mp4（turbo 辨識→檢查→簡轉繁） |

> 燒錄字幕（內嵌字幕，白字黑邊、PingFang TC）走 TUI 的「燒錄字幕」路線，不是參數。

### 進度顯示

在終端機執行時會顯示 **TUI 進度表**，逐階段呈現圖示 / 名稱 / 進度條 / 百分比 / 耗時：

```
✅ 抽取音軌  ━━━━━━━━━━━━━━━━ 100%  0:00:02
▶  人聲分離  ━━━━━━━━╶╶╶╶╶╶╶╶  52%  0:01:10
⏳ 語音辨識  ╶╶╶╶╶╶╶╶╶╶╶╶╶╶╶╶    0%  -:--:--
⏳ 輸出字幕  ╶╶╶╶╶╶╶╶╶╶╶╶╶╶╶╶    0%  -:--:--
```

人聲分離（Demucs）會顯示實際百分比；其餘階段以脈動進度條表示處理中。
輸出導向檔案（非終端機）或加 `--no-tui` 時，自動改為純文字。

### 繁體中文輸出

**Whisper** 對中文常輸出簡體，本工具預設用 **OpenCC（s2twp）** 把中文結果轉成
**繁體（台灣用語）**，例如「信息→資訊、視頻→影片、軟件→軟體」。
只在偵測語言為中文時轉換，不影響其他語言；加 `--no-zhtw` 可關閉。

Qwen3-ASR 輸出的同樣是簡體，走同一道轉換。

## 設定

可用環境變數或 `.env`（複製 `.env.example`）覆寫預設，詳見 `config.py`。
常用的幾個：

| 變數 | 預設 | 說明 |
|---|---|---|
| `ASR_ENGINE` | `whisper` | 預設引擎；中文專案可設 `qwen` |
| `QWEN_MODEL` | `Qwen/Qwen3-ASR-0.6B` | Qwen 模型 |
| `WHISPER_MODEL` | `mlx-community/whisper-large-v3-mlx` | Whisper 模型 |
| `WHISPER_LANGUAGE` | （空＝自動偵測） | 語言碼 |
| `DEFAULT_FORMAT` | `vtt` | `vtt` / `srt` / `both` / `txt` |
| `CONVERT_TO_TW` | `1` | 是否簡轉繁 |

## 流程

```
                         ┌─ Whisper（英文）──┐
輸入 → 抽音軌 → 人聲分離 ─┤                    ├→ VTT / SRT / 純文字稿
                         └─ Qwen3-ASR（中文）┘
```

1. **抽音軌**：ffmpeg → 立體聲 44.1 kHz WAV（pcm_s16le）
2. **人聲分離**（可選）：Demucs 取人聲，背景音樂或雜音重時建議開
3. **語音辨識**：依引擎走 Whisper 或 Qwen3-ASR
4. **輸出**：字幕（含時間軸）或聽打文字稿（一句一行）
