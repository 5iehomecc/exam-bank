# -*- coding: utf-8 -*-
"""配图完整性对账（Rules-数理化试卷 4.5 强制验证 / 4.7 第 22 条）

用法：
    python tools/verify_imgs.py                      # 默认扫描整个试题题库（各学科归档；跳过【待处理】临时区与 tools）
    python tools/verify_imgs.py --root <目录>         # 只扫某个目录（其下每个子文件夹视为一个卷夹）
    python tools/verify_imgs.py --root <目录> --csv out.csv
    python tools/verify_imgs.py --vol <卷夹路径>       # 只扫单个卷夹

检查项：
  1. 逐题图数对账：原卷该题图片数 == Q 文件题干区 -P{nn} 引用数（去重）
     · 材料题（请阅读《…》并回答 N 题）的图片归 N 题，不归上一题
  2. Q 文件引用的图片文件是否存在
  3. 孤儿图：卷夹内每张 *-P*.jpg/png… 必须被某个 Q 文件引用
  4. 题干区是否残留 <div>/<img>/<table>/http 远程链接
  5. 图片文件名中的 Q 号是否与 Q 文件一致
"""
import argparse
import csv
import glob
import os
import re
import sys

MD_IMG_MD = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
MD_IMG_HTML = re.compile(r"<img[^>]+src=[\"']([^\"']+)", re.I)


def md_imgs(text):
    return MD_IMG_MD.findall(text) + MD_IMG_HTML.findall(text)


LOCAL_P_REF = re.compile(r"-P\d+\.(?:jpg|jpeg|png|gif|webp|bmp|svg)", re.I)
P_FILE = re.compile(r"-P\d+\.(?:jpg|jpeg|png|gif|webp|bmp|svg)$", re.I)
MATERIAL_KEYS = ("请阅读", "阅读下列材料", "阅读材料", "请根据上述材料")


def list_volumes(root):
    """递归收集含 Q 文件的目录（视为卷夹），深度不超过 3，跳过 temp/缓存目录。"""
    vols = []
    root = os.path.abspath(root)
    skip_exact = {"temp", "__pycache__", ".git", ".obsidian", "tools", "cache",
                  "node_modules", "旧版-python", "【待处理】"}

    def _skipped(name):
        n = name.lower()
        return n in skip_exact or n.startswith("backup")

    for cur, dirs, _files in os.walk(root):
        dirs[:] = [x for x in dirs if not _skipped(x)]
        depth = cur[len(root):].count(os.sep)
        if depth > 3:
            dirs[:] = []
            continue
        if has_q_files(cur):
            vols.append(cur)
    return sorted(vols)


def has_q_files(d):
    return bool(glob.glob(os.path.join(d, "*-Q[0-9]*.md")))


def q_files(d):
    out = {}
    for p in glob.glob(os.path.join(d, "*-Q[0-9]*.md")):
        m = re.search(r"-Q(\d+)\.md$", os.path.basename(p))
        if m:
            out[int(m.group(1))] = p
    return out


def source_md(d):
    """原卷 MD：目录内非 Q、非 FIG、非 README 的 md，优先与文件夹同名。"""
    base = os.path.basename(d.rstrip("\\/"))
    cands = [p for p in glob.glob(os.path.join(d, "*.md"))
             if not re.search(r"-Q\d+\.md$", os.path.basename(p))
             and "FIG" not in os.path.basename(p)
             and os.path.basename(p).lower() != "readme.md"]
    for p in cands:
        if os.path.splitext(os.path.basename(p))[0] == base:
            return p
    return cands[0] if cands else None


