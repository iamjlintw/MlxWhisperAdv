#!/usr/bin/env python3
"""清掉 SRT 裡的幻覺重複片段。

Whisper 偶爾會在同一段時間反覆輸出同一句。處理原則：
- 同一句（長度 > 4）連續出現超過 2 次時，只保留第一次
- 單條文字只有標點或完全空白時，刪掉
- 其餘內容與時間軸一律不動

用法：
    clean_loop.py 來源.srt 目的.srt
"""

import re
import sys

TIMESTAMP_RE = re.compile(
    r"(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})"
)
# 只由標點或空白組成
EMPTY_RE = re.compile(r"^[\s,，。.、!！?？:：;；\-—…~]*$")


def read_blocks(path: str) -> list[dict]:
    """讀成 [{start, end, text}]。"""
    raw = open(path, encoding="utf-8").read()
    parts = re.split(r"\n(?=\d+\n\d{2}:\d{2}:\d{2},\d{3})", raw.strip())
    out = []
    for b in parts:
        m = TIMESTAMP_RE.search(b)
        if not m:
            continue
        body = re.sub(r"^\d+\n", "", b)
        body = TIMESTAMP_RE.sub("", body).strip()
        out.append({"start": m.group(1), "end": m.group(2), "text": body})
    return out


def clean(blocks: list[dict]) -> tuple[list[dict], int, int]:
    """回傳 (清理後, 刪掉的空條目數, 刪掉的重複條目數)。"""
    result = []
    removed_empty = 0
    removed_dup = 0
    prev_text = None
    run = 0  # 同一句已連續出現幾次

    for b in blocks:
        text = b["text"].replace("\n", "").strip()

        # 空條目：不列入輸出，但也不算斷連続（跳針中常夾空條目）
        if EMPTY_RE.match(text):
            removed_empty += 1
            continue

        if prev_text is not None and text == prev_text:
            run += 1
            # 短句（2～4 字）要到第 3 次才算跳針，避免誤刪正常的「好」
            # 長句（>4 字）第 2 次就算跳針，因為正常對話不會逐字重覆同一長句
            if (len(text) > 4 and run >= 1) or (len(text) >= 2 and run >= 2):
                removed_dup += 1
                continue
        else:
            prev_text = text
            run = 0

        result.append(b)

    return result, removed_empty, removed_dup


def write_srt(path: str, blocks: list[dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for i, b in enumerate(blocks, 1):
            f.write(f"{i}\n{b['start']} --> {b['end']}\n{b['text']}\n\n")


def main():
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        sys.exit(2)

    src, dst = sys.argv[1], sys.argv[2]
    blocks = read_blocks(src)
    cleaned, rm_empty, rm_dup = clean(blocks)
    write_srt(dst, cleaned)
    print(
        f"{src} → {dst}：{len(blocks)} 條 → {len(cleaned)} 條"
        f"（刪空 {rm_empty}、刪重複 {rm_dup}）"
    )


if __name__ == "__main__":
    main()
