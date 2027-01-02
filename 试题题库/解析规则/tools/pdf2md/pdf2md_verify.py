# -*- coding: utf-8 -*-
"""Q 文件机械校验：$ 配对、填空线空格、圈数包裹、行尾空白、残留 $$。

用法:
  python pdf2md_verify.py --dir 卷夹
  python pdf2md_verify.py --dir 卷夹 --glob "MAT-7-2-20250701-002-Q*.md"

已知误报：圈数判定用"前面 $ 的个数为奇数则视为在公式内"，
遇到 $$...$$ 残留时会误判成"圈数未包裹"——先把 $$ 改单 $（pdf2md_deblock.py）即可。
"""
import argparse
import glob
import os
import re
import sys

CIRCLE = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫"
PUNCT_AFTER_BLANK = "；;。，,.!！?？)）"
# 填空线硬伤：多下划线、左侧/右侧紧贴字母/数字/$/括号/标点（汉字旁不强加，口径同 Rules 2.3 自动批修）
RE_BLANK_RUN = re.compile(r"_{4,}")
RE_BLANK_LEFT = re.compile(r"([A-Za-z0-9$（(【\[。．，,；;：:！!？?）)】\].])___")
RE_BLANK_RIGHT = re.compile(r"___([A-Za-z0-9$）)】\]。．，,；;：:！!？?（(【\[\].])")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--glob", default="*-Q*.md")
    a = ap.parse_args()

    files = sorted(glob.glob(os.path.join(a.dir, a.glob)))
    bad = []
    for p in files:
        stem = os.path.basename(p)[:-3]
        with open(p, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        in_fm = False
        for i, line in enumerate(lines, 1):
            s = line.strip()
            # 只把文件头第一个 ---...--- 识别为 frontmatter；正文里的水平分割线不再翻转状态
            if i == 1 and s == "---":
                in_fm = True
                continue
            if in_fm and s == "---":
                in_fm = False
                continue
            if in_fm:
                continue
            plain = line.replace("\\$", "")
            if plain.count("$") % 2 == 1:
                bad.append((stem, i, "$ 单数", line[:70]))
            if "$$" in line:
                bad.append((stem, i, "残留 $$", line[:70]))
            for m in RE_BLANK_RUN.finditer(line):
                bad.append((stem, i, "填空线多下划线",
                            line[max(0, m.start() - 15):m.start() + 12]))
            for m in RE_BLANK_LEFT.finditer(line):
                bad.append((stem, i, "填空线左缺空格",
                            line[max(0, m.start() - 15):m.start() + 12]))
            for m in RE_BLANK_RIGHT.finditer(line):
                bad.append((stem, i, "填空线右缺空格",
                            line[max(0, m.start() - 15):m.start() + 12]))
            if line.lstrip().startswith("|") and "___" in line.replace("\\_\\_\\_", ""):
                bad.append((stem, i, "表格内填空线应转义 \\_\\_\\_", line[:70]))
            for m in re.finditer("(?<!\\$)([%s])" % CIRCLE, line):
                if line[:m.start()].count("$") % 2 == 0:
                    bad.append((stem, i, "圈数未包裹",
                                line[max(0, m.start() - 12):m.start() + 10]))
            if line != line.rstrip():
                bad.append((stem, i, "行尾空白", repr(line[-15:])))

    print("检查文件：%d" % len(files))
    if not bad:
        print("0 个问题")
        return 0
    for s, i, k, ctx in bad:
        print("%s:%d [%s] %s" % (s, i, k, ctx))
    print("\n合计 %d 个问题" % len(bad))
    return 1


if __name__ == "__main__":
    sys.exit(main())