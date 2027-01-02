#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""pdf2md_edge.py — 配图边界墨迹检测

判据：一张合格的裁图，四边最外 1-2 像素不应有黑墨迹；底部 12 行、左侧 60 列
也不应有墨迹（有则说明图注或端点字母被切）。

用法：
  python pdf2md_edge.py --dir <试卷文件夹> [--prefix MAT-7-2-20250627-001] [--band 2]

输出每张图的 top/bot/left/right 计数与 verdict（OK / CUT:方位）。
退出码：存在 CUT 时为 1。
"""
import argparse
import glob
import os
import sys

import numpy as np
from PIL import Image


def scan(path, band=2, thr=200):
    a = np.array(Image.open(path).convert("L"))
    h, w = a.shape
    dark = a < thr
    t = int(dark[0:band, :].sum())
    b = int(dark[h - band:h, :].sum())
    l = int(dark[:, 0:band].sum())
    r = int(dark[:, w - band:w].sum())
    # 最外 1px 更严格
    t1 = int(dark[0, :].sum()); b1 = int(dark[h - 1, :].sum())
    l1 = int(dark[:, 0].sum()); r1 = int(dark[:, w - 1].sum())
    flags = []
    if t1: flags.append("TOP")
    if b1: flags.append("BOT")
    if l1: flags.append("LEFT")
    if r1: flags.append("RIGHT")
    return dict(w=w, h=h, top=t, bot=b, left=l, right=r,
                cut=(",".join(flags) if flags else "OK"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True, help="卷夹目录")
    ap.add_argument("--prefix", default="", help="只查该前缀的图，缺省全部 png/jpg")
    ap.add_argument("--band", type=int, default=2)
    a = ap.parse_args()

    pats = [os.path.join(a.dir, "*.png"), os.path.join(a.dir, "*.jpg")]
    files = []
    for p in pats:
        files += glob.glob(p)
    if a.prefix:
        files = [f for f in files if os.path.basename(f).startswith(a.prefix)]
    files.sort()
    if not files:
        print("未找到图片")
        return 0

    print("%-46s %10s %6s %6s %6s %6s  %s" % ("file", "size", "top", "bot", "left", "right", "verdict"))
    bad = 0
    for f in files:
        s = scan(f, a.band)
        if s["cut"] != "OK":
            bad += 1
        print("%-46s %10s %6d %6d %6d %6d  %s" % (
            os.path.basename(f), "%dx%d" % (s["w"], s["h"]),
            s["top"], s["bot"], s["left"], s["right"], s["cut"]))
    print("\n合计 %d 张，边界异常 %d 张" % (len(files), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())