# -*- coding: utf-8 -*-
"""把独占一行的块公式 $$...$$ 统一改成行内 $...$。

规则口径（本项目已定）：全卷不使用 $$，即使是独立成行的推导也用单 $。

用法:
  python pdf2md_deblock.py --dir 卷夹            # 预览
  python pdf2md_deblock.py --dir 卷夹 --apply    # 写入（写前首次备份到 backup_deblock/<卷名>/）

只处理"整行形如 > $$X$$"的行；体内还含 $ 的会跳过并打印，交人工处理。
"""
import argparse
import glob
import io
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BAK = os.path.join(HERE, "backup_deblock")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--glob", default="*-Q*.md")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()

    files = sorted(glob.glob(os.path.join(a.dir, a.glob)))
    total = 0
    skipped = 0
    for path in files:
        with io.open(path, "r", encoding="utf-8-sig") as fh:
            text = fh.read()
        lines = text.split("\n")
        changed = []
        for i, ln in enumerate(lines):
            s = ln.rstrip()
            if s.startswith("> $$") and s.endswith("$$") and len(s) > 6:
                body = s[4:-2].strip()
                if "$" in body:
                    print("SKIP(体内含$): %s L%d  %s" % (os.path.basename(path), i + 1, s))
                    skipped += 1
                    continue
                lines[i] = "> $" + body + "$"
                changed.append(i + 1)
        if changed:
            total += len(changed)
            print("%s  %d 处  行号 %s" % (os.path.basename(path), len(changed),
                                          ",".join(str(n) for n in changed)))
            if a.apply:
                vol = os.path.basename(os.path.dirname(os.path.abspath(path)))
                bdir = os.path.join(BAK, vol)
                os.makedirs(bdir, exist_ok=True)
                bpath = os.path.join(bdir, os.path.basename(path))
                if not os.path.exists(bpath):
                    shutil.copy2(path, bpath)
                with io.open(path, "w", encoding="utf-8", newline="") as fh:
                    fh.write("\n".join(lines))
    print("\n合计 %d 处，跳过 %d 处%s"
          % (total, skipped, "" if a.apply else "（预览，未写入）"))
    return 0


if __name__ == "__main__":
    sys.exit(main())