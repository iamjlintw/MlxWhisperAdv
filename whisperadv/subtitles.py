"""把 Whisper segments 轉成 WebVTT / SRT 字幕檔。"""

from pathlib import Path
from typing import List


def _fmt_ts(seconds: float, sep: str) -> str:
    """秒數 → HH:MM:SS<sep>mmm。VTT 用 '.'，SRT 用 ','。"""
    if seconds < 0:
        seconds = 0
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def write_vtt(segments: List[dict], out_path: str) -> str:
    lines = ["WEBVTT", ""]
    for seg in segments:
        start = _fmt_ts(seg["start"], ".")
        end = _fmt_ts(seg["end"], ".")
        text = seg["text"].strip()
        lines.append(f"{start} --> {end}")
        lines.append(text)
        lines.append("")
    Path(out_path).write_text("\n".join(lines), encoding="utf-8")
    return out_path


def write_srt(segments: List[dict], out_path: str) -> str:
    lines = []
    for i, seg in enumerate(segments, start=1):
        start = _fmt_ts(seg["start"], ",")
        end = _fmt_ts(seg["end"], ",")
        text = seg["text"].strip()
        lines.append(str(i))
        lines.append(f"{start} --> {end}")
        lines.append(text)
        lines.append("")
    Path(out_path).write_text("\n".join(lines), encoding="utf-8")
    return out_path


def write_txt(segments: List[dict], out_path: str) -> str:
    """聽打模式：輸出純文字稿，一句一行、不含時間軸。

    與 Whisper 的 srt 去時間軸後的形狀一致（比對過 book/zhTW/V1.txt
    就是 V1_zhTW.srt 去掉序號與時間軸、一條一行）。
    """
    lines = []
    for seg in segments:
        text = seg.get("text", "").strip()
        if not text:
            continue
        lines.append(text)
    # 末尾保留單一個換行
    Path(out_path).write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return out_path


def write_subtitles(segments: List[dict], out_base: str, fmt: str) -> List[str]:
    """依 fmt（vtt / srt / both / txt）輸出，回傳實際產生的檔案路徑清單。

    out_base 為不含副檔名的輸出路徑前綴。
    txt 即聽打模式的純文字稿（一句一行）。
    """
    written = []
    if fmt in ("vtt", "both"):
        written.append(write_vtt(segments, f"{out_base}.vtt"))
    if fmt in ("srt", "both"):
        written.append(write_srt(segments, f"{out_base}.srt"))
    if fmt == "txt":
        written.append(write_txt(segments, f"{out_base}.txt"))
    if not written:
        raise ValueError(f"未知的字幕格式：{fmt}")
    return written
