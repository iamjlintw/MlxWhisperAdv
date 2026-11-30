#!/usr/bin/env python3
"""比對兩個 SRT 的辨識結果差異。

以時間軸為錨點，把兩邊落在大致相同時段的字幕配對，
逐對比對文字，統計一致／不同，並列出不同處供人眼判斷。
"""

import re
import sys

TS_RE = re.compile(r"(\d{2}):(\d{2}):(\d{2}),(\d{3})")


def to_sec(ts: str) -> float:
    m = TS_RE.search(ts)
    if not m:
        return -1.0
    h, mi, s, ms = (int(x) for x in m.groups())
    return h * 3600 + mi * 60 + s + ms / 1000


def parse_srt(path: str) -> list[tuple[float, float, str]]:
    """回傳 [(開始秒, 結束秒, 文字)]。"""
    out = []
    text = open(path, encoding="utf-8").read()
    blocks = re.split(r"\n\s*\n", text.strip())
    for b in blocks:
        lines = [x for x in b.split("\n") if x.strip()]
        start = end = -1.0
        body = []
        for x in lines:
            if "-->" in x:
                a, _, c = x.partition("-->")
                start, end = to_sec(a), to_sec(c)
            elif x.strip().isdigit() and start < 0:
                continue
            else:
                body.append(x.strip())
        if start >= 0 and body:
            out.append((start, end, "".join(body)))
    return out


def norm(s: str) -> str:
    """去掉標點與空白，只留文字，方便比對。"""
    return re.sub(r"[\s,，。.、!！?？:：;；\"'“”‘’()（）\[\]【】\-—…~]", "", s)


def overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def align(A, B):
    """用時間重疊把兩邊配對，回傳 [(A項目, B項目或 None)]。"""
    pairs = []
    used = set()
    for a in A:
        best, best_key = None, None
        for i, b in enumerate(B):
            if i in used:
                continue
            ov = overlap(a[0], a[1], b[0], b[1])
            if ov <= 0:
                continue
            # 排序依據：重疊越多越好，其次起點越接近越好
            key = (round(ov, 3), -abs(a[0] - b[0]))
            if best_key is None or key > best_key:
                best, best_key = i, key
        if best is not None:
            used.add(best)
            pairs.append((a, B[best]))
        else:
            pairs.append((a, None))
    return pairs


def main():
    if len(sys.argv) != 3:
        print("用法: diff_srt.py <A.srt> <B.srt>", file=sys.stderr)
        sys.exit(2)

    a_path, b_path = sys.argv[1], sys.argv[2]
    A = parse_srt(a_path)
    B = parse_srt(b_path)

    a_chars = sum(len(norm(x[2])) for x in A)
    b_chars = sum(len(norm(x[2])) for x in B)

    print(f"A: {a_path}")
    print(f"   條數 {len(A)}，字數 {a_chars}，最後時間 {A[-1][1]:.1f}s")
    print(f"B: {b_path}")
    print(f"   條數 {len(B)}，字數 {b_chars}，最後時間 {B[-1][1]:.1f}s")
    print(f"字數比 B/A = {b_chars / a_chars:.3f}")
    print()

    pairs = align(A, B)
    same = diff = missing = 0
    diff_list = []

    for a, b in pairs:
        if b is None:
            missing += 1
            diff_list.append((a, None))
            continue
        na, nb = norm(a[2]), norm(b[2])
        if na == nb:
            same += 1
        else:
            diff += 1
            diff_list.append((a, b))

    total = same + diff
    print(f"配對成功 {total} 對：完全一致 {same}（{same / total * 100:.1f}%），"
          f"有差異 {diff}（{diff / total * 100:.1f}%），A 有但 B 找不到 {missing}")

    # 完全相同但順序錯？用整段文字集合比對
    all_a = "".join(norm(x[2]) for x in A)
    all_b = "".join(norm(x[2]) for x in B)
    print(f"全文比對：A {len(all_a)} 字，B {len(all_b)} 字，"
          f"長度差 {len(all_b) - len(all_a):+d}")

    print()
    print("=" * 70)
    print("差異明細（最多列 40 對）")
    print("=" * 70)
    for i, (a, b) in enumerate(diff_list[:40], 1):
        print(f"\n[{i}] A {a[0]:.1f}-{a[1]:.1f}s")
        print(f"    A: {a[2]}")
        if b is None:
            print(f"    B: （找不到對應）")
        else:
            print(f"    B {b[0]:.1f}-{b[1]:.1f}s: {b[2]}")


if __name__ == "__main__":
    main()