def md_image_counts(path):
    """返回 {题号: 唯一图片数}。

    归属规则（依次判定）：
      · 图后紧跟的图注写“第 N 题图” → 归 N 题（跨题图，如“第22（1）题图”排在第 21 题末尾）；
      · 块内前部出现“阅读材料/请阅读”（≤60 字符）→ 属于本题；
      · 块尾出现“请阅读《…》并回答 N 题” → 归 N 题；
      · 其余属于本题。
    答案区（教师版评分参考）整体剔除。
    """
    with open(path, encoding="utf-8", errors="ignore") as fh:
        txt = fh.read()
    # 教师版/含答案卷：答案区（含评分参考）里的图属于解答，不计入题图。
    # 只在标题行以“答案/评分参考”结尾时才截断，避免“请把答案填写在横线上”这类误判。
    m = re.search(r"(?m)^#{1,4}\s*[^\n]{0,20}?(参考答案|答案及评分参考|答案与解析|试题答案|评分参考|评分标准)\s*$", txt)
    if m and m.start() > 200:
        txt = txt[:m.start()]
    parts = re.split(r"(?m)^(\d{1,3})[.．]\s*", txt)
    blocks = {}
    for i in range(1, len(parts), 2):
        n = int(parts[i])
        blocks[n] = blocks.get(n, "") + parts[i + 1]

    counts = {n: set() for n in blocks}
    for n, b in blocks.items():
        # 材料区：“请阅读《…》并回答 N 题”之后属于 N 题
        cut = -1
        for k in MATERIAL_KEYS:
            j = b.find(k)
            if j >= 0 and (cut < 0 or j < cut):
                cut = j
        mat_target = None
        if cut > 60:
            mm = re.search(r"回答\s*(\d{1,3})\s*题", b[cut:])
            if mm:
                mat_target = int(mm.group(1))
        # 逐张图判断图注归属
        for rx in (MD_IMG_MD, MD_IMG_HTML):
            for mm in rx.finditer(b):
                url = mm.group(1)
                tail = b[mm.end():mm.end() + 160]
                cap = re.search(r"第\s*(\d{1,3})\s*(?:[（(][^）)]{0,8}[）)])?\s*题\s*图", tail)
                if cap:
                    owner = int(cap.group(1))
                elif mat_target is not None and mm.start() > cut:
                    owner = mat_target
                else:
                    owner = n
                counts.setdefault(owner, set())
                counts[owner].add(url)
    return {n: len(v) for n, v in counts.items()}


def stem_part(t):
    s = t.split("> [!question]")[0]
    # 去掉 YAML frontmatter（source 字段常是微信链接，不算题干残留）
    m = re.match(r"^---\n.*?\n---\n", s, re.S)
    return s[m.end():] if m else s


