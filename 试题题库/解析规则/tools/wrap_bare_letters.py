# -*- coding: utf-8 -*-
"""幂等包裹初中数学卷公式外的裸拉丁数学字母（Rules 1.7）。

只在公式外文本上补 `$...$`，不增删/改写任何原文字符（全角括号、全角逗号、Unicode 箭头均保留）。
保护（不包裹）：
  - frontmatter、图片行 ![、双链行 [[、callout 标记行 [!、源卷 H1 标题行；
  - 已有 `$...$` 公式段（占位符保护，避免重复包裹/破坏公式）；
  - 结构性选项标记：行首标签 `A. `（含 callout `> A.`）、`【答案】B` 孤立选项答案、`选项A`/`选B`/`B选项`/`A 正确`/`干扰项 B` 等解析正文选项指代；
  - 英文/非数学词（PDF/Image/Rt/URL/FIG/SVG/OCR 等，大小写不敏感）、几何定理缩写（SAS/ASA/AAS/SSS/HL）与小写单位（cm/mm/km/kg/mg/g/s/min/h/ml 等，仅小写精确匹配，避免误杀大写点名 G/H/S）；
  - 形状比喻：引号内或后接“形”的 U/F/Z（如 “U”形、F形、Z形）；
  - 单位 m（数值/公式结束后、后接中文标点/行尾）按上下文判定，变量 m（如（m，…）、m+1、2m-1）包裹；
  - 相邻行内公式边界（还原后形如 `$a$$b$`）自动补一个空格为 `$a$ $b$`，避免 `$$` 粘连。
默认 dry-run；必须用 --dir 指定卷（可重复），不带 --dir 打印用法并退出；--apply 写回并首次备份到 tools/backup_wrap/<卷名>/。
apply 后建议再跑 fix_spacing_units.py --apply 统一 `$` 边界空格（本脚本不负责空格）。
幂等：已包裹的字母位于 `$...$` 内，二次运行不再匹配。
"""
import os, re, glob, shutil, argparse, sys

HERE = os.path.dirname(os.path.abspath(__file__))
# 本脚本位于 试题题库\解析规则\tools\，上两级到 试题题库，再进 初中数学
BASE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "初中数学")
# 不再内置默认卷；无 --dir 时安全退出，避免误扫历史批次
DEFAULT_VOLS = []
BAK = os.path.join(HERE, "backup_wrap")

RE_FORMULA = re.compile(r"\$[^$]*\$")
# 公式外“数字 + 空白 + 符号单位”先合并去空格（40 m -> 40m），随后由 RE_ALL 整体包成 $40m$；
# 单位后接运算符/字母/数字时视为代数式变量（2m-1），不合并
RE_NUM_UNIT_JOIN = re.compile(
    r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s+(cm/s|m/s|km/h|cm|mm|km|kg|mg|min|h|ml|g|m|s)"
    r"(?![A-Za-z0-9\-+*/^=<>])"
)
# 字母/数字开头、由 ASCII 数学字符组成的连续串（可数字开头以覆盖 2m-1；回调内要求含字母）
RE_ALL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_′'.+\-*/^=<>()]*")
RE_HAS_LETTER = re.compile(r"[A-Za-z]")
# 行首选项标签 A. / B、（兼容 callout 引用前缀 > 与多级 >>）
RE_OPT_LABEL = re.compile(r"^(\s*(?:>\s*)*)([A-Da-d])(?=\s*[.．、])")
# 【答案】后孤立选项字母（后接行尾/句读），如 “> 【答案】B”
RE_ANS_OPT = re.compile(r"(【答案】\s*)([A-Da-d])(?=\s*[。．.；;]?\s*$)")
# 选项引用 “选项A”
RE_OPT_REF = re.compile(r"(选项\s*)([A-Da-d])")
# 选项指代 “选B / 故选C / 应选 A / 答案选 D”（选后直接可选空白+选项字母）
RE_OPT_PICK = re.compile(r"(选\s*)([A-Da-d])(?![A-Za-z0-9])")
# 选项指代 “B 选项 / D选项”
RE_OPT_SUFFIX = re.compile(r"([A-Da-d])(\s*选项)")
# 选项判断 “A 正确 / B 错误 / C 对 / D 错”
RE_OPT_JUDGE = re.compile(r"([A-Da-d])(?=\s*(?:正确|错误|符合|不符合|对|错))")
# 选项指代 “干扰项 B / 正确项 C / 备选项 D / 答案项 A”（名词在前、字母在后）
RE_OPT_NOUN = re.compile(r"(干扰项|正确项|错误项|备选项|答案项|候选项)\s*([A-Da-d])(?![A-Za-z0-9])")
# 形状比喻：引号内 U/F/Z
RE_SHAPE_Q = re.compile(r"([\"“‘']\s*)([UFZufz])(\s*[\"”’'])")
# 形状比喻：后接“形”的 U/F/Z
RE_SHAPE_X = re.compile(r"([UFZufz])(?=\s*形)")

