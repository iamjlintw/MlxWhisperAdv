#!/usr/bin/env python3
"""SRT 簡轉繁（台灣繁體，保留「台」不轉「臺」）。

只轉換字幕文字行，序號與時間軸原封不動。
轉換走 OpenCC s2twp（詞彙＋台灣正體），再把臺還原成台。
"""

import re
import sys

import opencc

# 台灣用語與字形轉換（含詞彙轉換，例如 软件→軟體）
CONVERTER = opencc.OpenCC("s2twp")

# 時間軸行的樣式
TIMESTAMP_RE = re.compile(r"^\d{2}:\d{2}:\d{2},\d{3} --> \d{2}:\d{2}:\d{2},\d{3}")

# OpenCC 的 s2twp 會把「台灣」轉成「臺灣」（官方標準字形），
# 使用者要保留「台」，所以轉完再還原。
TAI_FIXES = [("臺灣", "台灣"), ("臺", "台")]


def convert_line(line: str) -> str:
    out = CONVERTER.convert(line)
    for src, dst in TAI_FIXES:
        out = out.replace(src, dst)
    return out


def convert_srt(src: str, dst: str) -> tuple[int, int]:
    """回傳 (總行數, 實際轉換行數)。"""
    with open(src, encoding="utf-8") as f:
        lines = f.read().split("\n")

    out = []
    changed = 0
    for line in lines:
        # 空白行、純數字序號、時間軸都不動
        if not line.strip() or line.strip().isdigit() or TIMESTAMP_RE.match(line):
            out.append(line)
            continue
        new = convert_line(line)
        if new != line:
            changed += 1
        out.append(new)

    with open(dst, "w", encoding="utf-8") as f:
        f.write("\n".join(out))

    return len(lines), changed


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("用法: srt_zhTW.py <來源.srt> <目的.srt>", file=sys.stderr)
        sys.exit(2)
    total, changed = convert_srt(sys.argv[1], sys.argv[2])
    print(f"完成：{sys.argv[1]} → {sys.argv[2]}")
    print(f"總行數 {total}，轉換 {changed} 行")
