# -*- coding: utf-8 -*-
"""check_label_clearance.py — 检查题干 SVG 的文字标签是否被主线段贯穿/贴得太近。

解析 geo.py 导出的 SVG（像素坐标，y 已翻转但欧氏距离不受影响）：
对每个 <text> 计算到所有 <line> 的最小距离，小于阈值（默认 0.8*font-size 像素）
即告警，提示把端点标签移到图形外侧空白处（优先移位，白描边仅兜底）。

坐标轴刻度数字（纯整数且位于长坐标轴两侧刻度带内）与坐标轴名（x/y/z，
位于长轴端部）属于参照标签，不参与几何贴线检测，自动豁免；
角度/边长/点名字母等仍正常检测。

用法:
  python check_label_clearance.py --vol <试卷文件夹> [--factor 0.8] [--all]
默认只扫题干图 *-P*.svg；--all 连解析 FIG 一起扫。
"""
import argparse
import glob
import os
import re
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


_TICK_RE = re.compile(r"^-?\d{1,3}$")
_AXIS_NAME_RE = re.compile(r"^[xyzXYZ]$")


def _is_grid_line(stroke, dash):
    """浅灰虚线网格：带 dasharray 且为浅灰，作为参照线不参与贴线检测。"""
    if not dash:
        return False
    if not stroke:
        return False
    m = re.fullmatch(r"#([0-9a-fA-F]{2})([0-9a-fA-F]{2})([0-9a-fA-F]{2})", stroke)
    if not m:
        return False
    r, g, b = (int(x, 16) for x in m.groups())
    return abs(r - g) < 12 and abs(g - b) < 12 and r >= 200


def _find_axes(lines, vw, vh):
    """识别近水平/竖直且足够长的坐标轴（用于豁免轴旁刻度数字与轴名）。"""
    x_axis = y_axis = None
    span = 0.5 * max(vw, vh)
    for x1, y1, x2, y2 in lines:
        dx, dy = x2 - x1, y2 - y1
        length = (dx * dx + dy * dy) ** 0.5
        if length < span:
            continue
        if abs(dy) <= 0.05 * abs(dx):
            if x_axis is None or length > x_axis[3]:
                x_axis = (min(x1, x2), max(x1, x2), y1, length)
        if abs(dx) <= 0.05 * abs(dy):
            if y_axis is None or length > y_axis[3]:
                y_axis = (min(y1, y2), max(y1, y2), x1, length)
    return x_axis, y_axis


def _is_axis_tick(txt, x, y, fs, x_axis, y_axis):
    """坐标轴刻度数字（纯整数、位于轴两侧刻度带内）豁免几何贴线检测。"""
    if not _TICK_RE.match((txt or "").strip()):
        return False
    band = 2.6 * fs
    if x_axis:
        ax1, ax2, ay, _ = x_axis
        if ax1 - 0.5 * fs <= x <= ax2 + 0.5 * fs:
            if ay + 0.35 * fs <= y <= ay + band or ay - band <= y <= ay - 0.35 * fs:
                return True
    if y_axis:
        ay1, ay2, ax, _ = y_axis
        if ay1 - 0.5 * fs <= y <= ay2 + 0.5 * fs:
            if ax + 0.35 * fs <= x <= ax + band or ax - band <= x <= ax - 0.35 * fs:
                return True
    return False


def _is_axis_name(txt, x, y, fs, lines):
    """坐标轴名（x/y/z 单字母、位于某条坐标轴端部附近）豁免几何贴线检测。

    轴名按惯例标注在轴端外侧，锚点天然贴近轴线，机械距离阈值会误报；
    仅当字母为 x/y/z 且落在某条近水平/竖直轴线的端部区域（沿轴 ≤3.2fs、
    垂直 ≤2.6fs，轴线长度 ≥1.5fs）时豁免。不依赖长轴识别，以兼容横长竖短的
    函数坐标系；几何点名字母（A/B/C/O/Q 等）与直线名（m、l 等）不受影响。
    """
    if not _AXIS_NAME_RE.match((txt or "").strip()):
        return False
    band = 2.6 * fs
    endband = 3.2 * fs
    min_len = 1.5 * fs
    for x1, y1, x2, y2 in lines:
        dx, dy = x2 - x1, y2 - y1
        length = (dx * dx + dy * dy) ** 0.5
        if length < min_len:
            continue
        if abs(dy) <= 0.05 * abs(dx):  # 近水平轴
            ay = y1
            if abs(y - ay) <= band and \
                    (abs(x - min(x1, x2)) <= endband or abs(x - max(x1, x2)) <= endband):
                return True
        elif abs(dx) <= 0.05 * abs(dy):  # 近竖直轴
            ax = x1
            if abs(x - ax) <= band and \
                    (abs(y - min(y1, y2)) <= endband or abs(y - max(y1, y2)) <= endband):
                return True
    return False


def check_svg(path, factor):
    root = ET.parse(path).getroot()
    lines, texts = [], []
    for el in root.iter():
        tag = _local(el.tag)
        if tag == "line":
            try:
                dash = el.get("stroke-dasharray")
                stroke = el.get("stroke")
                if _is_grid_line(stroke, dash):
                    continue  # 网格参照线不参与贴线检测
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
    vb = root.get("viewBox")
    vw = vh = 1600.0
    if vb:
        p = [float(v) for v in vb.split()]
        if len(p) == 4:
            vw, vh = p[2], p[3]
    x_axis, y_axis = _find_axes(lines, vw, vh)
    warns, n_skip = [], 0
    for x, y, fs, txt in texts:
        if not lines:
            continue
        if _is_axis_tick(txt, x, y, fs, x_axis, y_axis) or \
                _is_axis_name(txt, x, y, fs, lines):
            n_skip += 1
            continue
        best = min(_dist_point_seg(x, y, *ln) for ln in lines)
        thr = factor * fs
        if best < thr:
            warns.append((txt, best, thr, fs))
    return warns, n_skip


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
    skipped = 0
    for p in svgs:
        w, ns = check_svg(p, a.factor)
        skipped += ns
        if w:
            total += len(w)
            print(os.path.basename(p))
            for txt, d, thr, fs in w:
                print("   [近] %-6r 距主线 %5.1fpx < 阈值 %5.1fpx (fs=%.1f)" % (txt, d, thr, fs))
    print("\n扫描 %d 张 SVG，告警 %d 处，坐标轴参照豁免 %d 处（刻度/轴名）" % (len(svgs), total, skipped))
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
