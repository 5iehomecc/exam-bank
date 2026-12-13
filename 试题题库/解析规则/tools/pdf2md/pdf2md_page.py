# -*- coding: utf-8 -*-
"""页面出图：整页大图（看版面）或指定区域窗口图（看细节）。

用法:
  整页:  python pdf2md_page.py --pdf 卷.pdf --page 2 --out pages/p2.png --dpi 140
  区域:  python pdf2md_page.py --pdf 卷.pdf --page 2 --x 0.19,0.47 --y 0.30,0.51 --out win.png --dpi 300

整页用 140dpi 就够看清"哪块是图形、哪块是文字"，文件小、看得快；
区域用 300dpi，与最终裁图同分辨率，所见即所得。
"""
import argparse
import sys

import pymupdf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--page", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dpi", type=int, default=140)
    ap.add_argument("--x", default="", help="x0,x1；不给则整页")
    ap.add_argument("--y", default="", help="y0,y1；不给则整页")
    a = ap.parse_args()

    doc = pymupdf.open(a.pdf)
    p = doc[a.page - 1]
    r = p.rect
    clip = None
    if a.x and a.y:
        x0, x1 = [float(v) for v in a.x.split(",")]
        y0, y1 = [float(v) for v in a.y.split(",")]
        clip = pymupdf.Rect(
            r.x0 + x0 * r.width, r.y0 + y0 * r.height,
            r.x0 + x1 * r.width, r.y0 + y1 * r.height,
        )
    pix = p.get_pixmap(dpi=a.dpi, clip=clip)
    pix.save(a.out)
    print("%s  %dx%d  dpi=%d  页尺寸 %.1fx%.1fpt"
          % (a.out, pix.width, pix.height, a.dpi, r.width, r.height))
    doc.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())