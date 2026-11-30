"""語音辨識：支援兩個後端。

- whisper：mlx-whisper（Apple Silicon GPU 原生加速），英文首選。
- qwen：mlx-qwen3-asr（Qwen3-ASR 的 MLX 版），中文首選。

中文長音檔請用 qwen。whisper 的 large-v3 在長時間單人獨白上會反覆輸出
同一句（跳針），且中文 CER 約為 Qwen3-ASR 的 2～3 倍。
"""

from typing import Optional

import config


def _language_code(lang: Optional[str]) -> Optional[str]:
    """把各種寫法正規化成 whisper 的兩字母語言碼。"""
    if not lang:
        return None
    low = lang.strip().lower()
    mapping = {
        "chinese": "zh", "zh-tw": "zh", "zh-cn": "zh", "zh_tw": "zh", "cmn": "zh",
        "english": "en", "en-us": "en", "en_us": "en",
        "japanese": "ja", "korean": "ko",
    }
    return mapping.get(low, lang)


def _qwen_language_name(lang: Optional[str]) -> Optional[str]:
    """Qwen3-ASR 接受完整語言名（Chinese / English…）。"""
    if not lang:
        return None
    low = lang.strip().lower()
    mapping = {
        "zh": "Chinese", "zh-tw": "Chinese", "zh_cn": "Chinese",
        "chinese": "Chinese", "cmn": "Chinese",
        "en": "English", "english": "English",
        "ja": "Japanese", "japanese": "Japanese",
        "ko": "Korean", "korean": "Korean",
    }
    return mapping.get(low, lang)


def transcribe_whisper(audio_path: str, model: Optional[str] = None,
                       language: Optional[str] = None,
                       verbose: Optional[bool] = False) -> dict:
    """用 mlx-whisper 辨識，回傳含 segments 的 dict。"""
    import mlx_whisper

    model = model or config.WHISPER_MODEL
    language = _language_code(
        language if language is not None else config.WHISPER_LANGUAGE
    )

    result = mlx_whisper.transcribe(
        audio_path,
        path_or_hf_repo=model,
        language=language,
        word_timestamps=False,
        verbose=verbose,
    )
    return result


# 句子結尾標點：遇到就斷句。
_SENTENCE_END = "。！？!?…"
# 逗號類：累積到一定長度才可以斷句。
_SOFT_BREAK = "，,、；;：:"
# 這類符號不參與對位（不影響語意，只是排版用）。
_IGNORE_CHARS = "“”\"'「」『』（）()【】[]　 "


def _merge_char_segments(char_seqs: list[dict], full_text: str = "",
                        max_gap: float = 0.6,
                        soft_min: int = 22) -> list[dict]:
    """把 Qwen3-ASR 的逐字片段合併成句子。

    Qwen 的逐字時間戳片段**不含標點**，標點只存在於 result.text。
    且比對發現：逐字片段串起來（去標點）與全文去標點後幾乎逐字相同
    （差異只有引號等排版符號）。因此策略是：

    1. 用全文作為權威文本，逐字走一遍
    2. 遇到非標點字，就往前消耗一個逐字片段，用它的 start/end 當時間
    3. 遇到標點，依規則決定要不要在此斷句

    這樣標點位置與時間都會是正確的。
    """
    chars = [(seg.get("text") or "").strip() for seg in char_seqs]
    starts = [float(seg.get("start", 0.0)) for seg in char_seqs]
    ends = [float(seg.get("end", s)) for seg, s in zip(char_seqs, starts)]

    # 把逐字片段展開成「逐字元 + 時間」序列，囉英文詞（如 Alan）也能對位。
    unit_chars: list[str] = []
    unit_start: list[float] = []
    unit_end: list[float] = []
    for piece, s, e in zip(chars, starts, ends):
        if not piece:
            continue
        span = max(e - s, 0.0)
        n = len(piece)
        for k, pc in enumerate(piece):
            unit_chars.append(pc)
            unit_start.append(s + span * k / n)
            unit_end.append(s + span * (k + 1) / n)

    source = full_text or "".join(unit_chars)

    sentences: list[dict] = []
    buf: list[str] = []
    sent_start: Optional[float] = None
    sent_end: float = 0.0
    ui = 0  # 指向 unit_* 的游標

    def flush():
        nonlocal buf, sent_start, sent_end
        text = "".join(buf).strip()
        if text:
            sentences.append({
                "start": sent_start if sent_start is not None else sent_end,
                "end": sent_end,
                "text": text,
            })
        buf = []
        sent_start = None
        sent_end = 0.0

    for ch in source:
        if ch in _IGNORE_CHARS:
            continue

        # 標點：寫進句子，不消耗時間單位
        if ch in _SENTENCE_END or ch in _SOFT_BREAK:
            if buf:
                buf.append(ch)
            hard = ch in _SENTENCE_END
            soft = ch in _SOFT_BREAK
            if hard or (soft and len("".join(buf)) >= soft_min):
                flush()
            continue

        # 普通字：消耗一個逐字單位
        if ui < len(unit_chars):
            t_start, t_end = unit_start[ui], unit_end[ui]
            ui += 1
            if sent_start is None:
                sent_start = t_start
            sent_end = t_end
            buf.append(ch)
            # 下一個字距離太遠（換氣）且句子已夠長 → 斷句
            if ui < len(unit_start) and (unit_start[ui] - t_end) > max_gap \
                    and len("".join(buf)) >= soft_min:
                flush()
        else:
            buf.append(ch)

    flush()
    return sentences


