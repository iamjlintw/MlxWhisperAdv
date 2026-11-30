#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把切成好幾段辨識出來的 SRT 清乾淨後合併成一份。

清理規則（依使用者指示）：
1. 同一句無縫重複（時間軸相接、文字相同）只保留第一次，其餘刪掉
2. 重複被刪掉後，把保留的那一條與後續接續的內容合併成一句完整的話
3. 純標點或空白的條目刪掉
4. 其餘文字與時間軸一律不動

合併規則：
- 各段的時間軸都是從 0 開始，依段序加上偏移量（該段在母檔的起始秒數）

用法：
    merge_chunks.py -o 520_zhTW.srt \
        --chunk 520_01.srt:0 --chunk 520_02.srt:598.374 \
        --chunk 520_03.srt:1182.994 --chunk 520_04.srt:1781.250
"""

import argparse
import re
import sys
from pathlib import Path

TIMESTAMP_RE = re.compile(r"(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})")
EMPTY_RE = re.compile(r"^[\s,，。.、!！?？:：;；\-—…~]*$")

# 中文句子結尾標點：重複判定時不計入比較
TRAIL_PUNCT = "，,。.、!！?？;；:：…~ "


def to_ms(ts: str) -> int:
    h, m, rest = ts.split(":")
    s, ms = rest.split(",")
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms)


def to_ts(ms: int) -> str:
    ms = max(0, ms)
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def read_blocks(path: Path) -> list[dict]:
    """讀成 [{start, end, text}]（秒）。"""
    raw = path.read_text(encoding="utf-8")
    parts = re.split(r"\n(?=\d+\n\d{2}:\d{2}:\d{2},\d{3})", raw.strip())
    out = []
    for b in parts:
        m = TIMESTAMP_RE.search(b)
        if not m:
            continue
        body = re.sub(r"^\d+\n", "", b)
        body = TIMESTAMP_RE.sub("", body).strip()
        out.append({
            "start": to_ms(m.group(1)) / 1000,
            "end": to_ms(m.group(2)) / 1000,
            "text": body,
        })
    return out


def norm(text: str) -> str:
    """比較用：去掉結尾標點與空白。"""
    return text.strip().rstrip(TRAIL_PUNCT)


def clean(blocks: list[dict]) -> tuple[list[dict], int, int]:
    """回傳 (清理後, 刪掉的重複條數, 刪掉的空條目數)。"""
    removed_dup = removed_empty = 0
    result: list[dict] = []
    i = 0
    n = len(blocks)
    while i < n:
        cur = blocks[i]
        if not cur["text"].strip() or EMPTY_RE.match(cur["text"]):
            removed_empty += 1
            i += 1
            continue

        # 往後收集「與目前這條相同」且時間軸相接的重複群
        group_end = i
        j = i + 1
        while j < n and norm(blocks[j]["text"]) == norm(cur["text"]) and \
                blocks[j]["start"] <= blocks[group_end]["end"] + 0.35:
            group_end = j
            j += 1

        if group_end > i:
            removed_dup += group_end - i
            # 保留第一次的時間起點，結束時間取整個重複群的最後
            merged = {
                "start": cur["start"],
                "end": blocks[group_end]["end"],
                "text": cur["text"],
            }
        else:
            merged = dict(cur)
        result.append(merged)
        i = group_end + 1

    # 相鄰兩條若前一句沒有結束標點，且時間相接，接成一句完整的話
    joined: list[dict] = []
    for b in result:
        if joined:
            prev = joined[-1]
            prev_txt = prev["text"].rstrip()
            gap = b["start"] - prev["end"]
            no_end_punct = not prev_txt.endswith(("。", "?", "？", "!", "！", "…"))
            if no_end_punct and gap <= 1.2 and norm(prev_txt) == norm(b["text"]):
                prev["end"] = max(prev["end"], b["end"])
                continue
        joined.append(b)
    return joined, removed_dup, removed_empty


def main() -> int:
    ap = argparse.ArgumentParser(description="清理並合併分段 SRT")
    ap.add_argument("--chunk", action="append", required=True,
                    metavar="檔案:偏移秒數", help="可重複指定，順序即輸出順序")
    ap.add_argument("-o", "--output", required=True, help="輸出 srt")
    ap.add_argument("--dry-run", action="store_true", help="只印統計，不寫檔")
    args = ap.parse_args()

    all_blocks = []
    for spec in args.chunk:
        if ":" not in spec:
            print(f"格式錯誤，應為 檔案:偏移秒數 → {spec}", file=sys.stderr)
            return 2
        path_str, offset_str = spec.rsplit(":", 1)
        path = Path(path_str)
        offset = float(offset_str)
        if not path.exists():
            print(f"找不到 {path}", file=sys.stderr)
            return 1
        blocks = read_blocks(path)
        cleaned, dup, empty = clean(blocks)
        print(f"{path.name}：原 {len(blocks)} 條 → {len(cleaned)} 條"
              f"（刪重複 {dup}、刪空 {empty}）偏移 +{offset:.3f} 秒")
        for b in cleaned:
            all_blocks.append({
                "start": b["start"] + offset,
                "end": b["end"] + offset,
                "text": b["text"],
            })

    all_blocks.sort(key=lambda b: b["start"])

    lines = []
    for idx, b in enumerate(all_blocks, 1):
        lines.append(str(idx))
        lines.append(f"{to_ts(int(round(b['start']*1000)))} --> {to_ts(int(round(b['end']*1000)))}")
        lines.append(b["text"])
        lines.append("")

    total_chars = sum(len(b["text"]) for b in all_blocks)
    print(f"\n總計 {len(all_blocks)} 條，{total_chars} 字，"
          f"結束於 {to_ts(int(all_blocks[-1]['end']*1000)) if all_blocks else '—'}")

    if args.dry_run:
        return 0

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"已寫入 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
