"""串接整條流程：抽音軌 → (人聲分離) → 辨識 → 輸出字幕。

各階段進度透過 reporter 回報；reporter 可為 TUI（RichReporter）或純文字（NullReporter）。
"""

import contextlib
import io
import shutil
import tempfile
from pathlib import Path
from typing import List, Optional

import config
from whisperadv import audio, burner, separator, subtitles, transcriber, zhconv
from whisperadv.ui import NullReporter


def _quiet_if(active: bool):
    """active 時把 stderr 吞掉，避免 mlx_whisper 的進度條破壞 TUI 畫面。"""
    if active:
        return contextlib.redirect_stderr(io.StringIO())
    return contextlib.nullcontext()


def run(
    input_path: str,
    output: Optional[str] = None,
    model: Optional[str] = None,
    language: Optional[str] = None,
    device: Optional[str] = None,
    separate: bool = True,
    fmt: Optional[str] = None,
    keep_temp: bool = False,
    to_tw: bool = True,
    engine: Optional[str] = None,
    context: str = "",
    reporter=None,
) -> List[str]:
    """執行完整 pipeline，回傳產生的字幕檔路徑清單。

    output：字幕輸出前綴（不含副檔名）；預設與輸入同目錄同檔名。
    separate：是否做人聲分離（背景音很乾淨的檔可關閉以加速）。
    engine：辨識引擎（whisper / qwen）；省略時取自 config.ASR_ENGINE。
    context：領域熱詞（空白分隔），僅 Qwen 引擎使用，可提升專有名詞準確度。
    fmt：vtt / srt / both / txt；txt 即聽打模式（一句一行、無時間軸）。
    reporter：進度回報器；None 時不輸出進度。
    """
    src = Path(input_path)
    if not src.exists():
        raise FileNotFoundError(f"找不到輸入檔：{input_path}")

    reporter = reporter or NullReporter()
    fmt = fmt or config.DEFAULT_FORMAT
    out_base = output or str(src.with_suffix(""))

    engine_name = (engine or config.ASR_ENGINE or "whisper").strip().lower()
    model = model or transcriber.default_model_for(engine_name)

    stages = ["抽取音軌"]
    if separate:
        stages.append("人聲分離")
    stages += ["語音辨識", "輸出字幕"]

    tmp_dir = tempfile.mkdtemp(prefix="mlxwhisperadv_")
    try:
        with reporter:
            reporter.header({
                "輸入": src.name,
                "引擎": "Qwen3-ASR" if engine_name.startswith("qwen") else "Whisper",
                "模型": model,
                "人聲分離": ("是（%s）" % (device or config.SEPARATION_DEVICE)) if separate else "否",
                "格式": fmt,
            })
            reporter.add_stages(stages)
            try:
                # 1) 抽音軌
                reporter.start_stage("抽取音軌")
                wav = audio.extract_audio(str(src), str(Path(tmp_dir) / f"{src.stem}.wav"))
                reporter.finish_stage()

                # 2) 人聲分離（可選）
                if separate:
                    reporter.start_stage("人聲分離", total=100)
                    speech = separator.separate_vocals(
                        wav, str(Path(tmp_dir) / "demucs"),
                        device=device, on_progress=reporter.update,
                    )
                    reporter.finish_stage()
                else:
                    speech = wav

                # 3) 語音辨識
                reporter.start_stage("語音辨識")
                with _quiet_if(reporter.live):
                    result = transcriber.transcribe(
                        speech, model=model, language=language,
                        engine=engine_name, context=context,
                    )
                segments = result.get("segments", [])
                # 中文才做簡→繁（台灣用語）轉換，避免動到其他語言。
                if to_tw and result.get("language") == "zh":
                    zhconv.convert_segments(segments)
                reporter.finish_stage()

                # 4) 輸出字幕
                reporter.start_stage("輸出字幕")
                Path(out_base).parent.mkdir(parents=True, exist_ok=True)
                written = subtitles.write_subtitles(segments, out_base, fmt)
                reporter.finish_stage()
            except Exception:
                reporter.error_current()
                raise
        return written
    finally:
        if keep_temp:
            reporter.note(f"暫存目錄保留於：{tmp_dir}")
        else:
            shutil.rmtree(tmp_dir, ignore_errors=True)


def burn_only(video_path: str, subtitle_path: str, output: Optional[str] = None,
              reporter=None) -> str:
    """燒錄路線：把現有字幕燒進現有影片，輸出內嵌字幕影片。回傳輸出路徑。

    不跑辨識、不需模型/分離等設定。output 省略時為 <影片名>_內嵌字幕.mp4。
    """
    video = Path(video_path)
    if not video.exists():
        raise FileNotFoundError(f"找不到影片：{video_path}")
    if not Path(subtitle_path).exists():
        raise FileNotFoundError(f"找不到字幕：{subtitle_path}")
    if not burner.has_video(str(video)):
        raise RuntimeError(f"輸入無影像串流，無法燒錄字幕：{video.name}")

    out_path = output or str(video.with_suffix("")) + "_內嵌字幕.mp4"
    reporter = reporter or NullReporter()

    with reporter:
        reporter.header({
            "影片": video.name,
            "字幕": Path(subtitle_path).name,
            "輸出": Path(out_path).name,
        })
        reporter.add_stages(["燒錄字幕"])
        try:
            reporter.start_stage("燒錄字幕", total=100)
            Path(out_path).parent.mkdir(parents=True, exist_ok=True)
            burner.burn(str(video), str(subtitle_path), out_path, on_progress=reporter.update)
            reporter.finish_stage()
        except Exception:
            reporter.error_current()
            raise
    return out_path