def transcribe_qwen(audio_path: str, model: Optional[str] = None,
                    language: Optional[str] = None, context: str = "",
                    verbose: Optional[bool] = False) -> dict:
    """用 Qwen3-ASR（MLX）辨識，回傳統一格式的 dict。

    context 可給領域熱詞（空白分隔）以提升專有名詞準確度。
    Qwen 原生給的是逐字時間戳，這裡以 _merge_char_segments 併成句子。
    """
    from mlx_qwen3_asr import transcribe as qwen_transcribe

    model = model or config.QWEN_MODEL
    lang_name = _qwen_language_name(
        language if language is not None else config.WHISPER_LANGUAGE
    )

    result = qwen_transcribe(
        audio_path,
        model=model,
        language=lang_name,
        context=context or "",
        return_timestamps=True,
        verbose=bool(verbose),
    )

    raw = [
        {"start": float(s["start"]), "end": float(s["end"]),
         "text": (s.get("text") or "").strip()}
        for s in (result.segments or [])
    ]
    segments = _merge_char_segments(raw, full_text=result.text or "")
    # 若 Qwen 未回傳時間戳（極少數情況），退而用全文單一條。
    if not segments and result.text:
        segments = [{"start": 0.0, "end": 0.0, "text": result.text.strip()}]

    # Qwen 回傳的語言是完整名稱，統一成語言碼。
    lang = (result.language or "").strip().lower()
    lang_code = {"chinese": "zh", "english": "en", "japanese": "ja",
                 "korean": "ko"}.get(lang, lang)

    return {
        "text": result.text,
        "language": lang_code,
        "segments": segments,
        "truncated": bool(getattr(result, "truncated", False)),
    }


def transcribe(audio_path: str, model: Optional[str] = None,
               language: Optional[str] = None, engine: Optional[str] = None,
               context: str = "", verbose: Optional[bool] = False) -> dict:
    """依 engine 分派到對應後端。

    engine 預設取自 config.ASR_ENGINE（whisper / qwen）。
    model 省略時，whisper 用 config.WHISPER_MODEL、qwen 用 config.QWEN_MODEL。
    """
    engine = (engine or config.ASR_ENGINE or "whisper").strip().lower()
    if engine in ("qwen", "qwen3", "qwen3-asr"):
        return transcribe_qwen(audio_path, model=model, language=language,
                               context=context, verbose=verbose)
    if engine in ("whisper", "mlx-whisper"):
        return transcribe_whisper(audio_path, model=model, language=language,
                                  verbose=verbose)
    raise ValueError(f"不支援的辨識引擎：{engine}（可用：whisper、qwen）")


def default_model_for(engine: str) -> str:
    """回傳指定引擎的預設模型 id。"""
    engine = (engine or "whisper").strip().lower()
    return config.QWEN_MODEL if engine.startswith("qwen") else config.WHISPER_MODEL


def recommend_engine(language: Optional[str]) -> str:
    """依語言建議引擎：中文用 qwen，其餘用 whisper。

    language 為 None（自動偵測）時無法預判，交給呼叫端決定。
    """
    code = _language_code(language)
    if code == "zh":
        return "qwen"
    if code:
        return "whisper"
    return config.ASR_ENGINE or "whisper"
