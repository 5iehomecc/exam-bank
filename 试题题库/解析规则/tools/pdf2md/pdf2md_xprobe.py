# -*- coding: utf-8 -*-
"""横向列块扫描：给定一条 y 带，从左到右扫，按"足够宽的空白间隙"把页面切成列块。

用途：一页上并排两个图形（图1 左、图2 右）时，靠它自动找出每块图形的 x 边界，
避免手工目测把左边图注（如"频数(学生人数)"）切掉。

用法:
  python pdf2md_xprobe.py --pdf 卷.pdf --page 4 --y 0.301,0.578
  可选: --x 0.06,0.99  --gap 0.010  --dpi 300

参数:
  --x     横向扫描范围（默认整页可用区 0.06~0.99）
  --gap   判定"列间空白"的最小间隙，占扫描宽度的比例。默认 0.010（约 1% 页宽）
          间隙判小了会把一个图切成两半，判大了会把两个图并成一块；先 0.01 试，不对再调
输出: 每块给出 x 归一化范围、像素宽、内容实际高度、墨迹密度。
      高度明显偏低（比如只有 30px）的多半是文字行而不是图形，可直接排除。
"""
import argparse
import sys

import numpy as np
import pymupdf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--page", type=int, required=True)
    ap.add_argument("--y", required=True, help="y0,y1 归一化")
    ap.add_argument("--x", default="0.06,0.99", help="扫描范围 x0,x1（默认 0.06,0.99）")
    ap.add_argument("--gap", type=float, default=0.010)
    ap.add_argument("--dpi", type=int, default=300)
    a = ap.parse_args()

    xlo, xhi = [float(v) for v in a.x.split(",")]
    y0, y1 = [float(v) for v in a.y.split(",")]

    doc = pymupdf.open(a.pdf)
    p = doc[a.page - 1]
    r = p.rect
    clip = pymupdf.Rect(
        r.x0 + xlo * r.width, r.y0 + y0 * r.height,
        r.x0 + xhi * r.width, r.y0 + y1 * r.height,
    )
    pix = p.get_pixmap(dpi=a.dpi, clip=clip)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    g = arr[:, :, :3].mean(axis=2) if pix.n >= 3 else arr[:, :, 0].astype(float)

    ink = g < 165
    colprof = ink.sum(axis=0)
    has = colprof > 1
    gapx = max(3, int(a.gap * pix.width / (xhi - xlo)))

    print("页%d  y %.4f-%.4f  x %.4f-%.4f  宽%d高%d  gap=%dpx"
          % (a.page, y0, y1, xlo, xhi, pix.width, pix.height, gapx))
    blocks = []
    i = 0
    while i < pix.width:
        if has[i]:
            j = i
            last = i
            while j < pix.width:
                if has[j]:
                    last = j
                    j += 1
                else:
                    k = j
                    while k < min(pix.width, j + gapx) and not has[k]:
                        k += 1
                    if k < pix.width and has[k]:
                        j = k
                    else:
                        break
            blocks.append((i, last))
            i = last + 1
        else:
            i += 1

    for n, (c0, c1) in enumerate(blocks, 1):
        sub = ink[:, c0:c1 + 1]
        rows = np.where(sub.any(axis=1))[0]
        hh = int(rows[-1] - rows[0]) if len(rows) else 0
        nx0 = xlo + c0 / pix.width * (xhi - xlo)
        nx1 = xlo + (c1 + 1) / pix.width * (xhi - xlo)
        flag = "  ← 疑似文字行" if hh < 60 else ""
        print("  块%-2d  x %.4f - %.4f  宽%.4f (%4dpx)  内容高%4dpx  密度%.3f%s"
              % (n, nx0, nx1, nx1 - nx0, c1 - c0, hh, sub.mean(), flag))
    doc.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())