#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B2 只读体检：检测解析 Q MD 公式外“裸数字 + 中文量词”（Rules 1.7）。

只报告、不写盘。中文量词（个/次/分钟/小时/元/页/分/倍/名/种/遍）按 Rules 1.7
应把数字单独包入 $...$ 并与量词间留空格，如 `$40$ 个`；本脚本仅列出疑似项供
AI/人工定稿确认，绝不自动改写（与 fix/wrap 的自动改写职责分离）。

检测范围（高精确率，宁漏勿误）：
  - 默认仅扫描 Q 文件（*-Q<n>.md），不扫整卷源 MD（--all-md 可放开）；
  - 仅扫描解析引用行：`> [!question]` 解析 callout 区内的 `>` 行，以及 callout 外
    含【答案】/【解析】/【详解】/【易错点】/【考点】/【分析】/【解答】/【待确认】/解图
    等解析引导词的 `>` 行；题干普通行（无 `>` 前缀）不扫；
  - 剔除 $...$ 公式段；跳过图片行、双链行、选项标签行（> A.）、表格/HTML 行。

排除（非计量数量，不应包裹）：
  - 序数“第 N 次/个/秒/步/轮/页…”；章节编号 18-5、题号 Q01；
  - “分”后接 式/数/母/子/解/析/量/别/工/布/享/钟（分式、分数、分母、分析…）；
  - 年份/页码/百分号/角度等由量词表与上下文自然排除。

用法：
  python check_bare_quantifiers.py --dir <试卷文件夹> [--dir <试卷文件夹2> ...] [--all-md]
