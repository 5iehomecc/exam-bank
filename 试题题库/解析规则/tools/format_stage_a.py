# -*- coding: utf-8 -*-
"""阶段 A 格式化批修（Rules 第二章六项任务中尚未脚本化的机械改写）。

覆盖 4 项（只动格式标记/空格，不增删题干文字）：
  1. 题号归一：行首 `1、` → `1. `（2.1）
  2. 圈号包裹：连续圈号 `①②` → `$①②$`，公式内 / cases `\\text{①}` 豁免（1.2 / 2.2）
  3. 选项前缀归一：`(A)` / `[A]` / `（A）` → `A. `；同行多选项逐项拆行并保留空行（2.5）
  4. 填空线归一：连续下划线 → `___`；左右各留空格，括号内 `（ ___ ）`，后接标点前留空格（2.3）

已有脚本不重复做：
  - wrap_bare_letters.py：公式外裸拉丁字母 / 数字+单位包裹
  - fix_spacing_units.py：公式 `$` 边界空格、独立数字空格、Tab 还原

保护（不改写）：frontmatter、图片行 `![`、双链行 `[[`、callout 标记行 `[!`、源卷 H1 标题行、
已在 `$...$` 内的内容、cases 内 `\\text{①}`。

用法：
  python format_stage_a.py --dir <试卷文件夹> [--dir <试卷文件夹2> ...]
  默认 dry-run，仅打印拟改动；加 --apply 写回，写回前首次备份到 backup_format/<卷名>/。
  --dir 可传绝对路径，或相对学科根的卷名；无 --dir 打印用法并退出码 2。
"""
import argparse
import glob
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# 学科根：上两级到 试题题库；不硬编码“初中数学”，--dir 传绝对路径即可跨学科
BAK = os.path.join(HERE, "backup_format")

CIRCLE = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫"
RE_FORMULA = re.compile(r"\$[^$]*\$")
# 行首题号：`1、` / `1．` / `1.` 前的顿号（允许 callout `> ` 前缀、缩进）
RE_NUM_DUN = re.compile(r"^(\s*(?:>\s*)*)(\d+)\s*、")
# 选项前缀：(A) [A] （A），容忍前缀后空白
RE_OPT_PREFIX = re.compile(r"[(【\[]\s*([A-Da-d])\s*[)】\]]")
# 连续圈号（含上标变体不在此列，按 2.7.5 另查）
RE_CIRCLE_RUN = re.compile("[" + CIRCLE + "]{1,}")
# 连续下划线
RE_BLANK_RUN = re.compile(r"_{4,}")
# 填空线紧邻需补空格的字符：数字 / 字母 / $ / 括号 / 标点
RE_BLANK_LEFT_NEED = re.compile(r"[A-Za-z0-9$（(【\[。．，,；;：:！!？?）)】\].]")
RE_BLANK_RIGHT_NEED = re.compile(r"[A-Za-z0-9$）)】\]。．，,；;：:！!？?（(【\].]")

SKIP = {}


def add_skip(key):
    SKIP[key] = SKIP.get(key, 0) + 1


def strip_protected(line2):
    """占位保护已有公式段与 cases 内 \\text{①}，返回 (占位串列表, 替换后行)。"""
    store = []

    def stash(m):
        store.append(m.group(0))
        return "\x00%d\x00" % (len(store) - 1)

    out = RE_FORMULA.sub(stash, line2)
    out = re.sub(r"\\text\{[" + CIRCLE + r"]\}", stash, out)
    return store, out


def is_protected_line(line, in_fm, is_h1):
    if in_fm or is_h1:
        return True
    if "![" in line or "[[" in line or "[!" in line:
        return True
    return False


def fix_question_no(line):
    """题号 `1、` → `1. `。"""
    return RE_NUM_DUN.sub(r"\1\2. ", line)


def fix_option_prefix(line):
    """(A)/[A]/（A）→ `A. `；同行多选项拆行 + 空行。前缀后空格压成单个。"""
    # 前缀归一，括号内空白一并清掉
    line = RE_OPT_PREFIX.sub(r"\1. ", line)
    # 前缀后多余空白压成单个空格（`A.  文字` → `A. 文字`）
    line = re.sub(r"([A-Da-d])\.\s{2,}", r"\1. ", line)
    # 同行拆分：选项前缀须在行首或空白之后，避免词内字母+点被误拆
    parts = re.split(r"(?:^|\s)(?=[A-Da-d][.．、])", line)
    parts = [p.strip() for p in parts if p.strip()]
    if len(parts) <= 1:
        return line, False
    ok = all(re.match(r"^[A-Da-d][.．、]", p) for p in parts)
    if not ok:
        return line, False
    return "\n\n".join(parts), True


