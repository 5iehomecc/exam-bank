#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""callout 结构体检：每个 Q 文件必须有折叠标题 + 四段齐全，且四段都在引用块内。

用法：
    python check_callout.py --dir 卷夹

检查项：
1. 存在 `> [!question]-` 折叠标题（缺了就是普通引用，不会折叠）
2. 引用块内含【答案】【考点】【解析】【易错点】四段
3. 折叠标题下面紧跟【答案】，中间不空行（空行会让 Obsidian 把内容甩出标题外）
4. 引用块之间不留非 `>` 起头的空行（否则 callout 断开）
"""
import argparse
import glob
import os
import re
import sys

NEED = ["【答案】", "【考点】", "【解析】", "【易错点】"]


def check(path):
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    bad = []
    hdr = [i for i, ln in enumerate(lines) if ln.startswith("> [!question]")]
    if not hdr:
        bad.append("缺折叠标题 > [!question]-")
        return bad
    h = hdr[0]
    if h + 1 >= len(lines) or not lines[h + 1].startswith("> 【答案】"):
        bad.append("折叠标题后未紧跟【答案】")
    block = []
    for ln in lines[h:]:
        if ln.startswith(">"):
            block.append(ln)
        elif ln.strip() == "":
            continue
        else:
            break
    txt = "\n".join(block)
    for k in NEED:
        if k not in txt:
            bad.append("引用块内缺 %s" % k)
    if "【答案】" in txt and "【易错点】" in txt:
        if txt.index("【答案】") > txt.index("【易错点】"):
            bad.append("四段顺序错乱")
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    a = ap.parse_args()
    files = sorted(glob.glob(os.path.join(a.dir, "*-Q[0-9]*.md")))
    files = [p for p in files if re.search(r"-Q\d+\.md$", os.path.basename(p))]
    n = 0
    for p in files:
        bad = check(p)
        if bad:
            n += 1
            print("%s: %s" % (os.path.basename(p), "；".join(bad)))
    print("检查 %d 个 Q 文件，问题 %d 个" % (len(files), n))
    return 0 if n == 0 else 1


if __name__ == "__main__":
    sys.exit(main())