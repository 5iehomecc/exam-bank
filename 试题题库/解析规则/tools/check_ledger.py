#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""台账自检：比对「已处理试卷台账」与实际归档目录，找出遗漏 / 重复 / 未登记。

只读报告，不写盘。比对口径（台账第 5 行约定）：
  去掉日期后缀、扩展名、教师版 / 答案 / 含答案 等字样，去除括号与空格后再比较；
  精确相等为命中，未命中再做包含关系兜底并标「疑似 · 需人工辨认」。

匹配对象（学科目录下）：
  - 卷夹目录名（数理化建卷夹）；
  - 学科根目录散题整卷文件 stem（.md / .pdf）；
  - 单题 Q 文件（*-Qnn.md）不参与卷级匹配（其卷名在 frontmatter，不在文件名）。

用法：
  python check_ledger.py                      # 用默认题库根
  python check_ledger.py --root <试题题库根>  # 显式指定题库根
  python check_ledger.py --json out.json      # 落明细 JSON

退出码：0 = 无未闭合差异；1 = 有「台账有归档缺失」或「归档有未登记」精确项；
        2 = 未给可识别题库根。
"""
import argparse
import json
import os
import re
import sys

# 排除出归档扫描的目录名
EXCLUDE_DIRS = {"【待处理】", "解析规则"}
# 匹配时剥离的版本 / 答案类字样（不剥卷别：基础卷/提升卷，不剥章节号/Unit 号/年份主体）
DROP_WORDS = ["教师版", "含答案版", "含答案", "参考答案", "答案"]
# 末尾日期后缀：-20260403 / -202604 / 末尾纯年份 -2026
RE_DATE_TAIL = re.compile(r"[-_]\d{6,8}$")
RE_DATE_YEAR = re.compile(r"[-_]\d{4}$")
# 只剥离括号符号、保留内部序号（(2)、(Unit 2)、(一)）；版本词再由 DROP_WORDS 去除
RE_PAREN_BRACKET = re.compile(r"[（(【\[\]）)】]")
RE_NONWORD = re.compile(r"[^\u4e00-\u9fffA-Za-z0-9.]")


def normalize(name):
    """规范化卷名：去扩展名 / 括号符号（保留内部序号）/ 末尾日期后缀 / 答案版字样 / 非字数字符。

    保留章节号（7.7）、Unit 号、卷别（基础卷/提升卷）与卷名中间年份，避免不同卷归一撞车。
    """
    s = name
    m = re.match(r"^(.*)\.(md|pdf|docx?|png|jpe?g|svg)$", s, re.I)
    if m:
        s = m.group(1)
    s = RE_PAREN_BRACKET.sub("", s)
    for w in DROP_WORDS:
        s = s.replace(w, "")
    s = re.sub(r"[-_]\d{6,8}$", "", s)   # -20260403 / -202604
    s = re.sub(r"[-_]\d{4}$", "", s)      # 末尾纯年份 -2026
    s = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9.]", "", s).lower()
    return s


def parse_ledger(text):
    """解析台账，返回记录列表 [{name, subject, status, part, note}]。

    兼容三种布局（备注列可能含公式竖线 `|x+2|`，不得当列分隔，故备注合并剩余列）：
      7 列：序号|原始文件名|归档卷名|学科|日期|状态|备注
      5 列：序号|归档卷名|状态|日期|备注
      3 列：序号|归档卷名|状态
    part 区分「本次排查」与「历史基准」两区，跨区同名视为正常双区登记。
    """
    records = []
    cur_subject = ""
    part = ""
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            part = "本次排查" if "本次" in line else ("历史基准" if "历史" in line else "")
            continue
        if line.startswith("### "):
            section = line[4:].strip()
            cur_subject = re.sub(r"[（(].*?[)）]", "", section).strip()
            continue
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        cells = [c for c in cells if c != ""]
        if len(cells) < 2:
            continue
        if not re.match(r"^\d+$", cells[0]):
            continue  # 表头 / 分隔行
        is_seven = len(cells) >= 7 and (cells[1] == "—" or
                                        re.search(r"\.(docx?|pdf)$", cells[1], re.I))
        if is_seven:
            name, subject, status = cells[2], cells[3], cells[5]
            note = " | ".join(cells[6:])
        else:
            name, subject, status = cells[1], cur_subject, cells[2]
            note = " | ".join(cells[3:])
        if not name or name == "—":
            continue
        records.append({"name": name, "subject": subject, "status": status,
                        "part": part, "note": note})
    return records


def read_source_stem(path):
    """读单题 Q 文件 frontmatter 的 source 字段（卷名纯文本，可含双链锚点）。"""
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip() == "---":
                break
        for line in fh:
            s = line.strip()
            if s.startswith("source:"):
                v = s.split(":", 1)[1].strip().strip('"').strip("'")
                # 去掉双链锚点 #题号
                v = v.split("#", 1)[0]
                return v
    return None


def scan_archive(root):
    """扫描归档目录，返回 {学科: {规范化卷名: (原始名, 类型)}}。

    类型：dir=卷夹；file=根目录整卷散题；single-q=单题 Q 文件（卷名取自 source）。
    """
    archive = {}
    if not os.path.isdir(root):
        return archive
    for sub in sorted(os.listdir(root)):
        p = os.path.join(root, sub)
        if not os.path.isdir(p) or sub in EXCLUDE_DIRS:
            continue
        entries = {}
        for d in sorted(os.listdir(p)):
            dp = os.path.join(p, d)
            if os.path.isdir(dp):
                entries[normalize(d)] = (d, "dir")
        for f in sorted(os.listdir(p)):
            fp = os.path.join(p, f)
            if not os.path.isfile(fp):
                continue
            if not f.lower().endswith((".md", ".pdf")):
                continue
            stem = os.path.splitext(f)[0]
            if re.search(r"-Q\d+\.md$", f):
                src = read_source_stem(fp)
                if src:
                    entries[normalize(src)] = (f, "single-q")
            else:
                entries[normalize(stem)] = (f, "file")
        archive[sub] = entries
    return archive


def fuzzy_hit(norm, pool):
    """先精确命中，再包含兜底；返回 (命中名, 是否疑似)。"""
    if norm in pool:
        return pool[norm], False
    for k, v in pool.items():
        if k and (k in norm or norm in k):
            return v, True
    return None, False


def fuzzy_hit(norm, pool):
    """先精确命中，再包含兜底；返回 (原始名, 类型, 是否疑似)。"""
    if norm in pool:
        raw, kind = pool[norm]
        return raw, kind, False
    for k, (raw, kind) in pool.items():
        if k and (k in norm or norm in k):
            return raw, kind, True
    return None, None, False


def main():
    ap = argparse.ArgumentParser(description="台账与归档目录双向比对自检（只读）")
    here = os.path.dirname(os.path.abspath(__file__))
    # tools 在 试题题库\解析规则\tools，上两级即 试题题库
    default_root = os.path.dirname(os.path.dirname(here))
    ap.add_argument("--root", default=default_root, help="试题题库根目录")
    ap.add_argument("--ledger", default=None, help="台账 MD 路径（默认在【待处理】下）")
    ap.add_argument("--json", default=None, help="明细 JSON 输出路径")
    args = ap.parse_args()

    root = args.root
    ledger = args.ledger or os.path.join(root, "【待处理】", "已处理试卷台账.md")
    if not os.path.isdir(root) or not os.path.isfile(ledger):
        print("!! 找不到题库根或台账：%s" % ledger)
        return 2

    with open(ledger, encoding="utf-8") as fh:
        text = fh.read()
    records = parse_ledger(text)
    archive = scan_archive(root)

    # 归档侧规范化集合（跨学科合并一份，便于跨学科同名兜底）
    all_arch = {}
    for entries in archive.values():
        all_arch.update(entries)

    # 台账侧规范化集合（同区内判重；跨区同名视为正常双区登记）
    ledger_map = {}
    seen = {}
    duplicates = []
    for rec in records:
        nm = normalize(rec["name"])
        key = (rec.get("part", ""), nm)
        if key in seen:
            duplicates.append(rec)
        else:
            seen[key] = rec
        ledger_map.setdefault(nm, rec)

    missing, unregistered, single_q, suspect = [], [], [], []
    for rec in records:
        nm = normalize(rec["name"])
        raw, kind, fuzzy = fuzzy_hit(nm, all_arch)
        if raw is None:
            missing.append(rec)
        elif fuzzy:
            suspect.append({**rec, "archived_as": raw, "kind": kind})

    for sub, entries in archive.items():
        for norm, (raw, kind) in entries.items():
            if norm not in ledger_map:
                hit, _, fuzzy = fuzzy_hit(norm, {normalize(r["name"]): (r["name"], "") for r in records})
                if hit is None:
                    item = {"subject": sub, "name": raw, "kind": kind}
                    (single_q if kind == "single-q" else unregistered).append(item)
                elif fuzzy:
                    suspect.append({"subject": sub, "name": raw, "archived_as": hit, "kind": kind})

    n_ledger = len(records)
    n_dirs = sum(len(v) for v in archive.values())
    print("=== 台账自检 ===")
    print("题库根：%s" % root)
    print("台账记录 %d 条；归档条目 %d（卷夹+散题整卷+单题Q）" % (n_ledger, n_dirs))
    print()

    def show(title, items, key="name"):
        print("【%s】%d 项" % (title, len(items)))
        for it in items:
            extra = "（疑似：%s）" % it["archived_as"] if it.get("archived_as") else ""
            kind = it.get("kind", "-")
            print("  - [%s/%s] %s%s" % (it.get("subject", "-"), kind, it[key], extra))
        print()

    show("台账有、归档缺失", missing)
    show("整卷归档、台账未登记", unregistered)
    show("单题散题（未入卷台账，正常）", single_q)
    show("同区重复登记", duplicates)
    show("疑似 · 需人工辨认", suspect)

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"missing": missing, "unregistered": unregistered,
                       "single_q": single_q, "duplicates": duplicates, "suspect": suspect,
                       "counts": {"ledger": n_ledger, "archive": n_dirs}},
                      fh, ensure_ascii=False, indent=2)

    has_hard = bool(missing or unregistered or duplicates)
    print("结论：%s" % ("存在未闭合差异，见上" if has_hard else "台账与归档一致（单题散题/疑似项需人工确认）"))
    return 1 if has_hard else 0


if __name__ == "__main__":
    sys.exit(main())