退出码：0=无疑似；1=发现疑似（供闸门/人工处理）；2=未给 --dir。
"""
import argparse
import glob
import os
import re
import sys

# 中文量词（Rules 1.7）；“分钟”置于“分”之前优先匹配
RE_CAND = re.compile(
    r"(?<![\d.A-Za-z])(\d{1,4}(?:\.\d+)?)\s*"
    r"(分钟|小时|个|次|元|页|分|倍|名|种|遍)(?![A-Za-z0-9])"
)
RE_FORMULA = re.compile(r"\$[^$]*\$")
# 去掉 `>` 前缀后的选项标签行（A. / B、 / C．）
RE_OPT_LINE = re.compile(r"^\s*[A-Da-d]\s*[.．、]")
RE_GUIDE = re.compile(
    r"【答案】|【解析】|【详解】|【易错点】|【考点】|【分析】|【解答】|【待确认】|解图"
)
RE_CALLOUT_MARK = re.compile(r"\[!\w+")
# “分”后接这些字时是学科词/其他，而非量词
FEN_BAD_AFTER = set("式数母子解析量别工布享钟")
# 数字前（跳过空白）紧邻“第” → 序数（第 1 次 / 第 3 个方程）
RE_ORD_BEFORE = re.compile(r"第\s*$")
# 数字前紧邻“数字-” → 章节编号（18-5 分式方程中的 5）
RE_CHAP_BEFORE = re.compile(r"\d\s*-\s*$")
# 数字前紧邻 Q/q → 题号（Q01）
RE_Q_BEFORE = re.compile(r"[Qq]\s*$")

# 本仓库解析 callout 用 [!question]- 承载答案解析；其余常见解析类标记一并视为解析区
ANSWER_TAGS = {"[!question", "[!answer", "[!note", "[!tip", "[!example", "[!info"}


def strip_quote_prefix(line):
    """去掉行首引用前缀 `>`（可多级）与紧随空格；非引用行返回 None。"""
    m = re.match(r"^\s*>{1,}\s?", line)
    if not m:
        return None
    return line[m.end():]


def is_answer_callout_mark(content):
    m = RE_CALLOUT_MARK.search(content)
    return bool(m and m.group(0).lower() in ANSWER_TAGS)


def scan_file(path):
    """返回疑似列表 [(lineno, num_unit, context, suggestion), ...]。"""
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().split("\n")

    hits = []
    in_callout = False
    in_fm = False

    for i, raw in enumerate(lines, 1):
        s = raw.strip()

        # frontmatter 状态机（只认文件头第一个 --- 与第二个 ---）
        if i == 1 and s == "---":
            in_fm = True
            continue
        if in_fm:
            if s == "---":
                in_fm = False
            continue

        content = strip_quote_prefix(raw)
        if content is None:
            # 非引用普通行：结束解析 callout；题干行本身不检测
            if in_callout and s != "":
                in_callout = False
            continue

        c = content.strip()
        if c == "":
            continue  # callout 内的 `>` 空行，保持 in_callout 状态

        # 跳过图片 / 双链 / 表格 / HTML 残留
        if c.startswith("![") or "[[" in c or "|" in c or "<td" in c or "<tr" in c or "break-word" in c:
            continue
        # 跳过选项标签行（> A. …）
        if RE_OPT_LINE.match(c):
            continue
        # callout 折叠标记行：进入解析区，自身不检测
        if is_answer_callout_mark(c):
            in_callout = True
            continue

        # 检测范围：解析 callout 区内，或 callout 外的解析引导行
        in_scope = in_callout or bool(RE_GUIDE.search(c))
        if not in_scope:
            continue

        # 剔除 $...$ 公式段（等长占位，保证 m.start() 可回切原始 c）
        masked = RE_FORMULA.sub(lambda m: "\x00" * len(m.group(0)), c)

        for m in RE_CAND.finditer(masked):
            num, unit = m.group(1), m.group(2)
            before = masked[max(0, m.start(1) - 6):m.start(1)]
            after = masked[m.end(2):m.end(2) + 1]

            # 排除序数 / 章节编号 / 题号
            if RE_ORD_BEFORE.search(before):
                continue
            if RE_CHAP_BEFORE.search(before):
                continue
            if RE_Q_BEFORE.search(before):
                continue
            # “分”后接学科词
            if unit == "分" and after in FEN_BAD_AFTER:
                continue

            ctx = c[max(0, m.start() - 16):min(len(c), m.end() + 16)].strip()
            suggestion = "$%s$ %s" % (num, unit)
            hits.append((i, num + unit, ctx, suggestion))

    return hits


def collect_files(d, all_md):
    if all_md:
        return sorted(glob.glob(os.path.join(d, "*.md")))
    files = sorted(glob.glob(os.path.join(d, "*-Q[0-9]*.md")))
    return [p for p in files if re.search(r"-Q\d+\.md$", os.path.basename(p))]


def main():
    ap = argparse.ArgumentParser(
        description="只读检测解析 Q MD 公式外裸数字+中文量词（Rules 1.7），不写盘"
    )
    ap.add_argument("--dir", action="append", default=[], help="卷目录（可重复）")
    ap.add_argument("--all-md", action="store_true", help="扫描全部 .md（默认仅 *-Q<n>.md）")
    args = ap.parse_args()

    if not args.dir:
        ap.print_help()
        print("\n请用 --dir <试卷文件夹> 指定要检查的卷（可重复）；本脚本只读，不写盘。")
        return 2

    scanned = 0
    total_files = 0
    total_hits = 0
    for d in args.dir:
        if not os.path.isdir(d):
            print("!! 跳过不存在目录：" + d)
            continue
        files = collect_files(d, args.all_md)
        for p in files:
            scanned += 1
            hits = scan_file(p)
            if not hits:
                continue
            total_files += 1
            total_hits += len(hits)
            print("[%s]" % os.path.basename(p))
            for ln, nu, ctx, sug in hits:
                print("  L%-4d %s" % (ln, nu))
                print("        上下文: %s" % ctx)
                print("        建议: %s （人工确认；脚本不自动改写）" % sug)

    if total_hits:
        print("=== 共 %d 处疑似，涉及 %d/%d 个文件（只读报告，不自动改写）==="
              % (total_hits, total_files, scanned))
        return 1
    print("=== 未发现疑似裸量词（检查 %d 个 Q 文件）===" % scanned)
    return 0


if __name__ == "__main__":
    sys.exit(main())
