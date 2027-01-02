# -*- coding: utf-8 -*-
"""check_geo_fig.py — 几何 FIG 角弧 / 直角 / 标签归属的静态自检。

对照 geo.py 导出的 SVG（像素坐标，y 已翻转但叉积/距离不受影响），查四类本轮反复返工的问题：

  1. 角标签落到角楔形外侧：角号/角度数值应在对应两边夹成的小角内，叉积同侧判内外。
  2. 弧与标签颜色配反：同一角的弧 stroke 与标签 fill 应同色（ink/彩色各自归一）。
  3. 同顶点相邻角未分色：同一顶点多条弧应两两异色；同色成对视为等分（允许），
     同色超过两条告警。
  4. 直角标记边未落在主线段上：直角两条边方向应分别近平行于某条已画线段。

依赖 geo.py 在导出 arc/right_angle 时写入的 data-kind / data-vertex / data-v1 / data-v2；
老 SVG 无该元数据时，仅跳过几何内外/直角落线校验，不误报（颜色与分色仍尽量判断）。

用法:
  python check_geo_fig.py --vol <试卷文件夹> [--all]
默认扫全部 *.svg；与 check_label_clearance 一致，可按需 --all。
只读，不写回 SVG。
"""
import argparse
import glob
import os
import re
import sys
import xml.etree.ElementTree as ET


def _local(tag):
    return tag.split("}")[-1]


def _cross(ax, ay, bx, by):
    return ax * by - ay * bx


_INK = {"black", "#000000", "#000", "0.3", "0.4", "dimgray", "gray",
        "#696969", "#808080", "#555555", "#444444"}


def _norm_color(c):
    if not c:
        return None
    c = c.strip().lower()
    return "ink" if c in _INK else c


def _parse_pt(s):
    if not s:
        return None
    p = s.split(",")
    if len(p) != 2:
        return None
    try:
        return (float(p[0]), float(p[1]))
    except ValueError:
        return None


def _in_wedge(v, v1, v2, pt):
    """pt 是否在 v1→v2 夹成的小角楔形内。返回 (是否在内, 是否可判定)。"""
    u1x, u1y = v1[0] - v[0], v1[1] - v[1]
    u2x, u2y = v2[0] - v[0], v2[1] - v[1]
    wx, wy = pt[0] - v[0], pt[1] - v[1]
    s = _cross(u1x, u1y, u2x, u2y)
    if abs(s) < 1e-9:
        return True, False  # 两边共线，不判定
    c1 = _cross(u1x, u1y, wx, wy)
    c2 = _cross(wx, wy, u2x, u2y)
    if s > 0:
        inside = c1 >= -1e-9 and c2 >= -1e-9
    else:
        inside = c1 <= 1e-9 and c2 <= 1e-9
    return inside, True


def _near_parallel(a1, a2, b1, b2, tol=0.18):
    dx1, dy1 = a2[0] - a1[0], a2[1] - a1[1]
    dx2, dy2 = b2[0] - b1[0], b2[1] - b1[1]
    l1 = (dx1 * dx1 + dy1 * dy1) ** 0.5
    l2 = (dx2 * dx2 + dy2 * dy2) ** 0.5
    if l1 < 1e-9 or l2 < 1e-9:
        return False
    cos = abs(dx1 * dx2 + dy1 * dy2) / (l1 * l2)
    return cos >= 1 - tol


