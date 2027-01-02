# -*- coding: utf-8 -*-
"""题干位图自动去白边：按墨迹包围盒收紧四周留白（不裁图形、不识别文字残迹）。

定位：新卷上线时的标准化去白边工具；**不替代人工对照原卷核对**——相邻题干
文字 / 公式残迹无法靠 bbox 区分，仍须人工目检；贴边图形靠 padding 保护不被切掉。

检测对象：位图 jpg/jpeg/png，排除 backup*/cache*/【待处理】/`*_imgcheck.json`。
跳过：整页大图（宽高均 >= `--page-side`）、近空白、bbox 占比 >= `--min-fill`（白边本就够紧）。

算法：灰度二值化（< `--thresh` 视为墨迹）→ 行列投影求包围盒 → 四周外扩 `--margin`
（相对短边比例，默认 6%）→ 裁剪，保留原色。

默认 dry-run 只打印前后尺寸与收紧量；`--apply` 写回前首次备份到
`backup_autocrop/<卷名>/`；`--review` 生成前后对比拼图供目检。

用法:
  python autocrop_images.py --dir <试卷文件夹>                       # dry-run 预览
  python autocrop_images.py --dir <试卷文件夹> --review prev.png      # 出对比拼图
  python autocrop_images.py --dir <试卷文件夹> --apply               # 写回（先备份）
  python autocrop_images.py --root <学科目录> --margin 0.08
退出码：成功 0；目录缺失 2；有处理失败 1。
"""
import argparse
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

EXTS = {".jpg", ".jpeg", ".png"}
SKIP_PARTS = {"backup", "cache", "backup_png", "【待处理】"}


def skipped(p: Path, root: Path) -> bool:
    # 只判定相对 root 之下的路径段，避免 root 自身或祖先目录名命中而误跳
    try:
        rel = p.relative_to(root)
    except ValueError:
        return True
    return any(part in SKIP_PARTS or part.startswith("backup") for part in rel.parts)


def collect(root: Path, skip=True):
    for p in root.rglob("*"):
        if p.suffix.lower() in EXTS and (not skip or not skipped(p, root)):
            yield p


def ink_bbox(gray: np.ndarray, thresh: int):
    mask = gray < thresh
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def plan_crop(im: Image.Image, margin: float, thresh: int, min_fill: float,
              page_side: int):
    w, h = im.size
    if w >= page_side and h >= page_side:
        return None, "整页大图跳过"
    gray = np.asarray(im.convert("L"))
    bb = ink_bbox(gray, thresh)
    if bb is None:
        return None, "近空白跳过"
    x0, y0, x1, y1 = bb
    fill = (x1 - x0) * (y1 - y0) / (w * h)
    if fill >= min_fill:
        return None, "白边已够紧(占比 %.2f)跳过" % fill
    pad = round(margin * min(w, h))
    x0 = max(0, x0 - pad); y0 = max(0, y0 - pad)
    x1 = min(w, x1 + pad); y1 = min(h, y1 + pad)
    return (x0, y0, x1, y1), "占比 %.2f → 裁后 %dx%d" % (fill, x1 - x0, y1 - y0)


def collect(root: Path, skip=True):
    for p in root.rglob("*"):
        if p.suffix.lower() in EXTS and (not skip or not skipped(p)):
            yield p


def main():
    ap = argparse.ArgumentParser(description="题干位图自动去白边（dry-run 优先，写回前备份）")
    ap.add_argument("--dir", help="单个卷夹")
    ap.add_argument("--root", help="批量学科 / 题库根目录")
    ap.add_argument("--margin", type=float, default=0.06, help="四周留白，相对短边比例（默认 0.06）")
    ap.add_argument("--thresh", type=int, default=245, help="非白灰度阈值（默认 245）")
    ap.add_argument("--min-fill", type=float, default=0.50, help="bbox 占比 < 此值才裁（默认 0.50；旋转/斜置图形四角白三角属构图，不当白边）")
    ap.add_argument("--page-side", type=int, default=800, help="整页大图边长阈值，超过跳过")
    ap.add_argument("--apply", action="store_true", help="写回（默认 dry-run）")
    ap.add_argument("--review", default=None, help="前后对比拼图输出路径")
    a = ap.parse_args()

    root = Path(a.dir) if a.dir else Path(a.root) if a.root else None
    if root is None or not root.is_dir():
        print("!! 需 --dir <试卷文件夹> 或 --root <目录>")
        return 2

    backup_root = None
    planned, failed, tiles = [], [], []
    for p in collect(root, skip=bool(a.root)):
        try:
            im = Image.open(p)
            box, msg = plan_crop(im, a.margin, a.thresh, a.min_fill, a.page_side)
            if box is None:
                print("  - %s  %s" % (p.name, msg))
                continue
            planned.append((p, im, box, msg))
            print("  * %s  %s" % (p.name, msg))
        except Exception as e:
            failed.append((p.name, str(e)))
            print("  ! %s  %s" % (p.name, e))

    print("\n计划裁剪 %d 张，跳过/失败 %d 张" % (len(planned), len(failed)))

    if a.apply and planned:
        backup_root = root / "backup_autocrop"
        for p, im, box, msg in planned:
            rel = p.relative_to(root)
            dst = backup_root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst)
            im.crop(box).save(p)
        print("已写回，备份目录：" + str(backup_root))

    if a.review and planned:
        cells = []
        for p, im, box, msg in planned:
            cropped = im.crop(box)
            cells.append((p.name, im.convert("RGB"), cropped.convert("RGB")))
        W, LBL = 520, 24
        rows = len(cells)
        rowh = []
        for _n, o, c in cells:
            rowh.append(max(o.height, c.height))
        H = sum(rowh) + (LBL + 6) * rows
        canvas = Image.new("RGB", (W * 2 + 20, H), "white")
        d = ImageDraw.Draw(canvas)
        y = 0
        for (n, o, c), rh in zip(cells, rowh):
            d.text((6, y + 4), n, fill="red")
            o.thumbnail((W, rh)); c.thumbnail((W, rh))
            canvas.paste(o, (6, y + LBL))
            canvas.paste(c, (W + 14, y + LBL))
            y += rh + LBL + 6
        canvas.save(a.review)
        print("对比拼图 -> %s" % a.review)

    if failed:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
