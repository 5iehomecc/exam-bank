# -*- coding: utf-8 -*-
"""check_label_clearance.py — 检查题干 SVG 的文字标签是否被主线段贯穿/贴得太近。

解析 geo.py 导出的 SVG（像素坐标，y 已翻转但欧氏距离不受影响）：
对每个 <text> 计算到所有 <line> 的最小距离，小于阈值（默认 0.8*font-size 像素）
即告警，提示把端点标签移到图形外侧空白处（优先移位，白描边仅兜底）。

用法:
  python check_label_clearance.py --vol <卷夹> [--factor 0.8] [--all]
默认只扫题干图 *-P*.svg；--all 连解析 FIG 一起扫。
"""
import argparse
import glob
import os
import sys
import xml.etree.ElementTree as ET


def _local(tag):
    return tag.split("}")[-1]


def _dist_point_seg(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return ((px - ax) ** 2 + (py - ay) ** 2) ** 0.5
    t = ((px - ax) * dx + (py - ay) * dy) / l2
    t = max(0.0, min(1.0, t))
    cx, cy = ax + t * dx, ay + t * dy
    return ((px - cx) ** 2 + (py - cy) ** 2) ** 0.5


def check_svg(path, factor):
    root = ET.parse(path).getroot()
    lines, texts = [], []
    for el in root.iter():
        tag = _local(el.tag)
        if tag == "line":
            try:
                lines.append(tuple(float(el.get(k)) for k in ("x1", "y1", "x2", "y2")))
            except (TypeError, ValueError):
                pass
        elif tag == "text":
            try:
                x = float(el.get("x"))
                y = float(el.get("y"))
                fs = float(el.get("font-size", "16"))
                txt = (el.text or "").strip()
                texts.append((x, y, fs, txt))
            except (TypeError, ValueError):
                pass
    warns = []
    for x, y, fs, txt in texts:
        if not lines:
            continue
        best = min(_dist_point_seg(x, y, *ln) for ln in lines)
        thr = factor * fs
        if best < thr:
            warns.append((txt, best, thr, fs))
    return warns


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vol", required=True)
    ap.add_argument("--factor", type=float, default=0.8,
                    help="中心到主线距离阈值 = factor*font-size，默认 0.8")
    ap.add_argument("--all", action="store_true", help="扫描全部 svg（默认仅 *-P 题干图）")
    a = ap.parse_args()

    pat = "*.svg" if a.all else "*-P*.svg"
    svgs = sorted(glob.glob(os.path.join(a.vol, pat)))
    total = 0
    for p in svgs:
        w = check_svg(p, a.factor)
        if w:
            total += len(w)
            print(os.path.basename(p))
            for txt, d, thr, fs in w:
                print("   [近] %-6r 距主线 %5.1fpx < 阈值 %5.1fpx (fs=%.1f)" % (txt, d, thr, fs))
    print("\n扫描 %d 张 SVG，告警 %d 处" % (len(svgs), total))
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
