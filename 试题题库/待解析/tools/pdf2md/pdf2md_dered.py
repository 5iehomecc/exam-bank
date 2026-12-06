#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""pdf2md_dered.py — 擦除裁图边缘被切断的红笔批注残迹

只删红色/粉色像素，不动黑色印刷内容；可选区域限定，避免误伤图内的红角标。
擦除后再用 --purge 做一次浅色二值净化，清掉抗锯齿留下的淡粉残影。

用法：
  # 擦除左侧 0-60 像素内的红色
  python pdf2md_dered.py --file 卷夹\\前缀-Q24-P01.png --region 0,0,60,-1

  # 再净化该区域灰度 >205 的浅色残影
  python pdf2md_dered.py --file ... --region 0,0,64,-1 --purge 205

  # 批处理（先擦红再净化），区域用 --region 指定
  python pdf2md_dered.py --glob "卷夹\\*Q25-P01.png" --region 270,330,-1,-1 --purge 205

region 用 x0,y0,x1,y1 像素坐标，-1 表示到边界。
"""
import argparse
import glob as globmod
import sys

import numpy as np
from PIL import Image


def apply(path, region, purge=None, dilate=True, thr_red=(12, 6, 90)):
    a = np.array(Image.open(path).convert("RGB"), dtype=int)
    h, w = a.shape[:2]
    x0, y0, x1, y1 = region
    x0 = 0 if x0 < 0 else x0
    y0 = 0 if y0 < 0 else y0
    x1 = w if x1 < 0 or x1 > w else x1
    y1 = h if y1 < 0 or y1 > h else y1
    R, G, B = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    rb, rg, rmin = thr_red
    reddish = (R - B > rb) & (R - G > rg) & (R > rmin) & \
              ~((np.abs(R - G) < 12) & (np.abs(G - B) < 12) & (R < 140))
    m = np.zeros((h, w), bool)
    m[y0:y1, x0:x1] = True
    kill = reddish & m
    if dilate:
        k = kill.copy()
        k[1:, :] |= kill[:-1, :]; k[:-1, :] |= kill[1:, :]
        k[:, 1:] |= kill[:, :-1]; k[:, :-1] |= kill[:, 1:]
        k &= m
        kill = k
    n1 = int(kill.sum())
    a[kill] = [255, 255, 255]
    n2 = 0
    if purge is not None:
        g = a.mean(axis=2)
        sub = g[y0:y1, x0:x1]
        pm = sub > purge
        n2 = int(pm.sum())
        a[y0:y1, x0:x1][pm] = [255, 255, 255]
    Image.fromarray(a.astype(np.uint8)).save(path)
    return n1, n2


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--file", help="单张图片路径")
    g.add_argument("--glob", help="通配符，如 \"卷夹\\*Q25-P01.png\"")
    ap.add_argument("--region", required=True, help="x0,y0,x1,y1（像素，-1 表示到边界）")
    ap.add_argument("--purge", type=int, default=None, help="净化阈值，如 205")
    ap.add_argument("--no-dilate", action="store_true")
    a = ap.parse_args()

    region = tuple(int(v) for v in a.region.split(","))
    if len(region) != 4:
        print("region 需要 4 个数")
        return 2
    files = [a.file] if a.file else sorted(globmod.glob(a.glob))
    if not files:
        print("未找到文件")
        return 0
    for f in files:
        n1, n2 = apply(f, region, a.purge, not a.no_dilate)
        print("%-46s red=%d purge=%d" % (f.split("\\")[-1], n1, n2))
    return 0


if __name__ == "__main__":
    sys.exit(main())