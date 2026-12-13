#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
题干忠实度体检（文本层版）：PDF 带文本层时，直接用文本层当权威底稿比 MD。
比 OCR 版更准：文本层是排版系统导出的原文，不存在误识。

用法：
    python fidelity_text.py --md 卷.md --pdf 卷.pdf [--th 0.98]

做法：按题取"前 8 个汉字"当锚点，在文本层汉字串里顺序定位，切出该题对应片段，
再用 difflib 求匹配字数占比 cov_md。锚点定位失败 = 该题在原文里找不到，直接报警。
只比汉字；公式符号、数字、标点在文本层里常缺失或乱序，不进主判据。
"""
import argparse
import difflib
import re
import sys

import pymupdf

CJK = re.compile(r"[\u4e00-\u9fff]")


def cjk_only(s):
    return "".join(CJK.findall(s))


def md_questions(md_text):
    lines = md_text.split("\n")
    qs, cur, buf = {}, None, []
    for ln in lines:
        m = re.match(r"^(\d{1,3})[.．]\s*", ln)
        if m:
            if cur is not None:
                qs[cur] = "\n".join(buf)
            cur, buf = int(m.group(1)), [ln]
            continue
        if ln.startswith(">") or ln.startswith("!["):
            continue
        if cur is not None:
            buf.append(ln)
    if cur is not None:
        qs[cur] = "\n".join(buf)
    return qs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", required=True)
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--th", type=float, default=0.98)
    ap.add_argument("--json", default="")
    a = ap.parse_args()

    with open(a.md, encoding="utf-8") as fh:
        md = fh.read()
    with pymupdf.open(a.pdf) as doc:
        ref = cjk_only("\n".join(p.get_text("text") for p in doc))
    qs = md_questions(md)

    seq = sorted(qs)
    anchors, pos, starts = {}, 0, {}
    for n in seq:
        s = cjk_only(qs[n])
        anc = s[:8]
        p = ref.find(anc, pos)
        if p < 0:
            p = ref.find(anc)
        starts[n] = p
        if p >= 0:
            pos = p
    order = sorted([n for n in seq if starts[n] >= 0], key=lambda x: starts[n])

    print("题号  cov_md  差异片段")
    res, bad = {}, []
    for idx, n in enumerate(seq):
        s = cjk_only(qs[n])
        p = starts[n]
        if p < 0:
            print("%3d     -    定位失败（原文找不到该题锚点） 需复核" % n)
            bad.append(n)
            continue
        nxt = [starts[m] for m in order if starts[m] > p]
        seg = ref[p: min(nxt) if nxt else len(ref)]
        sm = difflib.SequenceMatcher(None, s, seg, autojunk=False)
        hit = sum(b.size for b in sm.get_matching_blocks())
        cov = hit / max(1, len(s))
        diffs = [("MD「%s」/原文「%s」" % (s[i1:i2], seg[j1:j2]))
                 for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal"]
        res[n] = cov
        flag = "" if cov >= a.th else "需复核"
        if flag:
            bad.append(n)
        print("%3d  %.3f  %s %s" % (n, cov, diffs[0] if diffs else "", flag))

    avg = sum(res.values()) / max(1, len(res))
    print("\n共 %d 题，平均 cov_md = %.3f，需复核 %d 题：%s" % (len(seq), avg, len(bad), bad))
    if a.json:
        import json
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({str(k): round(v, 4) for k, v in res.items()}, fh,
                      ensure_ascii=False, indent=1)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())