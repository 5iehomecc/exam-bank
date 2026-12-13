# -*- coding: utf-8 -*-
"""题干忠实度体检：源卷 MD 的题干 vs 扫描件 OCR 文本，逐题比对。

为什么需要它：扫描版试卷转写时，模型容易把"读懂"当"抄写"，改写原句而自查不出来。
本脚本提供一道机械闸门：与原卷 OCR 明显不一致的题会被点名，必须回原图复核。

用法：
  python fidelity_check.py --md "卷.md" --ocr "ocr目录" [--th 0.95] [--json out.json]

判定口径（只比汉字序列，规避 OCR 对字母、符号、上下标的误识）：
  cov_md  = MD 题干中被 OCR 证实的汉字占比（主判据；改写会显著拉低它）
  cov_ocr = OCR 文本中被 MD 覆盖的占比（图注、页脚会造成它偏低，仅供参考）
  cov_md < --th 判为"需复核"；数字串差异仅作提示（OCR 易把 0/O、1/l 混淆）
"""
import argparse, json, os, re, sys
from difflib import SequenceMatcher

CJK = re.compile(r"[\u4e00-\u9fff]")
NUM = re.compile(r"\d+(?:\.\d+)?")
BOILER = re.compile(r"(八年级物理|第.{0,2}页|共.{0,3}页)")
HEAD = re.compile(r"^[一二三四五六]、?[^。]{0,12}(选择题|填空题|实验探究题|科普阅读题|计算题)")


def cjk_only(s: str) -> str:
    return "".join(CJK.findall(s))


def md_questions(md_text: str):
    lines = md_text.replace("\r\n", "\n").split("\n")
    starts = []
    for i, l in enumerate(lines):
        m = re.match(r"^(\d+)[.．]\s*", l)
        if m:
            starts.append((i, int(m.group(1))))
    out = {}
    for i, num in starts:
        j = i + 1
        while j < len(lines):
            if lines[j].startswith("## ") or re.match(r"^\d+[.．]\s*", lines[j]):
                break
            j += 1
        out[num] = "\n".join(l for l in lines[i:j] if not l.startswith("!["))
    return out


def ocr_lines(ocr_dir: str):
    files = sorted([f for f in os.listdir(ocr_dir) if re.fullmatch(r"p\d+\.txt", f)],
                   key=lambda x: int(re.findall(r"\d+", x)[0]))
    lines = []
    for f in files:
        with open(os.path.join(ocr_dir, f), encoding="utf-8-sig") as fh:
            lines += [l.rstrip("\n") for l in fh]
    return [re.sub(r"\s+", "", l).replace("\ufeff", "") for l in lines]


def trim_segment(lines):
    """去掉页脚与后续大题/科普短文，避免非题干内容拉低相似度。"""
    keep = []
    for l in lines:
        if HEAD.match(l) or "阅读下面的短文" in l:
            break
        if BOILER.search(l):
            continue
        keep.append(l)
    return "\n".join(keep)


def split_by_anchor(md_q, lines):
    """用每题开头若干汉字定位起始行，避免依赖 OCR 对题号分隔符的识别。"""
    idx, pos = {}, 0
    for n in sorted(md_q):
        anchor = cjk_only(md_q[n])[:12]
        if not anchor:
            continue
        best, bi = 0.0, None
        for i in range(pos, len(lines)):
            cand = cjk_only(lines[i])
            if len(cand) < 4:
                continue
            r = SequenceMatcher(None, anchor, cand[:len(anchor) + 6]).ratio()
            if r > best:
                best, bi = r, i
        if bi is not None and best >= 0.55:
            idx[n] = bi
            pos = bi + 1
    seg, ks = {}, sorted(idx)
    for k, n in enumerate(ks):
        end = idx[ks[k + 1]] if k + 1 < len(ks) else len(lines)
        seg[n] = trim_segment(lines[idx[n]:end])
    return seg


def tokens(s: str):
    return sorted(NUM.findall(s.replace(" ", "")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", required=True)
    ap.add_argument("--ocr", required=True)
    ap.add_argument("--th", type=float, default=0.95)
    ap.add_argument("--json")
    a = ap.parse_args()

    with open(a.md, encoding="utf-8") as fh:
        md_q = md_questions(fh.read())
    seg = split_by_anchor(md_q, ocr_lines(a.ocr))

    rows, bad = [], []
    for n in sorted(md_q):
        if n not in seg:
            rows.append((n, None, None, "定位失败", []))
            bad.append(n)
            continue
        m, o = cjk_only(md_q[n]), cjk_only(seg[n])
        sm = SequenceMatcher(None, m, o)
        matched = sum(b.size for b in sm.get_matching_blocks())
        cov_md = matched / max(len(m), 1)
        cov_ocr = matched / max(len(o), 1)
        miss = [t for t in tokens(seg[n]) if t not in tokens(md_q[n])]
        flag = "" if cov_md >= a.th else "需复核"
        if flag:
            bad.append(n)
        rows.append((n, cov_md, cov_ocr, flag, miss))

    print("题号  cov_md  cov_ocr  判定    数字提示（OCR 有而 MD 无）")
    for n, r, c, f, miss in rows:
        rs = "  -  " if r is None else "%.3f" % r
        cs = "  -  " if c is None else "%.3f" % c
        print("%3d   %s   %s   %-6s  %s" % (n, rs, cs, f, ",".join(miss[:8])))
    vals = [r for _, r, _, _, _ in rows if r is not None]
    print("\n共 %d 题，平均 cov_md = %.3f，需复核 %d 题：%s"
          % (len(rows), sum(vals) / max(len(vals), 1), len(bad), bad if bad else "无"))

    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump([{"q": n, "cov_md": r, "cov_ocr": c, "flag": f, "missing_numbers": miss}
                       for n, r, c, f, miss in rows], fh, ensure_ascii=False, indent=1)
        print("已写出", a.json)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())