def fix_circles(line):
    """圈号包裹 `$①②$`；跳过占位公式段与 cases 内 \\text{①}。"""
    return RE_CIRCLE_RUN.sub(lambda m: "$" + m.group(0) + "$", line)


def fix_blank(line):
    """填空线归一：多下划线 → `___`，左右补空格。"""
    def repl(m):
        return "___"
    line = RE_BLANK_RUN.sub(repl, line)
    # 左侧紧邻需补空格：`x___` → `x ___`（汉字不强加，遵循 2.3 自动批修口径）
    line = re.sub(r"([A-Za-z0-9$（(【\[。．，,；;：:！!？?）)】\]])___", r"\1 ___", line)
    # 右侧紧邻需补空格：`___x` → `___ x`
    line = re.sub(r"___([A-Za-z0-9$）)】\]。．，,；;：:！!？?（(【\[])", r"___ \1", line)
    return line


def transform_line(line, in_fm, is_h1):
    raw = line
    if is_protected_line(line, in_fm, is_h1):
        return line, False
    store, line2 = strip_protected(line)
    changed = False

    new = fix_question_no(line2)
    if new != line2:
        changed = True
    line2 = new

    new, ch = fix_option_prefix(line2)
    if ch:
        changed = True
    line2 = new

    line2 = fix_circles(line2)
    line2 = fix_blank(line2)

    # 还原占位公式段
    def unstash(m):
        return store[int(m.group(1))]
    line2 = re.sub(r"\x00(\d+)\x00", unstash, line2)

    return line2, (line2 != raw)


def resolve_targets(args):
    if not args.dir:
        return []
    out = []
    for d in args.dir:
        if os.path.isabs(d):
            out.append(d)
        else:
            # 相对学科根：上两级到 试题题库 下按学科子目录查找卷名
            out.append(d)
    return out


def main():
    ap = argparse.ArgumentParser(description="阶段 A 格式化批修（题号/圈号/选项/填空线）")
    ap.add_argument("--apply", action="store_true", help="写回（默认仅 dry-run）")
    ap.add_argument("--dir", action="append", default=[], help="卷目录（可重复）")
    args = ap.parse_args()
    apply = args.apply
    targets = resolve_targets(args)
    if not targets:
        ap.print_help()
        print("\n请用 --dir <试卷文件夹> 指定要处理的卷（可重复）；默认 dry-run，加 --apply 才写回。")
        return 2

    total_files = total_lines = 0
    samples = []
    for d in targets:
        v = os.path.basename(d.rstrip(os.sep))
        if not os.path.isdir(d):
            print("!! 跳过不存在目录：" + d)
            continue
        for fn in sorted(glob.glob(os.path.join(d, "*.md"))):
            # 阶段 A 只处理源卷 MD，不碰 Q 文件（-Qnn.md）
            if re.search(r"-Q\d+\.md$", os.path.basename(fn)):
                continue
            with open(fn, encoding="utf-8") as f:
                lines = f.read().splitlines(keepends=True)
            in_fm = False
            changed = 0
            out = []
            for i, line in enumerate(lines):
                s = line.strip()
                if i == 0 and s == "---":
                    in_fm = True
                elif in_fm and s == "---":
                    in_fm = False
                is_h1 = line.lstrip().startswith("# ")
                new, ch = transform_line(line, in_fm, is_h1)
                if ch:
                    changed += 1
                    samples.append((os.path.basename(fn), i + 1,
                                    line.rstrip()[:130], new.rstrip()[:130]))
                out.append(new)
            if changed:
                total_files += 1
                total_lines += changed
                if apply:
                    bdir = os.path.join(BAK, v)
                    os.makedirs(bdir, exist_ok=True)
                    bpath = os.path.join(bdir, os.path.basename(fn))
                    if not os.path.exists(bpath):
                        shutil.copy2(fn, bpath)
                    with open(fn, "w", encoding="utf-8", newline="") as f:
                        f.writelines(out)

    mode = "APPLY" if apply else "DRY-RUN"
    print("=== %s === changed_files=%d changed_lines=%d" % (mode, total_files, total_lines))
    print("skip stats =", dict(SKIP))
    for fn, ln, old, new in samples:
        print("[%s:%d]" % (fn, ln))
        print("  - " + old)
        print("  + " + new)
    return 0


if __name__ == "__main__":
    sys.exit(main())