# 英文/非数学词：大小写不敏感（PDF、Image、Rt、URL 等）
BLACK_WORD = {
    "pdf", "image", "jpg", "jpeg", "png", "gif", "http", "https", "www", "id",
    "source", "knowledge", "tags", "question", "answer", "callout", "todo", "url",
    "html", "md", "doc", "docx", "rt",
    # 技术/排版缩写（定稿卷裸写，不包 $）：配图阶段标记、矢量图、OCR
    "fig", "svg", "ocr",
    # 几何全等判定定理缩写（多字母大写，正体裸写；区别于线段名 AB/CD 仍需包裹）
    "sas", "asa", "aas", "sss", "hl",
}
# 小写单位：仅精确小写匹配，避免大写点名 G/H/S/M/L 被误杀；单独 l（升）不列入（线名 l 需包裹），毫升用 ml
BLACK_UNIT = {
    "cm", "mm", "km", "kg", "mg", "g", "s", "min", "h", "ml", "cm/s", "m/s", "km/h",
}

SKIP_STATS = {}


def add_skip(key):
    SKIP_STATS[key] = SKIP_STATS.get(key, 0) + 1


def is_unit_m(line, start, end):
    """token 恰为小写 m 时，按上下文判断是否为单位（米）。"""
    if line[start:end] != "m":
        return False
    i = start - 1
    while i >= 0 and line[i] == " ":
        i -= 1
    prev = line[i] if i >= 0 else ""
    j = end
    while j < len(line) and line[j] == " ":
        j += 1
    nxt = line[j] if j < len(line) else ""
    prev_ok = prev.isdigit() or prev == "\x00" or prev == "$"
    next_ok = nxt in "，。；：、）】)" or nxt == "" or nxt == "\n"
    return prev_ok and next_ok


def build_protected(line2):
    """返回需保护（不包裹）的字符区间列表 [(start,end), ...]。"""
    spans = []
    for rx, grp in ((RE_OPT_LABEL, 2), (RE_ANS_OPT, 2), (RE_OPT_REF, 2),
                   (RE_OPT_PICK, 2), (RE_OPT_SUFFIX, 1), (RE_OPT_JUDGE, 1),
                   (RE_OPT_NOUN, 2),
                   (RE_SHAPE_Q, 2), (RE_SHAPE_X, 1)):
        for m in rx.finditer(line2):
            spans.append((m.start(grp), m.end(grp)))
    return spans


def in_spans(pos, spans):
    for a, b in spans:
        if a <= pos < b:
            return True
    return False


def wrap_line(line, in_fm, is_h1):
    raw = line
    if in_fm or is_h1:
        return line, False
    if "![" in line or "[[" in line or "[!" in line:
        return line, False

    # 1) 占位符保护已有公式段
    store = []

    def stash(m):
        store.append(m.group(0))
        return "\x00%d\x00" % (len(store) - 1)

    line2 = RE_FORMULA.sub(stash, line)
    line2 = RE_NUM_UNIT_JOIN.sub(r"\1\2", line2)
    spans = build_protected(line2)

    # 2) 扫描并包裹
    def repl(m):
        t = m.group(0)
        s, e = m.start(), m.end()
        if in_spans(s, spans):
            add_skip("structure")
            return t
        if not RE_HAS_LETTER.search(t):
            return t  # 纯数字/符号串
        if t.lower() in BLACK_WORD:
            add_skip("blacklist_word")
            return t
        if t in BLACK_UNIT:
            add_skip("blacklist_unit")
            return t
        if t == "m" and is_unit_m(line2, s, e):
            add_skip("unit_m")
            return t
        add_skip("wrap")
        return "$" + t + "$"

    line3 = RE_ALL.sub(repl, line2)

    # 3) 还原公式段
    def unstash(m):
        return store[int(m.group(1))]

    line4 = re.sub(r"\x00(\d+)\x00", unstash, line3)
    # 相邻行内公式边界（如 $①$$B$、$C$$\left(...\right)$）补空格，避免 $$ 粘连
    line4 = re.sub(r"\$\$", "$ $", line4)
    return line4, (line4 != raw)


def resolve_targets(args):
    if not args.dir:
        return []
    return [d if os.path.isabs(d) else os.path.join(BASE, d) for d in args.dir]


def main():
    ap = argparse.ArgumentParser(description="幂等包裹数学卷公式外裸拉丁字母")
    ap.add_argument("--apply", action="store_true", help="写回（默认仅 dry-run）")
    ap.add_argument("--dir", action="append", default=[], help="卷目录（可重复）")
    args = ap.parse_args()
    apply = args.apply
    targets = resolve_targets(args)
    if not targets:
        ap.print_help()
        print("\n请用 --dir <试卷文件夹> 指定要处理的卷（可重复）；默认仅 dry-run，加 --apply 才写回。")
        return 2

    total_files = total_lines = 0
    samples = []
    for d in targets:
        v = os.path.basename(d.rstrip(os.sep))
        if not os.path.isdir(d):
            print("!! 跳过不存在目录：" + d)
            continue
        for fn in sorted(glob.glob(os.path.join(d, "*.md"))):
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
                new, ch = wrap_line(line, in_fm, is_h1)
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
    print("skip stats =", dict(SKIP_STATS))
    for fn, ln, old, new in samples:
        print("[%s:%d]" % (fn, ln))
        print("  - " + old)
        print("  + " + new)


if __name__ == "__main__":
    sys.exit(main())
