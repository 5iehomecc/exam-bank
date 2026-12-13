# -*- coding: utf-8 -*-
"""按 JSON 清单批量裁图，并生成验收拼图 review.png。

清单格式（UTF-8，无 BOM）:
[
  {"q":"Q03","idx":1,"page":1,"x0":0.7290,"y0":0.5540,"x1":0.9025,"y1":0.6530},
  {"q":"Q19","idx":2,"page":4,"x0":0.4880,"y0":0.3010,"x1":0.9600,"y1":0.5775}
]

用法:
  python pdf2md_crop.py --pdf 卷.pdf --out 卷夹 --prefix MAT-7-2-20250701-002 --spec crops.json
  可选: --dpi 300  --review review.png  --only Q19,Q24  --dry

输出文件名固定为 <prefix>-<q>-P<idx两位>.png，与 MD 里的引用路径一一对应，
所以改坐标不需要改 MD，重跑即可覆盖。
"""
import argparse
import json
import os
import sys

import pymupdf
from PIL import Image, ImageDraw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", required=True, help="输出目录（卷夹）")
    ap.add_argument("--prefix", required=True, help="ID 前缀，如 MAT-7-2-20250701-002")
    ap.add_argument("--spec", required=True, help="crops.json 路径")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--review", default="review.png", help="拼图输出路径，空字符串则不生成")
    ap.add_argument("--only", default="", help="只裁这些题号，逗号分隔，如 Q19,Q24")
    ap.add_argument("--dry", action="store_true", help="只打印不写文件")
    a = ap.parse_args()

    with open(a.spec, encoding="utf-8-sig") as fh:
        crops = json.load(fh)
    only = {s.strip() for s in a.only.split(",") if s.strip()}

    doc = pymupdf.open(a.pdf)
    tiles = []
    for c in crops:
        if only and c["q"] not in only:
            continue
        p = doc[c["page"] - 1]
        r = p.rect
        clip = pymupdf.Rect(
            r.x0 + c["x0"] * r.width, r.y0 + c["y0"] * r.height,
            r.x0 + c["x1"] * r.width, r.y0 + c["y1"] * r.height,
        )
        pix = p.get_pixmap(dpi=a.dpi, clip=clip)
        name = "%s-%s-P%02d.png" % (a.prefix, c["q"], c["idx"])
        fn = os.path.join(a.out, name)
        if a.dry:
            print("%-34s %4dx%-4d (dry)" % (name, pix.width, pix.height))
            continue
        pix.save(fn)
        tiles.append(("%s-P%02d" % (c["q"], c["idx"]), Image.open(fn).convert("RGB")))
        print("%-34s %4dx%-4d %6.1fKB" % (name, pix.width, pix.height,
                                          os.path.getsize(fn) / 1024.0))
    doc.close()

    if a.dry or not a.review or not tiles:
        return 0

    W, LBL = 720, 26
    cells = [(t, im.resize((W, max(1, int(im.height * W / im.width))))) for t, im in tiles]
    rows = (len(cells) + 1) // 2
    rowh = [0] * rows
    for k, (_t, im) in enumerate(cells):
        rowh[k // 2] = max(rowh[k // 2], im.height)
    H = sum(rowh) + (LBL + 8) * rows
    canvas = Image.new("RGB", (W * 2 + 16, H), "white")
    d = ImageDraw.Draw(canvas)
    y = 0
    for row in range(rows):
        for col in range(2):
            k = row * 2 + col
            if k >= len(cells):
                break
            t, im = cells[k]
            x = col * (W + 16) + 6
            d.text((x + 2, y + 6), t, fill="red")
            canvas.paste(im, (x, y + LBL))
        y += rowh[row] + LBL + 8
    canvas.save(a.review)
    print("review -> %s  %dx%d" % (a.review, canvas.size[0], canvas.size[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())