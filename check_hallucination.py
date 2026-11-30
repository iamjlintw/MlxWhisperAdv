#!/usr/bin/env python3
"""檢查 SRT 的幻覺問題。

Whisper 常見的兩種損壞：
1. 跳針循環：同一句在短時間內重複幾十上百次
2. 空條目：整條字幕只有標點或什麼都沒有

用法：
    check_hallucination.py 字幕.srt [字幕2.srt ...]
"""

import re
import sys
from collections import Counter


def parse_srt(path: str):
    """回傳 [(開始秒, 結束秒, 文字)]。"""
    out = []
    raw = open(path, encoding="utf-8").read()
    blocks = re.split(r"\n(?=\d+\n\d{2}:\d{2}:\d{2},\d{3})", raw.strip())
    for b in blocks:
        m = re.search(
            r"(\d{2}):(\d{2}):(\d{2}),\d{3} --> (\d{2}):(\d{2}):(\d{2}),\d{3}", b
        )
        if not m:
            continue
        s = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        e = int(m.group(4)) * 3600 + int(m.group(5)) * 60 + int(m.group(6))
        body = re.sub(r"^\d+\n", "", b)
        body = re.sub(
            r"^\d{2}:\d{2}:\d{2},\d{3} --> \d{2}:\d{2}:\d{2},\d{3}\n", "", body
        )
        out.append((s, e, body.strip().replace("\n", "")))
    return out


def check(path: str) -> bool:
    """回傳 True 代表乾淨，False 代表有問題。"""
    items = parse_srt(path)
    if not items:
        print(f"{path}：解析不到任何字幕")
        return False

    total_chars = sum(len(x[2]) for x in items)
    counter = Counter(x[2] for x in items)

    # 跳針：同一句（長度 > 4）重複超過 3 次
    loops = [(t, n) for t, n in counter.items() if n > 3 and len(t) > 4]
    loop_count = sum(n for _, n in loops)
    loop_chars = sum(len(t) * n for t, n in loops)

    # 空條目：文字去掉標點後什麼都沒有
    empties = [x for x in items if not re.sub(r"[\s,，。.、!！?？:：;；]", "", x[2])]

    # 極短時間戳：只統計「前後兩條文字完全相同」又幾乎同時的情況，
    # 這才是跳針。單純的無縫接續是講話連續，屬正常。
    short_gaps = 0
    for i in range(1, len(items)):
        if (
            items[i][2] == items[i - 1][2]
            and 0 <= items[i][0] - items[i - 1][1] < 0.02
        ):
            short_gaps += 1

    ok = True
    print(f"\n{'=' * 64}")
    print(f"{path}")
    print(f"  條數 {len(items)}，字數 {total_chars}，結束於 {items[-1][1] // 60} 分")

    if loops:
        ok = False
        print(f"  ❌ 跳針：{len(loops)} 種句子重複 >3 次，共 {loop_count} 條"
              f"（佔全部 {loop_count / len(items) * 100:.1f}%），"
              f"約 {loop_chars} 字垃圾")
        for t, n in sorted(loops, key=lambda x: -x[1])[:3]:
            print(f"       {n} 次：{t[:38]}")
    else:
        print("  ✅ 沒有跳針")

    if short_gaps > 3:
        ok = False
        print(f"  ❌ 同句無縫重複 {short_gaps} 處，跳針特徵")
    else:
        print("  ✅ 時間軸正常")

    if empties:
        print(f"  ⚠️  空條目 {len(empties)} 條（只有標點或空白）")
    else:
        print("  ✅ 沒有空條目")

    # 有效字數（扣掉跳針重複的部分）
    eff = total_chars - sum(len(t) * (n - 1) for t, n in loops)
    print(f"  有效字數（扣跳針重複）約 {eff} 字")

    return ok


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    results = [check(p) for p in sys.argv[1:]]
    sys.exit(0 if all(results) else 1)
