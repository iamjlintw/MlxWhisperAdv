#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""依停頓點把長 mp3 切成約每十分鐘一段，不切斷句子。

做法：
1. 用 ffmpeg 的 silencedetect 抓出所有停頓（silence_end 就是一句話開始的地方）
2. 每隔 TARGET 秒（預設 600）安排一個切點，在目標點前後 WINDOW 秒內
   找最近的停頓點下刀；找不到就退回目標點硬切
3. 用 ffmpeg -ss/-to 切出片段，不重新編碼（-c copy）

用法：
    python3 split_by_silence.py 520.mp3                 # 每 10 分鐘切一段
    python3 split_by_silence.py 520.mp3 --target 600 --window 60
    python3 split_by_silence.py 520.mp3 --noise -32dB --min-silence 0.5
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path


def duration_of(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True,
    ).stdout.strip()
    return float(out)


def find_silences(path: Path, noise: str, min_silence: float) -> list[tuple[float, float]]:
    """回傳 [(silence_start, silence_end)]。"""
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn",
         "-af", f"silencedetect=noise={noise}:d={min_silence}", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    log = proc.stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", log)]
    pairs = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else s
        pairs.append((max(s, 0.0), e))
    return pairs


def plan_cuts(total: float, silences: list[tuple[float, float]],
              target: float, window: float) -> list[float]:
    """算出切點（秒）。每個切點盡量落在停頓結束處，也就是新句子的開頭。"""
    cut_points = [e for _, e in silences if 0 < e < total]
    cuts = []
    pos = 0.0
    while total - pos > target * 1.5:
        goal = pos + target
        lo, hi = goal - window, goal + window
        candidates = [c for c in cut_points if lo <= c <= hi and c > pos + target * 0.4]
        if candidates:
            # 取最接近目標時間的停頓點
            cut = min(candidates, key=lambda c: abs(c - goal))
            note = f"停頓點（距目標 {cut - goal:+.1f} 秒）"
        else:
            cut = goal
            note = "找不到停頓點，硬切"
        cuts.append(cut)
        print(f"  切點 {cut/60:6.2f} 分　{note}")
        pos = cut
    return cuts


def split(src: Path, cuts: list[float], total: float, outdir: Path) -> list[Path]:
    outdir.mkdir(parents=True, exist_ok=True)
    bounds = [0.0] + cuts + [total]
    made = []
    n = len(bounds) - 1
    for i in range(n):
        a, b = bounds[i], bounds[i + 1]
        stem = f"{src.stem}_{i + 1:02d}"
        dst = outdir / f"{stem}.mp3"
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
             "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", str(src),
             "-c", "copy", "-id3v2_version", "3", str(dst)],
            check=True,
        )
        size = dst.stat().st_size / 1024 / 1024
        print(f"  {dst.name}　{b - a:6.1f} 秒（{a/60:.2f}～{b/60:.2f} 分）　{size:.1f} MB")
        made.append(dst)
    return made


def main() -> int:
    ap = argparse.ArgumentParser(description="依停頓點把 mp3 切成約每十分鐘一段")
    ap.add_argument("source", help="來源 mp3")
    ap.add_argument("--target", type=float, default=600, help="目標長度（秒），預設 600＝10 分鐘")
    ap.add_argument("--window", type=float, default=60, help="在目標點前後幾秒內找停頓點，預設 60")
    ap.add_argument("--noise", default="-32dB", help="靜音音量門檻，預設 -32dB")
    ap.add_argument("--min-silence", type=float, default=0.5, help="停頓至少幾秒才算，預設 0.5")
    ap.add_argument("-o", "--outdir", default=None, help="輸出資料夾，預設在來源旁邊開 chunks/")
    args = ap.parse_args()

    src = Path(args.source).resolve()
    if not src.exists():
        print(f"找不到檔案：{src}", file=sys.stderr)
        return 1
    outdir = Path(args.outdir).resolve() if args.outdir else src.parent / "chunks"

    total = duration_of(src)
    print(f"來源：{src.name}　總長 {total/60:.2f} 分")

    print("偵測停頓點…")
    silences = find_silences(src, args.noise, args.min_silence)
    print(f"  找到 {len(silences)} 段停頓")

    print("計算切點：")
    cuts = plan_cuts(total, silences, args.target, args.window)

    print(f"切成 {len(cuts) + 1} 段：")
    made = split(src, cuts, total, outdir)
    print(f"\n完成，輸出在 {outdir}（{len(made)} 個檔）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
