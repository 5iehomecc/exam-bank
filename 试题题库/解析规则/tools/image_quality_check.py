# -*- coding: utf-8 -*-
"""题干位图离线体检：筛出低清 / 模糊 / 贴边 / 近空白 / 低对比的复查候选。

定位：只读筛查，不自动判废、不改图；是否裁剪留白 / 重绘须人工对照原卷确认
（贴边可能是原卷构图，整页扫描大图铺满属正常）。

检测对象：卷夹内位图 `*.jpg/*.jpeg/*.png`；SVG 矢量不检。自动排除 `backup_*/`、
`cache/`、`【待处理】/`、`*_imgcheck.json`。

指标（灰度 numpy，不依赖 cv2）：
  - 尺寸：宽 / 高 / 总像素；
  - blur：Laplacian 二阶差分平方均值（越小越糊，参考列）；
  - gray_std：灰度标准差（越小越接近空白 / 低对比）；
  - edge：最大边带（3px）非白占比；仅局部小图（宽高均 < `--page-side`）参与贴边判定；
  - 压缩比：KB / 万像素（JPEG 过度压缩参考列，不单独打标）。

标签（可叠加）：
  - `blank`        近空白（gray_std < --blank-std）
  - `tiny`        尺寸过小（短边 < --min-side 或总像素 < --min-pixels）
  - `blurry`      偏糊（blur < --blurry-lap）
  - `edge-touch`  局部图贴边（edge > --edge-thr）
  - `low-contrast`低对比（gray_std < --low-std）

分级：FAIL＝blank 或总像素 < 5000；其余标签为 WARN；无标签 OK。
退出码：存在 FAIL 为 1；仅 WARN / 全 OK 为 0；无扫描目录 2。

用法：
  python image_quality_check.py --dir <试卷文件夹>
  python image_quality_check.py --root <学科目录> --csv report.csv
  python image_quality_check.py --dir <试卷文件夹> --blurry-lap 150 --edge-thr 0.6
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image

EXTS = {".jpg", ".jpeg", ".png"}
SKIP_PARTS = {"backup", "cache", "backup_png", "【待处理】"}
MIN_PIXELS_FAIL = 5000


def is_skipped(p: Path, root: Path) -> bool:
    # 只判定相对 root 之下的路径段，避免 root 自身或祖先目录名命中而误跳
    try:
        rel = p.relative_to(root)
    except ValueError:
        return True
    return any(part in SKIP_PARTS or part.startswith("backup") for part in rel.parts)


def measure(p: Path):
    im = Image.open(p)
    w, h = im.size
    g = np.asarray(im.convert("L"), dtype=np.float32)
    pixels = w * h
    # Laplacian 二阶差分
    lap = (g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
           - 4 * g[1:-1, 1:-1])
    blur = float((lap * lap).mean()) if lap.size else 0.0
    gray_std = float(g.std())
    b = 3
    bands = [g[:b, :], g[-b:, :], g[:, :b], g[:, -b:]]
    edge = float(max((band < 245).mean() for band in bands))
    kb = p.stat().st_size / 1024
    comp = kb / (pixels / 10000) if pixels else 0.0
    return {"w": w, "h": h, "pixels": pixels, "blur": round(blur, 1),
            "gray_std": round(gray_std, 1), "edge": round(edge, 2),
            "kb": round(kb, 1), "comp": round(comp, 2)}


def classify(m: dict, args) -> list:
    tags = []
    if m["gray_std"] < args.blank_std:
        tags.append("blank")
    if m["w"] < args.min_side or m["h"] < args.min_side or m["pixels"] < args.min_pixels:
        tags.append("tiny")
    # 模糊度受尺寸 / 线条密度影响大：仅对大图（>10 万像素）判定，小片段线条少天然偏低
    if m["pixels"] > 100000 and m["blur"] < args.blurry_lap:
        tags.append("blurry")
    if m["w"] < args.page_side and m["h"] < args.page_side and m["edge"] > args.edge_thr:
        tags.append("edge-touch")
    if m["gray_std"] < args.low_std:
        tags.append("low-contrast")
    return tags


def level(tags, m, warn_tiny: bool) -> str:
    if "blank" in tags or m["pixels"] < MIN_PIXELS_FAIL:
        return "FAIL"
    warn_tags = set(tags)
    if not warn_tiny:
        warn_tags.discard("tiny")
    return "WARN" if warn_tags else "OK"


def collect(root: Path, skip=True):
    for p in root.rglob("*"):
        if p.suffix.lower() in EXTS and (not skip or not is_skipped(p, root)):
            yield p


def main():
    ap = argparse.ArgumentParser(description="题干位图离线体检（只读筛查）")
    ap.add_argument("--dir", help="单个卷夹路径")
    ap.add_argument("--root", help="批量扫描的学科 / 题库根目录")
    ap.add_argument("--csv", default=None, help="明细落盘 CSV")
    ap.add_argument("--json", default=None, help="汇总落盘 JSON")
    ap.add_argument("--min-side", type=int, default=120, help="tiny 短边阈值（默认 120）")
    ap.add_argument("--min-pixels", type=int, default=15000, help="tiny 总像素阈值（默认 1.5 万）")
    ap.add_argument("--blurry-lap", type=float, default=100, help="blurry Laplacian 阈值（默认 100）")
    ap.add_argument("--blank-std", type=float, default=10, help="blank 灰度 std 阈值（默认 10）")
    ap.add_argument("--low-std", type=float, default=22, help="low-contrast 灰度 std 阈值（默认 22）")
    ap.add_argument("--edge-thr", type=float, default=0.5, help="edge-touch 贴边率阈值（默认 0.5）")
    ap.add_argument("--page-side", type=int, default=800, help="整页大图边长阈值，超过则豁免贴边判定")
    ap.add_argument("--warn-tiny", action="store_true", help="把 tiny（局部小图尺寸小）也计入 WARN，默认仅作信息列")
    a = ap.parse_args()

    root = Path(a.dir) if a.dir else Path(a.root) if a.root else None
    if root is None or not root.is_dir():
        print("!! 需 --dir <试卷文件夹> 或 --root <目录>")
        return 2

    rows = []
    for p in collect(root, skip=bool(a.root)):
        try:
            m = measure(p)
            tags = classify(m, a)
            lv = level(tags, m, a.warn_tiny)
            rows.append({"path": str(p), "name": p.name, "level": lv,
                         "tags": ",".join(tags), **m})
        except Exception as e:
            rows.append({"path": str(p), "name": p.name, "level": "FAIL",
                         "tags": "read-error", "error": str(e)})

    order = {"FAIL": 0, "WARN": 1, "OK": 2}
    rows.sort(key=lambda r: (order[r["level"]], r["name"]))

    counts = {"FAIL": 0, "WARN": 0, "OK": 0}
    for r in rows:
        counts[r["level"]] += 1

    print("扫描位图 %d 张：FAIL %d / WARN %d / OK %d" %
          (len(rows), counts["FAIL"], counts["WARN"], counts["OK"]))
    for r in rows:
        if r["level"] == "OK":
            continue
        print("  [%s] %s  %dx%d px=%d blur=%s std=%s edge=%s %s" %
              (r["level"], r["name"], r["w"], r["h"], r["pixels"],
               r["blur"], r["gray_std"], r["edge"], r["tags"]))

    if a.csv:
        with open(a.csv, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["level", "name", "tags", "w", "h",
                              "pixels", "blur", "gray_std", "edge", "kb", "comp", "path"])
            w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k, "") for k in w.fieldnames})
        print("明细已写入 " + a.csv)

    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"root": str(root), "counts": counts, "rows": rows},
                      f, ensure_ascii=False, indent=2)

    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