def check_svg(path):
    root = ET.parse(path).getroot()
    lines = []
    arcs = []  # 角弧 / 直角
    labels = []
    for el in root.iter():
        tag = _local(el.tag)
        if tag == "line":
            try:
                lines.append(tuple(float(el.get(k)) for k in ("x1", "y1", "x2", "y2")))
            except (TypeError, ValueError):
                pass
        elif tag == "path":
            v = _parse_pt(el.get("data-vertex"))
            if v is None:
                continue  # 无元数据的普通折线/辅助线，跳过
            v1 = _parse_pt(el.get("data-v1"))
            v2 = _parse_pt(el.get("data-v2"))
            kind = el.get("data-kind", "arc")
            if v1 is None or v2 is None:
                continue
            arcs.append({
                "kind": kind, "v": v, "v1": v1, "v2": v2,
                "color": _norm_color(el.get("stroke")),
            })
        elif tag == "text":
            try:
                x = float(el.get("x"))
                y = float(el.get("y"))
                fs = float(el.get("font-size", "16"))
                txt = (el.text or "").strip()
                weight = el.get("font-weight", "normal")
                if not txt:
                    continue
                labels.append({
                    "x": x, "y": y, "fs": fs, "txt": txt,
                    "color": _norm_color(el.get("fill")),
                    "bold": weight == "bold",
                })
            except (TypeError, ValueError):
                pass

    warns = []
    # 1) 角标签归属最近弧（同色优先），校验同色 + 落楔形内
    for lab in labels:
        if lab["bold"]:
            continue  # 端点字母不参与角标签配对
        pt = (lab["x"], lab["y"])
        # 同色弧优先，再退化为全局最近；弧半径+留白使标签距顶点约 0.3 数据单位，
        # 像素距离随缩放放大，归属阈值放宽到 6*fs，避免把角号误判为无关文字。
        same_color = [a for a in arcs if a["color"] == lab["color"]]
        pool = same_color if same_color else arcs
        # 同顶点同色有多条弧时，优先配到标签落进其楔形内的那条，
        # 避免按顶点最近距离错配到相邻等分弧而误报"出角外"
        inside = [a for a in pool if a["kind"] == "arc"
                  and _in_wedge(a["v"], a["v1"], a["v2"], pt)[0]]
        cand = inside if inside else pool
        best, best_d = None, None
        for arc in cand:
            d = ((pt[0] - arc["v"][0]) ** 2 + (pt[1] - arc["v"][1]) ** 2) ** 0.5
            if best_d is None or d < best_d:
                best, best_d = arc, d
        if best is None or best_d > 6.0 * lab["fs"]:
            continue  # 无归属弧（边长/文字标注等），跳过
        # 颜色配对
        if best["color"] and lab["color"] and best["color"] != lab["color"]:
            warns.append("颜色配反 标签 %r（%s）配到 %s 弧（%s）"
                         % (lab["txt"], lab["color"], best["kind"], best["color"]))
        # 楔形内外（仅角弧，直角不判楔形）
        if best["kind"] == "arc":
            inside, ok = _in_wedge(best["v"], best["v1"], best["v2"], pt)
            if ok and not inside:
                warns.append("标签出角外 角号 %r 落在该角楔形之外（顶点 %s）"
                             % (lab["txt"], "%.0f,%.0f" % best["v"]))

    # 2) 直角标记两边独立校验落线（不依赖角标签触发）
    for arc in arcs:
        if arc["kind"] != "ra":
            continue
        for idx, a in enumerate((arc["v1"], arc["v2"])):
            hit = any(_near_parallel(arc["v"], a, (ln[0], ln[1]), (ln[2], ln[3]))
                      for ln in lines)
            if not hit:
                warns.append("直角边未落线 直角(%s) 第 %d 边方向未对齐任何主线段"
                             % ("%.0f,%.0f" % arc["v"], idx + 1))

    # 2) 同顶点相邻弧分色：同色成对允许，同色 >2 告警
    vw = vh = 1600.0
    vb = root.get("viewBox")
    if vb:
        p = [float(v) for v in vb.split()]
        if len(p) == 4:
            vw, vh = p[2], p[3]
    cluster_tol = 0.04 * min(vw, vh)
    used = [False] * len(arcs)
    for i, a in enumerate(arcs):
        if used[i] or a["kind"] == "ra":
            continue
        group = [a]
        used[i] = True
        for j in range(i + 1, len(arcs)):
            if used[j] or arcs[j]["kind"] == "ra":
                continue
            b = arcs[j]
            if ((a["v"][0] - b["v"][0]) ** 2 + (a["v"][1] - b["v"][1]) ** 2) ** 0.5 <= cluster_tol:
                group.append(b)
                used[j] = True
        if len(group) < 2:
            continue
        colors = [g["color"] for g in group]
        cnt = {}
        for c in colors:
            cnt[c] = cnt.get(c, 0) + 1
        if max(cnt.values()) > 2:
            warns.append("同顶点同色弧 %d 条（>2），相邻角应分色 顶点 %s"
                         % (len(colors), "%.0f,%.0f" % a["v"]))
    return warns, len(arcs), len(labels)


def main():
    ap = argparse.ArgumentParser(description="几何 FIG 角弧/直角/标签归属静态自检（只读）")
    ap.add_argument("--vol", required=True, help="卷夹绝对路径")
    ap.add_argument("--all", action="store_true", help="扫描全部 svg（默认即全部）")
    a = ap.parse_args()

    svgs = sorted(glob.glob(os.path.join(a.vol, "*.svg")))
    total_warn = 0
    n_arc = n_lab = 0
    for p in svgs:
        warns, n_a, n_l = check_svg(p)
        n_arc += n_a
        n_lab += n_l
        if warns:
            total_warn += len(warns)
            print(os.path.basename(p))
            for w in warns:
                print("   [!] " + w)
    print("\n扫描 %d 张 SVG，角弧/直角 %d 处，标签 %d 个，告警 %d 处"
          % (len(svgs), n_arc, n_lab, total_warn))
    return 1 if total_warn else 0


if __name__ == "__main__":
    sys.exit(main())
