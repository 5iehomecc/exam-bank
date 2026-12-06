# -*- coding: utf-8 -*-
"""纵向墨迹投影：在一条窄横带内找出所有连续的"墨迹行段"，用来定位图形的上下边界。

原理：把指定矩形裁出来渲染成灰度图，逐行统计黑像素数，连续有墨的行合并成一段。
图形内部行与行之间几乎无空白，而图形与题干文字、图形与图注之间有明显空行，
于是"段"的边界就是天然的分界。

用法:
  python pdf2md_band.py --pdf 卷.pdf --page 2 --x 0.20,0.78 --y 0.10,0.36
  可选: --dpi 300  --pad 3  --minink 3

参数说明:
  --x/--y   归一化坐标（0~1，相对页宽页高），给出探测窗口
  --pad     每段上下各留多少像素余量（默认 3，防止切掉笔画边缘）
  --minink  一行至少几个黑像素才算"有墨"（默认 3；细线图可降到 1~2）
输出: 每段给出像素区间与归一化 y 区间，直接把想要的段用作裁图 y0/y1。
"""
import argparse
import sys

import numpy as np
import pymupdf


def render_gray(doc, page, x0, x1, y0, y1, dpi):
    p = doc[page - 1]
    r = p.rect
    clip = pymupdf.Rect(
        r.x0 + x0 * r.width, r.y0 + y0 * r.height,
        r.x0 + x1 * r.width, r.y0 + y1 * r.height,
    )
    pix = p.get_pixmap(dpi=dpi, clip=clip)
    a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    g = a[:, :, :3].mean(axis=2) if pix.n >= 3 else a[:, :, 0].astype(float)
    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--page", type=int, required=True)
    ap.add_argument("--x", required=True, help="x0,x1 归一化")
    ap.add_argument("--y", required=True, help="y0,y1 归一化")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--pad", type=int, default=3)
    ap.add_argument("--minink", type=int, default=3)
    a = ap.parse_args()

    x0, x1 = [float(v) for v in a.x.split(",")]
    y0, y1 = [float(v) for v in a.y.split(",")]
    doc = pymupdf.open(a.pdf)
    g = render_gray(doc, a.page, x0, x1, y0, y1, a.dpi)
    h, w = g.shape

    prof = (g < 160).astype(np.int32).sum(axis=1)
    rows = prof > a.minink

    print("页%d  x[%.4f,%.4f] y[%.4f,%.4f]  渲染 %dx%d  阈值160/minink%d"
          % (a.page, x0, x1, y0, y1, w, h, a.minink))
    i = 0
    k = 0
    while i < h:
        if rows[i]:
            j = i
            while j < h and rows[j]:
                j += 1
            k += 1
            ya = max(y0, y0 + (i - a.pad) / h * (y1 - y0))
            yb = min(y1, y0 + (j + a.pad) / h * (y1 - y0))
            print("  段%-2d  px %5d-%5d  高%4d  ->  y %.4f - %.4f  (高 %.4f)"
                  % (k, i, j, j - i, ya, yb, yb - ya))
            i = j
        else:
            i += 1
    if k == 0:
        print("  ！窗口内没有任何墨迹，检查坐标是否落在图形上")
    doc.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())