def load_waiver(d):
    """卷夹内 _imgcheck.json：{"Q23": "原卷三图已合并为一张，内容完整"} 表示已人工核对。"""
    p = os.path.join(d, "_imgcheck.json")
    if not os.path.exists(p):
        return {}
    try:
        import json
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def check_volume(d):
    issues = []   # (kind, q, detail, level)  level: error / warn
    qs = q_files(d)
    if not qs:
        return None
    md = source_md(d)
    md_counts = md_image_counts(md) if md else {}
    if md and not md_counts:
        # 目录里的 md 不是卷（散题/知识点文），没有原卷可对账
        md = None
    # 题号结构是否可信（原卷题号集合与 Q 文件一一对应）
    struct_ok = bool(md) and set(md_counts) == set(qs)
    struct_info = None
    if md and not struct_ok:
        miss = sorted(set(qs) - set(md_counts))
        extra = sorted(set(md_counts) - set(qs))
        # 题号不可 1:1 时，逐题对账无意义，只做卷级总量比对（结论在下面汇总）
        struct_info = (len(md_counts), len(qs), miss[:6], extra[:6])
        md_total = sum(md_counts.values())
    else:
        md_total = None
    used = set()
    for q, p in sorted(qs.items()):
        with open(p, encoding="utf-8", errors="ignore") as fh:
            t = fh.read()
        head = stem_part(t)
        refs = [r for r in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", head)]
        p_refs = [r for r in refs if LOCAL_P_REF.search(r)]
        uniq = []
        for r in p_refs:
            if r not in uniq:
                uniq.append(r)
        # 孤儿判定看全文引用（解析区引用同一张图也算已用）
        all_refs = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", t) + md_imgs(t)
        used |= {os.path.basename(r) for r in all_refs}
        used |= {os.path.basename(r) for r in refs}
        # 1) 数量对账（仅题号 1:1 时逐题比；否则卷级比，见下）
        if md is not None and struct_ok:
            want = md_counts.get(q, 0)
            if want != len(uniq):
                issues.append(("图数不符", q, "原卷 %d 张 / Q 文件 %d 张" % (want, len(uniq)), "error"))
        # 2) 文件缺失
        for r in refs:
            if not os.path.exists(os.path.join(d, r)):
                issues.append(("文件缺失", q, r, "error"))
        # 3) HTML / 远程残留
        if re.search(r"<div|<img|<table|<center", head):
            issues.append(("HTML残留", q, "题干区含 HTML 标签", "error"))
        if "http" in head:
            issues.append(("远程未本地化", q, "题干区含 http 链接", "error"))
        # 4) 文件名题号一致性
        for r in uniq:
            m = re.search(r"-Q(\d+)-P\d+\.", os.path.basename(r))
            if m and int(m.group(1)) != q:
                issues.append(("图归属错", q, os.path.basename(r), "error"))
    # 5) 孤儿图（只统计与本题集同源的图；前缀可能缺 -001 段，按包含关系判定）
    def q_prefix(name):
        return name.split("-Q")[0]

    q_prefixes = {q_prefix(os.path.basename(p)) for p in qs.values()}
    all_p = []
    for x in glob.glob(os.path.join(d, "*-P[0-9]*.*")):
        nm = os.path.basename(x)
        if not P_FILE.search(nm):
            continue
        pfx = q_prefix(nm)
        if any(pfx.startswith(q) or q.startswith(pfx) for q in q_prefixes):
            all_p.append(nm)
    orphans = sorted(set(all_p) - used)
    for o in orphans:
        issues.append(("孤儿图", None, o, "error"))
    if md_total is not None:
        if md_total > len(all_p):
            issues.append(("卷级缺图", None,
                           "原卷唯一图 %d 张 / 本地 %d 张" % (md_total, len(all_p)), "error"))
        elif md_total < len(all_p):
            issues.append(("卷级多图", None,
                           "原卷唯一图 %d 张 / 本地 %d 张" % (md_total, len(all_p)), "warn"))
    if struct_info is not None:
        n_md, n_q, miss, extra = struct_info
        same = md_total == len(all_p)
        issues.append(("题号结构", None,
                       "原卷 %d 个题号 / Q 文件 %d 个（缺 %s 多 %s）；按卷级核对：原卷图 %d / 本地图 %d，%s"
                       % (n_md, n_q, miss, extra, md_total, len(all_p),
                          "总量一致（原卷题号 OCR 缺失/混排所致，逐题对账不适用）"
                          if same else "总量不一致，需人工确认"),
                       "warn" if same else "error"))
    # 已人工核对的条目（合并图、口径差异）降为提示
    wv = load_waiver(d)
    if wv:
        kept = []
        for kind, q, detail, lv in issues:
            key = "Q%02d" % q if q else None
            if key and key in wv:
                kept.append((kind, q, "%s（已核：%s）" % (detail, wv[key]), "waived"))
            else:
                kept.append((kind, q, detail, lv))
        issues = kept
    return {
        "dir": d,
        "q_count": len(qs),
        "md_images": sum(md_counts.values()) if md else None,
        "local_p": len(all_p),
        "orphans": len(orphans),
        "issues": issues,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    ap.add_argument("--vol", default=None)
    ap.add_argument("--csv", default=None)
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    # 本脚本位于 试题题库\解析规则\tools\，默认扫描上两级的题库根
    default_root = os.path.dirname(os.path.dirname(here))
    root = args.root or default_root
    if args.vol:
        vols = [args.vol]
    elif os.path.isdir(root):
        vols = list_volumes(root)
    else:
        print("目录不存在:", root)
        return 2

    rows = []
    n_err = n_warn = n_waived = 0
    for v in vols:
        r = check_volume(v)
        if not r:
            continue
        rows.append(r)
        errs = [x for x in r["issues"] if x[3] == "error"]
        warns = [x for x in r["issues"] if x[3] == "warn"]
        waived = [x for x in r["issues"] if x[3] == "waived"]
        n_err += len(errs)
        n_warn += len(warns)
        n_waived += len(waived)
        if r["issues"]:
            print("\n%s" % os.path.basename(v))
            for kind, q, detail, lv in r["issues"]:
                tag = "Q%02d" % q if q else "--"
                mark = {"error": "!", "warn": "?", "waived": "v"}[lv]
                print("   %s [%s] %s %s" % (mark, kind, tag, detail))

    print("\n扫描卷夹 %d 个，问题 %d 处（待修 %d / 待核 %d / 已核 %d）"
          % (len(rows), n_err + n_warn + n_waived, n_err, n_warn, n_waived))
    print("%-58s %5s %8s %8s %6s %6s" % ("卷夹", "题数", "原卷图", "本地图", "孤儿", "问题"))
    for r in rows:
        if r["issues"]:
            print("%-58s %5d %8s %8d %6d %6d" % (
                os.path.basename(r["dir"])[:58], r["q_count"],
                r["md_images"] if r["md_images"] is not None else "-",
                r["local_p"], r["orphans"], len(r["issues"])))

    if args.csv:
        with open(args.csv, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["卷夹", "题号", "问题类型", "级别", "详情"])
            for r in rows:
                for kind, q, detail, lv in r["issues"]:
                    w.writerow([os.path.basename(r["dir"]), "Q%02d" % q if q else "",
                                kind, {"error": "待修", "warn": "待核",
                                       "waived": "已核"}[lv], detail])
        print("明细已写入", args.csv)
    return 0 if n_err == 0 else 1


if __name__ == "__main__":
    sys.exit(main())